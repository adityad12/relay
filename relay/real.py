"""The real, networked dependencies: Gemini chat model, Gemini embeddings and the Chroma store.

Everything that needs the network or an API key lives here, so the rest of Relay can be tested with fakes.
The key is read from relay/.env (git-ignored); it is never printed or passed around.
"""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
CHAT_MODEL = "gemini-3.5-flash-lite"           # decision D6; passed in as a parameter so it can change
EMBEDDING_MODEL = "models/gemini-embedding-001"


def _load_key() -> None:
    from dotenv import load_dotenv

    load_dotenv(BASE / ".env")
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        raise RuntimeError("Put GEMINI_API_KEY in relay/.env (it is git-ignored).")


def make_real_model(model_name: str = CHAT_MODEL):
    from langchain_google_genai import ChatGoogleGenerativeAI

    _load_key()
    return ChatGoogleGenerativeAI(model=model_name, temperature=0, max_retries=3, max_tokens=2048)


def make_real_store(index: bool = True):
    """Chroma on disk with real Gemini embeddings. Indexes any chunks not stored yet."""
    from langchain_chroma import Chroma
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    import ingest

    _load_key()
    store = Chroma(
        collection_name="relay-docs",
        embedding_function=GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL),
        persist_directory=str(BASE / "chroma_db"),
    )
    if index:
        chunks, ids = ingest.load_chunks()
        ingest.index_missing(store, chunks, ids)
    return store
