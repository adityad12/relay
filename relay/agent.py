"""The single Relay agent: a hand-built LangGraph graph (decision D19).

    START -> agent --(model asked for tools)--> tools --> agent ...
                  \\--(model gave an answer)--> finalize --> END

  agent     calls the model with a system prompt built for the signed-in employee, right now
  tools     runs the tools the model asked for (search_docs, get_leave_balance, raise_ticket, maybe web_search)
  finalize  checks the model's citations against what the tools returned this turn and builds the Sources list

The model, the tools and "who is signed in" are all passed in (dependency injection, D16), so tests use a fake
model and nothing here touches the network.
"""
from dataclasses import dataclass
from typing import Any, Callable, Iterator

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

import citations
import retrieval
from ingest import load_registry

MAX_STEPS = 12  # graph steps per question; stops a model that keeps calling tools forever
WRITE_ANSWER_REMINDER = (
    "(Reminder from the system, not from the employee: now write your answer. Say it the way a colleague would say it "
    "out loud, in your own words. Do not reuse any sentence or phrase from the passages above. Answer only what was "
    "asked. Keep numbers exactly as written and put the citation once, at the end.)"
)
GAVE_UP_REPLY = (
    "Sorry, I couldn't finish working that out. Please start a new chat and try rephrasing, "
    "or ask me to raise a ticket."
)


# ---------- The system prompt: rebuilt on every model call for whoever is signed in ----------
def system_prompt(employee: dict, registry: dict, web_enabled: bool) -> str:
    """Rules plus the departments THIS employee may use (decisions D12, D25, D29)."""
    names = {d["id"]: d for d in registry["departments"]}
    lines = []
    for dept_id in retrieval.allowed_departments(employee, registry):
        d = names[dept_id]
        general = "  (may use general guidance if the documents lack the answer)" if d["answer_policy"] == "documents_then_general" else ""
        lines.append(f"- {dept_id}: {d['name']}. {d['covers']}{general}")

    if web_enabled:
        fallback = (
            "For a department that may use general guidance (marked above), if the documents do not contain the "
            "answer, call web_search with a short generic query. Never put company names, people's names or anything "
            "from internal documents in it. Cite results as markdown links, for example [Title](url), and start your "
            "answer with \"General guidance, not company policy.\""
        )
    else:
        fallback = (
            "For a department that may use general guidance (marked above), if the documents do not contain the answer "
            "you may give generic guidance from your own knowledge. Start with \"General guidance, not company policy.\", "
            "keep it to generic troubleshooting, never suggest anything that weakens security, and never invent "
            "company-specific details."
        )

    return (
        f"You are Relay, the company's support assistant. You are talking to {employee['name']} "
        f"({employee['department']}).\n\n"
        "Departments you can search (use the id with the tools):\n" + "\n".join(lines) + "\n\n"
        "Rules:\n"
        "1. You only help with this company's departments, policies and processes. If a question is unrelated to the "
        "company (general knowledge, trivia, entertainment), say briefly that you can only help with company questions. "
        "Do not answer it.\n"
        "2. For any question about company policy or process, call search_docs for the most relevant department "
        "first. Answer only from the passages it returns.\n"
        "3. Cite facts from the documents like [Leave Policy, p.1], using exactly the title and page shown in the "
        "passage label. Put a citation once, at the end of the sentence or short paragraph it supports, not after every "
        "sentence. Never cite anything you were not given.\n"
        f"4. {fallback} For every other department, if the documents do not contain the answer, say you could not find "
        "it in the company documents and offer to raise a ticket. Do not guess.\n"
        "5. If the employee asks about a department that is not in your list above, tell them that department is not "
        "available to them and suggest contacting it directly. Do not keep searching.\n"
        "6. raise_ticket only PREPARES a ticket. Tell the employee it is not created until they confirm it; never say "
        "it has been created.\n"
        "7. Use get_leave_balance for the employee's own leave. You cannot look up anyone else's.\n"
        "8. Sound like a friendly, knowledgeable colleague chatting with the employee, not like a document. Answer only "
        "what they asked, in two or three short sentences at most, starting with the answer itself. Leave out related "
        "details they did not ask about. Use your own words, contractions and \"you\"; never copy the document's phrases, "
        "headings or bullet lists. Keep every number, percentage, date, name and limit exactly as the document states "
        "it. Mention a condition or exception only if it matters to the question. Example of the style (invented, not "
        "from any real document): the document says \"Visitors must be signed in at reception and wear a badge at all "
        "times.\" and the employee asks how to bring a guest in; a good answer is \"Just sign them in at reception and "
        "make sure they keep a badge on the whole visit [Office Guide, p.2].\"\n"
        "9. If a tool returns an error, read it and adjust. Never repeat the same call.\n"
    )


def get_text(msg: Any) -> str:
    """Gemini can return content as a list of blocks; flatten to plain text."""
    if isinstance(msg.content, str):
        return msg.content
    return "".join(b["text"] for b in msg.content if isinstance(b, dict) and b.get("type") == "text")


