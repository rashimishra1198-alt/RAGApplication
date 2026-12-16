import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy import func, select

from app.api import router
from app.config import Settings
from app.contracts import ChangeRequest, Evidence
from app.http_support import BodyLimitMiddleware, error_response
from app.persistence import AnalysisRecord, Base, Database, DocumentRecord
from app.runtime import Runtime
from app.services.documents import DocumentConflict
from app.services.rag_service import RAGService
from app.services.risk_scoring import RiskScorer


class SyntheticEmbeddings:
    def embed(self, text):
        return [0.0, 1.0, 0.0] if any(w in text.lower() for w in ("avatar", "profile")) else [1.0, 0.0, 0.0]

    def embed_many(self, texts):
        return [self.embed(text) for text in texts]


@pytest.fixture
def rt(tmp_path):
    config = Settings(database_url=f"sqlite:///{tmp_path}/test.db", vector_size=3)
    client = QdrantClient(":memory:")
    runtime = Runtime(config, client)
    Base.metadata.create_all(runtime.database.engine)
    runtime.documents.embeddings = SyntheticEmbeddings()
    yield runtime
    runtime.database.engine.dispose()
    client.close()


@pytest.fixture
def api(rt):
    app = FastAPI()
    app.include_router(router)
    app.state.runtime = rt
    app.state.logger = Mock()
    app.add_middleware(BodyLimitMiddleware, max_bytes=rt.config.max_upload_bytes + 65536)

    async def invalid(request, exc):
        return error_response(request, 409 if isinstance(exc, DocumentConflict) else 400, str(exc))

    app.add_exception_handler(ValueError, invalid)
    with TestClient(app) as client:
        yield client


def upload(rt, content=None, kind="requirements", filename="refund.json"):
    content = content or json.dumps([{
        "requirement_id": "REQ-REF-001", "title": "Prevent duplicate refunds",
        "criticality": "critical", "service_name": "payments",
        "description": "Duplicate refunds must return HTTP 409."
    }]).encode()
    return rt.documents.upload(filename, content, kind)


def test_document_lifecycle_replacement_and_historical_source(rt, api):
    original = upload(rt, b"Refund validation. " * 70, filename="refund.txt")
    assert original.chunks > 1
    with pytest.raises(DocumentConflict):
        upload(rt, b"Refund validation. " * 70, filename="refund.txt")
    replacement = rt.documents.upload("refund.txt", b"Refund validation updated.", "requirements", original.id)
    assert replacement.version == 2 and replacement.chunks == 1
    assert rt.store.client.count(rt.store.collection_name).count == 1
    assert rt.documents.upload("refund.txt", b"Refund validation updated.", "requirements", original.id).version == 2
    result = rt.analysis.retrieve("Refund change")
    assert len(result) == 1 and result[0].version == 2
    assert api.get(f"/api/v1/documents/{original.id}/versions/1").content == b"Refund validation. " * 70
    rt.documents.delete(original.id)
    assert rt.analysis.retrieve("Refund change") == []
    assert rt.store.client.count(rt.store.collection_name).count == 0


def test_failed_replacement_preserves_active_document(rt):
    original = upload(rt)
    rt.documents.embeddings = Mock()
    rt.documents.embeddings.embed_many.side_effect = RuntimeError("Ollama unavailable")
    with pytest.raises(RuntimeError):
        rt.documents.upload("refund.json", b'[{"title":"replacement"}]', "requirements", original.id)
    assert rt.documents.active_versions() == [f"{original.id}:1"]
    with rt.database.sessions() as session:
        assert session.get(DocumentRecord, original.id).version == 1


def test_analysis_persistence_deduplication_and_irrelevance(rt, api):
    upload(rt)
    payload = {"release_id": "REL-001", "change_description": "Change duplicate refund validation"}
    response = api.post("/api/v1/releases/analyze", json=payload)
    assert response.status_code == 201
    report = response.json()
    assert report["risk_score"] is not None
    assert report["impacted_requirements"][0]["entity_id"] == "REQ-REF-001"
    assert report["score_breakdown"][0]["points"] == 25
    assert api.get(f"/api/v1/releases/{report['id']}").json() == report
    assert api.get("/api/v1/dashboard").json()["total_analyses"] == 1
    assert api.get("/api/v1/releases?search=duplicate").json()["total"] == 1
    assert api.get("/api/v1/releases?search=%25").json()["total"] == 0
    unrelated = api.post("/api/v1/releases/analyze", json={
        **payload, "change_description": "Change avatar image cropping in user profile UI"
    }).json()
    assert unrelated["risk_level"] == "INSUFFICIENT_EVIDENCE"
    assert unrelated["risk_score"] is None and unrelated["evidence"] == []
    assert unrelated["impacted_test_cases"] == []
    with Database(rt.config.database_url).sessions() as session:
        assert session.scalar(select(func.count()).select_from(AnalysisRecord)) == 2


def test_metadata_service_filter_applies_to_dense_and_lexical(rt):
    upload(rt)
    assert rt.analysis.retrieve("Refund validation", service_name="payments")
    assert rt.analysis.retrieve("Refund validation", service_name="inventory") == []


