
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services.rag_service import RAGService


def make_point(point_id, text, source):

    return SimpleNamespace(
        id=point_id,
        payload={
            "text": text,
            "source": source,
            "record_id": f"record-{point_id}",
            "chunk_index": 0
        }
    )


@pytest.fixture
def rag_service():

    fake_client = Mock()

    fake_client.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(
            content="Duplicate requests may cause duplicate refunds [S1]."
        )
    )

    return RAGService(
        model="llama3.2:latest",
        ollama_client=fake_client
    )


def test_generates_answer_with_source_citation(
    rag_service, monkeypatch
):

    point = make_point(
        1,
        "Duplicate refund requests must be prevented.",
        "refund-api.yaml"
    )

    monkeypatch.setattr(
        "app.services.rag_service.hybrid_search",
        lambda **kwargs: [(point, 0.03)]
    )

    result = rag_service.answer_question(
        question="What happens with duplicate refunds?",
        store=Mock(),
        embedding_service=Mock()
    )

    assert "[S1]" in result["answer"]
    assert result["sources"][0]["source"] == "refund-api.yaml"


def test_returns_no_evidence_without_calling_llm(
    rag_service, monkeypatch
):

    monkeypatch.setattr(
        "app.services.rag_service.hybrid_search",
        lambda **kwargs: []
    )

    result = rag_service.answer_question(
        question="Unknown payment behavior?",
        store=Mock(),
        embedding_service=Mock()
    )

    assert result["sources"] == []
    rag_service.client.chat.assert_not_called()


def test_replaces_unknown_citation(
    rag_service, monkeypatch
):

    point = make_point(
        1,
        "Refund requests must be validated.",
        "refund-api.yaml"
    )

    rag_service.client.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(
            content="The refund is approved [S99]."
        )
    )

    monkeypatch.setattr(
        "app.services.rag_service.hybrid_search",
        lambda **kwargs: [(point, 0.03)]
    )

    result = rag_service.answer_question(
        question="How is a refund handled?",
        store=Mock(),
        embedding_service=Mock()
    )

    assert "[unverified citation]" in result["answer"]


def test_rejects_empty_question(rag_service):

    with pytest.raises(ValueError):

        rag_service.answer_question(
            question=" ",
            store=Mock(),
            embedding_service=Mock()
        )


def test_relevance_gate_is_opt_in_preserving_rag_contract(rag_service):
    dense = make_point(1, "Duplicate refunds must be prevented.", "refund-api.yml")
    dense.score = 0.4
    lexical_only = make_point(
        2, "Duplicate refunds must be rejected.", "refund-requirements.txt"
    )
    store = Mock()
    store.search.return_value = [dense]
    store.client.scroll.return_value = ([dense, lexical_only], None)

    result = rag_service.answer_question(
        "Duplicate refunds?", store, Mock(), limit=2
    )

    assert set(result) == {"answer", "sources"}
    assert "[S1]" in result["answer"]
    assert {source["source"] for source in result["sources"]} == {
        "refund-api.yml", "refund-requirements.txt"
    }
    assert all(set(source) == {
        "citation", "source", "record_id", "chunk_index", "retrieval_score"
    } for source in result["sources"])
    rag_service.client.chat.assert_called_once()
