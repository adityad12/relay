"""The RAG agent from gemini_first.py, refactored into an importable worker.

Nothing here runs at import time: no indexing, no API calls, no input() loop.
Everything that touches the network is passed in (dependency injection) or
created inside `make_real_dependencies()`, so tests can swap in fakes and a
supervisor can later call `build_docs_agent(...)` to get this as a worker.
"""
import time
from pathlib import Path
from typing import Any, Callable

from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
CHROMA_DIR = str(BASE_DIR / "chroma_db")

BATCH_SIZE = 90      # stay under the 100 embed requests/minute free-tier limit
PAUSE_SECONDS = 62   # wait for the per-minute quota to reset

# Kept verbatim from gemini_first.py: this step is a refactor, not a behaviour change.
SYSTEM = SystemMessage(
    "You answer questions about the user's documents. "
    "Use search_docs for any factual question about them. "
    "Answer only from the retrieved text and mention the source and page. "
    "If the documents don't contain the answer say you dont't know"
)


# ---------- Indexing (pure logic, store is injected) ----------
def index_missing(
    vector_store: Any,
    chunks: list,
    ids: list[str],
    batch_size: int = BATCH_SIZE,
    pause: float = PAUSE_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Add only the chunks whose ids are not stored yet. Returns how many were added.

    `sleep` is a parameter so tests can pass a no-op instead of waiting 62s.
    """
    existing = set(vector_store.get(ids=ids)["ids"])
    todo = [(c, i) for c, i in zip(chunks, ids) if i not in existing]

    for start in range(0, len(todo), batch_size):
        batch = todo[start:start + batch_size]
        vector_store.add_documents([c for c, _ in batch], ids=[i for _, i in batch])
        if start + batch_size < len(todo):
            sleep(pause)
    return len(todo)


def load_chunks(docs_dir: Path = DOCS_DIR):
    """Read PDFs and split them into chunks with stable ids (page + position)."""
    from langchain_community.document_loaders import PyPDFLoader
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    pdf_files = [p for p in docs_dir.glob("*") if p.suffix.lower() == ".pdf"]
    if not pdf_files:
        raise FileNotFoundError(f"No PDFs found in {docs_dir}")

    docs = []
    for p in pdf_files:
        docs += PyPDFLoader(str(p)).load()

    chunks = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200).split_documents(docs)
    ids = [
        f"{Path(c.metadata.get('source', '')).name}:{c.metadata.get('page')}:{i}"
        for i, c in enumerate(chunks)
    ]
    return chunks, ids


# ---------- The agent graph ----------
def make_search_tool(vector_store: Any):
    """Build the retrieval tool around whatever store we are given."""

    @tool
    def search_docs(query: str) -> str:
        """Search the user's documents for information relevant to the query."""
        results = vector_store.similarity_search(query, k=4)
        if not results:
            return "No relevant passages found."
        return "\n\n".join(
            f"[{Path(d.metadata.get('source', '')).name}, page {d.metadata.get('page')}]\n{d.page_content}"
            for d in results
        )

    return search_docs


def build_docs_agent(model: Any, vector_store: Any, checkpointer: Any = None):
    """Return the compiled LangGraph agent. This is the function a supervisor will import."""
    tools = [make_search_tool(vector_store)]
    llm_with_tools = model.bind_tools(tools)

    def agent(state: MessagesState):
        return {"messages": [llm_with_tools.invoke([SYSTEM] + state["messages"])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer or MemorySaver())


def get_text(msg: Any) -> str:
    """Gemini can return content as a list of blocks; flatten to plain text."""
    if isinstance(msg.content, str):
        return msg.content
    return "".join(
        b["text"] for b in msg.content if isinstance(b, dict) and b.get("type") == "text"
    )


def ask(app: Any, question: str, thread_id: str = "chat-1") -> str:
    """One question in, final answer text out. The worker's 'interface' for a supervisor."""
    result = app.invoke({"messages": [("user", question)]}, {"configurable": {"thread_id": thread_id}})
    return get_text(result["messages"][-1])


# ---------- Real dependencies (network, API key) live here only ----------
def make_real_dependencies():
    from dotenv import load_dotenv
    from langchain_chroma import Chroma
    from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

    load_dotenv()
    model = ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite", temperature=0, max_retries=3, max_tokens=2048, top_p=0.9
    )
    store = Chroma(
        collection_name="docs",
        embedding_function=GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001"),
        persist_directory=CHROMA_DIR,
    )
    return model, store


def main():
    model, store = make_real_dependencies()
    chunks, ids = load_chunks()
    added = index_missing(store, chunks, ids)
    print(f"Index ready ({added} new chunks added).")
    app = build_docs_agent(model, store)
    while True:
        q = input("You: ")
        if q.lower() in {"exit", "quit"}:
            break
        print("Agent:", ask(app, q), "\n")


if __name__ == "__main__":
    main()
