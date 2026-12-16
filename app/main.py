
from contextlib import asynccontextmanager
import logging
from app.config import settings
from fastapi import FastAPI, HTTPException
from qdrant_client import QdrantClient
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from ollama import ResponseError
import httpx
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from app.api import router
from app.runtime import Runtime
from app.services.documents import DocumentConflict
from app.http_support import BodyLimitMiddleware, error_response, request_logging

from app.schemas import (
    ReleaseAnalysisRequest,
    ReleaseAnalysisResponse,
    RAGQuestionRequest,
    RAGQuestionResponse
)

from app.services.embedding_service import EmbeddingService
from app.services.qdrant_store import QdrantVectorStore
from app.services.release_impact_service import ReleaseImpactService
from app.services.rag_service import RAGService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("releaseguard")


@asynccontextmanager
async def lifespan(app: FastAPI):

    client = (
        QdrantClient(path=settings.qdrant_path) if settings.qdrant_path
        else QdrantClient(url=settings.qdrant_url, timeout=10, check_compatibility=False)
    )

    try:
        embedding_service = EmbeddingService(model=settings.embedding_model, host=settings.ollama_host)

        # Initialize Qdrant vector store
        store = QdrantVectorStore(
            client=client,
            vector_size=settings.vector_size
        )

        # Initialize release impact analysis service
        impact_service = ReleaseImpactService(
            store=store,
            embedding_service=embedding_service
        )

        # Initialize RAG service
        rag_service = RAGService(
            model=settings.ollama_model, host=settings.ollama_host, timeout=settings.request_timeout
        )

        # Make services available to API endpoints
        app.state.impact_service = impact_service
        app.state.rag_service = rag_service
        app.state.store = store
        app.state.embedding_service = embedding_service
        app.state.runtime = Runtime(settings, client)
        app.state.logger = logger

        logger.info("ReleaseGuard AI application started successfully")

        yield

    finally:
        if hasattr(app.state, "runtime"):
            app.state.runtime.database.engine.dispose()
        client.close()
        logger.info("Qdrant client connection closed")


app = FastAPI(
    title="ReleaseGuard AI",
    description="Release Risk and Test Impact Analysis API",
    version="1.0.0",
    lifespan=lifespan
)
app.include_router(router)
app.middleware("http")(request_logging)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"],
)
app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_upload_bytes + 65536)


@app.exception_handler(DocumentConflict)
async def conflict_error(request, exc):
    return error_response(request, 409, str(exc))


@app.exception_handler(ValueError)
async def input_error(request, exc):
    return error_response(request, 400, str(exc))


@app.exception_handler(LookupError)
async def not_found(request, exc):
    return error_response(request, 404, "Requested record was not found.")


async def dependency_error(request, exc):
    logger.error("Dependency operation failed", exc_info=exc)
    return error_response(request, 503, "A required service is unavailable or returned invalid output.")


for error_type in (
    SQLAlchemyError, RuntimeError, ResponseError, httpx.HTTPError, ConnectionError,
    ResponseHandlingException, UnexpectedResponse,
):
    app.add_exception_handler(error_type, dependency_error)


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    logger.error("Unexpected request failure", exc_info=exc)
    return error_response(request, 500, "Request processing failed.")


@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "application": "ReleaseGuard AI"
    }


@app.post(
    "/release/analyze",
    response_model=ReleaseAnalysisResponse
)
def analyze_release(
    request: ReleaseAnalysisRequest
):

    try:
        result = app.state.impact_service.analyze_change(
            change_description=request.change_description,
            limit=request.limit
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        ) from exc


@app.post(
    "/rag/ask",
    response_model=RAGQuestionResponse
)
def ask_question(
    request: RAGQuestionRequest
):
    return app.state.rag_service.answer_question(
        question=request.question,
        store=app.state.store,
        embedding_service=app.state.embedding_service,
        limit=request.limit
    )
