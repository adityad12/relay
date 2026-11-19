"""Tests for app.py: the chat page wired to the agent (decisions D7, D28).

Pure rendering functions are tested directly. The wiring is tested by launching the real Gradio app on a local port
and calling it through its API, with a scripted fake model playing Gemini (no network, no key).
"""
import pytest
from gradio_client import Client
from langchain_chroma import Chroma
from langchain_core.embeddings import DeterministicFakeEmbedding

import app
import backends
import ingest
import search_page
import session as session_mod
import tickets
from fakes import say, scripted, tool_call

EMPLOYEES = search_page.load_employees()
REGISTRY = ingest.load_registry()


# ---- rendering ----
def test_steps_show_each_tool_with_its_arguments_and_a_result_preview():
    out = app.render_steps([
        {"tool": "search_docs", "args": {"query": "annual leave", "department": "hr"}, "result": "[Leave Policy] 25 days"},
        {"tool": "get_leave_balance", "args": {}, "result": "Priya Shah: 18 days"},
    ])
    assert "**1. search_docs**(query='annual leave', department='hr')" in out
    assert "> [Leave Policy] 25 days" in out
    assert "**2. get_leave_balance**(no arguments)" in out


def test_long_results_are_shortened_and_whitespace_collapsed():
    out = app.render_steps([{"tool": "search_docs", "args": {}, "result": "word  \n" * 100}])
    preview = out.split("> ")[1]
    assert len(preview) <= 161 and preview.endswith("…") and "\n" not in preview


def test_no_steps_says_no_tools_were_needed():
    assert app.render_steps([]) == app.NO_TOOLS_NEEDED


def test_ticket_card_shows_the_department_and_summary_and_says_nothing_is_created_yet():
    pending = tickets.PendingTicket("abc", "priya", "it", "it-servicedesk", "Screen flickers", 0.0)
    card = app.render_ticket_card(pending)
    assert "IT" in card and "Screen flickers" in card and "Nothing is created until you confirm" in card


# ---- wiring: the real app, served locally, driven through its API ----
@pytest.fixture(scope="module")
def store():
    s = Chroma(collection_name="app-test", embedding_function=DeterministicFakeEmbedding(size=64))
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(s, chunks, ids, pause=0, sleep=lambda x: None)
    return s


@pytest.fixture
def served(store):
    model = scripted(
        tool_call("get_leave_balance", {}, "a"), say("You have 18 days left."),
        tool_call("raise_ticket", {"department": "it", "summary": "Laptop screen keeps flickering"}, "b"),
        say("I have prepared a ticket. Please confirm it."),
    )
    system = backends.FakeTicketSystem()
    desk = tickets.TicketDesk(system)
    hr = backends.FakeHRSystem.from_file()

    def make_session(employee_id):
        return session_mod.Session(model, store, desk, hr, EMPLOYEES, REGISTRY, employee_id, max_distance=None)

    demo = app.build_app(make_session, EMPLOYEES, REGISTRY, word_pause=0)
    _, url, _ = demo.launch(prevent_thread_lock=True, quiet=True, css=app.CSS + app.EXTRA_CSS, theme=app.theme())
    yield Client(url, verbose=False), system
    demo.close()


def text_of(message):
    content = message["content"]
    return content[0]["text"] if isinstance(content, list) else content


def val(output):
    """A component update comes back from the API as {'value': ..., '__type__': 'update'}."""
    return output["value"] if isinstance(output, dict) else output


def send_step_one(client, question, history=None):
    # API outputs (States and layout columns are not exposed): hero, chat, recents, query
    hero, chat, recents, query = client.predict(question, history or [], api_name="/on_send")
    return chat["value"], recents, val(query)


def send(client, question, history=None):
    """Both chained events, as the browser runs them. Returns (conversation, recents, query box, steps, ticket card)."""
    waiting, recents, query = send_step_one(client, question, history)
    chat, steps, card = client.predict(waiting, api_name="/on_answer")  # chat, steps, ticket card (column not exposed)
    return val(chat), recents, query, steps, val(card)


def test_asking_shows_the_answer_the_recents_and_the_steps(served):
    """Also the regression test for a real bug: Gradio deep-copies gr.State, and a compiled agent cannot be copied,
    so the first version replied 'Sorry, I couldn't reach the assistant' (InvalidUpdateError) in the browser only."""
    client, _ = served
    history, recents, query, steps, card = send(client, "How much leave do I have left?")
    assert text_of(history[-1]) == "You have 18 days left."
    assert text_of(history[0]) == "How much leave do I have left?"
    assert "How much leave do I have left?" in recents
    assert query == ""  # the box is cleared
    assert "get_leave_balance" in steps
    assert card == ""  # nothing to confirm


def test_empty_question_changes_nothing(served):
    client, _ = served
    history, *_ = send_step_one(client, "   ")
    assert history == []


def test_sending_shows_the_question_and_a_thinking_bubble_before_the_model_is_called(served):
    """Step 1 must not wait for the model: the question appears, the box clears, a placeholder holds the answer's place.
    (Before D32 the whole page sat under a 'processing' overlay until the model replied.)"""
    client, _ = served
    history, recents, query = send_step_one(client, "How much leave do I have left?")
    assert [text_of(m) for m in history] == ["How much leave do I have left?", app.THINKING]
    assert "How much leave do I have left?" in recents
    assert query == ""


def test_the_answer_replaces_the_thinking_bubble_instead_of_adding_a_third_message(served):
    client, _ = served
    history, *_ = send(client, "How much leave do I have left?")
    assert [text_of(m) for m in history] == ["How much leave do I have left?", "You have 18 days left."]


