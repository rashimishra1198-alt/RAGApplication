from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services.hybrid_retrieval import (
    tokenize,
    keyword_search,
    reciprocal_rank_fusion,
    hybrid_search
)


def make_point(point_id, text, source="refund.md"):
    return SimpleNamespace(
        id=point_id,
        payload={
            "text": text,
            "source": source
        }
    )


def test_tokenize_removes_stop_words():

    result = tokenize("How does POST refunds work?")

    assert result == {"post", "refunds", "work"}


def test_keyword_search_finds_exact_terms():

    point1 = make_point(1, "POST refunds returns status 409")
    point2 = make_point(2, "Customer account information")

    class FakeClient:

        def scroll(self, **kwargs):
            return [point1, point2], None

    results = keyword_search(
        client=FakeClient(),
        collection_name="test",
        query="POST refunds 409",
        limit=5
    )

    assert len(results) == 1
    assert results[0].id == 1


def test_keyword_search_applies_source_filter():

    point1 = make_point(
        1, "POST refunds returns 409", "api.yaml"
    )

    point2 = make_point(
        2, "POST refunds returns 409", "requirements.md"
    )

    class FakeClient:

        def scroll(self, **kwargs):
            return [point1, point2], None

    results = keyword_search(
        client=FakeClient(),
        collection_name="test",
        query="POST refunds",
        source="api.yaml"
    )

    assert len(results) == 1
    assert results[0].id == 1


def test_rrf_prioritizes_document_in_both_lists():

    point1 = make_point(1, "Refund API")
    point2 = make_point(2, "Refund requirement")
    point3 = make_point(3, "Refund defect")

    results = reciprocal_rank_fusion([
        [point1, point2],
        [point1, point3]
    ])

    assert results[0][0].id == 1


def test_keyword_search_rejects_empty_query():

    with pytest.raises(ValueError):
        keyword_search(
            client=None,
            collection_name="test",
            query=""
        )


def test_relevance_gate_filters_before_fusion_and_limit():
    points = [
        SimpleNamespace(id=index, score=score, payload={
            "text": "inventory reservation", "source": "inventory.yaml"
        })
        for index, score in enumerate([0.6599, 0.66, 0.6601])
    ]
    lexical_only = make_point(99, "inventory reservation", "inventory.yaml")
    store = Mock()
    store.search.return_value = points
    store.client.scroll.return_value = (points + [lexical_only], None)

    results = hybrid_search(
        store, Mock(), "inventory reservation", limit=2,
        source="inventory.yaml", min_similarity_score=0.66
    )

    assert {point.id for point, _ in results} == {1, 2}
    assert all(point.score >= 0.66 for point, _ in results)
    assert store.search.call_args.kwargs["source"] == "inventory.yaml"


@pytest.mark.parametrize("threshold", [-1.1, 1.1, float("nan"), True])
def test_relevance_gate_rejects_invalid_threshold(threshold):
    store = Mock()

    with pytest.raises(ValueError, match="similarity"):
        hybrid_search(
            store, Mock(), "inventory reservation",
            min_similarity_score=threshold
        )

    store.search.assert_not_called()


def test_relevance_gate_does_not_mask_retrieval_failure():
    store = Mock()
    store.search.side_effect = RuntimeError("Qdrant unavailable")

    with pytest.raises(RuntimeError, match="Qdrant unavailable"):
        hybrid_search(
            store, Mock(), "inventory reservation",
            min_similarity_score=0.66
        )


def test_relevance_gate_rejects_nonfinite_retrieval_score():
    store = Mock()
    store.search.return_value = [
        SimpleNamespace(id=1, score=float("nan"), payload={})
    ]

    with pytest.raises(RuntimeError, match="similarity score"):
        hybrid_search(
            store, Mock(), "inventory reservation",
            min_similarity_score=0.66
        )