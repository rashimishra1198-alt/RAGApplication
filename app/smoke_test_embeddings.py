
from app.services.embedding_service import EmbeddingService


def main():
    service = EmbeddingService()

    documents = [
        "Duplicate refund requests must return HTTP 409.",
        "Successful payment refunds return HTTP 200.",
        "Refunds must not exceed the original payment amount."
    ]

    try:
        vectors = service.embed_many(documents)

        dimensions = {len(vector) for vector in vectors}

        print("Documents processed:", len(documents))
        print("Embeddings generated:", len(vectors))
        print("Vector dimensions:", dimensions)
        print("First five values:", vectors[0][:5])

        if dimensions != {1024}:
            raise RuntimeError(
                f"Unexpected embedding dimensions: {dimensions}"
            )

        print("Embedding smoke test PASSED")

    except Exception as exc:
        raise SystemExit(
            f"Embedding smoke test FAILED: {exc}"
        ) from exc


if __name__ == "__main__":
    main()
