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
