import hashlib
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from uuid import uuid4
from zipfile import BadZipFile

import yaml
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError
from pypdf.errors import PdfReadError
from qdrant_client import models
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.contracts import DocumentInfo, DocumentType
from app.ingestion.chunker import chunk_document
from app.ingestion.loader import load_file
from app.persistence import AuditEvent, Database, DocumentRecord, DocumentVersion
from app.services.qdrant_store import QdrantVectorStore


logger = logging.getLogger(__name__)
SUPPORTED = {".pdf", ".docx", ".txt", ".md", ".json", ".yaml", ".yml", ".csv"}


class DocumentConflict(ValueError):
    pass


def version_filter(ids: list[str]) -> models.Filter:
    return models.Filter(must=[
        models.FieldCondition(key="version_id", match=models.MatchAny(any=ids))
    ])


class DocumentService:
    def __init__(self, database: Database, store: QdrantVectorStore, embeddings, config: Settings):
        self.database = database
        self.store = store
        self.embeddings = embeddings
        self.config = config
        self.lock = RLock()

    def _parse(self, filename: str, content: bytes, kind: DocumentType):
        if Path(filename).name != filename or "\\" in filename or len(filename) > 255:
            raise ValueError("Filename must be a basename of at most 255 characters.")
        if Path(filename).suffix.lower() not in SUPPORTED:
            raise ValueError("Unsupported document format.")
        if not content or len(content) > self.config.max_upload_bytes:
            raise ValueError("Document is empty or exceeds the upload limit.")
        with TemporaryDirectory(prefix="releaseguard-") as folder:
            path = Path(folder) / filename
            path.write_bytes(content)
            try:
                if path.suffix.lower() in {".yaml", ".yml"}:
                    parsed = yaml.safe_load(content)
                    if not isinstance(parsed, (dict, list)):
                        raise ValueError("YAML must contain a mapping or sequence.")
                documents = load_file(path)
            except (
                ValueError, UnicodeError, yaml.YAMLError, PdfReadError, BadZipFile,
                KeyError, PackageNotFoundError, XMLSyntaxError,
            ) as exc:
                raise ValueError("Document could not be parsed. Check its encoding and format.") from exc
        if not documents or not any(d.text.strip() for d in documents):
            raise ValueError("Document contains no extractable text; scanned PDFs need OCR.")
        if sum(len(d.text) for d in documents) > self.config.max_document_chars:
            raise ValueError("Extracted document exceeds the text size limit.")
        for document in documents:
            document.metadata["category"] = kind
            document.metadata["record_id"] = str(document.metadata.get("record_id", "document"))
        return documents

    def info(self, record: DocumentRecord, version: DocumentVersion) -> DocumentInfo:
        return DocumentInfo(
            id=record.id, filename=record.filename, document_type=record.document_type,
            version=record.version, status=record.status, chunks=version.chunks,
            checksum=version.checksum, created_at=record.created_at.isoformat(),
        )

    def upload(self, filename: str, content: bytes, kind: DocumentType, replace_id: str | None = None) -> DocumentInfo:
        documents = self._parse(filename, content, kind)
        checksum = hashlib.sha256(content).hexdigest()
        with self.lock, self.database.sessions() as session:
            record = session.scalar(select(DocumentRecord).where(
                DocumentRecord.id == replace_id if replace_id else DocumentRecord.filename == filename
            ).with_for_update())
            if replace_id and record is None:
                raise LookupError("Document not found.")
            if record and not replace_id:
                raise DocumentConflict("Filename already exists. Use replacement to create a new version.")
            if record and record.filename != filename:
                raise DocumentConflict("Replacement must retain the original filename.")
            if record:
                current = session.get(DocumentVersion, f"{record.id}:{record.version}")
                if current and current.checksum == checksum and record.document_type == kind and record.status == "indexed":
                    return self.info(record, current)
            else:
                record = DocumentRecord(id=str(uuid4()), filename=filename, document_type=kind, version=0)
                session.add(record)
                try:
                    session.flush()
                except IntegrityError as exc:
                    raise DocumentConflict("Filename already exists.") from exc
            version = record.version + 1
            version_id = f"{record.id}:{version}"
            chunks = []
            for document in documents:
                document.metadata.update({
                    "document_id": record.id, "version": version, "version_id": version_id,
                    "source": filename,
                })
                chunks.extend(chunk_document(document))
            self.store.ensure_collection()
            # Uncommitted version IDs are invisible to managed retrieval.
            self.store.client.delete(
                collection_name=self.store.collection_name,
                points_selector=models.FilterSelector(filter=version_filter([version_id])),
                wait=True,
            )
            self.store.upsert_chunks(chunks, self.embeddings)
            stored = DocumentVersion(
                id=version_id, document_id=record.id, version=version,
                checksum=checksum, content=content, chunks=len(chunks),
            )
            session.add(stored)
            record.version = version
            record.document_type = kind
            record.status = "indexed"
            session.add(AuditEvent(
                id=str(uuid4()), action="document.replaced" if replace_id else "document.uploaded",
                entity_id=record.id, details={"version": version, "checksum": checksum},
            ))
            session.commit()
            result = self.info(record, stored)
            # Historical vector cleanup is retryable; SQL's active version remains authoritative.
            old_ids = list(session.scalars(select(DocumentVersion.id).where(
                DocumentVersion.document_id == record.id, DocumentVersion.version != version
            )))
            if old_ids:
                try:
                    self.store.client.delete(
                        collection_name=self.store.collection_name,
                        points_selector=models.FilterSelector(filter=version_filter(old_ids)),
                        wait=True,
                    )
                except Exception:
                    logger.exception("Inactive vector cleanup failed; run document reconciliation.")
            return result

    def delete(self, document_id: str) -> None:
        with self.lock, self.database.sessions() as session:
            record = session.scalar(select(DocumentRecord).where(
                DocumentRecord.id == document_id
            ).with_for_update())
            if not record:
                raise LookupError("Document not found.")
            record.status = "deleted"
            session.add(AuditEvent(
                id=str(uuid4()), action="document.deleted", entity_id=record.id,
                details={"last_version": record.version},
            ))
            session.commit()
            self.store.client.delete(
                collection_name=self.store.collection_name,
                points_selector=models.FilterSelector(filter=models.Filter(must=[
                    models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))
                ])), wait=True,
            )

    def active_versions(self) -> list[str]:
        with self.database.sessions() as session:
            return [
                f"{r.id}:{r.version}" for r in session.scalars(
                    select(DocumentRecord).where(DocumentRecord.status == "indexed")
                )
            ]

    def reconcile(self) -> int:
        """Remove orphaned/inactive vectors left by interrupted uploads or cleanup."""
        active = set(self.active_versions())
        offset = None
        removed = 0
        while True:
            points, offset = self.store.client.scroll(
                collection_name=self.store.collection_name, limit=256, offset=offset,
                with_payload=True, with_vectors=False,
            )
            stale = [p.id for p in points if (p.payload or {}).get("version_id") not in active]
            if stale:
                self.store.client.delete(
                    collection_name=self.store.collection_name,
                    points_selector=models.PointIdsList(points=stale), wait=True,
                )
                removed += len(stale)
            if offset is None:
                return removed
