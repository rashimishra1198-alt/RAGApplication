"""Isolated automation-only backend. Never use this module for the real application."""
from contextlib import asynccontextmanager
from types import SimpleNamespace

from qdrant_client import QdrantClient

from app.config import Settings
from app.main import app
from app.persistence import Base
from app.runtime import Runtime


class FixtureEmbeddings:
    def embed(self, text):
        return [0.0, 1.0, 0.0] if any(w in text.lower() for w in ("avatar", "profile")) else [1.0, 0.0, 0.0]

    def embed_many(self, texts):
        return [self.embed(text) for text in texts]


class FixtureGeneration:
    def chat(self, **kwargs):
        return SimpleNamespace(message=SimpleNamespace(
            content='{"answer":"Duplicate refunds return HTTP 409 [S1].","insufficient":false}'
        ))


@asynccontextmanager
async def lifespan(application):
    client = QdrantClient(":memory:")
    rt = Runtime(Settings(database_url="sqlite:///:memory:", vector_size=3), client)
    Base.metadata.create_all(rt.database.engine)
    rt.documents.embeddings = FixtureEmbeddings()
    rt.rag.client = FixtureGeneration()
    application.state.runtime = rt
    try:
        yield
    finally:
        client.close()
        rt.database.engine.dispose()


app.router.lifespan_context = lifespan
