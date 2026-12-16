
import pytest

from pathlib import Path

from app.ingestion.loader import (
    Document,
    load_file,
    load_knowledge_base
)

from app.ingestion.chunker import chunk_document


def test_csv_creates_separate_documents(tmp_path):

    file = tmp_path / "cases.csv"

    file.write_text(
        "test_case_id,title\n"
        "TC-001,Successful refund\n"
        "TC-002,Duplicate refund\n",
        encoding="utf-8"
    )

    documents = load_file(file)

    assert len(documents) == 2
    assert documents[0].metadata["record_id"] == "TC-001"


def test_json_creates_separate_documents(tmp_path):

    file = tmp_path / "defects.json"

    file.write_text(
        '[{"id":"BUG-001"},{"id":"BUG-002"}]',
        encoding="utf-8"
    )

    documents = load_file(file)

    assert len(documents) == 2
    assert documents[0].metadata["record_id"] == "BUG-001"


def test_chunk_overlap():

    document = Document(text="0123456789")

    chunks = chunk_document(
        document,
        max_chars=6,
        overlap=2
    )

    assert len(chunks) == 2
    assert chunks[0].text[-2:] == chunks[1].text[:2]


def test_chunk_metadata():

    document = Document(
        text="Payment refund completed",
        metadata={"source": "refund.md"}
    )

    chunks = chunk_document(document)

    assert chunks[0].metadata["source"] == "refund.md"
    assert chunks[0].metadata["chunk_index"] == 0


def test_invalid_overlap():

    document = Document(text="Some payment text")

    with pytest.raises(ValueError):
        chunk_document(document, max_chars=10, overlap=10)


def test_unsupported_file(tmp_path):

    file = tmp_path / "document.exe"
    file.write_text("invalid format")

    with pytest.raises(ValueError):
        load_file(file)


def test_load_complete_knowledge_base(tmp_path):

    (tmp_path / "requirements").mkdir()

    (tmp_path / "requirements" / "refund.md").write_text(
        "Refund requirements",
        encoding="utf-8"
    )

    documents = load_knowledge_base(tmp_path)

    assert len(documents) == 1
    assert documents[0].text == "Refund requirements"
