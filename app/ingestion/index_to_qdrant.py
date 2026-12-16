from pathlib import Path

from qdrant_client import QdrantClient

from app.ingestion.loader import load_knowledge_base
from app.ingestion.chunker import chunk_document
from app.services.embedding_service import EmbeddingService
from app.services.qdrant_store import QdrantVectorStore
from app.services.hybrid_retrieval import hybrid_search


def main():

    root = Path(__file__).resolve().parents[2]
    knowledge_base = root / "knowledge-base"

    client = QdrantClient(
        url="http://localhost:6333"
    )

    try:

        # Step 1: Read documents.
        documents = load_knowledge_base(knowledge_base)

        print("Documents loaded:", len(documents))

        # Step 2: Split documents into chunks.
        chunks = []

        for document in documents:

            chunks.extend(
                chunk_document(
                    document,
                    max_chars=500,
                    overlap=80
                )
            )

        print("Chunks created:", len(chunks))

        # Step 3: Initialize embedding service.
        embedding_service = EmbeddingService()

        # Step 4: Initialize Qdrant.
        store = QdrantVectorStore(
            client=client,
            vector_size=1024
        )

        store.ensure_collection()
        store.ensure_source_index()

        # Step 5: Generate embeddings and store points.
        stored = store.upsert_chunks(
            chunks,
            embedding_service
            
        )
        

        print("Points stored:", stored)

        # Hybrid retrieval demonstration
        query = "POST refunds duplicate request 409"

        results = hybrid_search(
            store=store,
            embedding_service=embedding_service,
            query=query,
            limit=5
        )

        print("\nHYBRID SEARCH RESULTS")

        for point, score in results:

            print("\n-------------------------")
            print("RRF score:", round(score, 5))
            print("Source:", point.payload.get("source"))
            print("Text:", point.payload.get("text"))

        # Search across all documents.
        all_results = store.search(
            query="How does the refund API handle failed refunds?",
            embedding_service=embedding_service,
            limit=5
        )

        print("\nALL DOCUMENTS")

        for result in all_results:
            print(result.payload.get("source"))
            print(result.payload.get("text"))
            print("----------------")

        # Search only the API specification.
        api_results = store.search(
            query="How does the refund API handle failed refunds?",
            embedding_service=embedding_service,
            limit=5,
            source="knowledge-base/api-specs/refund-api.yaml"
        )

        print("\nAPI SPECIFICATION ONLY")

        for result in api_results:
            print(result.payload.get("source"))
            print(result.payload.get("text"))
            print("----------------")

        # Step 6: Perform a real semantic search.
        query = (
            "What happens when the same refund "
            "is submitted twice?"
        )

        results = store.search(
            query,
            embedding_service,
            limit=3
        )

        print("\nSearch query:", query)

        for result in results:

            print("\n-------------------------")
            print("Score:", round(result.score, 4))
            print("Source:", result.payload["source"])
            print("Text:", result.payload["text"])

        print("\nReleaseGuard indexing completed!")

    except Exception as exc:

        raise SystemExit(
            f"Indexing failed: {exc}"
        ) from exc

    finally:
        client.close()


if __name__ == "__main__":
    main()