
import os
from collections.abc import Sequence

from ollama import Client


class EmbeddingService:
    """
    Generates embeddings for ReleaseGuard AI documents
    using a locally running Ollama model.
    """

    def __init__(
        self,
        model: str | None = None,
        host: str | None = None,
        client=None
    ):
        self.model = model or os.getenv(
            "EMBEDDING_MODEL", "mxbai-embed-large"
        )

        self.client = client or Client(
            host=host or os.getenv(
                "OLLAMA_HOST", "http://localhost:11434"
            )
        )

    def embed(self, text: str) -> list[float]:
        """Generate an embedding for one text."""

        return self.embed_many([text])[0]

    def embed_many(
        self,
        texts: Sequence[str]
    ) -> list[list[float]]:
        """Generate embeddings for multiple texts."""

        if not texts:
            raise ValueError("Input texts cannot be empty")

        cleaned_texts = []

        for text in texts:
            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    "Every input must be a non-empty string"
                )

            cleaned_texts.append(text.strip())

        # Send the complete batch to Ollama.
        response = self.client.embed(
            model=self.model,
            input=cleaned_texts
        )

        vectors = [
            list(vector)
            for vector in response.embeddings
        ]

        # Validate the response from the embedding model.
        if len(vectors) != len(cleaned_texts):
            raise RuntimeError(
                "Number of embeddings does not match input count"
            )

        if any(not vector for vector in vectors):
            raise RuntimeError("Empty embedding returned")

        dimensions = {len(vector) for vector in vectors}

        if len(dimensions) != 1:
            raise RuntimeError(
                "Inconsistent embedding dimensions returned"
            )

        return vectors
