
from dataclasses import dataclass, field

from app.ingestion.loader import Document


@dataclass
class Chunk:
    text: str
    metadata: dict = field(default_factory=dict)


def chunk_document(
    document: Document,
    max_chars: int = 500,
    overlap: int = 80
) -> list[Chunk]:

    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    if overlap < 0 or overlap >= max_chars:
        raise ValueError(
            "overlap must be non-negative and smaller than max_chars"
        )

    text = document.text

    if not text.strip():
        return []

    chunks = []
    start = 0
    chunk_index = 0

    while start < len(text):

        end = min(start + max_chars, len(text))

        chunk_text = text[start:end]

        if chunk_text.strip():

            metadata = {
                **document.metadata,
                "chunk_index": chunk_index,
                "start_char": start,
                "end_char": end
            }

            chunks.append(
                Chunk(
                    text=chunk_text,
                    metadata=metadata
                )
            )

            chunk_index += 1

        if end == len(text):
            break

        # Retain some text from the previous chunk.
        start = end - overlap

    return chunks
