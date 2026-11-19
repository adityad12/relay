"""Tests for tools.py: the tools the MODEL can call, and what it cannot do (decisions D9, D10, D4).

These tests check the guarantees structurally: look at the tools' names and parameters, not at behaviour
that depends on any language model.
"""
import pytest
from langchain_chroma import Chroma
from langchain_core.embeddings import DeterministicFakeEmbedding

import backends
import ingest
import search_page
import tickets
import tools
import web as web_mod

EMPLOYEES = search_page.load_employees()


@pytest.fixture(scope="module")
def store():
    s = Chroma(collection_name="tools-test", embedding_function=DeterministicFakeEmbedding(size=64))
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(s, chunks, ids, pause=0, sleep=lambda x: None)
    return s


@pytest.fixture
def world(store):
    """A fresh fake backend plus a mutable 'who is signed in', as the app will hold it."""
    system = backends.FakeTicketSystem()
    desk = tickets.TicketDesk(system)
    state = {"employee": EMPLOYEES["priya"]}
    built = tools.build_model_tools(
        store=store, desk=desk, hr=backends.FakeHRSystem.from_file(),
        get_employee=lambda: state["employee"], max_distance=None,
    )
    return {t.name: t for t in built}, system, desk, state


# ---- structure: what the model is allowed to see and do ----
def test_the_model_gets_exactly_three_tools(world):
    named, *_ = world
    assert set(named) == {"search_docs", "get_leave_balance", "raise_ticket"}


def test_there_is_no_tool_that_confirms_or_cancels(world):
    named, *_ = world
    assert not [n for n in named if "confirm" in n or "cancel" in n]


@pytest.mark.parametrize("name", ["search_docs", "get_leave_balance", "raise_ticket"])
def test_no_tool_takes_an_employee_or_group_parameter(world, name):
    named, *_ = world
    params = set(named[name].args)
    assert not {p for p in params if "employee" in p or "group" in p or p == "user"}, params


def test_tool_parameters_are_exactly_what_the_model_should_supply(world):
    named, *_ = world
    assert set(named["search_docs"].args) == {"query", "department"}
    assert set(named["get_leave_balance"].args) == set()
    assert set(named["raise_ticket"].args) == {"department", "summary"}


# ---- get_leave_balance ----
def test_leave_balance_is_the_signed_in_employees_own(world):
    named, _, _, state = world
    hr = backends.FakeHRSystem.from_file()
    priya_days = hr.leave_balance("priya")["annual_days_remaining"]
    marcus_days = hr.leave_balance("marcus")["annual_days_remaining"]
    assert f"{priya_days} days" in named["get_leave_balance"].invoke({})
    state["employee"] = EMPLOYEES["marcus"]  # identity is read at call time, not captured at build time
    assert f"{marcus_days} days" in named["get_leave_balance"].invoke({})


# ---- raise_ticket ----
def test_raise_ticket_only_prepares_it(world):
    named, system, desk, _ = world
    out = named["raise_ticket"].invoke({"department": "it", "summary": "Laptop will not start"})
    assert system.tickets == []  # nothing created
    assert "NOT created" in out and "confirm" in out.lower()
    assert len(desk.pending_for(EMPLOYEES["priya"])) == 1


def test_raise_ticket_prepares_it_for_the_signed_in_employee_only(world):
    named, _, desk, state = world
    state["employee"] = EMPLOYEES["marcus"]
    named["raise_ticket"].invoke({"department": "hr", "summary": "x"})
    assert desk.pending_for(EMPLOYEES["priya"]) == []
    assert len(desk.pending_for(EMPLOYEES["marcus"])) == 1


def test_raise_ticket_problems_come_back_as_text_the_model_can_act_on(world):
    named, system, *_ = world
    out = named["raise_ticket"].invoke({"department": "fps", "summary": "x"})  # Priya (SDE) may not use FPS
    assert out.startswith("Error:") and "not available" in out
    assert system.tickets == []


# ---- search_docs ----
def test_search_docs_returns_labelled_passages_for_an_allowed_department(world):
    named, *_ = world
    out = named["search_docs"].invoke({"query": "annual leave", "department": "hr"})
    assert "[Leave Policy (hr/leave-policy.pdf), page 1]" in out


