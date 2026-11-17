"""Tests for ingest.py: manifest + PDFs in, tagged chunks out (decisions D11, D13, D22)."""
import shutil
from pathlib import Path

import pytest

import ingest

DOCS = Path(__file__).parent / "docs"


@pytest.fixture(scope="module")
def loaded():
    return ingest.load_chunks(DOCS)


def test_every_manifest_pdf_produces_chunks(loaded):
    chunks, _ = loaded
    sources = {c.metadata["source"] for c in chunks}
    assert sources == {row["file"] for row in ingest.load_manifest(DOCS)}


def test_chunk_metadata_has_department_title_and_one_based_page(loaded):
    chunks, _ = loaded
    leave = [c for c in chunks if c.metadata["source"] == "hr/leave-policy.pdf"]
    assert leave
    for c in leave:
        assert c.metadata["department"] == "hr"  # from the folder name (D13)
        assert c.metadata["title"] == "Leave Policy"
        assert c.metadata["page"] == 1  # humans count pages from 1; pypdf counts from 0


def test_everyone_documents_get_the_everyone_flag_only(loaded):
    chunks, _ = loaded
    leave = next(c for c in loaded[0] if c.metadata["source"] == "hr/leave-policy.pdf")
    flags = {k for k in leave.metadata if k.startswith("aud_")}
    assert flags == {"aud_everyone"}
    assert leave.metadata["aud_everyone"] is True


def test_restricted_documents_get_one_flag_per_group_and_never_everyone(loaded):
    chunks, _ = loaded
    salary = [c for c in chunks if c.metadata["source"] == "hr/manager-salary-review-guide.pdf"]
    assert salary
    for c in salary:
        flags = {k for k in c.metadata if k.startswith("aud_")}
        assert flags == {"aud_people-managers", "aud_hr-staff"}


def test_chunk_ids_are_unique_and_stable_when_other_documents_change(loaded, tmp_path):
    chunks, ids = loaded
    assert len(ids) == len(set(ids)) == len(chunks)
    # Remove one document: ids of every OTHER document must not change.
    smaller = tmp_path / "docs"
    shutil.copytree(DOCS, smaller)
    (smaller / "it" / "password-and-account-policy.pdf").unlink()
    manifest = ingest.load_manifest(smaller)
    kept = [r for r in manifest if r["file"] != "it/password-and-account-policy.pdf"]
    ingest.write_manifest(smaller, kept)
    _, ids_after = ingest.load_chunks(smaller)
    removed_prefix = "it/password-and-account-policy.pdf:"
    assert set(ids_after) == {i for i in ids if not i.startswith(removed_prefix)}


def test_pdf_missing_from_manifest_is_not_indexed(tmp_path):
    copy = tmp_path / "docs"
    shutil.copytree(DOCS, copy)
    shutil.copy(copy / "hr" / "leave-policy.pdf", copy / "hr" / "rogue.pdf")
    chunks, _ = ingest.load_chunks(copy)
    assert "hr/rogue.pdf" not in {c.metadata["source"] for c in chunks}  # fails closed


def test_manifest_row_without_a_pdf_fails_loudly(tmp_path):
    copy = tmp_path / "docs"
    shutil.copytree(DOCS, copy)
    (copy / "hr" / "leave-policy.pdf").unlink()
    with pytest.raises(FileNotFoundError, match="leave-policy.pdf"):
        ingest.load_chunks(copy)


def test_index_missing_adds_only_new_chunks_and_is_idempotent():
    from langchain_chroma import Chroma
    from langchain_core.embeddings import DeterministicFakeEmbedding

    store = Chroma(collection_name="ingest-test", embedding_function=DeterministicFakeEmbedding(size=32))
    chunks, ids = ingest.load_chunks(DOCS)
    first = ingest.index_missing(store, chunks, ids, pause=0, sleep=lambda s: None)
    second = ingest.index_missing(store, chunks, ids, pause=0, sleep=lambda s: None)
    assert first == len(chunks)
    assert second == 0
