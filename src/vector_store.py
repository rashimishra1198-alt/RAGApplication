
import chromadb
from sentence_transformers import SentenceTransformer
from transformers import AutoTokenizer

from document_loader import load_pdf
from test_chunk import split_into_chunks
from embedding import generate_embeddings, MODEL_NAME, PDF_PATH


DB_PATH = "data/chroma_db"
COLLECTION_NAME = "sdet_handbook"


def store_embeddings(chunks, embeddings):

    # Create persistent local ChromaDB database
    client = chromadb.PersistentClient(path=DB_PATH)

    # Delete old collection to rebuild with updated chunks
    try:
        client.delete_collection(name=COLLECTION_NAME)
    except Exception:
        pass

    # Create a fresh collection
    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}
    )

    # Generate unique IDs for chunks
    ids = [f"chunk_{i}" for i in range(len(chunks))]

    # Extract original text
    documents = [chunk["text"] for chunk in chunks]

    # Store source and page information
    metadatas = [
        {
            "source": chunk["source"],
            "page_number": chunk["page_number"]
        }
        for chunk in chunks
    ]

    # Save everything in ChromaDB
    collection.upsert(
        ids=ids,
        embeddings=embeddings.tolist(),
        documents=documents,
        metadatas=metadatas
    )

    print("\n--- Vector Store Results ---")
    print("Total records stored:", collection.count())
    print("Database location:", DB_PATH)

    return collection


if __name__ == "__main__":

    print("Loading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    tokenizer.model_max_length = 1000000

    print("Loading PDF...")
    documents = load_pdf(PDF_PATH)

    print("Creating chunks...")
    chunks = split_into_chunks(documents, tokenizer)

    print("Loading embedding model...")
    model = SentenceTransformer(MODEL_NAME)

    print("Generating embeddings...")
    embeddings = generate_embeddings(chunks, model)

    print("Storing vectors in ChromaDB...")
    collection = store_embeddings(chunks, embeddings)
