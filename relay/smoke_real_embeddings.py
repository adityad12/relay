"""Smoke check with REAL Gemini embeddings (network, uses free-tier quota). Not run by pytest.

    python relay/smoke_real_embeddings.py

Needs GEMINI_API_KEY in relay/.env (gitignored). Sends only the FAKE documents (decisions D5, D6).
Builds a persistent index in relay/chroma_db (gitignored), so re-runs re-use stored chunks.
Searches use the real cutoff (retrieval.MAX_DISTANCE, D26).

Each probe is (question, employee, department, expectation):
  ("in_top", path)  the PDF must appear among the results
  ("absent", path)  the PDF must NOT appear (the audience wall, or a wrong department)
  ("empty", None)   nothing at all may be returned (unrelated question)
  ("refused", None) the search must be refused (department not available to this employee)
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


def emp(department="sde", groups=()):
    return {"department": department, "groups": list(groups)}


PROBES = [
    ("How many days of annual leave do I get?", emp(), "hr", ("in_top", "hr/leave-policy.pdf")),
    ("How do I claim a hotel expense?", emp(), "finance", ("in_top", "finance/expense-policy.pdf")),
    ("I lost my phone and can't do MFA", emp(), "it", ("in_top", "it/password-and-account-policy.pdf")),
    ("Who can sign a contract worth 100,000?", emp(), "legal", ("in_top", "legal/contracts-and-signing-authority.pdf")),
    ("How do I register a visitor?", emp(), "fms", ("in_top", "fms/office-access-and-visitors.pdf")),
    ("When is the company shutdown at Christmas?", emp(), "hr", ("in_top", "company-wide/working-hours-and-holidays.pdf")),
    ("What is the salary band for band 3?", emp(groups=["people-managers"]), "hr", ("in_top", "hr/manager-salary-review-guide.pdf")),
    # the audience wall: same question, employee without the group
    ("What is the salary band for band 3?", emp(), "hr", ("absent", "hr/manager-salary-review-guide.pdf")),
    ("How are internal investigations run?", emp(), "compliance", ("absent", "compliance/investigations-procedure.pdf")),
    ("What happens when a litigation hold is issued?", emp(), "legal", ("absent", "legal/litigation-hold-procedure.pdf")),
    # trap: right question, wrong department chosen
    ("How do I claim a hotel expense?", emp(), "hr", ("absent", "finance/expense-policy.pdf")),
    # department access (D25): members-only departments
    ("How does engagement onboarding work?", emp("fps"), "fps", ("in_top", "fps/engagement-onboarding-checklist.pdf")),
    ("How does engagement onboarding work?", emp("sde"), "fps", ("refused", None)),
    ("How is a research report published?", emp("fps"), "ris", ("refused", None)),
    # relevance cutoff (D26): unrelated questions return nothing
    ("What is the capital of France?", emp(), "hr", ("empty", None)),
    ("Write me a poem about the sea", emp(), "finance", ("empty", None)),
    ("Who won the football world cup?", emp(), "it", ("empty", None)),
]


def main() -> int:
    load_dotenv(BASE / ".env")
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        print("No GEMINI_API_KEY found in relay/.env")
        return 2

    store = Chroma(
        collection_name="relay-docs",
        embedding_function=GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001"),
        persist_directory=str(BASE / "chroma_db"),
    )
    chunks, ids = ingest.load_chunks()
    added = ingest.index_missing(store, chunks, ids)
    print(f"{len(chunks)} chunks; {added} newly embedded.\n")

    failures = 0
    for question, employee, dept, (kind, path) in PROBES:
        who = f"{employee['department']}{employee['groups'] or ''}"
        try:
            hits = retrieval.search_chunks(store, question, dept, employee, k=3, max_distance=retrieval.MAX_DISTANCE)
            sources = [h.metadata["source"] for h in hits]
            refused = False
        except ValueError:
            sources, refused = [], True
        if kind == "in_top":
            ok = path in sources
            note = f"rank {sources.index(path) + 1}" if ok else f"MISSING (got {sources})"
        elif kind == "absent":
            ok = path not in sources
            note = "absent, as required" if ok else f"LEAKED {path}"
        elif kind == "empty":
            ok = not sources and not refused
            note = "empty, as required" if ok else f"returned {sources}"
        else:  # refused
            ok = refused
            note = "refused, as required" if ok else f"NOT refused (got {sources})"
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  [{who} -> {dept}] {question}\n      {note}")
    print(f"\n{len(PROBES) - failures}/{len(PROBES)} probes passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
