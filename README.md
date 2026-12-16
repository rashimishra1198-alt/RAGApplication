# Personal Learning Assistant (RAG System)

A local Retrieval-Augmented Generation (RAG) app that answers questions using your own learning material. It extracts text from a PDF, splits it into chunks, stores embeddings in a local ChromaDB database, and uses a local Llama 3.2 model (via Ollama) to generate answers grounded in the retrieved passages.

## Features

- Extracts text from PDF documents page by page
- Splits text into overlapping token-based chunks
- Creates sentence embeddings with `all-MiniLM-L6-v2`
- Stores vectors and metadata (source, page number) in a persistent local ChromaDB collection
- Retrieves the top matching chunks for a question using cosine similarity
- Generates answers with Llama 3.2 through Ollama, restricted to the retrieved context
- Streamlit chat UI with conversation history, a "Clear conversation" button, and expandable source passages showing page number and distance

## Project Structure

```
RagSystem/
├── documents/
│   └── course_materials/
│       └── SDET_Interview_questions_playbook.pdf   # Source document
├── data/
│   └── chroma_db/                                  # Persistent ChromaDB store (generated)
└── src/
    ├── app.py              # Streamlit chat UI (entry point)
    ├── document_loader.py  # Extracts text per page from a PDF (PyMuPDF)
    ├── test_chunk.py       # Token-based chunking with overlap
    ├── embedding.py        # Embedding generation with Sentence Transformers
    ├── vector_store.py     # Builds the ChromaDB collection (ingestion script)
    ├── retriever.py        # Shared config and similarity search
    ├── rag_pipeline.py     # Prompt construction and Ollama answer generation
    └── inspect_page.py     # Debug helper to print the raw text of one PDF page
```

### Module details

| File | Purpose |
| --- | --- |
| `src/app.py` | Streamlit entry point. Loads the embedding model and ChromaDB collection (cached), handles chat input, shows retrieved sources, and keeps session history. |
| `src/document_loader.py` | `load_pdf(file_path)` returns a list of `{text, page_number, source}` for each non-empty page. |
| `src/test_chunk.py` | `split_into_chunks(documents, tokenizer)` splits page text into 190-token chunks with 30-token overlap, mapping tokens back to original character offsets. |
| `src/embedding.py` | `generate_embeddings(chunks, model)` returns normalized embeddings. Defines `MODEL_NAME` and `PDF_PATH`. |
| `src/vector_store.py` | `store_embeddings(chunks, embeddings)` deletes and recreates the `sdet_handbook` collection (cosine space) and upserts all chunks. |
| `src/retriever.py` | Defines `MODEL_NAME`, `DB_PATH`, `COLLECTION_NAME`, and `retrieve_chunks(question, model, collection, top_k=3)`. |
| `src/rag_pipeline.py` | `generate_answer(question, results)` builds a context-only prompt and calls Ollama with `llama3.2:latest`. |
| `src/inspect_page.py` | Prints the extracted text of PDF page 82 to help check PDF extraction quality. |

## How It Works

1. **Ingestion** (`vector_store.py`): load the PDF → split into chunks → embed each chunk → store in ChromaDB.
2. **Query** (`app.py`): embed the question → retrieve the top 3 chunks from ChromaDB.
3. **Answer** (`rag_pipeline.py`): send the question and retrieved chunks to Llama 3.2 with rules to answer only from the context and cite page numbers.

## Configuration

| Setting | Value | Location |
| --- | --- | --- |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2` | `src/retriever.py`, `src/embedding.py`, `src/test_chunk.py` |
| Chunk size / overlap | 190 / 30 tokens | `src/test_chunk.py` |
| Vector DB path | `data/chroma_db` | `src/retriever.py`, `src/vector_store.py` |
| Collection name | `sdet_handbook` | `src/retriever.py`, `src/vector_store.py` |
| Distance metric | cosine | `src/vector_store.py` |
| Results per question | 3 | `src/app.py` |
| LLM | `llama3.2:latest` (Ollama) | `src/rag_pipeline.py` |

## Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com) running locally, with the model pulled:
  ```bash
  ollama pull llama3.2
  ```

### Python packages

The repository does not include a requirements file. These packages are imported by the code:

- `streamlit`
- `chromadb`
- `sentence-transformers` (also pulls in `transformers`)
- `pymupdf`
- `ollama`

Install them into a virtual environment, for example:

```bash
python -m venv .venv
source .venv/bin/activate
pip install streamlit chromadb sentence-transformers pymupdf ollama
```

## Usage

Paths in the code are relative, so run every command from the project root (`RagSystem/`).

### 1. Build the vector store (one-time, or after changing the PDF)

```bash
python src/vector_store.py
```

This creates `data/chroma_db/` and prints the number of stored records.

### 2. Start the chat app

```bash
streamlit run src/app.py
```

Then open the URL Streamlit prints (usually http://localhost:8501) and ask a question.

### Optional: command-line tools

```bash
python src/retriever.py      # Enter a question and view the raw retrieved chunks
python src/rag_pipeline.py   # Enter a question and get an answer printed in the terminal
python src/document_loader.py  # Print the first two extracted pages
python src/embedding.py      # Generate embeddings and print their shape
```

## Notes

- The sidebar in `src/app.py` shows hard-coded knowledge base details (document name, chunk count `1,494`, and model names). Update them if you change the document or models.
- `src/test_chunk.py` contains the chunking logic used by ingestion. Despite its name, it is not a test file.
- The `.venv/` and `venv/` folders, `__pycache__/`, and `.DS_Store` are local artifacts and are not part of the application logic.