@pytest.mark.parametrize("filename,content", [
    ("file.exe", b"refund"), ("file.txt", b""), ("file.txt", b" "),
    ("bad.json", b"{broken"), ("bad.yml", b"a: [broken"),
    ("../file.txt", b"refund"), ("bad.pdf", b"not a pdf"),
    ("bad.docx", b"not a zip"), ("bad.txt", b"\xff\xff"),
])
def test_invalid_uploads_are_rejected_without_indexing(rt, filename, content):
    with pytest.raises(ValueError):
        rt.documents.upload(filename, content, "other")
    assert rt.documents.active_versions() == []


def test_upload_api_validation_and_pagination(api):
    response = api.post("/api/v1/documents", files={"file": ("one.txt", b"Refund data")},
                        data={"document_type": "requirements"})
    assert response.status_code == 201
    assert api.get("/api/v1/documents?limit=1").json()["total"] == 1
    assert api.post("/api/v1/documents", files={"file": ("one.txt", b"Refund data")}).status_code == 409
    assert api.post("/api/v1/documents", files={"file": ("two.txt", b"data")},
                    data={"document_type": "not-a-type"}).status_code == 422
    assert api.post("/api/v1/releases/analyze", json={}).status_code == 422
    assert api.post("/api/v1/rag/ask", json={"question": "   "}).status_code == 422


def test_docx_extracts_text(rt):
    from docx import Document
    source = Document()
    source.add_paragraph("Refund validation must reject duplicates.")
    buffer = BytesIO()
    source.save(buffer)
    info = rt.documents.upload("refund.docx", buffer.getvalue(), "requirements")
    assert info.chunks == 1
    assert "reject duplicates" in rt.analysis.retrieve("Refund validation")[0].text


def test_oversized_upload(rt):
    rt.config.max_upload_bytes = 10
    with pytest.raises(ValueError, match="limit"):
        rt.documents.upload("file.txt", b"x" * 11, "other")


def make_evidence(category="requirements", metadata=None):
    return Evidence(
        citation="S1", point_id="p1", document_id="d1", version=1, source="refund.json",
        record_id="REQ-1", chunk_index=0, category=category, text="Refund returns 409.",
        similarity=0.8, retrieval_score=0.03, metadata=metadata or {},
    )


def test_risk_does_not_count_duplicate_chunks_and_explains_sum():
    scorer = RiskScorer(Settings().risk_weights)
    evidence = make_evidence(metadata={"criticality": "critical"})
    score, level, breakdown = scorer.score([evidence], "high")
    duplicate = evidence.model_copy(update={"chunk_index": 1, "citation": "S2"})
    assert scorer.score([evidence, duplicate], "high")[0] == score
    assert score == round(sum(f.points for f in breakdown))
    assert 0 <= score <= 100
    assert scorer.score([], "critical") == (None, "INSUFFICIENT_EVIDENCE", [])


@pytest.mark.parametrize("severity,expected_score,expected_level", [
    ("low", 25, "LOW"), ("medium", 50, "MEDIUM"),
    ("high", 75, "HIGH"), ("critical", 100, "HIGH"),
])
def test_risk_boundaries(severity, expected_score, expected_level):
    weights = {key: 0 for key in Settings().risk_weights}
    weights["change_severity"] = 100
    scorer = RiskScorer(weights, medium=50, high=75)
    assert scorer.score([make_evidence()], severity)[:2] == (expected_score, expected_level)


def test_critical_defect_and_coverage_factors():
    scorer = RiskScorer(Settings().risk_weights)
    req = make_evidence(metadata={"criticality": "critical", "requirement_id": "REQ-1"})
    defect = make_evidence("defects", {"severity": "critical"}).model_copy(update={"record_id": "BUG-1"})
    test = make_evidence("test_cases", {"requirement_id": "REQ-1"}).model_copy(update={"record_id": "TC-1"})
    before = scorer.score([req, defect], "critical")
    after = scorer.score([req, defect, test], "critical")
    assert before[0] - after[0] == 15
    assert before[1] == "HIGH"
    assert next(f for f in after[2] if f.factor == "defects").points == 25
    with pytest.raises(ValueError):
        RiskScorer({"bad": 100})


@pytest.mark.parametrize("output", [
    "", "not json", '{"answer":"","insufficient":false}',
    '{"answer":"Refund returns 409.","insufficient":false}',
    '{"answer":"Refund returns 409 [S99].","insufficient":false}',
    '{"answer":"Run TC-INVENTED-01 [S1].","insufficient":false}',
])
def test_strict_rag_rejects_unsupported_output(output):
    client = Mock()
    client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content=output))
    with pytest.raises(RuntimeError):
        RAGService(ollama_client=client).answer_from_evidence("Refund behavior?", [make_evidence()])


def test_strict_rag_valid_answer_and_no_evidence():
    client = Mock()
    service = RAGService(ollama_client=client)
    assert service.answer_from_evidence("Unknown?", []).status == "INSUFFICIENT_EVIDENCE"
    client.chat.assert_not_called()
    client.chat.return_value = SimpleNamespace(message=SimpleNamespace(
        content='{"answer":"Refund returns 409 [S1].","insufficient":false}'
    ))
    answer = service.answer_from_evidence("Refund?", [make_evidence()])
    assert answer.status == "ANSWERED" and answer.sources[0].citation == "S1"


