
from qdrant_client import QdrantClient

from app.services.embedding_service import EmbeddingService
from app.services.qdrant_store import QdrantVectorStore
from app.services.release_impact_service import ReleaseImpactService


def main():

    client = QdrantClient(
        url="http://localhost:6333"
    )

    try:
        embedding_service = EmbeddingService()

        store = QdrantVectorStore(
            client=client,
            vector_size=1024
        )

        impact_service = ReleaseImpactService(
            store=store,
            embedding_service=embedding_service
        )

        # Synthetic release change.
        change = (
            "Update refund API duplicate-request handling "
            "to prevent multiple refunds for the same transaction."
        )

        report = impact_service.analyze_change(
            change_description=change,
            limit=10
        )

        print("\n========== RELEASEGUARD IMPACT REPORT ==========")

        print("\nRelease change:")
        print(report["change_description"])

        print("\nRisk indicator:")
        print(report["risk_level"])

        print("\nEvidence count:")
        print(report["evidence_count"])

        print("\nImpacted areas:")

        for category, count in report["impacted_areas"].items():
            print(f"{category}: {count}")

        print("\nRisk signals:")

        for signal in report["risk_signals"]:
            print("-", signal)

        print("\nRetrieved evidence:")

        for index, item in enumerate(report["evidence"], start=1):
            print(f"\nEvidence {index}")
            print("Category:", item["category"])
            print("Source:", item["source"])
            print("Text:", item["text"][:300])
            print("Retrieval score:", item["retrieval_score"])

        print("\n================================================")

    except Exception as exc:
        raise SystemExit(
            f"Release impact analysis failed: {exc}"
        ) from exc

    finally:
        client.close()


if __name__ == "__main__":
    main()
