"""Stand-ins for the Gemini model and the Chroma store, so tests need no network or API key."""
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage


class FakeChatModel(GenericFakeChatModel):
    """Replays queued AIMessages. `bind_tools` returns self because the script already
    decides when a tool call happens; it records the tools it was offered."""

    offered_tools: list = []
    seen_prompts: list = []

    def bind_tools(self, tools, **kwargs):
        self.offered_tools = list(tools)
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen_prompts.append(list(messages))  # snapshot what the model was shown
        return super()._generate(messages, *args, **kwargs)


def scripted(*messages: AIMessage) -> FakeChatModel:
    return FakeChatModel(messages=iter(messages), seen_prompts=[])


def tool_call_msg(query: str, call_id: str = "call-1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": "search_docs", "args": {"query": query}, "id": call_id}])


class FakeStore:
    """Mimics the two Chroma methods we use, and records calls."""

    def __init__(self, docs=None, stored_ids=()):
        self.docs = docs or []
        self.stored_ids = set(stored_ids)
        self.queries: list[tuple[str, int]] = []
        self.added: list[list[str]] = []

    def similarity_search(self, query, k=4):
        self.queries.append((query, k))
        return self.docs

    def get(self, ids):
        return {"ids": [i for i in ids if i in self.stored_ids]}

    def add_documents(self, docs, ids):
        self.added.append(list(ids))
        self.stored_ids.update(ids)


def doc(text: str, source="docs/a.pdf", page=3) -> Document:
    return Document(page_content=text, metadata={"source": source, "page": page})
