"""A scripted stand-in for the Anthropic client, so tests need no network or API key."""
from types import SimpleNamespace


def text(t: str):
    return SimpleNamespace(type="text", text=t)


def tool_use(id: str, name: str, input: dict):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def response(*blocks):
    has_tool = any(b.type == "tool_use" for b in blocks)
    return SimpleNamespace(content=list(blocks), stop_reason="tool_use" if has_tool else "end_turn")


class FakeClient:
    """Returns the queued responses in order and records every request it receives."""

    def __init__(self, *responses):
        self._queue = list(responses)
        self.calls: list[dict] = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        # Snapshot the message list: a correct loop mutates it between calls.
        snap = dict(kwargs)
        snap["messages"] = list(kwargs["messages"])
        self.calls.append(snap)
        return self._queue.pop(0)
