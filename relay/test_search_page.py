"""Tests for search_page.py logic (no browser, no network)."""
import pytest
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

import ingest
import retrieval
import search_page

SALARY = "Band 3 ranges from 52,000 to 68,000"
MEMBERS_ONLY = {"fps", "cfo-office", "dig", "ris"}


@pytest.fixture(scope="module")
def store():
    s = Chroma(collection_name="page-test", embedding_function=DeterministicFakeEmbedding(size=64))
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(s, chunks, ids, pause=0, sleep=lambda x: None)
    return s


@pytest.fixture(scope="module")
def employees():
    return search_page.load_employees()


@pytest.fixture(scope="module")
def registry():
    return ingest.load_registry()


# ---- the fake employees ----
def test_fake_employees_cover_the_groups_used_by_restricted_documents(employees):
    wanted = {g for row in ingest.load_manifest() if row["audience"] != "everyone" for g in row["audience"]}
    have = {g for e in employees.values() for g in e["groups"]}
    assert wanted <= have, f"no fake employee for groups: {wanted - have}"
    assert any(not e["groups"] for e in employees.values()), "need an employee with no groups"


def test_every_employee_department_is_registered_and_each_members_only_department_has_an_employee(employees, registry):
    ids = {d["id"] for d in registry["departments"]}
    assert {e["department"] for e in employees.values()} <= ids
    assert MEMBERS_ONLY <= {e["department"] for e in employees.values()}


# ---- the dropdowns ----
def test_dropdown_shows_shared_departments_to_a_regular_employee(employees, registry):
    values = {v for _, v in search_page.department_choices(employees["priya"], registry)}
    assert values == {"it", "hr", "compliance", "finance", "legal", "lnd", "fms", "sde"}


@pytest.mark.parametrize("emp_id, dept", [("fiona", "fps"), ("carlos", "cfo-office"), ("dana", "dig"), ("rahul", "ris")])
def test_dropdown_adds_only_the_employees_own_members_only_department(employees, registry, emp_id, dept):
    values = {v for _, v in search_page.department_choices(employees[emp_id], registry)}
    assert dept in values
    assert not (MEMBERS_ONLY - {dept}) & values


def test_dropdown_labels_are_short_names(employees, registry):
    labels = [label for label, _ in search_page.department_choices(employees["fiona"], registry)]
    assert "FPS" in labels and "SDE" in labels
    assert not any("(" in label for label in labels)


def test_employee_dropdown_shows_name_and_department(employees, registry):
    labels = [label for label, _ in search_page.employee_choices(employees, registry)]
    assert "Priya Shah · SDE" in labels
    assert len(labels) == len(employees)


# ---- searching ----
def test_search_as_employee_without_groups_hides_restricted_text(store, employees):
    view = search_page.run_search(store, employees["priya"], "hr", SALARY, k=50, max_distance=None)
    assert view["results"]
    assert all("52,000" not in r["text"] for r in view["results"])


def test_search_as_people_manager_shows_it(store, employees):
    view = search_page.run_search(store, employees["marcus"], "hr", SALARY, k=50, max_distance=None)
    assert any("52,000" in r["text"] for r in view["results"])


def test_outsider_cannot_search_a_members_only_department_even_with_the_name_typed_in(store, employees):
    """The dropdown hides it AND the search refuses it: hiding a menu entry is not enforcement."""
    with pytest.raises(ValueError, match="not available"):
        search_page.run_search(store, employees["priya"], "fps", "engagement", max_distance=None)


def test_members_only_employee_can_search_their_department(store, employees):
    view = search_page.run_search(store, employees["fiona"], "fps", "engagement", k=50, max_distance=None)
    assert {r["department"] for r in view["results"]} == {"fps", "company-wide"}


def test_view_reports_the_filter_that_was_applied(store, employees):
    view = search_page.run_search(store, employees["marcus"], "hr", "leave", k=3, max_distance=None)
    assert view["filter"]["$and"][0] == {"department": {"$in": ["hr", "company-wide"]}}
    assert {"aud_people-managers": True} in view["filter"]["$and"][1]["$or"]


def test_empty_question_is_rejected(store, employees):
    with pytest.raises(ValueError, match="question"):
        search_page.run_search(store, employees["priya"], "hr", "   ")


class FarAwayStub:
    """A store whose best passage is unrelated (distance 0.9, past the 0.72 cutoff)."""

    def similarity_search_with_score(self, query, k, filter):
        return [(Document(page_content="irrelevant", metadata={"title": "t", "source": "x.pdf", "page": 1,
                                                                "department": "hr"}), 0.9)]


def test_unrelated_question_returns_no_results_with_the_default_cutoff(employees):
    view = search_page.run_search(FarAwayStub(), employees["priya"], "hr", "What is the capital of France?")
    assert view["results"] == []
    assert search_page.render_results(view) == search_page.NOTHING_FOUND


# ---- rendering ----
def test_render_results_labels_source_and_page(store, employees):
    view = search_page.run_search(store, employees["priya"], "hr", "annual leave", k=2, max_distance=None)
    md = search_page.render_results(view)
    assert "`hr/leave-policy.pdf` · page 1" in md
    assert "Searching as" not in md  # identity is in the top bar, not repeated in every answer


def test_render_with_no_results_shows_only_the_empty_note():
    view = {"employee": "X", "groups": [], "filter": {}, "results": []}
    assert search_page.render_results(view) == search_page.NOTHING_FOUND


@pytest.mark.parametrize("hour, expected", [(8, "Good morning"), (13, "Good afternoon"), (19, "Good evening")])
def test_greeting_follows_the_time_of_day_and_uses_the_first_name(employees, hour, expected):
    assert f"{expected}, Priya" in search_page.greeting(employees["priya"], hour=hour)


def test_recents_lists_questions_newest_first_and_shortens_long_ones():
    out = search_page.render_recents(["first question", "second question", "x" * 80])
    lines = out.splitlines()
    assert lines[0].startswith("- xxx") and lines[0].endswith("…")
    assert lines[-1] == "- first question"


def test_recents_when_empty_shows_a_hint():
    assert search_page.render_recents([]) == search_page.EMPTY_RECENTS


def test_recents_keeps_only_the_latest_eight():
    out = search_page.render_recents([f"q{i}" for i in range(20)])
    assert len(out.splitlines()) == 8 and out.splitlines()[0] == "- q19"


def test_app_builds(store):
    assert search_page.build_app(store) is not None


def test_app_builds_with_an_existing_conversation(store):
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": search_page.NOTHING_FOUND}]
    assert search_page.build_app(store, initial_history=history) is not None
