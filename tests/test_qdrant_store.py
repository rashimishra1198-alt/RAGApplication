import pytest

from qdrant_client import QdrantClient

from app.ingestion.chunker import Chunk
from app.services.qdrant_store import QdrantVectorStore


class FakeEmbeddingService:

    def embed_many(self, texts):

        return [
            [1.0, 0.0, 0.0]
            for _ in texts
        ]

    def embed(self, text):

        return [1.0, 0.0, 0.0]


@pytest.fixture
def store():

    client = QdrantClient(":memory:")

    vector_store = QdrantVectorStore(
        client=client,
        collection_name="test_collection",
        vector_size=3
    )

    vector_store.ensure_collection()

    yield vector_store

    client.close()


def test_create_collection(store):

    store.ensure_collection()

    assert store.client.collection_exists(
        "test_collection"
    )


def test_store_and_retrieve_chunk(store):

    chunk = Chunk(
        text="Duplicate refunds must return HTTP 409",
        metadata={
            "source": "refund.md",
            "document_type": "md",
            "chunk_index": 0
        }
    )

    embedding_service = FakeEmbeddingService()

    count = store.upsert_chunks(
        [chunk],
        embedding_service
    )

    assert count == 1

    results = store.search(
        "How are duplicate refunds handled?",
        embedding_service,
        limit=1
    )

    assert len(results) == 1

    assert (
        results[0].payload["text"]
        == chunk.text
    )

    assert results[0].payload["source"] == "refund.md"


def test_empty_chunks(store):

    count = store.upsert_chunks(
        [],
        FakeEmbeddingService()
    )

    assert count == 0


def test_invalid_vector_dimension(store):

    class InvalidEmbeddingService:

        def embed_many(self, texts):
            return [[0.1, 0.2]]

    chunk = Chunk(
        text="Payment refund",
        metadata={
            "source": "refund.md",
            "chunk_index": 0
        }
    )

    with pytest.raises(ValueError):

        store.upsert_chunks(
            [chunk],
            InvalidEmbeddingService()
        )


def test_invalid_search_limit(store):

    with pytest.raises(ValueError):

        store.search(
            "Refund requirements",
            FakeEmbeddingService(),
            limit=0
        )