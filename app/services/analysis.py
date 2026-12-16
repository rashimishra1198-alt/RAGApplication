from collections import defaultdict
from uuid import uuid4

from app.contracts import (
    AnalysisReport, ChangeRequest, Evidence, Impact, Recommendation,
)
from app.persistence import AnalysisRecord, AuditEvent, utcnow
from app.services.documents import DocumentService, version_filter
from app.services.hybrid_retrieval import hybrid_search
from app.services.release_impact_service import ReleaseImpactService
from app.services.risk_scoring import RiskScorer, entity_key


class AnalysisService:
    def __init__(self, documents: DocumentService, scorer: RiskScorer):
        self.documents = documents
        self.scorer = scorer

    def retrieve(self, query: str, limit: int = 15, service_name: str | None = None) -> list[Evidence]:
        active = self.documents.active_versions()
        if not active:
            return []
        query_filter = version_filter(active)
        if service_name:
            from qdrant_client import models
            query_filter.must.append(models.FieldCondition(
                key="service_name", match=models.MatchValue(value=service_name)
            ))
        results = hybrid_search(
            self.documents.store, self.documents.embeddings, query, limit=limit,
            min_similarity_score=ReleaseImpactService.MIN_SIMILARITY_SCORE,
            query_filter=query_filter,
        )
        evidence = []
        seen = set()
        for point, score in results:
            payload = point.payload or {}
            if payload.get("version_id") not in active or str(point.id) in seen:
                continue
            if not payload.get("text", "").strip() or not payload.get("source"):
                raise RuntimeError("Managed evidence has invalid source metadata.")
            seen.add(str(point.id))
            evidence.append(Evidence(
                citation=f"S{len(evidence) + 1}", point_id=str(point.id),
                document_id=payload["document_id"], version=payload["version"],
                source=payload["source"], record_id=payload.get("record_id"),
                chunk_index=payload["chunk_index"], category=payload["category"],
                text=payload["text"], similarity=point.score, retrieval_score=score,
                metadata={k: v for k, v in payload.items() if k not in {"text"}},
            ))
        return evidence

    def analyze(self, request: ChangeRequest) -> AnalysisReport:
        evidence = self.retrieve(request.change_description, request.limit, request.service_name)
        score, level, factors = self.scorer.score(evidence, request.change_severity)
        groups = defaultdict(list)
        for item in evidence:
            groups[entity_key(item)].append(item)
        impacts: dict[str, list[Impact]] = defaultdict(list)
        for (category, record_id), items in groups.items():
            impacts[category].append(Impact(
                entity_id=record_id, title=str(items[0].metadata.get("title") or record_id),
                category=category,
                reason="Potential impact: accepted semantic evidence relates this entity to the change; human review required.",
                citations=[item.citation for item in items],
            ))
        recommendations = [
            Recommendation(
                text=f"Run and review the retrieved test {item.entity_id}: {item.title}.",
                citations=item.citations, kind="evidence_based",
            ) for item in impacts["test_cases"]
        ]
        if impacts["defects"]:
            recommendations.append(Recommendation(
                text="Recheck the failure scenarios described by the related historical defects.",
                citations=[c for i in impacts["defects"] for c in i.citations],
            ))
        if any(f.factor == "coverage_gap" and f.points > 0 for f in factors):
            recommendations.append(Recommendation(
                text="Review missing requirement-to-test links and add regression coverage where genuinely absent.",
                citations=[e.citation for e in evidence if e.category == "requirements"],
            ))
        if not evidence:
            recommendations.append(Recommendation(
                text="Supporting evidence is insufficient. Index relevant documents before assessing release readiness.",
                citations=[],
            ))
        result = AnalysisReport(
            id=str(uuid4()), release_id=request.release_id, created_at=utcnow().isoformat(),
            change_description=request.change_description, change_severity=request.change_severity,
            risk_score=score, risk_level=level, score_breakdown=factors,
            scoring_policy=self.scorer.policy, evidence=evidence,
            impacted_requirements=impacts["requirements"], impacted_apis=impacts["api_specs"],
            impacted_test_cases=impacts["test_cases"], related_defects=impacts["defects"],
            recommendations=recommendations, limitations=[
                "Similarity is not causal impact or probability. A human must confirm recommendations.",
                "Coverage gaps reflect retrieved metadata, not the complete automated test inventory.",
                "The 0.66 cosine threshold is locally calibrated, not universally validated.",
            ],
        )
        with self.documents.database.sessions() as session:
            session.add(AnalysisRecord(
                id=result.id, release_id=result.release_id,
                change_description=result.change_description, risk_level=result.risk_level,
                risk_score=result.risk_score, report=result.model_dump(mode="json"),
            ))
            session.add(AuditEvent(
                id=str(uuid4()), action="release.analyzed", entity_id=result.id,
                details={"scoring_policy": result.scoring_policy, "evidence_ids": [e.point_id for e in evidence]},
            ))
            session.commit()
        return result
