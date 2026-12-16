
import chromadb
from sentence_transformers import SentenceTransformer

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DB_PATH = "data/chroma_db"
COLLECTION_NAME = "sdet_handbook"

def retrieve_chunks(question, model, collection, top_k=3):

    # Convert user question into an embedding
    question_embedding = model.encode(
        [question],
        normalize_embeddings=True,
        convert_to_numpy=True
    )

    # Search ChromaDB for similar vectors
    results = collection.query(
        query_embeddings=question_embedding.tolist(),
        n_results=top_k,
        include=["documents", "metadatas", "distances"]
    )

    return results


if __name__ == "__main__":

    print("Loading embedding model...")
    model = SentenceTransformer(MODEL_NAME)

    print("Connecting to ChromaDB...")
    client = chromadb.PersistentClient(path=DB_PATH)
    collection = client.get_collection(name=COLLECTION_NAME)

    question = input("\nEnter your question: ")

    results = retrieve_chunks(question, model, collection)

    print("\n--- Retrieved Results ---")

    for i, document in enumerate(results["documents"][0]):

        metadata = results["metadatas"][0][i]
        distance = results["distances"][0][i]

        print(f"\nResult {i + 1}")
        print("Page:", metadata["page_number"])
        print("Distance:", round(distance, 4))
        print("Content:")
        print(document)
        print("-" * 60)
