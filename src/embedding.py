
from sentence_transformers import SentenceTransformer
from transformers import AutoTokenizer

from document_loader import load_pdf
from test_chunk import split_into_chunks


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

PDF_PATH = "documents/course_materials/SDET_Interview_questions_playbook.pdf"


def generate_embeddings(chunks, model):
    """
    Convert text chunks into numerical embeddings.

    Args:
        chunks: List of text chunks.
        model: Loaded Sentence Transformer model.

    Returns:
        Numerical embeddings as a NumPy array.
    """

    texts = [chunk["text"] for chunk in chunks]

    embeddings = model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    return embeddings


if __name__ == "__main__":

    print("Loading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    tokenizer.model_max_length = 1000000

    print("Loading PDF...")
    documents = load_pdf(PDF_PATH)

    print("Creating chunks...")
    chunks = split_into_chunks(documents, tokenizer)

    print(f"Total chunks: {len(chunks)}")

    print("\nLoading embedding model...")
    model = SentenceTransformer(MODEL_NAME)

    print("Generating embeddings...")
    embeddings = generate_embeddings(chunks, model)

    print("\n--- Embedding Results ---")
    print("Total embeddings:", len(embeddings))
    print("Embedding dimensions:", model.get_embedding_dimension())
    print("Embedding shape:", embeddings.shape)

    print("\nFirst chunk:")
    print(chunks[0]["text"][:200])

    print("\nFirst 10 embedding values:")
    print(embeddings[0][:10])

