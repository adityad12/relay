"""Tests for session.py: one browser tab's state (who is signed in, the conversation, pending tickets).

No Gradio and no network: a scripted fake model plays Gemini.
"""
import itertools

import pytest
from langchain_chroma import Chroma
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.messages import HumanMessage

import agent
import backends
import ingest
import search_page
import session as session_mod
import tickets
from fakes import say, scripted, scripted_iter, tool_call

EMPLOYEES = search_page.load_employees()
REGISTRY = ingest.load_registry()


@pytest.fixture(scope="module")
def store():
    s = Chroma(collection_name="session-test", embedding_function=DeterministicFakeEmbedding(size=64))
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(s, chunks, ids, pause=0, sleep=lambda x: None)
    return s


@pytest.fixture
def world(store):
    """Shared fake backends, as the running app has them; each test builds sessions on top."""
    system = backends.FakeTicketSystem()
    desk = tickets.TicketDesk(system)

    def new_session(model, employee_id="priya"):
        return session_mod.Session(
            model=model, store=store, desk=desk, hr=backends.FakeHRSystem.from_file(),
            employees=EMPLOYEES, registry=REGISTRY, employee_id=employee_id, max_distance=None,
        )

    return new_session, system, desk


# ---- asking, streamed (D34) ----
def test_ask_stream_yields_text_then_the_turn(world):
    new_session, *_ = world
    s = new_session(scripted(tool_call("get_leave_balance", {}), say("You have 18 days left.")))
    items = list(s.ask_stream("How much leave do I have left?"))
    assert isinstance(items[-1], agent.TurnResult) and items[-1].reply == "You have 18 days left."
    assert [i for i in items[:-1] if isinstance(i, str)][-1] == "You have 18 days left."
    assert [step["tool"] for step in items[-1].steps] == ["get_leave_balance"]


def test_ask_stream_turns_a_model_failure_into_a_friendly_reply(world):
    new_session, *_ = world
    s = new_session(scripted())  # no scripted messages left: the fake model raises
    items = list(s.ask_stream("hello"))
    assert len(items) == 1 and items[0].reply.startswith("Sorry, I couldn't reach the assistant")


def test_ask_stream_starts_a_new_thread_after_giving_up(world):
    new_session, *_ = world
    s = new_session(scripted_iter(tool_call("get_leave_balance", {}, f"c{i}") for i in itertools.count()))
    old = s.thread_id
    items = list(s.ask_stream("loop forever"))
    assert items[-1].reply == agent.GAVE_UP_REPLY and s.thread_id != old


# ---- asking ----
def test_ask_returns_the_reply_and_the_steps(world):
    new_session, *_ = world
    s = new_session(scripted(tool_call("get_leave_balance", {}), say("You have 18 days left.")))
    turn = s.ask("How much leave do I have left?")
    assert turn.reply == "You have 18 days left."
    assert [st["tool"] for st in turn.steps] == ["get_leave_balance"]
    assert "Priya Shah: 18 days" in turn.steps[0]["result"]


def test_signing_in_as_someone_else_changes_who_the_tools_act_for(world):
    new_session, *_ = world
    model = scripted(
        tool_call("get_leave_balance", {}, "a"), say("one"),
        tool_call("get_leave_balance", {}, "b"), say("two"),
    )
    s = new_session(model)
    assert "Priya Shah: 18 days" in s.ask("leave?").steps[0]["result"]
    s.sign_in("marcus")
    assert s.employee["id"] == "marcus"
    assert "Marcus Lee: 21 days" in s.ask("leave?").steps[0]["result"]


def test_signing_in_starts_a_fresh_conversation(world):
    new_session, *_ = world
    model = scripted(say("one"), say("two"))
    s = new_session(model)
    s.ask("question from Priya")
    s.sign_in("marcus")
    s.ask("question from Marcus")
    humans = [m.content for m in model.seen_prompts[-1] if isinstance(m, HumanMessage)]
    assert humans == ["question from Marcus"]  # Priya's history is not shown to Marcus


