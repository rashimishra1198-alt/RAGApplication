from pathlib import Path

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import func, select, text

from app.contracts import (
    AnalysisPage, AnalysisReport, Answer, ChangeRequest, Dashboard,
    DocumentInfo, DocumentPage, DocumentType, QuestionRequest,
)
from app.persistence import AnalysisRecord, DocumentRecord, DocumentVersion, EvaluationRun


router = APIRouter(prefix="/api/v1")


def runtime(request: Request):
    return request.app.state.runtime


@router.get("/ready")
def ready(request: Request):
    rt = runtime(request)
    checks = {}
    for name, check in {
        "postgresql" if rt.config.database_url.startswith("postgresql") else "sqlite": lambda: _check_database(rt),
        "qdrant": lambda: rt.store.ensure_collection(),
        "ollama": lambda: _check_ollama(rt),
    }.items():
        try:
            check()
            checks[name] = "ready"
        except Exception:
            request.app.state.logger.exception("Readiness check failed: %s", name)
            checks[name] = "unavailable"
    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=200 if all(v == "ready" for v in checks.values()) else 503,
        content={"status": "ready" if all(v == "ready" for v in checks.values()) else "degraded",
                 "dependencies": checks},
    )


def _check_database(rt):
    with rt.database.sessions() as session:
        session.execute(text("SELECT 1"))
        session.execute(select(DocumentRecord.id).limit(1))


def _check_ollama(rt):
    with httpx.Client(timeout=5, trust_env=False) as client:
        response = client.get(f"{rt.config.ollama_host}/api/tags")
        response.raise_for_status()
        names = {m["name"].removesuffix(":latest") for m in response.json()["models"]}
        if any(m.removesuffix(":latest") not in names for m in (
            rt.config.ollama_model, rt.config.embedding_model
        )):
            raise RuntimeError("Required local models are unavailable.")


