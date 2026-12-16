
from pathlib import Path

from app.ingestion.loader import load_knowledge_base
from app.ingestion.chunker import chunk_document


def main():

    knowledge_base = (
        Path(__file__).resolve().parents[2]
        / "knowledge-base"
    )

    try:
        documents = load_knowledge_base(knowledge_base)

        print("Documents loaded:", len(documents))

        all_chunks = []

        for document in documents:

            chunks = chunk_document(
                document,
                max_chars=250,
                overlap=40
            )

            all_chunks.extend(chunks)

        print("Total chunks generated:", len(all_chunks))

        for chunk in all_chunks:

            print("\n------------------------")
            print("Source:", chunk.metadata["source"])
            print("Type:", chunk.metadata["document_type"])
            print("Chunk:", chunk.metadata["chunk_index"])
            print("Text:", chunk.text)

        print("\nDocument ingestion completed successfully!")

    except (OSError, ValueError) as exc:
        raise SystemExit(f"Ingestion failed: {exc}") from exc


if __name__ == "__main__":
    main()