def test_new_chat_starts_a_fresh_conversation_for_the_same_employee(world):
    new_session, *_ = world
    model = scripted(say("one"), say("two"), say("three"))
    s = new_session(model)
    s.ask("first")
    s.ask("second")
    assert len([m for m in model.seen_prompts[-1] if isinstance(m, HumanMessage)]) == 2
    s.new_chat()
    s.ask("third")
    assert [m.content for m in model.seen_prompts[-1] if isinstance(m, HumanMessage)] == ["third"]


def test_unknown_employee_cannot_sign_in(world):
    new_session, *_ = world
    with pytest.raises(KeyError):
        new_session(scripted(say("x"))).sign_in("ghost")


# ---- failures ----
class BoomModel:
    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages, *args, **kwargs):
        raise RuntimeError("quota exceeded")


def test_a_model_failure_becomes_a_friendly_message_and_the_session_survives(world):
    new_session, *_ = world
    s = new_session(BoomModel())
    turn = s.ask("hello")
    assert "Sorry" in turn.reply and "RuntimeError" in turn.reply
    assert turn.steps == []
    assert s.ask("again").reply.startswith("Sorry")  # still usable


def test_hitting_the_step_limit_starts_a_new_thread(world):
    new_session, *_ = world
    s = new_session(scripted_iter(tool_call("get_leave_balance", {}, f"c{i}") for i in range(1000)))
    before = s.thread_id
    assert s.ask("loop").reply == agent.GAVE_UP_REPLY
    assert s.thread_id != before  # the old thread may end mid tool-call (issue 02)


# ---- tickets: confirm and cancel belong to the PAGE, never the model (D10, D28) ----
def raise_it_ticket_model():
    return scripted(
        tool_call("raise_ticket", {"department": "it", "summary": "Laptop screen keeps flickering"}),
        say("I have prepared a ticket. Please confirm it."),
    )


def test_a_prepared_ticket_is_pending_until_the_employee_confirms(world):
    new_session, system, desk = world
    s = new_session(raise_it_ticket_model())
    assert s.pending() is None
    s.ask("Please raise a ticket for my flickering screen")
    pending = s.pending()
    assert pending.summary == "Laptop screen keeps flickering" and pending.department == "it"
    assert system.tickets == []


def test_confirming_creates_the_ticket_for_the_signed_in_employee(world):
    new_session, system, _ = world
    s = new_session(raise_it_ticket_model())
    s.ask("raise a ticket")
    ticket, message = s.confirm()
    assert ticket.id == "TKT-0001" and ticket.employee_id == "priya" and ticket.owner == "it-servicedesk"
    assert "TKT-0001" in message
    assert system.tickets == [ticket]
    assert s.pending() is None


def test_cancelling_discards_the_ticket(world):
    new_session, system, _ = world
    s = new_session(raise_it_ticket_model())
    s.ask("raise a ticket")
    assert "cancel" in s.cancel().lower()
    assert s.pending() is None and system.tickets == []


def test_confirm_and_cancel_with_nothing_pending_say_so(world):
    new_session, system, _ = world
    s = new_session(scripted(say("x")))
    ticket, message = s.confirm()
    assert ticket is None and "nothing" in message.lower()
    assert "nothing" in s.cancel().lower()
    assert system.tickets == []


def test_another_employees_session_cannot_see_or_confirm_my_pending_ticket(world):
    new_session, system, _ = world
    priya = new_session(raise_it_ticket_model())
    priya.ask("raise a ticket")
    marcus = new_session(scripted(say("x")), employee_id="marcus")  # same desk, different person
    assert marcus.pending() is None
    assert marcus.confirm()[0] is None
    assert system.tickets == []
    assert priya.pending() is not None  # still there for its owner


def test_signing_in_as_someone_else_does_not_expose_the_previous_persons_pending_ticket(world):
    new_session, system, _ = world
    s = new_session(raise_it_ticket_model())
    s.ask("raise a ticket")
    s.sign_in("marcus")
    assert s.pending() is None
    assert s.confirm()[0] is None and system.tickets == []
