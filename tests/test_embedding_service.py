
import pytest

from types import SimpleNamespace

from app.services.embedding_service import EmbeddingService


class FakeOllamaClient:
    """Simulates Ollama without making a network request."""

    def __init__(self, embeddings):
        self.embeddings = embeddings
        self.last_call = None

    def embed(self, model, input):
        self.last_call = {
            "model": model,
            "input": input
        }

        return SimpleNamespace(
            embeddings=self.embeddings
        )


def test_generate_single_embedding():

    fake = FakeOllamaClient([[0.1, 0.2, 0.3]])

    service = EmbeddingService(client=fake)

    vector = service.embed("Refund successful")

    assert vector == [0.1, 0.2, 0.3]
    assert fake.last_call["model"] == "mxbai-embed-large"


def test_generate_batch_embeddings():

    fake = FakeOllamaClient([
        [0.1, 0.2],
        [0.3, 0.4]
    ])

    service = EmbeddingService(client=fake)

    vectors = service.embed_many([
        "Payment successful",
        "Refund successful"
    ])

    assert len(vectors) == 2
    assert len(vectors[0]) == 2
    assert len(vectors[1]) == 2


def test_reject_empty_input():

    service = EmbeddingService(
        client=FakeOllamaClient([])
    )

    with pytest.raises(ValueError):
        service.embed("   ")


def test_reject_empty_batch():

    service = EmbeddingService(
        client=FakeOllamaClient([])
    )

    with pytest.raises(ValueError):
        service.embed_many([])


def test_reject_inconsistent_dimensions():

    fake = FakeOllamaClient([
        [0.1, 0.2],
        [0.3, 0.4, 0.5]
    ])

    service = EmbeddingService(client=fake)

    with pytest.raises(RuntimeError):
        service.embed_many(["First", "Second"])
