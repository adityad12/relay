"""Measure the distance of the best passage for related and unrelated questions (REAL embeddings, network).

    python relay/calibrate_cutoff.py

Used once to choose retrieval.MAX_DISTANCE (decision D26). Smaller distance = more similar.
Sends only short test questions and the FAKE documents' text to Gemini (decisions D5, D6).
"""
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from dotenv import load_dotenv  # noqa: E402
from langchain_chroma import Chroma  # noqa: E402
from langchain_google_genai import GoogleGenerativeAIEmbeddings  # noqa: E402

import ingest  # noqa: E402
import retrieval  # noqa: E402

PERSON = {"department": "sde", "groups": []}

RELATED = [  # (question, department the employee picked)
    ("How many days of annual leave do I get?", "hr"),
    ("How do I claim a hotel expense?", "finance"),
    ("I lost my phone and can't do MFA", "it"),
    ("Who can sign a contract worth 100,000?", "legal"),
    ("How do I register a visitor?", "fms"),
    ("When is the company shutdown at Christmas?", "hr"),
    ("can I work from home?", "hr"),
    ("how much is my learning budget", "lnd"),
    ("who approves a purchase order", "finance"),
    ("when are releases allowed", "sde"),
    ("do I have to declare a gift from a supplier", "compliance"),
    ("leave", "hr"),
]
UNRELATED = [
    ("What is the capital of France?", "hr"),
    ("Best recipe for lasagna", "finance"),
    ("Who won the football world cup?", "it"),
    ("Explain quantum entanglement", "legal"),
    ("How tall is Mount Everest?", "fms"),
    ("Translate hello into Spanish", "lnd"),
    ("What is the weather today?", "sde"),
    ("Write me a poem about the sea", "hr"),
    ("how do I fix my home router", "it"),
    ("book me a flight to Paris", "finance"),
    ("what is 17 times 23", "compliance"),
    ("tell me a joke", "hr"),
]


def best_distance(store, question, dept):
    where = retrieval.build_filter(dept, PERSON)
    scored = store.similarity_search_with_score(question, k=1, filter=where)
    return scored[0][1] if scored else float("inf")


def main():
    load_dotenv(BASE / ".env")
    assert os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"), "Put GEMINI_API_KEY in relay/.env"
    store = Chroma(
        collection_name="relay-docs",
        embedding_function=GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001"),
        persist_directory=str(BASE / "chroma_db"),
    )
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(store, chunks, ids)

    related = sorted((best_distance(store, q, d), q, d) for q, d in RELATED)
    unrelated = sorted((best_distance(store, q, d), q, d) for q, d in UNRELATED)
    print("RELATED (best passage distance):")
    for dist, q, d in related:
        print(f"  {dist:.3f}  [{d}] {q}")
    print("UNRELATED:")
    for dist, q, d in unrelated:
        print(f"  {dist:.3f}  [{d}] {q}")
    worst_related, best_unrelated = related[-1][0], unrelated[0][0]
    print(f"\nWorst related: {worst_related:.3f}   Best unrelated: {best_unrelated:.3f}")
    print("Clean gap exists" if worst_related < best_unrelated else "NO clean gap: the groups overlap")


if __name__ == "__main__":
    main()
