
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services.release_impact_service import ReleaseImpactService


def make_point(point_id, text, source, document_type, score=0.8):

    return SimpleNamespace(
        id=point_id,
        score=score,
        payload={
            "text": text,
            "source": source,
            "type": document_type,
            "record_id": f"record-{point_id}",
            "chunk_index": 0
        }
    )


@pytest.fixture
def service():
    return ReleaseImpactService(
        store=Mock(),
        embedding_service=Mock()
    )


def test_classifies_api_evidence(service):

    payload = {
        "source": "knowledge-base/api-specs/refund-api.yaml",
        "type": "api_spec"
    }

    assert service._classify_evidence(payload) == "api_specs"


def test_identifies_high_risk_when_defect_evidence_exists(
    service, monkeypatch
):

    point = make_point(
        1,
        "Previous defect: duplicate refund processing.",
        "knowledge-base/defects/refund-defects.json",
        "defect"
    )

    monkeypatch.setattr(
        "app.services.release_impact_service.hybrid_search",
        lambda **kwargs: [(point, 0.03)]
    )

    report = service.analyze_change(
        "Change duplicate refund handling"
    )

    assert report["risk_level"] == "HIGH"
    assert report["impacted_areas"]["defects"] == 1


def test_returns_insufficient_evidence_when_nothing_found(
    service, monkeypatch
):

    monkeypatch.setattr(
        "app.services.release_impact_service.hybrid_search",
        lambda **kwargs: []
    )

    report = service.analyze_change(
        "Change refund timeout behavior"
    )

    assert report["risk_level"] == "INSUFFICIENT_EVIDENCE"
    assert report["evidence_count"] == 0


def test_rejects_empty_change_description(service):

    with pytest.raises(ValueError):
        service.analyze_change(" ")


def test_counts_impacted_test_cases(service, monkeypatch):

    point = make_point(
        2,
        "Test duplicate refund requests and verify rejection.",
        "knowledge-base/test-cases/refund-test-cases.csv",
        "test_case"
    )

    monkeypatch.setattr(
        "app.services.release_impact_service.hybrid_search",
        lambda **kwargs: [(point, 0.04)]
    )

    report = service.analyze_change(
        "Change duplicate refund handling"
    )

    assert report["impacted_areas"]["test_cases"] == 1
    assert report["risk_level"] == "MEDIUM"


@pytest.fixture
def retrieval_store():
    store = Mock()
    store.search.return_value = []
    store.client.scroll.return_value = ([], None)
    return store


@pytest.mark.parametrize("change,score", [
    ("Change avatar image cropping in user profile UI", 0.3751),
    ("Fix duplicate avatar upload requests returning an error", 0.6422),
])
def test_relevance_rejects_unrelated_avatar_change(retrieval_store, change, score):
    point = make_point(
        1, "Duplicate refund requests returning an error",
        "refund-defects.json", "defect", score=score
    )
    retrieval_store.search.return_value = [point]
    retrieval_store.client.scroll.return_value = ([point], None)
    service = ReleaseImpactService(retrieval_store, Mock())

    report = service.analyze_change(change)

    assert report["risk_level"] == "INSUFFICIENT_EVIDENCE"
    assert report["evidence"] == []
    assert report["evidence_count"] == 0
    assert all(count == 0 for count in report["impacted_areas"].values())
    assert any("insufficient" in signal.lower() for signal in report["risk_signals"])
    assert retrieval_store.search.call_args.kwargs["query"] == change


def test_relevance_retains_refund_evidence_but_excludes_unrelated_defect(
    retrieval_store
):
    refund = make_point(
        1, "Duplicate refund validation returns HTTP 409",
        "refund-api.yml", "api_spec", score=0.78
    )
    unrelated = make_point(
        2, "Duplicate inventory reservation validation failed",
        "inventory-defects.json", "defect", score=0.54
    )
    retrieval_store.search.return_value = [refund, unrelated]
    retrieval_store.client.scroll.return_value = ([refund, unrelated], None)
    service = ReleaseImpactService(retrieval_store, Mock())

    report = service.analyze_change("Change duplicate refund validation")

    assert report["risk_level"] == "MEDIUM"
    assert report["evidence_count"] == 1
    assert report["evidence"][0]["source"] == "refund-api.yml"
    assert report["impacted_areas"]["api_specs"] == 1
    assert report["impacted_areas"]["defects"] == 0
    assert not any("historical defect" in signal for signal in report["risk_signals"])


