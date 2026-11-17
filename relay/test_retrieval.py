"""Tests for retrieval.py: department access, department scope and the audience wall (D11, D13, D25)."""
from pathlib import Path

import pytest
from langchain_chroma import Chroma
from langchain_core.embeddings import DeterministicFakeEmbedding

import ingest
import retrieval

DOCS = Path(__file__).parent / "docs"
SALARY_TEXT = "Band 3 ranges from 52,000 to 68,000"  # appears only in a restricted HR document
MEMBERS_ONLY = {"fps", "cfo-office", "dig", "ris"}
SHARED = {"it", "hr", "compliance", "finance", "legal", "lnd", "fms", "sde"}


def emp(department: str = "sde", groups=()) -> dict:
    """A minimal employee record, the same shape current_employee() will return (D9)."""
    return {"department": department, "groups": list(groups)}


# ---- allowed_departments: which departments an employee may search (decision D25) ----
def test_everyone_may_search_the_shared_departments():
    assert SHARED <= set(retrieval.allowed_departments(emp("sde")))


def test_members_only_departments_are_hidden_from_other_employees():
    assert not MEMBERS_ONLY & set(retrieval.allowed_departments(emp("sde")))


@pytest.mark.parametrize("dept", sorted(MEMBERS_ONLY))
def test_a_members_only_employee_also_gets_their_own_department(dept):
    allowed = set(retrieval.allowed_departments(emp(dept)))
    assert allowed == SHARED | {dept}  # their own, and not the other three


def test_employee_in_an_unregistered_department_is_an_error():
    with pytest.raises(ValueError, match="payroll"):
        retrieval.allowed_departments(emp("payroll"))


# ---- build_filter: pure logic, no store needed ----
def test_filter_for_no_groups_is_department_plus_everyone():
    f = retrieval.build_filter("hr", emp("sde"))
    assert f == {"$and": [
        {"department": {"$in": ["hr", "company-wide"]}},
        {"aud_everyone": True},
    ]}


def test_filter_adds_one_clause_per_group():
    f = retrieval.build_filter("hr", emp("sde", ["people-managers", "hr-staff"]))
    audience = f["$and"][1]["$or"]
    assert {"aud_everyone": True} in audience
    assert {"aud_people-managers": True} in audience
    assert {"aud_hr-staff": True} in audience
    assert len(audience) == 3


def test_company_wide_is_not_a_requestable_department():
    with pytest.raises(ValueError, match="company-wide"):
        retrieval.build_filter("company-wide", emp())


def test_unknown_department_is_rejected():
    with pytest.raises(ValueError, match="payroll"):
        retrieval.build_filter("payroll", emp())


@pytest.mark.parametrize("dept", sorted(MEMBERS_ONLY))
def test_outsider_cannot_search_a_members_only_department(dept):
    with pytest.raises(ValueError, match="not available"):
        retrieval.build_filter(dept, emp("sde"))


def test_one_members_only_employee_cannot_search_another_members_only_department():
    with pytest.raises(ValueError, match="not available"):
        retrieval.build_filter("ris", emp("fps"))


def test_members_only_employee_can_search_their_own_department():
    f = retrieval.build_filter("fps", emp("fps"))
    assert f["$and"][0] == {"department": {"$in": ["fps", "company-wide"]}}


# ---- search_docs against real (in-memory) Chroma with fake embeddings ----
@pytest.fixture(scope="module")
def store():
    s = Chroma(collection_name="relay-test", embedding_function=DeterministicFakeEmbedding(size=64))
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(s, chunks, ids, pause=0, sleep=lambda x: None)
    return s


def test_employee_without_groups_never_sees_restricted_text(store):
    out = retrieval.search_docs(store, SALARY_TEXT, "hr", emp(), k=50)
    assert "52,000" not in out
    assert "manager-salary-review-guide" not in out


def test_people_manager_can_see_the_restricted_document(store):
    out = retrieval.search_docs(store, SALARY_TEXT, "hr", emp("sde", ["people-managers"]), k=50)
    assert "52,000" in out


def test_unrelated_group_does_not_unlock_the_document(store):
    out = retrieval.search_docs(store, SALARY_TEXT, "hr", emp("sde", ["legal-staff"]), k=50)
    assert "52,000" not in out


def test_search_covers_requested_department_plus_company_wide_only(store):
    docs = retrieval.search_chunks(store, "policy", "finance", emp(), k=100)
    assert {d.metadata["department"] for d in docs} == {"finance", "company-wide"}


def test_fps_employee_retrieves_fps_documents_but_an_outsider_cannot(store):
    docs = retrieval.search_chunks(store, "engagement", "fps", emp("fps"), k=100)
    assert {d.metadata["department"] for d in docs} == {"fps", "company-wide"}
    with pytest.raises(ValueError, match="not available"):
        retrieval.search_chunks(store, "engagement", "fps", emp("sde"), k=100)


def test_results_carry_source_and_page_labels(store):
    out = retrieval.search_docs(store, "annual leave", "hr", emp(), k=3)
    assert "[Leave Policy (hr/leave-policy.pdf), page 1]" in out


def test_no_matching_documents_returns_a_clear_message():
    empty = Chroma(collection_name="empty", embedding_function=DeterministicFakeEmbedding(size=64))
    assert retrieval.search_docs(empty, "anything", "hr", emp()) == "No relevant passages found."


# ---- relevance cutoff (decision D26): stub store with known distances ----
class ScoredStub:
    """Returns fixed (document, distance) pairs, like Chroma's similarity_search_with_score."""

    def __init__(self, pairs):
        self.pairs = pairs

    def similarity_search_with_score(self, query, k, filter):
        return self.pairs[:k]


def _doc(title):
    from langchain_core.documents import Document

    return Document(page_content=f"text of {title}", metadata={"title": title, "source": f"x/{title}.pdf", "page": 1})


def test_passages_farther_than_the_cutoff_are_dropped():
    store = ScoredStub([(_doc("near"), 0.50), (_doc("edge"), 0.72), (_doc("far"), 0.90)])
    docs = retrieval.search_chunks(store, "q", "hr", emp(), max_distance=0.72)
    assert [d.metadata["title"] for d in docs] == ["near", "edge"]  # the cutoff is inclusive


def test_nothing_related_returns_an_empty_list():
    store = ScoredStub([(_doc("far"), 0.90), (_doc("farther"), 0.95)])
    assert retrieval.search_chunks(store, "q", "hr", emp(), max_distance=retrieval.MAX_DISTANCE) == []
    assert retrieval.search_docs(store, "q", "hr", emp(), max_distance=retrieval.MAX_DISTANCE) == "No relevant passages found."


def test_no_cutoff_keeps_everything():
    store = ScoredStub([(_doc("a"), 0.1), (_doc("b"), 5.0)])
    assert len(retrieval.search_chunks(store, "q", "hr", emp())) == 2


def test_the_default_cutoff_is_set_between_related_and_unrelated_scores():
    assert 0.669 < retrieval.MAX_DISTANCE < 0.780  # measured gap, see calibrate_cutoff.py
