import time
from pathlib import Path
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from langchain_core.tools import tool
from langchain_core.messages import SystemMessage
from langgraph.graph import StateGraph, MessagesState, START
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.memory import MemorySaver

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
CHROMA_DIR = str(BASE_DIR / "chroma_db")

BATCH_SIZE = 90        # stay under the 100 embed requests/minute free-tier limit
PAUSE_SECONDS = 62     # wait for the per-minute quota to reset

model = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",
    temperature=0,
    max_retries=3,
    max_tokens=2048,
    top_p=0.9,
)

# ---------- 1. Vector store (persistent) ----------
embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")

vector_store = Chroma(
    collection_name="docs",
    embedding_function=embeddings,
    persist_directory=CHROMA_DIR,
)

# ---------- 2. Load and chunk PDFs ----------
def load_chunks():
    pdf_files = [p for p in DOCS_DIR.glob("*") if p.suffix.lower() == ".pdf"]
    print(f"Looking in: {DOCS_DIR}")
    print(f"Found {len(pdf_files)} PDF(s): {[p.name for p in pdf_files]}")
    if not pdf_files:
        raise SystemExit(f"No PDFs found. Put at least one PDF in {DOCS_DIR}")

    docs = []
    for p in pdf_files:
        docs += PyPDFLoader(str(p)).load()

    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks = splitter.split_documents(docs)
    if not chunks:
        raise SystemExit("PDFs contained no extractable text (scanned images?).")

    # Stable ids so indexing can resume and skip chunks that are already stored
    ids = [
        f"{Path(c.metadata.get('source', '')).name}:{c.metadata.get('page')}:{i}"
        for i, c in enumerate(chunks)
    ]
    return chunks, ids

# ---------- 3. Index only what's missing (resumable) ----------
def index_documents():
    chunks, ids = load_chunks()

    existing = set(vector_store.get(ids=ids)["ids"])
    todo = [(c, i) for c, i in zip(chunks, ids) if i not in existing]

    if not todo:
        print(f"Index up to date ({len(existing)} chunks on disk).")
        return

    print(f"{len(existing)} chunks already indexed, {len(todo)} to go.")

    for start in range(0, len(todo), BATCH_SIZE):
        batch = todo[start:start + BATCH_SIZE]
        batch_docs = [c for c, _ in batch]
        batch_ids = [i for _, i in batch]

        for attempt in range(3):
            try:
                vector_store.add_documents(batch_docs, ids=batch_ids)
                break
            except Exception as e:
                if "RESOURCE_EXHAUSTED" in str(e) and attempt < 2:
                    print("Rate limited, waiting 65s...")
                    time.sleep(65)
                else:
                    raise

        done = min(start + BATCH_SIZE, len(todo))
        print(f"Indexed {done}/{len(todo)} new chunks")
        if done < len(todo):
            time.sleep(PAUSE_SECONDS)

index_documents()

# ---------- 4. Retrieval tool ----------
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

tools = [search_docs]
llm_with_tools = model.bind_tools(tools)

# ---------- 5. Agent node ----------
SYSTEM = SystemMessage(
    "You answer questions about the user's documents. "
    "Use search_docs for any factual question about them. "
    "Answer only from the retrieved text and mention the source and page. "
    "If the documents don't contain the answer, if its related to the to the docs then say not in the file. If not related go on to answer them with you knowledge"
)

def agent(state: MessagesState):
    model_messages = [SYSTEM] + state["messages"]
    response = llm_with_tools.invoke(model_messages)
    print(f"Model messages - {model_messages}")
    return {"messages": [response]}

# ---------- 6. Graph with memory ----------
graph = StateGraph(MessagesState)
graph.add_node("agent", agent)
graph.add_node("tools", ToolNode(tools))
graph.add_edge(START, "agent")
graph.add_conditional_edges("agent", tools_condition)
graph.add_edge("tools", "agent")

app = graph.compile(checkpointer=MemorySaver())
config = {"configurable": {"thread_id": "chat-1"}}

def get_text(msg):
    if isinstance(msg.content, str):
        return msg.content
    return "".join(
        b["text"] for b in msg.content
        if isinstance(b, dict) and b.get("type") == "text"
    )

# ---------- 7. Chat loop ----------
while True:
    q = input("You: ")
    if q.lower() in {"exit", "quit"}:
        break
    result = app.invoke({"messages": [("user", q)]}, config)
    print("Agent:", result, "\n")