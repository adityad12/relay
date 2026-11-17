"""Checks the fake data follows the format the loader (step 2) will rely on (decision D22)."""
from pathlib import Path

import pytest
import yaml
from pypdf import PdfReader

ROOT = Path(__file__).parent
DOCS = ROOT / "docs"
REGISTRY = yaml.safe_load((ROOT / "registry.yaml").read_text(encoding="utf-8"))
MANIFEST = yaml.safe_load((DOCS / "manifest.yaml").read_text(encoding="utf-8"))["documents"]
DEPT_IDS = [d["id"] for d in REGISTRY["departments"]]
COMPANY_WIDE = REGISTRY["company_wide_id"]
REQUIRED_DEPT_KEYS = {"id", "name", "covers", "answer_policy", "ticket_owner", "visibility"}
VISIBILITIES = {"shared", "members_only"}
POLICIES = {"documents_only", "documents_then_general"}
ALL_PDFS = sorted(p.relative_to(DOCS).as_posix() for p in DOCS.glob("*/*.pdf"))


def test_registry_entries_are_complete_and_unique():
    assert len(DEPT_IDS) == len(set(DEPT_IDS))
    for d in REGISTRY["departments"]:
        assert REQUIRED_DEPT_KEYS <= d.keys(), d["id"]
        assert d["answer_policy"] in POLICIES, d["id"]
        assert d["visibility"] in VISIBILITIES, d["id"]


def test_members_only_departments():  # decision D25
    members_only = {d["id"] for d in REGISTRY["departments"] if d["visibility"] == "members_only"}
    assert members_only == {"fps", "cfo-office", "dig", "ris"}


def test_only_it_may_use_general_knowledge():  # decision D12
    general = [d["id"] for d in REGISTRY["departments"] if d["answer_policy"] == "documents_then_general"]
    assert general == ["it"]


def test_every_docs_folder_is_a_registered_department():
    folders = {p.name for p in DOCS.iterdir() if p.is_dir()}
    assert folders <= set(DEPT_IDS) | {COMPANY_WIDE}


def test_manifest_and_pdfs_match_exactly():
    """A PDF missing from the manifest would be silently unindexed; a row with no PDF is a broken link."""
    listed = [row["file"] for row in MANIFEST]
    assert len(listed) == len(set(listed)), "duplicate manifest rows"
    assert sorted(listed) == ALL_PDFS


@pytest.mark.parametrize("row", MANIFEST, ids=lambda r: r["file"])
def test_manifest_row_and_pdf_text(row):
    audience = row["audience"]
    assert audience == "everyone" or (isinstance(audience, list) and audience and all(isinstance(g, str) for g in audience))
    reader = PdfReader(DOCS / row["file"])
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert row["title"] in text, "title not found in the PDF's extracted text"
    assert len(text) > 200, "PDF text looks empty or too short"


@pytest.mark.parametrize("dept", DEPT_IDS + [COMPANY_WIDE])
def test_each_department_has_at_least_two_documents(dept):
    assert len(list((DOCS / dept).glob("*.pdf"))) >= 2


def test_restricted_documents_exist_to_test_the_audience_filter():  # decision D11
    restricted = {r["file"].split("/")[0] for r in MANIFEST if r["audience"] != "everyone"}
    assert {"hr", "compliance", "legal", "finance"} <= restricted


def test_deliberate_overlap_topics_exist():
    """Expenses must appear in both HR and Finance so routing can be tested."""
    def text_of(path):
        return " ".join(p.extract_text() for p in PdfReader(DOCS / path).pages).lower()
    assert "expense" in text_of("hr/leave-policy.pdf")
    assert "expense" in text_of("finance/expense-policy.pdf")
