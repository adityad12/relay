import importlib
import sys

from langchain_core.messages import AIMessage, ToolMessage

from docs_agent import SYSTEM, ask, build_docs_agent, get_text, index_missing, make_search_tool
from fakes import FakeStore, doc, scripted, tool_call_msg


# ---------- importability (the reason for the refactor) ----------
def test_import_has_no_side_effects(monkeypatch):
    """Importing must not read input(), index, or build a model."""
    monkeypatch.setattr("builtins.input", lambda *_: (_ for _ in ()).throw(AssertionError("input() called")))
    sys.modules.pop("docs_agent", None)
    importlib.import_module("docs_agent")  # would raise if module-level code ran the chat loop


# ---------- the search tool ----------
def test_search_tool_formats_source_and_page():
    store = FakeStore(docs=[doc("Paris is the capital.", source="C:/x/geo.pdf", page=7)])
    out = make_search_tool(store).invoke({"query": "capital of France"})
    assert "[geo.pdf, page 7]" in out and "Paris is the capital." in out
    assert store.queries == [("capital of France", 4)]


def test_search_tool_reports_no_results():
    out = make_search_tool(FakeStore(docs=[])).invoke({"query": "anything"})
    assert out == "No relevant passages found."


# ---------- the graph ----------
def test_answers_directly_without_tool():
    model = scripted(AIMessage(content="Hello!"))
    store = FakeStore()
    assert ask(build_docs_agent(model, store), "hi") == "Hello!"
    assert store.queries == []  # retrieval never ran


def test_tool_loop_retrieves_then_answers():
    model = scripted(tool_call_msg("capital of France"), AIMessage(content="Paris (geo.pdf, page 7)."))
    store = FakeStore(docs=[doc("Paris is the capital.", source="geo.pdf", page=7)])
    app = build_docs_agent(model, store)

    assert ask(app, "What is the capital of France?") == "Paris (geo.pdf, page 7)."
    assert store.queries == [("capital of France", 4)]

    # The second model call must have been shown the tool result.
    second_prompt = model.seen_prompts[1]
    assert any(isinstance(m, ToolMessage) and "Paris is the capital." in m.content for m in second_prompt)


def test_system_prompt_is_prepended_but_not_stored_in_state():
    model = scripted(AIMessage(content="ok"))
    app = build_docs_agent(model, FakeStore())
    result = app.invoke({"messages": [("user", "hi")]}, {"configurable": {"thread_id": "t"}})
    assert model.seen_prompts[0][0] == SYSTEM          # model saw it first
    assert SYSTEM not in result["messages"]            # ...but state does not accumulate it


def test_memory_is_per_thread():
    model = scripted(AIMessage(content="a1"), AIMessage(content="a2"), AIMessage(content="b1"))
    app = build_docs_agent(model, FakeStore())
    ask(app, "first", thread_id="A")
    ask(app, "second", thread_id="A")
    ask(app, "other", thread_id="B")
    thread_a_prompt, thread_b_prompt = model.seen_prompts[1], model.seen_prompts[2]
    assert [m.content for m in thread_a_prompt if m.type == "human"] == ["first", "second"]
    assert [m.content for m in thread_b_prompt if m.type == "human"] == ["other"]


def test_get_text_flattens_block_content():
    msg = AIMessage(content=[{"type": "text", "text": "Hel"}, {"type": "text", "text": "lo"}, {"type": "other"}])
    assert get_text(msg) == "Hello"


# ---------- indexing ----------
def test_index_missing_skips_stored_chunks():
    store = FakeStore(stored_ids={"a", "b"})
    added = index_missing(store, ["A", "B", "C", "D"], ["a", "b", "c", "d"], sleep=lambda _: None)
    assert added == 2 and store.added == [["c", "d"]]


def test_index_missing_is_a_noop_when_up_to_date():
    store = FakeStore(stored_ids={"a"})
    assert index_missing(store, ["A"], ["a"], sleep=lambda _: None) == 0
    assert store.added == []


def test_index_missing_batches_and_pauses_between_batches_only():
    store, sleeps = FakeStore(), []
    index_missing(store, list("12345"), list("abcde"), batch_size=2, pause=62, sleep=sleeps.append)
    assert store.added == [["a", "b"], ["c", "d"], ["e"]]
    assert sleeps == [62, 62]  # no pause after the last batch