def test_a_second_send_while_an_answer_is_pending_is_ignored(served):
    client, _ = served
    waiting, *_ = send_step_one(client, "How much leave do I have left?")  # ends with the Thinking bubble
    hero, chat, recents, query = client.predict("another question", waiting, api_name="/on_send")
    assert not (isinstance(chat, dict) and chat.get("value") and len(chat["value"]) != len(waiting))  # chat not extended
    assert "another question" not in str(recents)


def test_the_enter_key_script_clicks_send_unless_shift_is_held():
    assert "'Enter'" in app.ENTER_TO_SEND_JS and "e.shiftKey" in app.ENTER_TO_SEND_JS
    assert "#composer textarea" in app.ENTER_TO_SEND_JS and "#send" in app.ENTER_TO_SEND_JS
    assert "isComposing" in app.ENTER_TO_SEND_JS  # an input-method confirm must not send


def test_words_appear_one_at_a_time():
    assert app.word_prefixes("", "You have 18 days left.", complete=True) == [
        "You ", "You have ", "You have 18 ", "You have 18 days ", "You have 18 days left.",
    ]


def test_typing_carries_on_from_what_is_already_shown():
    assert app.word_prefixes("You have ", "You have 18 days", complete=True) == ["You have 18 ", "You have 18 days"]


def test_a_half_arrived_word_is_held_back_until_the_model_finishes_it():
    assert app.word_prefixes("", "You have 18 da", complete=False) == ["You ", "You have ", "You have 18 "]
    assert app.word_prefixes("", "Hello", complete=False) == []          # one word, still arriving
    assert app.word_prefixes("", "Hello", complete=True) == ["Hello"]    # the model is done: show it


def test_text_that_does_not_continue_what_is_shown_replaces_it():
    """E.g. the verified reply swapped a made-up citation for a marker: no typing, just show the corrected text."""
    assert app.word_prefixes("It is 99 days [Invented, p.9]", "It is 99 days [source not verified]", True) == [
        "It is 99 days [source not verified]"
    ]


def test_nothing_new_to_type_gives_no_steps():
    assert app.word_prefixes("All done.", "All done.", complete=True) == []


def test_message_text_reads_a_string_or_a_list_of_text_blocks():
    assert app.message_text({"content": "hi"}) == "hi"
    assert app.message_text({"content": [{"type": "text", "text": "hi"}, {"type": "text", "text": " there"}]}) == "hi there"


def test_a_ticket_needs_the_confirm_click_and_then_exists(served):
    client, system = served
    history, *_ = send(client, "How much leave do I have left?")
    history, _, _, _, card = send(client, "Please raise a ticket for my flickering screen", history)
    assert "Laptop screen keeps flickering" in card  # the Confirm / Cancel card is showing
    assert system.tickets == []  # prepared, not created

    _, chat, card = client.predict(history, api_name="/on_confirm")
    assert len(system.tickets) == 1 and system.tickets[0].employee_id == "priya"
    assert "TKT-0001" in text_of(chat["value"][-1])
    assert val(card) == ""  # the card is gone


def test_cancelling_creates_nothing(served):
    client, system = served
    history, *_ = send(client, "How much leave do I have left?")
    history, *_ = send(client, "Please raise a ticket for my flickering screen", history)
    _, chat, card = client.predict(history, api_name="/on_cancel")
    assert system.tickets == []
    assert "No ticket was created" in text_of(chat["value"][-1])
    assert val(card) == ""


def test_switching_employee_resets_the_page_and_hides_the_other_persons_ticket(served):
    client, system = served
    history, *_ = send(client, "How much leave do I have left?")
    send(client, "Please raise a ticket for my flickering screen", history)  # pending for Priya
    hero, chat, recents, steps, card = client.predict("marcus", api_name="/on_employee_change")
    assert "Marcus" in hero["value"] and hero["visible"] is True
    assert chat["visible"] is False and chat["value"] in ([], None)
    assert val(card) == ""  # Priya's pending ticket is not shown to Marcus
    assert system.tickets == []


def test_new_chat_clears_the_conversation_but_keeps_the_pending_ticket(served):
    client, _ = served
    history, *_ = send(client, "How much leave do I have left?")
    send(client, "Please raise a ticket for my flickering screen", history)
    hero, chat, recents, steps, card = client.predict(api_name="/on_new_chat")
    assert hero["visible"] is True and chat["visible"] is False
    assert "Laptop screen keeps flickering" in val(card)  # still waiting for Priya's decision


def test_each_browser_tab_has_its_own_session(store):
    """Two tabs must never share an identity: tab A signs in as Marcus, tab B must still be Priya."""
    model = scripted(
        tool_call("get_leave_balance", {}, "a"), say("tab B answer"),
    )
    desk = tickets.TicketDesk(backends.FakeTicketSystem())
    hr = backends.FakeHRSystem.from_file()
    demo = app.build_app(
        lambda eid: session_mod.Session(model, store, desk, hr, EMPLOYEES, REGISTRY, eid, max_distance=None),
        EMPLOYEES, REGISTRY,
    )
    _, url, _ = demo.launch(prevent_thread_lock=True, quiet=True, css=app.CSS, theme=app.theme())
    try:
        tab_a, tab_b = Client(url, verbose=False), Client(url, verbose=False)
        tab_a.predict("marcus", api_name="/on_employee_change")
        _, _, _, steps, _ = send(tab_b, "How much leave do I have left?")
        assert "Priya Shah: 18 days" in steps  # tab B was not affected by tab A's sign-in
    finally:
        demo.close()
