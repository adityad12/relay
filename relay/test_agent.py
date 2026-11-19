"""Tests for agent.py: the single Relay agent, a hand-built LangGraph graph (decisions D19, D12, D29).

A scripted fake model plays the language model, so these tests check OUR code: the loop, the per-employee
system prompt, the citation check and the guards. They cannot show how Gemini behaves; smoke_real_agent.py does.
"""
import itertools

import pytest
from langchain_chroma import Chroma
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

import agent
import backends
import citations
import ingest
import search_page
import tickets
import tools
import web as web_mod
from fakes import FakeChatModel, say, scripted, scripted_iter, tool_call

EMPLOYEES = search_page.load_employees()
WEB = lambda: web_mod.FakeWebSearch([web_mod.WebResult("How to power on a laptop", "https://example.com/power", "Hold the power button.")])


@pytest.fixture(scope="module")
def store():
    s = Chroma(collection_name="agent-test", embedding_function=DeterministicFakeEmbedding(size=64))
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(s, chunks, ids, pause=0, sleep=lambda x: None)
    return s


@pytest.fixture
def make(store):
    """make(model, web=None) -> (app, desk, ticket_system, state); `state['employee']` is who is signed in."""

    def _make(model, web=None):
        system = backends.FakeTicketSystem()
        desk = tickets.TicketDesk(system)
        state = {"employee": EMPLOYEES["priya"]}
        model_tools = tools.build_model_tools(
            store=store, desk=desk, hr=backends.FakeHRSystem.from_file(),
            get_employee=lambda: state["employee"], max_distance=None, web=web,
        )
        app = agent.build_agent(model, model_tools, lambda: state["employee"], web_enabled=web is not None)
        return app, desk, system, state

    return _make


def tool_results(model, call_index):
    """The tool messages the model was shown on its `call_index`-th call."""
    return [m.content for m in model.seen_prompts[call_index] if isinstance(m, ToolMessage)]


# ---- the loop ----
def test_a_document_answer_is_cited_and_gets_a_code_built_sources_list(make):
    model = scripted(
        tool_call("search_docs", {"query": "annual leave", "department": "hr"}),
        say("You get 25 days of annual leave [Leave Policy, p.1]."),
    )
    app, *_ = make(model)
    reply = agent.ask(app, "How many days of annual leave do I get?")
    assert reply.startswith("You get 25 days of annual leave [Leave Policy, p.1].")
    assert reply.endswith("Sources:\n- Leave Policy (hr/leave-policy.pdf), page 1")
    assert any("25 days of paid annual leave" in r for r in tool_results(model, 1))  # the model really saw the passage


# ---- streaming (D34) ----
def test_stream_yields_the_growing_answer_then_the_verified_turn_result(make):
    model = scripted(
        tool_call("search_docs", {"query": "annual leave", "department": "hr"}),
        say("You get 25 days of annual leave [Leave Policy, p.1]."),
    )
    app, *_ = make(model)
    items = list(agent.stream(app, "How many days of annual leave do I get?"))
    *partials, final = items
    assert len(partials) > 1                                   # arrived in pieces, not in one lump
    assert all(isinstance(p, str) for p in partials)
    assert all(b.startswith(a) for a, b in zip(partials, partials[1:]))  # each is the whole text so far, growing
    assert partials[-1] == "You get 25 days of annual leave [Leave Policy, p.1]."
    assert isinstance(final, agent.TurnResult)
    assert final.reply.endswith("Sources:\n- Leave Policy (hr/leave-policy.pdf), page 1")  # verified, Sources added
    assert [s["tool"] for s in final.steps] == ["search_docs"]


def test_stream_never_shows_text_from_the_tool_step(make):
    """Only the model's own words are streamed; the passages the tool returned must not leak into the stream."""
    model = scripted(tool_call("search_docs", {"query": "annual leave", "department": "hr"}), say("Twenty five days."))
    app, *_ = make(model)
    partials = [i for i in agent.stream(app, "How many days of annual leave do I get?") if isinstance(i, str)]
    assert partials and all("paid annual leave per calendar year" not in p for p in partials)


def test_stream_drops_a_wrong_citation_in_the_final_reply(make):
    model = scripted(say("It is 99 days [Invented Policy, p.9]."))
    app, *_ = make(model)
    *_, final = agent.stream(app, "anything")
    assert "[source not verified]" in final.reply and "Invented Policy" not in final.reply


def test_stream_gives_up_cleanly_when_the_step_limit_is_hit(make):
    model = scripted_iter(tool_call("get_leave_balance", {}, f"c{i}") for i in itertools.count())
    app, *_ = make(model)
    items = list(agent.stream(app, "loop forever"))
    assert items[-1].reply == agent.GAVE_UP_REPLY


