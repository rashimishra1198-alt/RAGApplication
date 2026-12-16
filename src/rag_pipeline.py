
import chromadb
import ollama
from sentence_transformers import SentenceTransformer

from retriever import (
    retrieve_chunks,
    MODEL_NAME,
    DB_PATH,
    COLLECTION_NAME
)

LLM_MODEL = "llama3.2:latest"


def generate_answer(question, results):

    context_parts = []

    for i, document in enumerate(results["documents"][0]):
        page = results["metadatas"][0][i]["page_number"]

        context_parts.append(
            f"Source: Page {page}\n{document}"
        )

    context = "\n\n".join(context_parts)

    prompt = f"""
You are a Personal Learning Assistant.
Answer the user's question strictly using the provided context.

Rules:
1. Preserve the exact meaning of the source material.
2. Include all important points, categories, examples, and conditions.
3. Do not omit relevant details from the context.
4. Do not introduce assumptions or information from outside the context.
5. Keep the answer concise and directly address the question.
6. If the context does not contain the answer, say:
   "The provided learning material does not contain this information."
7. Mention the source page number.

Context:
{context}

User question:
{question}

Answer:
"""

    response = ollama.chat(
        model=LLM_MODEL,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    return response["message"]["content"]


if __name__ == "__main__":

    print("Loading embedding model...")
    embedding_model = SentenceTransformer(MODEL_NAME)

    print("Connecting to ChromaDB...")
    client = chromadb.PersistentClient(path=DB_PATH)
    collection = client.get_collection(name=COLLECTION_NAME)

    question = input("\nEnter your question: ")

    print("\nRetrieving relevant chunks...")
    results = retrieve_chunks(
        question,
        embedding_model,
        collection,
        top_k=3
    )

    print("\nGenerating answer using Ollama...")
    answer = generate_answer(question, results)

    print("\n--- RAG Answer ---")
    print(answer)

