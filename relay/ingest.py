"""Turn the company's PDFs into tagged chunks, and put new chunks in a vector store.

Nothing here talks to the network except through the `vector_store` you pass in
(dependency injection, as in exercises/docs_agent/docs_agent.py, decision D16).
"""
import time
from pathlib import Path
from typing import Any, Callable

import yaml
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
REGISTRY_PATH = BASE_DIR / "registry.yaml"

BATCH_SIZE = 90      # stay under the 100 embed requests/minute free-tier limit
PAUSE_SECONDS = 62   # wait for the per-minute quota to reset


# ---------- Registry and manifest (the two data files from D8 and D22) ----------
def load_registry(path: Path = REGISTRY_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_manifest(docs_dir: Path = DOCS_DIR) -> list[dict]:
    return yaml.safe_load((docs_dir / "manifest.yaml").read_text(encoding="utf-8"))["documents"]


def write_manifest(docs_dir: Path, rows: list[dict]) -> None:
    (docs_dir / "manifest.yaml").write_text(yaml.safe_dump({"documents": rows}, sort_keys=False), encoding="utf-8")


# ---------- Audience as flags ----------
def audience_flags(audience: str | list[str]) -> dict[str, bool]:
    """Chroma metadata can't hold a list, so each group becomes its own True flag.

    "everyone"                -> {"aud_everyone": True}
    ["hr-staff", "managers"]  -> {"aud_hr-staff": True, "aud_managers": True}
    The search filter (retrieval.build_filter) asks "aud_everyone OR any of my groups".
    A restricted document never gets aud_everyone, so it can't leak by default.
    """
    if audience == "everyone":
        return {"aud_everyone": True}
    if not isinstance(audience, list) or not audience:
        raise ValueError(f"audience must be 'everyone' or a non-empty list of groups, got {audience!r}")
    return {f"aud_{group}": True for group in audience}


# ---------- Loading ----------
def load_chunks(docs_dir: Path = DOCS_DIR) -> tuple[list[Document], list[str]]:
    """Read every PDF listed in the manifest and return (chunks, ids).

    Only manifest rows are indexed: a PDF not listed is ignored (fails closed, D22).
    A listed PDF that is missing raises, so a typo can't silently drop a document.
    """
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks: list[Document] = []
    ids: list[str] = []

    for row in load_manifest(docs_dir):
        pdf_path = docs_dir / row["file"]
        if not pdf_path.exists():
            raise FileNotFoundError(f"Manifest lists {row['file']} but {pdf_path} does not exist")
        department = row["file"].split("/")[0]  # folder name is the tag (D13)
        flags = audience_flags(row["audience"])

        for page_index, page in enumerate(PdfReader(pdf_path).pages):
            page_doc = Document(page_content=page.extract_text() or "")
            for i, piece in enumerate(splitter.split_documents([page_doc])):
                piece.metadata = {
                    "source": row["file"],
                    "title": row["title"],
                    "page": page_index + 1,
                    "department": department,
                    **flags,
                }
                chunks.append(piece)
                # Id = file + page + position within the page. It does not depend on other
                # documents, so adding or removing a PDF never renames the rest.
                ids.append(f"{row['file']}:p{page_index + 1}:{i}")
    return chunks, ids


# ---------- Indexing ----------
def index_missing(
    vector_store: Any,
    chunks: list[Document],
    ids: list[str],
    batch_size: int = BATCH_SIZE,
    pause: float = PAUSE_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Add only chunks whose ids are not stored yet. Returns how many were added.

    `sleep` is a parameter so tests can skip the 62 s quota wait.
    """
    existing = set(vector_store.get(ids=ids)["ids"])
    todo = [(c, i) for c, i in zip(chunks, ids) if i not in existing]

    for start in range(0, len(todo), batch_size):
        batch = todo[start:start + batch_size]
        vector_store.add_documents([c for c, _ in batch], ids=[i for _, i in batch])
        if start + batch_size < len(todo):
            sleep(pause)
    return len(todo)