def test_the_write_your_own_words_reminder_comes_last_on_the_answer_call_only_and_is_not_saved(make):
    model = scripted(
        tool_call("search_docs", {"query": "annual leave", "department": "hr"}),
        say("You get 25 days [Leave Policy, p.1]."),
        say("Sure, anything else?"),
    )
    app, *_ = make(model)
    agent.ask(app, "How many days of annual leave do I get?", "t1")
    agent.ask(app, "Thanks", "t1")
    first_call, answer_call, next_turn_call = model.seen_prompts
    assert agent.WRITE_ANSWER_REMINDER not in str([m.content for m in first_call])   # deciding to search: no reminder
    assert answer_call[-1].content == agent.WRITE_ANSWER_REMINDER                    # writing the answer: last thing read
    assert isinstance(answer_call[-2], ToolMessage)                                  # ...straight after the passages
    assert agent.WRITE_ANSWER_REMINDER not in str([m.content for m in next_turn_call])  # never kept in the history


def test_the_model_is_offered_the_tools_it_was_built_with(make):
    model = scripted(say("hi"))
    app, *_ = make(model)
    agent.ask(app, "hello")
    assert {t.name for t in model.offered_tools} == {"search_docs", "get_leave_balance", "raise_ticket"}


def test_a_made_up_citation_never_reaches_the_employee(make):
    model = scripted(
        tool_call("search_docs", {"query": "annual leave", "department": "hr"}),
        say("You get 40 days [Imaginary Holiday Policy, p.3]."),
    )
    app, *_ = make(model)
    reply = agent.ask(app, "How many days of annual leave do I get?")
    assert "Imaginary" not in reply
    assert citations.UNVERIFIED in reply and "could not be verified" in reply
    assert "Sources:" not in reply


def test_citing_without_searching_at_all_is_not_trusted(make):
    model = scripted(say("You get 25 days [Leave Policy, p.1]."))  # the model answered from memory
    app, *_ = make(model)
    reply = agent.ask(app, "How many days of annual leave do I get?")
    assert citations.UNVERIFIED in reply and "Sources:" not in reply


def test_citations_are_checked_against_this_turns_search_only(make):
    model = scripted(
        tool_call("search_docs", {"query": "annual leave", "department": "hr"}),
        say("25 days [Leave Policy, p.1]."),
        say("Same again [Leave Policy, p.1]."),  # second question: no new search
    )
    app, *_ = make(model)
    assert "Sources:" in agent.ask(app, "first question", thread_id="t")
    second = agent.ask(app, "second question", thread_id="t")
    assert citations.UNVERIFIED in second  # last turn's passages do not count


def test_conversation_history_is_kept_per_thread(make):
    model = scripted(say("one"), say("two"))
    app, *_ = make(model)
    agent.ask(app, "my first question", thread_id="t")
    agent.ask(app, "my second question", thread_id="t")
    humans = [m.content for m in model.seen_prompts[-1] if isinstance(m, HumanMessage)]
    assert humans == ["my first question", "my second question"]


# ---- web fallback (IT only; decisions D12, D29) ----
def test_a_web_answer_cites_a_real_link_and_carries_the_general_guidance_label(make):
    model = scripted(
        tool_call("search_docs", {"query": "turn on laptop", "department": "it"}, "c1"),
        tool_call("web_search", {"query": "turn on a dead windows laptop", "department": "it"}, "c2"),
        say("Hold the power button for ten seconds [How to power on a laptop](https://example.com/power)."),
    )
    web = WEB()
    app, *_ = make(model, web=web)
    reply = agent.ask(app, "How do I turn on my laptop?")
    assert reply.startswith(citations.WEB_LABEL)
    assert "- How to power on a laptop: https://example.com/power" in reply
    assert web.queries == ["turn on a dead windows laptop"]


def test_a_web_link_the_search_never_returned_is_removed(make):
    model = scripted(
        tool_call("web_search", {"query": "turn on laptop", "department": "it"}),
        say("See [Totally Real Guide](https://made-up.example/guide)."),
    )
    app, *_ = make(model, web=WEB())
    reply = agent.ask(app, "How do I turn on my laptop?")
    assert "made-up.example" not in reply and citations.UNVERIFIED in reply


def test_the_model_cannot_use_web_search_for_a_documents_only_department(make):
    model = scripted(
        tool_call("web_search", {"query": "salary bands", "department": "hr"}),
        say("I could not find that in the company documents."),
    )
    web = WEB()
    app, *_ = make(model, web=web)
    agent.ask(app, "What is the salary band?")
    assert any("not available" in r for r in tool_results(model, 1))
    assert web.queries == []  # nothing was sent out


# ---- the system prompt is built per employee, per call ----
def test_system_prompt_lists_only_the_departments_the_signed_in_employee_may_use(make):
    model = scripted(say("a"), say("b"))
    app, _, _, state = make(model)
    agent.ask(app, "hello", thread_id="priya-chat")
    state["employee"] = EMPLOYEES["fiona"]
    agent.ask(app, "hello", thread_id="fiona-chat")
    priya_prompt, fiona_prompt = (model.seen_prompts[i][0] for i in (0, 1))
    assert isinstance(priya_prompt, SystemMessage)
    assert "Priya Shah" in priya_prompt.content and "- fps:" not in priya_prompt.content
    assert "Fiona Grant" in fiona_prompt.content and "- fps:" in fiona_prompt.content