@router.get("/documents", response_model=DocumentPage)
def documents(request: Request, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    rt = runtime(request)
    with rt.database.sessions() as session:
        query = select(DocumentRecord, DocumentVersion).join(
            DocumentVersion,
            (DocumentVersion.document_id == DocumentRecord.id)
            & (DocumentVersion.version == DocumentRecord.version),
        ).where(DocumentRecord.status != "deleted")
        total = session.scalar(select(func.count()).select_from(query.subquery()))
        rows = session.execute(query.order_by(DocumentRecord.created_at.desc()).offset(offset).limit(limit))
        return DocumentPage(
            items=[rt.documents.info(r, v) for r, v in rows],
            total=total, offset=offset, limit=limit,
        )


@router.post("/documents", response_model=DocumentInfo, status_code=201)
async def upload(request: Request, file: UploadFile = File(...), document_type: DocumentType = Form("other")):
    rt = runtime(request)
    content = await file.read(rt.config.max_upload_bytes + 1)
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(rt.documents.upload, file.filename or "", content, document_type)


@router.put("/documents/{document_id}", response_model=DocumentInfo)
async def replace(document_id: str, request: Request, file: UploadFile = File(...),
                  document_type: DocumentType = Form("other")):
    rt = runtime(request)
    content = await file.read(rt.config.max_upload_bytes + 1)
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(rt.documents.upload, file.filename or "", content, document_type, document_id)


@router.delete("/documents/{document_id}", status_code=204)
def delete(document_id: str, request: Request):
    runtime(request).documents.delete(document_id)
    return Response(status_code=204)


@router.get("/documents/{document_id}/versions/{version}")
def document_version(document_id: str, version: int, request: Request):
    with runtime(request).database.sessions() as session:
        record = session.get(DocumentRecord, document_id)
        stored = session.get(DocumentVersion, f"{document_id}:{version}")
        if not record or not stored:
            raise HTTPException(404, "Document version not found.")
        return Response(
            stored.content, media_type="application/octet-stream",
            headers={"Content-Disposition": 'attachment; filename="document-source"',
                     "X-Content-Type-Options": "nosniff"},
        )


@router.post("/documents/ingest", response_model=list[DocumentInfo])
def seed(request: Request):
    rt = runtime(request)
    root = Path(__file__).resolve().parents[1] / "knowledge-base"
    kinds = {"requirements": "requirements", "api-specs": "api_specs",
             "test-cases": "test_cases", "defects": "defects", "release-notes": "release_notes"}
    results = []
    for file in sorted(root.rglob("*")):
        if not file.is_file() or file.suffix.lower() not in {".json", ".csv", ".yml", ".yaml", ".md", ".txt"}:
            continue
        with rt.database.sessions() as session:
            existing = session.scalar(select(DocumentRecord).where(DocumentRecord.filename == file.name))
        results.append(rt.documents.upload(
            file.name, file.read_bytes(), kinds.get(file.parent.name, "other"),
            existing.id if existing else None,
        ))
    return results


@router.post("/documents/reconcile")
def reconcile(request: Request):
    rt = runtime(request)
    with rt.documents.lock:
        return {"removed_inactive_vectors": rt.documents.reconcile()}


@router.post("/rag/ask", response_model=Answer)
def ask(question: QuestionRequest, request: Request):
    rt = runtime(request)
    evidence = rt.analysis.retrieve(question.question, question.limit)
    return rt.rag.answer_from_evidence(question.question, evidence)


@router.post("/releases/analyze", response_model=AnalysisReport, status_code=201)
def analyze(change: ChangeRequest, request: Request):
    return runtime(request).analysis.analyze(change)


@router.get("/releases", response_model=AnalysisPage)
def releases(request: Request, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
             search: str = Query("", max_length=200), risk_level: str | None = None):
    query = select(AnalysisRecord)
    if search:
        query = query.where(AnalysisRecord.change_description.icontains(search, autoescape=True))
    if risk_level:
        if risk_level not in {"LOW", "MEDIUM", "HIGH", "INSUFFICIENT_EVIDENCE"}:
            raise ValueError("Unknown risk level.")
        query = query.where(AnalysisRecord.risk_level == risk_level)
    with runtime(request).database.sessions() as session:
        total = session.scalar(select(func.count()).select_from(query.subquery()))
        records = session.scalars(query.order_by(AnalysisRecord.created_at.desc()).offset(offset).limit(limit))
        return {"items": [r.report for r in records], "total": total, "offset": offset, "limit": limit}


@router.get("/releases/{analysis_id}", response_model=AnalysisReport)
@router.get("/releases/{analysis_id}/impact", response_model=AnalysisReport)
def release(analysis_id: str, request: Request):
    with runtime(request).database.sessions() as session:
        record = session.get(AnalysisRecord, analysis_id)
        if record is None:
            raise LookupError("Analysis not found.")
        return record.report


@router.get("/dashboard", response_model=Dashboard)
def dashboard(request: Request):
    with runtime(request).database.sessions() as session:
        counts = dict(session.execute(select(
            AnalysisRecord.risk_level, func.count()
        ).group_by(AnalysisRecord.risk_level)).all())
        total_docs = session.scalar(select(func.count()).select_from(DocumentRecord).where(
            DocumentRecord.status == "indexed"
        ))
        recent = session.scalars(select(AnalysisRecord).order_by(AnalysisRecord.created_at.desc()).limit(5))
        return Dashboard(
            total_analyses=sum(counts.values()), high=counts.get("HIGH", 0),
            medium=counts.get("MEDIUM", 0), low=counts.get("LOW", 0),
            insufficient_evidence=counts.get("INSUFFICIENT_EVIDENCE", 0),
            documents_indexed=total_docs, recent_analyses=[AnalysisReport(**r.report) for r in recent],
        )


@router.get("/evaluations")
def evaluations(request: Request, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    with runtime(request).database.sessions() as session:
        rows = session.scalars(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).offset(offset).limit(limit))
        return {"items": [{"id": r.id, "created_at": r.created_at.isoformat(), "report": r.report} for r in rows],
                "total": session.scalar(select(func.count()).select_from(EvaluationRun)),
                "offset": offset, "limit": limit}