def test_search_docs_refuses_a_department_the_employee_may_not_use(world):
    named, _, _, state = world
    out = named["search_docs"].invoke({"query": "engagement", "department": "fps"})
    assert out.startswith("Error:") and "not available" in out
    state["employee"] = EMPLOYEES["fiona"]
    assert "Engagement" in named["search_docs"].invoke({"query": "engagement", "department": "fps"})


def test_search_docs_applies_the_audience_wall_for_the_signed_in_employee(world):
    named, _, _, state = world
    ask = {"query": "Band 3 ranges from 52,000 to 68,000", "department": "hr"}
    assert "52,000" not in named["search_docs"].invoke(ask)  # Priya has no groups
    state["employee"] = EMPLOYEES["marcus"]
    assert "52,000" in named["search_docs"].invoke(ask)  # Marcus is a people manager


# ---- web_search (decisions D12, D29): only offered when a provider is plugged in, only for IT ----
@pytest.fixture
def web_world(store):
    system = backends.FakeTicketSystem()
    state = {"employee": EMPLOYEES["priya"]}
    web = web_mod.FakeWebSearch([web_mod.WebResult("How to power on a laptop", "https://example.com/power", "Hold the power button.")])
    built = tools.build_model_tools(
        store=store, desk=tickets.TicketDesk(system), hr=backends.FakeHRSystem.from_file(),
        get_employee=lambda: state["employee"], max_distance=None, web=web,
    )
    return {t.name: t for t in built}, web, state


def test_web_search_is_offered_only_when_a_provider_is_given(world, web_world):
    assert "web_search" not in world[0]
    assert "web_search" in web_world[0]
    assert set(web_world[0]["web_search"].args) == {"query", "department"}


def test_web_search_returns_results_with_urls_for_it(web_world):
    named, web, _ = web_world
    out = named["web_search"].invoke({"query": "turn on a laptop", "department": "it"})
    assert "How to power on a laptop" in out and "https://example.com/power" in out
    assert web.queries == ["turn on a laptop"]


@pytest.mark.parametrize("department", ["hr", "finance", "legal", "compliance"])
def test_web_search_is_refused_for_documents_only_departments(web_world, department):
    named, web, _ = web_world
    out = named["web_search"].invoke({"query": "anything", "department": department})
    assert out.startswith("Error:") and "not available" in out
    assert web.queries == []  # nothing was sent out


def test_web_search_refuses_a_department_the_employee_may_not_use(web_world):
    named, web, _ = web_world
    out = named["web_search"].invoke({"query": "x", "department": "fps"})
    assert out.startswith("Error:") and web.queries == []


@pytest.mark.parametrize("query", ["Priya Shah laptop problem", "laptop for priya", "PRIYA"])
def test_web_search_refuses_queries_that_contain_the_employees_name(web_world, query):
    named, web, _ = web_world
    out = named["web_search"].invoke({"query": query, "department": "it"})
    assert out.startswith("Error:") and "names" in out
    assert web.queries == []


def test_web_search_refuses_empty_and_overlong_queries(web_world):
    named, web, _ = web_world
    assert named["web_search"].invoke({"query": "  ", "department": "it"}).startswith("Error:")
    assert named["web_search"].invoke({"query": "x" * 201, "department": "it"}).startswith("Error:")
    assert web.queries == []


def test_web_search_with_no_results_says_so(store):
    built = tools.build_model_tools(
        store=store, desk=tickets.TicketDesk(backends.FakeTicketSystem()), hr=backends.FakeHRSystem.from_file(),
        get_employee=lambda: EMPLOYEES["priya"], max_distance=None, web=web_mod.FakeWebSearch([]),
    )
    out = {t.name: t for t in built}["web_search"].invoke({"query": "x", "department": "it"})
    assert out == "No web results found."


def test_a_refused_department_error_lists_the_departments_the_employee_may_use(world):
    named, *_ = world
    for call, args in (("search_docs", {"query": "x", "department": "fps"}), ("raise_ticket", {"department": "fps", "summary": "x"})):
        out = named[call].invoke(args)
        assert out.startswith("Error:") and "not available" in out
        allowed_part = out.split("may search:")[-1].split("may use:")[-1]
        assert "it, hr" in allowed_part and "fps" not in allowed_part