def test_system_prompt_mentions_web_search_only_when_it_is_available(make):
    without, with_web = scripted(say("a")), scripted(say("a"))
    agent.ask(make(without)[0], "hello")
    agent.ask(make(with_web, web=WEB())[0], "hello")
    assert "web_search" not in without.seen_prompts[0][0].content
    assert "web_search" in with_web.seen_prompts[0][0].content


def test_system_prompt_states_the_answer_rules(make):
    model = scripted(say("a"))
    agent.ask(make(model)[0], "hello")
    prompt = model.seen_prompts[0][0].content
    assert "search_docs" in prompt and "cite" in prompt.lower()
    assert "General guidance, not company policy" in prompt  # the IT fallback label (D12)
    assert "raise_ticket" in prompt and "confirm" in prompt.lower()
    assert "unrelated to the company" in prompt  # scope: no trivia (found by the real-model smoke test)
    assert "not available to them" in prompt     # a department the employee may not use: say so, do not keep searching


def test_system_prompt_asks_for_a_natural_answer_in_the_models_own_words(make):
    """Users found answers that echoed the document text 'not very connecting' (D33). The wording is only a prompt
    rule, so this checks it is present; whether the model obeys is a spot check with the real model."""
    model = scripted(say("a"))
    agent.ask(make(model)[0], "hello")
    prompt = model.seen_prompts[0][0].content
    assert "own words" in prompt and "never copy the document's phrases" in prompt
    assert "exactly as the document states it" in prompt  # natural wording, but numbers stay exact
    assert "Answer only what they asked" in prompt         # not a dump of everything related (D34)
    assert "not after every sentence" in prompt            # one citation per thought, not one per sentence


# ---- actions and guards ----
def test_raising_a_ticket_only_prepares_it(make):
    model = scripted(
        tool_call("raise_ticket", {"department": "it", "summary": "My laptop is dead"}),
        say("I have prepared a ticket for IT. Please confirm it."),
    )
    app, desk, system, state = make(model)
    agent.ask(app, "Please raise a ticket, my laptop is dead")
    assert system.tickets == []
    assert [p.summary for p in desk.pending_for(state["employee"])] == ["My laptop is dead"]


def test_leave_balance_comes_from_the_signed_in_employee(make):
    model = scripted(tool_call("get_leave_balance", {}), say("You have 18 days left."))
    app, *_ = make(model)
    agent.ask(app, "How much leave do I have left?")
    assert any("Priya Shah: 18 days" in r for r in tool_results(model, 1))


def test_a_model_that_never_stops_calling_tools_is_cut_off_politely(make):
    endless = scripted_iter(tool_call("get_leave_balance", {}, f"c{i}") for i in itertools.count())
    app, *_ = make(endless)
    reply = agent.ask(app, "loop forever")
    assert reply == agent.GAVE_UP_REPLY


def test_gemini_style_block_content_is_flattened_to_text():
    from langchain_core.messages import AIMessage

    msg = AIMessage(content=[{"type": "text", "text": "Hello "}, {"type": "text", "text": "there"}])
    assert agent.get_text(msg) == "Hello there"


# ---- run(): the answer plus a trace of what the agent did (shown on the page) ----
def test_run_returns_the_reply_and_the_tool_steps_of_this_turn(make):
    model = scripted(
        tool_call("search_docs", {"query": "annual leave", "department": "hr"}),
        say("25 days [Leave Policy, p.1]."),
    )
    app, *_ = make(model)
    result = agent.run(app, "How many days of annual leave do I get?")
    assert result.reply.startswith("25 days [Leave Policy, p.1].")
    assert [s["tool"] for s in result.steps] == ["search_docs"]
    assert result.steps[0]["args"] == {"query": "annual leave", "department": "hr"}
    assert "Leave Policy" in result.steps[0]["result"]


def test_run_steps_only_cover_the_current_question(make):
    model = scripted(tool_call("get_leave_balance", {}), say("18 days."), say("Hello again."))
    app, *_ = make(model)
    agent.run(app, "leave?", thread_id="t")
    second = agent.run(app, "hi", thread_id="t")
    assert second.steps == []  # the first question's tool call is not repeated here


def test_run_with_no_tools_has_no_steps(make):
    app, *_ = make(scripted(say("I can only help with company questions.")))
    assert agent.run(app, "joke").steps == []


def test_run_reports_the_step_limit_as_a_reply(make):
    endless = scripted_iter(tool_call("get_leave_balance", {}, f"c{i}") for i in itertools.count())
    app, *_ = make(endless)
    assert agent.run(app, "loop").reply == agent.GAVE_UP_REPLY
