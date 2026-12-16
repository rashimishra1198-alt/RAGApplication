
from qdrant_client import QdrantClient

from app.services.embedding_service import EmbeddingService
from app.services.qdrant_store import QdrantVectorStore
from app.services.rag_service import RAGService


def main():

    client = QdrantClient(
        url="http://localhost:6333"
    )

    try:
        # Initialize existing services.
        embedding_service = EmbeddingService()

        store = QdrantVectorStore(
            client=client,
            vector_size=1024
        )

        # Initialize the RAG generation service.
        rag = RAGService(
            model="llama3.2:latest"
        )

        question = (
            "What is the risk if the same refund "
            "request is submitted twice?"
        )

        # Retrieve evidence and generate an answer.
        result = rag.answer_question(
            question=question,
            store=store,
            embedding_service=embedding_service,
            limit=5
        )

        print("\nQUESTION:")
        print(question)

        print("\nRELEASEGUARD ANSWER:")
        print(result["answer"])

        print("\nSOURCE REFERENCES:")

        for source in result["sources"]:
            print(
                f"[{source['citation']}] "
                f"{source['source']}"
            )

    except Exception as exc:
        raise SystemExit(
            f"RAG demo failed: {exc}"
        ) from exc

    finally:
        client.close()


if __name__ == "__main__":
    main()
