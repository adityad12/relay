import pytest

from fakes import FakeClient, response, text, tool_use
from loop import run_agent

TOOLS = [{"name": "add", "description": "Add two ints.", "input_schema": {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}, "required": ["a", "b"]}}]


def add(a, b):
    return str(a + b)


def run(client, fns=None, **kw):
    return run_agent(client, "test-model", TOOLS, fns or {"add": add}, "go", **kw)


def test_no_tool_use_returns_text_immediately():
    c = FakeClient(response(text("hello")))
    assert run(c) == "hello"
    assert len(c.calls) == 1


def test_single_tool_round_trip_sends_result_with_matching_id():
    c = FakeClient(
        response(text("let me add"), tool_use("toolu_1", "add", {"a": 2, "b": 3})),
        response(text("5")),
    )
    assert run(c) == "5"
    second = c.calls[1]["messages"]
    assert [m["role"] for m in second] == ["user", "assistant", "user"]
    result = second[2]["content"][0]
    assert result["type"] == "tool_result"
    assert result["tool_use_id"] == "toolu_1"
    assert result["content"] == "5"


def test_assistant_content_is_appended_as_is():
    first = response(tool_use("toolu_1", "add", {"a": 1, "b": 1}))
    c = FakeClient(first, response(text("2")))
    run(c)
    assert c.calls[1]["messages"][1]["content"] is first.content


def test_parallel_calls_all_answered_in_one_user_message():
    c = FakeClient(
        response(tool_use("t1", "add", {"a": 1, "b": 2}), tool_use("t2", "add", {"a": 10, "b": 20})),
        response(text("done")),
    )
    run(c)
    msgs = c.calls[1]["messages"]
    assert len(msgs) == 3  # not one user message per result
    ids = [b["tool_use_id"] for b in msgs[2]["content"]]
    assert ids == ["t1", "t2"]
    assert [b["content"] for b in msgs[2]["content"]] == ["3", "30"]


def test_tool_exception_becomes_is_error_and_loop_continues():
    def boom(a, b):
        raise ValueError("bad numbers")

    c = FakeClient(response(tool_use("t1", "add", {"a": 1, "b": 2})), response(text("sorry")))
    assert run(c, {"add": boom}) == "sorry"
    block = c.calls[1]["messages"][2]["content"][0]
    assert block["is_error"] is True
    assert "bad numbers" in block["content"]


def test_unknown_tool_becomes_is_error():
    c = FakeClient(response(tool_use("t1", "nope", {})), response(text("ok")))
    run(c)
    block = c.calls[1]["messages"][2]["content"][0]
    assert block["is_error"] is True
    assert "nope" in block["content"]


def test_max_iterations_raises():
    looping = [response(tool_use(f"t{i}", "add", {"a": 1, "b": 1})) for i in range(10)]
    c = FakeClient(*looping)
    with pytest.raises(RuntimeError):
        run(c, max_iterations=3)
    assert len(c.calls) == 3


def test_request_includes_tools_and_model():
    c = FakeClient(response(text("x")))
    run(c)
    assert c.calls[0]["tools"] == TOOLS
    assert c.calls[0]["model"] == "test-model"
    assert c.calls[0]["messages"] == [{"role": "user", "content": "go"}]