# ---------- The graph ----------
def build_agent(
    model: Any,
    tools: list,
    get_employee: Callable[[], dict],
    registry: dict | None = None,
    web_enabled: bool = False,
    checkpointer: Any = None,
):
    registry = registry or load_registry()
    llm = model.bind_tools(tools)

    def agent(state: MessagesState):
        prompt = SystemMessage(system_prompt(get_employee(), registry, web_enabled))  # built NOW, for whoever is signed in
        messages = [prompt] + state["messages"]
        if isinstance(state["messages"][-1], ToolMessage):
            # The model is about to write its answer with the document passage as the last thing it read, and tends to
            # copy it. A reminder at the very end is followed far better than a rule at the top (D34). It is only added
            # to this call, never saved in the conversation.
            messages = messages + [HumanMessage(WRITE_ANSWER_REMINDER)]
        return {"messages": [llm.invoke(messages)]}

    def route(state: MessagesState) -> str:
        return "tools" if state["messages"][-1].tool_calls else "finalize"

    def finalize(state: MessagesState):
        """Replace the model's answer with the verified version (same message id, so it replaces, not appends)."""
        messages = state["messages"]
        last = messages[-1]
        this_turn: list = []
        for m in reversed(messages[:-1]):  # walk back to the employee's latest question
            if isinstance(m, HumanMessage):
                break
            this_turn.append(m)

        passages: list[citations.Passage] = []
        urls: list[str] = []
        for m in this_turn:
            if isinstance(m, ToolMessage) and m.name == "search_docs":
                passages += citations.parse_passages(get_text(m))
            elif isinstance(m, ToolMessage) and m.name == "web_search":
                urls += citations.parse_urls(get_text(m))
        return {"messages": [AIMessage(content=citations.render(get_text(last), passages, urls), id=last.id)]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route, ["tools", "finalize"])
    graph.add_edge("tools", "agent")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer or MemorySaver())


@dataclass
class TurnResult:
    reply: str
    steps: list[dict]  # one per tool call this turn: {"tool": name, "args": {...}, "result": text}


def run(app: Any, question: str, thread_id: str = "chat-1") -> TurnResult:
    """One question in: the verified answer plus a trace of the tools the agent called to get it."""
    try:
        result = app.invoke(
            {"messages": [("user", question)]},
            {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS},
        )
    except GraphRecursionError:
        # The thread's history may now end mid tool-call, so the caller should start a NEW thread (a new chat).
        return TurnResult(GAVE_UP_REPLY, [])
    return _turn_result(result["messages"])


def stream(app: Any, question: str, thread_id: str = "chat-1") -> Iterator["str | TurnResult"]:
    """Like `run`, but yields the answer as it is written, then the finished TurnResult (decision D34).

    Each str yielded is the WHOLE answer text so far (it grows), not just the new piece. The last item is always the
    TurnResult, whose reply is the verified version: citations checked and the Sources list added by `finalize`.
    So the streamed text can differ at the very end from the final reply; callers should show the final one.
    """
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS}
    text, call_step, messages = "", None, None
    try:
        # "messages" gives model tokens as they arrive; "values" gives the whole state after each graph step.
        for mode, data in app.stream({"messages": [("user", question)]}, config, stream_mode=["messages", "values"]):
            if mode == "values":
                messages = data["messages"]
                continue
            chunk, meta = data
            # Only the model's own answer. `finalize` also emits a message; the tools' output is not tokens.
            if meta.get("langgraph_node") != "agent" or not isinstance(chunk, AIMessageChunk):
                continue
            if meta.get("langgraph_step") != call_step:  # a new model call (e.g. after a tool ran): start its text afresh
                call_step, text = meta.get("langgraph_step"), ""
            piece = get_text(chunk)
            if piece:
                text += piece
                yield text
    except GraphRecursionError:
        yield TurnResult(GAVE_UP_REPLY, [])
        return
    yield _turn_result(messages)


def _turn_result(messages: list) -> TurnResult:
    """The answer plus the tool calls made since the employee's latest question."""
    this_turn: list = []
    for m in reversed(messages):  # back to the employee's latest question
        if isinstance(m, HumanMessage):
            break
        this_turn.append(m)
    this_turn.reverse()

    steps: list[dict] = []
    by_call_id: dict[str, dict] = {}
    for m in this_turn:
        if isinstance(m, AIMessage) and m.tool_calls:
            for call in m.tool_calls:
                step = {"tool": call["name"], "args": call["args"], "result": ""}
                steps.append(step)
                by_call_id[call["id"]] = step
        elif isinstance(m, ToolMessage) and m.tool_call_id in by_call_id:
            by_call_id[m.tool_call_id]["result"] = get_text(m)
    return TurnResult(get_text(messages[-1]), steps)


def ask(app: Any, question: str, thread_id: str = "chat-1") -> str:
    """Just the answer text. `thread_id` keeps one conversation's history together."""
    return run(app, question, thread_id).reply
