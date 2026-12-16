
import streamlit as st
import chromadb
from sentence_transformers import SentenceTransformer

from retriever import (
    retrieve_chunks,
    MODEL_NAME,
    DB_PATH,
    COLLECTION_NAME
)

from rag_pipeline import generate_answer


# ---------------- PAGE CONFIG ----------------

st.set_page_config(
    page_title="Personal Learning Assistant",
    page_icon="📚",
    layout="wide"
)


# ---------------- LOAD RESOURCES ----------------

@st.cache_resource
def load_resources():

    model = SentenceTransformer(MODEL_NAME)

    client = chromadb.PersistentClient(path=DB_PATH)

    collection = client.get_collection(
        name=COLLECTION_NAME
    )

    return model, collection


# ---------------- HEADER ----------------

st.title("📚 Personal Learning Assistant")

st.markdown(
    "Your AI-powered learning companion. "
    "Ask questions from your uploaded learning material."
)

st.caption(
    "Powered by RAG • Sentence Transformers • ChromaDB • Ollama"
)

st.divider()


# ---------------- SIDEBAR ----------------

with st.sidebar:

    st.header("About this project")

    st.markdown("""
    **Personal Learning Assistant**

    This application uses Retrieval-Augmented Generation (RAG)
    to answer questions based on your learning documents.
    """)

    st.divider()

    st.subheader("Current knowledge base")

    st.write("📄 SDET Interview Handbook")
    st.write("🔢 1,494 stored chunks")
    st.write("🧠 all-MiniLM-L6-v2")
    st.write("💾 ChromaDB (local)")
    st.write("🤖 Llama 3.2 (Ollama)")

    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()


# ---------------- SESSION STATE ----------------

if "messages" not in st.session_state:
    st.session_state.messages = []


# ---------------- LOAD MODEL ----------------

try:

    with st.spinner("Loading your learning assistant..."):
        embedding_model, collection = load_resources()

    st.success("Your learning assistant is ready!")

except Exception as error:

    st.error(f"Unable to load resources: {error}")

    st.info(
        "Check that ChromaDB has been populated "
        "and your embedding model is available."
    )

    st.stop()


# ---------------- DISPLAY CHAT HISTORY ----------------

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])

        if message["role"] == "assistant" and message.get("sources"):

            with st.expander("View retrieved sources"):

                for source in message["sources"]:

                    st.markdown(
                        f"**Page {source['page']} "
                        f"| Distance: {source['distance']}**"
                    )

                    st.write(source["text"])

                    st.divider()


# ---------------- USER QUESTION ----------------

question = st.chat_input(
    "Ask something about your learning material..."
)


if question:

    # Display user question
    st.session_state.messages.append({
        "role": "user",
        "content": question
    })

    with st.chat_message("user"):
        st.markdown(question)

    # Retrieve and generate answer
    with st.chat_message("assistant"):

        try:

            with st.spinner("Searching your documents..."):

                results = retrieve_chunks(
                    question,
                    embedding_model,
                    collection,
                    top_k=3
                )

            with st.spinner("Generating your answer..."):

                answer = generate_answer(question, results)

            st.markdown(answer)

            # Prepare source information
            sources = []

            for i, document in enumerate(results["documents"][0]):

                metadata = results["metadatas"][0][i]
                distance = results["distances"][0][i]

                sources.append({
                    "page": metadata["page_number"],
                    "distance": round(distance, 4),
                    "text": document
                })

            with st.expander("View retrieved sources"):

                for source in sources:

                    st.markdown(
                        f"**Page {source['page']} "
                        f"| Distance: {source['distance']}**"
                    )

                    st.write(source["text"])

                    st.divider()

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer,
                "sources": sources
            })

        except Exception as error:

            error_message = f"Something went wrong: {error}"

            st.error(error_message)

            st.session_state.messages.append({
                "role": "assistant",
                "content": error_message,
                "sources": []
            })
