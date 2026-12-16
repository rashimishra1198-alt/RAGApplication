import pytest
from types import SimpleNamespace
from unittest.mock import Mock

from app.services.qdrant_store import QdrantVectorStore


class FakeEmbeddingService:

    def embed(self, text):
        return [0.1] * 1024


@pytest.fixture
def store():

    instance = QdrantVectorStore.__new__(QdrantVectorStore)

    # Mock Qdrant client
    instance.client = Mock()

    # Configure collection
    instance.collection_name = "releaseguard_knowledge"

    # Match mxbai-embed-large dimensions
    instance.vector_size = 1024

    # Mock Qdrant search response
    instance.client.query_points.return_value = SimpleNamespace(
        points=[]
    )

    return instance


def test_search_applies_exact_source_filter(store):

    source = "knowledge-base/api-specs/refund-api.yaml"

    store.search(
        query="refund API",
        embedding_service=FakeEmbeddingService(),
        source=source
    )

    kwargs = store.client.query_points.call_args.kwargs

    applied_filter = kwargs["query_filter"]

    assert applied_filter.must[0].key == "source"
    assert applied_filter.must[0].match.value == source


def test_search_without_source_is_unfiltered(store):

    store.search(
        query="refund API",
        embedding_service=FakeEmbeddingService()
    )

    kwargs = store.client.query_points.call_args.kwargs

    assert kwargs["query_filter"] is None


def test_search_rejects_empty_query(store):

    with pytest.raises(ValueError):
        store.search(
            query=" ",
            embedding_service=FakeEmbeddingService()
        )


def test_search_rejects_invalid_limit(store):

    with pytest.raises(ValueError):
        store.search(
            query="refund API",
            embedding_service=FakeEmbeddingService(),
            limit=0
        )