def test_failed_analysis_not_persisted(rt):
    upload(rt)
    rt.documents.embeddings = Mock()
    rt.documents.embeddings.embed.side_effect = RuntimeError("Unavailable")
    with pytest.raises(RuntimeError):
        rt.analysis.analyze(ChangeRequest(release_id="REL-1", change_description="Change refund behavior"))
    with rt.database.sessions() as session:
        assert session.scalar(select(func.count()).select_from(AnalysisRecord)) == 0


def test_cross_document_entity_deduplication_and_linked_test_identity(rt):
    upload(rt)
    duplicate = json.dumps([{
        "requirement_id": "REQ-REF-001", "title": "Prevent duplicate refunds",
        "criticality": "critical"
    }]).encode()
    upload(rt, duplicate, filename="copy.json")
    tests = json.dumps([{
        "test_case_id": "TC-REF-001", "requirement_id": "REQ-REF-001",
        "title": "Reject duplicate refunds"
    }]).encode()
    upload(rt, tests, kind="test_cases", filename="tests.json")
    report = rt.analysis.analyze(ChangeRequest(
        release_id="REL-DEDUP", change_description="Change duplicate refund validation"
    ))
    assert len(report.impacted_requirements) == 1
    assert report.impacted_test_cases[0].entity_id == "TC-REF-001"
    assert next(f for f in report.score_breakdown if f.factor == "requirements").points == 2
    assert next(f for f in report.score_breakdown if f.factor == "coverage_gap").points == 0


def test_strict_rag_repairs_missing_citation_once():
    client = Mock()
    client.chat.side_effect = [
        SimpleNamespace(message=SimpleNamespace(content='{"answer":"Returns 409.","insufficient":false}')),
        SimpleNamespace(message=SimpleNamespace(content='{"answer":"Returns 409 [S1].","insufficient":false}')),
    ]
    answer = RAGService(ollama_client=client).answer_from_evidence("Refund?", [make_evidence()])
    assert answer.status == "ANSWERED"
    assert client.chat.call_count == 2


def test_retry_after_partial_vector_write_cannot_activate_stale_chunks(rt, monkeypatch):
    original = upload(rt, b"Refund validation.", filename="refund.txt")
    upsert = rt.store.upsert_chunks

    def fail_after_write(chunks, embeddings):
        upsert(chunks, embeddings)
        raise RuntimeError("Interrupted after vector write")

    monkeypatch.setattr(rt.store, "upsert_chunks", fail_after_write)
    with pytest.raises(RuntimeError):
        rt.documents.upload("refund.txt", b"Refund validation. " * 100, "requirements", original.id)
    assert len(rt.analysis.retrieve("Refund validation")) == 1
    monkeypatch.setattr(rt.store, "upsert_chunks", upsert)
    rt.documents.upload("refund.txt", b"Refund corrected.", "requirements", original.id)
    assert rt.store.client.count(rt.store.collection_name).count == 1
    assert rt.analysis.retrieve("Refund corrected")[0].text == "Refund corrected."


def test_deleted_document_can_be_reindexed_without_silent_noop(rt):
    original = upload(rt)
    rt.documents.delete(original.id)
    with rt.database.sessions() as session:
        from app.persistence import DocumentVersion
        content = session.get(DocumentVersion, f"{original.id}:1").content
    restored = rt.documents.upload("refund.json", content, "requirements", original.id)
    assert restored.status == "indexed" and restored.version == 2
    assert rt.analysis.retrieve("Refund validation")


def test_pdf_extracts_text(rt):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=400)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
    })
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 300 Td (Duplicate refund returns HTTP 409.) Tj ET")
    page[NameObject("/Contents")] = stream
    buffer = BytesIO()
    writer.write(buffer)
    info = rt.documents.upload("refund.pdf", buffer.getvalue(), "requirements")
    assert info.chunks == 1
    assert "HTTP 409" in rt.analysis.retrieve("Refund validation")[0].text


def test_request_body_limit(api, rt):
    response = api.post("/api/v1/documents", files={
        "file": ("oversized.txt", b"x" * (rt.config.max_upload_bytes + 100_000))
    })
    assert response.status_code == 413
    assert rt.documents.active_versions() == []


def test_production_api_dependency_error_is_safe(rt, monkeypatch):
    import app.main as main
    upload(rt)
    monkeypatch.setattr(main, "QdrantClient", Mock())
    monkeypatch.setattr(main, "Runtime", lambda config, client: rt)
    rt.documents.embeddings = Mock()
    rt.documents.embeddings.embed.side_effect = RuntimeError("private-internal-connection-detail")
    with TestClient(main.app, raise_server_exceptions=False) as client:
        response = client.post("/api/v1/releases/analyze", json={
            "release_id": "REL-FAILED", "change_description": "Change refund validation"
        })
    assert response.status_code == 503
    assert "private-internal" not in response.text
    assert response.json()["request_id"]
