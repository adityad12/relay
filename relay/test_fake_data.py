"""Checks that the fake data follows the format the loader (step 2) will rely on."""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parent
DOCS = ROOT / "docs"
REGISTRY = yaml.safe_load((ROOT / "registry.yaml").read_text(encoding="utf-8"))
DEPT_IDS = [d["id"] for d in REGISTRY["departments"]]
COMPANY_WIDE = REGISTRY["company_wide_id"]
REQUIRED_DEPT_KEYS = {"id", "name", "covers", "answer_policy", "ticket_owner"}
POLICIES = {"documents_only", "documents_then_general"}


def read_front_matter(path: Path) -> dict:
    """Return the YAML block between the first two '---' lines of a document."""
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path} has no front matter"
    return yaml.safe_load(text.split("---\n", 2)[1])


ALL_DOCS = sorted(DOCS.glob("*/*.md"))


def test_registry_entries_are_complete_and_unique():
    assert len(DEPT_IDS) == len(set(DEPT_IDS))
    for d in REGISTRY["departments"]:
        assert REQUIRED_DEPT_KEYS <= d.keys(), d["id"]
        assert d["answer_policy"] in POLICIES, d["id"]


def test_only_it_may_use_general_knowledge():  # decision D12
    general = [d["id"] for d in REGISTRY["departments"] if d["answer_policy"] == "documents_then_general"]
    assert general == ["it"]


def test_every_docs_folder_is_a_registered_department():
    folders = {p.name for p in DOCS.iterdir() if p.is_dir()}
    assert folders <= set(DEPT_IDS) | {COMPANY_WIDE}


@pytest.mark.parametrize("path", ALL_DOCS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_document_front_matter(path):
    meta = read_front_matter(path)
    assert meta["title"]
    assert meta["department"] == path.parent.name  # folder name is the tag (D13)
    audience = meta["audience"]
    assert audience == "everyone" or (isinstance(audience, list) and audience), "audience: everyone or a non-empty group list"


@pytest.mark.xfail(reason="only HR is drafted so far; remaining departments pending review of the format", strict=False)
@pytest.mark.parametrize("dept", DEPT_IDS)
def test_each_department_has_two_documents(dept):
    assert len(list((DOCS / dept).glob("*.md"))) >= 2


def test_hr_has_a_restricted_document():  # needed to test the audience filter (D11)
    audiences = [read_front_matter(p)["audience"] for p in (DOCS / "hr").glob("*.md")]
    assert any(a != "everyone" for a in audiences)
