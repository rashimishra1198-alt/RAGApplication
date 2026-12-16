
import csv
import json

from dataclasses import dataclass, field
from pathlib import Path


METADATA_FIELDS = (
    "requirement_id", "test_case_id", "defect_id", "service_name", "api_name",
    "severity", "criticality", "priority", "release_version", "title"
)


def record_metadata(record: dict) -> dict:
    return {
        key: value for key in METADATA_FIELDS
        if isinstance((value := record.get(key)), (str, int, float, bool))
    }


@dataclass
class Document:
    text: str
    metadata: dict = field(default_factory=dict)


def record_to_text(record: dict) -> str:
    """Convert a structured record into searchable text."""

    return "\n".join(
        f"{key}: {value}"
        for key, value in record.items()
        if value is not None and str(value).strip()
    )


def load_file(path: Path) -> list[Document]:

    extension = path.suffix.lower()

    if extension in {".pdf", ".docx"}:
        if extension == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(path)
            if reader.is_encrypted or len(reader.pages) > 100:
                raise ValueError("PDF must be unencrypted and at most 100 pages.")
            text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            from docx import Document as WordDocument
            from zipfile import ZipFile
            with ZipFile(path) as archive:
                if sum(info.file_size for info in archive.infolist()) > 20_000_000:
                    raise ValueError("Expanded DOCX exceeds 20 MB.")
            word = WordDocument(path)
            text = "\n".join(
                [p.text for p in word.paragraphs]
                + [" | ".join(c.text for c in row.cells)
                   for table in word.tables for row in table.rows]
            )
        return [Document(text, {"source": path.name, "document_type": extension[1:]})] if text.strip() else []

    # Markdown, text and YAML are initially read as raw text.
    if extension in {".md", ".txt", ".yaml", ".yml"}:

        text = path.read_text(encoding="utf-8")

        if not text.strip():
            return []

        return [
            Document(
                text=text,
                metadata={
                    "source": path.name,
                    "document_type": extension.lstrip(".")
                }
            )
        ]

    # Each CSV row becomes an independent document.
    if extension == ".csv":

        documents = []

        with path.open(
            "r",
            encoding="utf-8",
            newline=""
        ) as file:

            reader = csv.DictReader(file)

            if reader.fieldnames is None:
                raise ValueError(f"Missing CSV header: {path}")

            for index, row in enumerate(reader, start=1):

                text = record_to_text(row)

                if not text.strip():
                    continue

                documents.append(
                    Document(
                        text=text,
                        metadata={
                            **record_metadata(row),
                            "source": path.name,
                            "document_type": "csv",
                            "record_id": (
                                row.get("test_case_id") or f"row-{index}"
                            )
                        }
                    )
                )

        return documents

    # Each JSON object becomes an independent document.
    if extension == ".json":

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Invalid JSON in {path}: {exc}"
            ) from exc

        records = data if isinstance(data, list) else [data]

        documents = []

        for index, record in enumerate(records, start=1):

            if not isinstance(record, dict):
                record = {"value": record}

            text = record_to_text(record)

            if not text.strip():
                continue

            documents.append(
                Document(
                    text=text,
                    metadata={
                        **record_metadata(record),
                        "source": path.name,
                        "document_type": "json",
                        "record_id": (
                            record.get("id") or record.get("test_case_id")
                            or record.get("defect_id") or record.get("requirement_id")
                            or f"record-{index}"
                        )
                    }
                )
            )

        return documents

    raise ValueError(f"Unsupported file format: {extension}")


def load_knowledge_base(root: Path) -> list[Document]:

    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(
            f"Knowledge base directory not found: {root}"
        )

    supported = {
        ".md", ".txt", ".yaml", ".yml", ".csv", ".json", ".pdf", ".docx"
    }

    documents = []

    for path in sorted(root.rglob("*")):

        if path.is_file() and path.suffix.lower() in supported:
            documents.extend(load_file(path))

    return documents