def test_relevance_allows_supported_high_risk(retrieval_store):
    point = make_point(
        1, "Duplicate refund processed twice",
        "refund-defects.json", "defect", score=0.7524
    )
    retrieval_store.search.return_value = [point]
    retrieval_store.client.scroll.return_value = ([point], None)

    report = ReleaseImpactService(retrieval_store, Mock()).analyze_change(
        "Change duplicate refund validation"
    )

    assert report["risk_level"] == "HIGH"
    assert report["impacted_areas"]["defects"] == 1


def test_relevance_is_not_payment_specific(retrieval_store):
    point = make_point(
        1, "Reserve inventory stock before confirming an order",
        "inventory-api.yml", "api_spec", score=0.81
    )
    retrieval_store.search.return_value = [point]
    retrieval_store.client.scroll.return_value = ([point], None)

    report = ReleaseImpactService(retrieval_store, Mock()).analyze_change(
        "Change inventory stock reservation"
    )

    assert report["risk_level"] == "MEDIUM"
    assert report["evidence_count"] == 1


@pytest.mark.parametrize("invalid_metadata", [
    {"source": ""},
    {"source": None},
    {"source": "Unknown source"},
    {"chunk_index": None},
    {"chunk_index": -1},
    {"chunk_index": True},
    {"text": "   "},
])
def test_relevance_rejects_uncitable_evidence(retrieval_store, invalid_metadata):
    point = make_point(
        1, "Duplicate refund processed twice", "refund-defects.json", "defect"
    )
    point.payload.update(invalid_metadata)
    retrieval_store.search.return_value = [point]
    retrieval_store.client.scroll.return_value = ([point], None)

    report = ReleaseImpactService(retrieval_store, Mock()).analyze_change(
        "Change duplicate refund validation"
    )

    assert report["risk_level"] == "INSUFFICIENT_EVIDENCE"
    assert report["evidence"] == []
    assert report["evidence_count"] == 0
    assert all(count == 0 for count in report["impacted_areas"].values())
    assert report["risk_signals"]


def test_relevance_empty_retrieval_explains_insufficiency(retrieval_store):
    report = ReleaseImpactService(retrieval_store, Mock()).analyze_change(
        "Change duplicate refund validation"
    )

    assert report["risk_level"] == "INSUFFICIENT_EVIDENCE"
    assert report["evidence"] == []
    assert any("insufficient" in signal.lower() for signal in report["risk_signals"])


@pytest.mark.parametrize("score,risk_level", [
    (0.3751, "INSUFFICIENT_EVIDENCE"),
    (0.7879, "MEDIUM"),
])
def test_relevance_preserves_release_api_contract(
    retrieval_store, monkeypatch, score, risk_level
):
    import app.main as main
    from fastapi.testclient import TestClient

    point = make_point(
        1, "Duplicate refund returns HTTP 409",
        "refund-api.yml", "api_spec", score=score
    )
    retrieval_store.search.return_value = [point]
    retrieval_store.client.scroll.return_value = ([point], None)
    service = ReleaseImpactService(retrieval_store, Mock())
    monkeypatch.setattr(main, "QdrantClient", Mock())
    monkeypatch.setattr(main, "EmbeddingService", Mock())
    monkeypatch.setattr(main, "RAGService", Mock())
    monkeypatch.setattr(main, "ReleaseImpactService", Mock(return_value=service))

    with TestClient(main.app) as client:
        response = client.post("/release/analyze", json={
            "change_description": "Change duplicate refund validation"
        })

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "change_description", "risk_level", "risk_signals",
        "evidence_count", "impacted_areas", "evidence"
    }
    assert body["risk_level"] == risk_level
    assert set(body["impacted_areas"]) == {
        "requirements", "api_specs", "test_cases", "defects", "other"
    }
    if body["evidence"]:
        assert set(body["evidence"][0]) == {
            "source", "category", "text", "record_id", "chunk_index",
            "retrieval_score"
        }

def test_legacy_rag_dependency_error_returns_503(monkeypatch):
    import httpx
    import app.main as main
    from fastapi.testclient import TestClient

    rag_service = Mock()
    rag_service.answer_question.side_effect = httpx.ConnectError(
        "Private Ollama connection details"
    )

    monkeypatch.setattr(main, "QdrantClient", Mock())
    monkeypatch.setattr(main, "EmbeddingService", Mock())
    monkeypatch.setattr(main, "RAGService", Mock(return_value=rag_service))
    monkeypatch.setattr(main, "ReleaseImpactService", Mock())

    with TestClient(main.app) as client:
        response = client.post(
            "/rag/ask",
            json={"question": "Explain the refund processing flow"}
        )

    assert response.status_code == 503
    assert "Private Ollama connection details" not in response.text