from ollama import Client

from app.config import Settings
from app.persistence import Database
from app.services.analysis import AnalysisService
from app.services.documents import DocumentService
from app.services.embedding_service import EmbeddingService
from app.services.qdrant_store import QdrantVectorStore
from app.services.rag_service import RAGService
from app.services.risk_scoring import RiskScorer


class Runtime:
    def __init__(self, config: Settings, client):
        self.config = config
        self.database = Database(config.database_url)
        self.store = QdrantVectorStore(client, config.managed_collection, config.vector_size)
        self.embeddings = EmbeddingService(
            model=config.embedding_model,
            client=Client(host=config.ollama_host, timeout=config.request_timeout),
        )
        self.documents = DocumentService(self.database, self.store, self.embeddings, config)
        self.scorer = RiskScorer(config.risk_weights, config.risk_medium_threshold, config.risk_high_threshold)
        self.analysis = AnalysisService(self.documents, self.scorer)
        self.rag = RAGService(
            model=config.ollama_model, host=config.ollama_host, timeout=config.request_timeout,
        )
