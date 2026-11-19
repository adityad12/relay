"""A scripted stand-in for the Gemini model, so agent tests need no network, key or quota (decision D16).

Adapted from exercises/docs_agent/fakes.py. The script decides when a tool call happens; the fake records
every prompt it was shown so tests can check what the model saw (system prompt, tool results, history).
"""
import json
import re

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk


class FakeChatModel(GenericFakeChatModel):
    offered_tools: list = []
    seen_prompts: list = []

    def bind_tools(self, tools, **kwargs):
        self.offered_tools = list(tools)
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen_prompts.append(list(messages))  # snapshot of what the model was shown
        return super()._generate(messages, *args, **kwargs)

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        """Word by word, like a real model. The parent class streams the text but drops `tool_calls`, so a streamed
        turn that calls a tool would never reach the tools node; send them as one extra chunk, as real models do."""
        message = self._generate(messages, stop=stop, run_manager=run_manager, **kwargs).generations[0].message
        for token in re.split(r"(\s)", message.content) if message.content else []:
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=token, id=message.id))
            if run_manager:
                run_manager.on_llm_new_token(token, chunk=chunk)
            yield chunk
        if message.tool_calls:
            calls = [
                {"name": c["name"], "args": json.dumps(c["args"]), "id": c["id"], "index": i}
                for i, c in enumerate(message.tool_calls)
            ]
            yield ChatGenerationChunk(message=AIMessageChunk(content="", id=message.id, tool_call_chunks=calls))


def scripted(*messages: AIMessage) -> FakeChatModel:
    return FakeChatModel(messages=iter(messages), seen_prompts=[])


def scripted_iter(messages) -> FakeChatModel:
    """Like `scripted` but takes any iterator (for endless scripts)."""
    return FakeChatModel(messages=messages, seen_prompts=[])


def tool_call(name: str, args: dict, call_id: str = "call-1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def say(text: str) -> AIMessage:
    return AIMessage(content=text)
