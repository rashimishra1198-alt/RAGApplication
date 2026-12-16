
import re
from transformers import AutoTokenizer
from document_loader import load_pdf

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

CHUNK_SIZE = 190
CHUNK_OVERLAP = 30



def split_into_chunks(documents, tokenizer):

    chunks = []

    for document in documents:

        text = document["text"]

        # Tokenize the original text and retain character positions
        encoded = tokenizer(
            text,
            add_special_tokens=False,
            return_offsets_mapping=True
        )

        offsets = encoded["offset_mapping"]
        total_tokens = len(offsets)

        start = 0

        while start < total_tokens:

            end = min(start + CHUNK_SIZE, total_tokens)

            # Map token positions back to original character positions
            char_start = offsets[start][0]
            char_end = offsets[end - 1][1]

            # Extract directly from original PDF text
            chunk_text = text[char_start:char_end].strip()

            if chunk_text:
                chunks.append({
                    "text": chunk_text,
                    "page_number": document["page_number"],
                    "source": document["source"]
                })

            if end == total_tokens:
                break

            # Move forward while retaining overlapping tokens
            start = end - CHUNK_OVERLAP

    return chunks
