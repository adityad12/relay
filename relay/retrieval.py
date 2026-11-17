"""Search the indexed documents for one department, as one employee.

Three rules are applied HERE, in code, before any text is returned. The model never decides them:
  1. Department access (D25): shared departments plus the employee's own.
  2. Department scope (D13): the requested department plus company-wide documents.
  3. Audience wall (D11): everyone-documents plus documents for the employee's groups.
A relevance cutoff (D26) then drops passages that are not actually related to the question.
"""
from typing import Any

from ingest import load_registry

# Vector distance cutoff (smaller = more similar), chosen by calibrate_cutoff.py with gemini-embedding-001:
# related questions scored 0.512-0.669, unrelated 0.780-0.969; 0.72 sits in that gap (decision D26).
# It is only valid for that embedding model and distance metric: re-run calibrate_cutoff.py if either changes.
# Callers pass it as `max_distance`; the default of None means "no cutoff" (tests with fake embeddings).
MAX_DISTANCE: float = 0.72


def allowed_departments(employee: dict, registry: dict | None = None) -> list[str]:
    """Departments this employee may search: every shared one, plus their own (decision D25)."""
    registry = registry or load_registry()
    known = {d["id"] for d in registry["departments"]}
    own = employee["department"]
    if own not in known:
        raise ValueError(f"Employee department {own!r} is not in the registry")
    return [d["id"] for d in registry["departments"] if d["visibility"] == "shared" or d["id"] == own]


def build_filter(department: str, employee: dict, registry: dict | None = None) -> dict:
    """The Chroma `where` filter: (department OR company-wide) AND (everyone OR any of my groups)."""
    registry = registry or load_registry()
    known = {d["id"] for d in registry["departments"]}  # company-wide is not here on purpose: always searched
    if department not in known:
        raise ValueError(f"Unknown department {department!r}. Valid: {sorted(known)}")
    if department not in allowed_departments(employee, registry):
        raise ValueError(f"Department {department!r} is not available to {employee['department']!r} employees")

    audience = [{"aud_everyone": True}] + [{f"aud_{g}": True} for g in employee["groups"]]
    audience_clause = audience[0] if len(audience) == 1 else {"$or": audience}  # Chroma needs >= 2 for $or
    return {"$and": [{"department": {"$in": [department, registry["company_wide_id"]]}}, audience_clause]}


def search_chunks(
    vector_store: Any, query: str, department: str, employee: dict, k: int = 4, max_distance: float | None = None
) -> list:
    """Chunks the employee may see, most similar first. Anything farther than `max_distance` is dropped."""
    scored = vector_store.similarity_search_with_score(query, k=k, filter=build_filter(department, employee))
    return [doc for doc, distance in scored if max_distance is None or distance <= max_distance]


def search_docs(
    vector_store: Any, query: str, department: str, employee: dict, k: int = 4, max_distance: float | None = None
) -> str:
    """Passages as text, each labelled with title, file and page (the D12 provenance label)."""
    results = search_chunks(vector_store, query, department, employee, k, max_distance)
    if not results:
        return "No relevant passages found."
    return "\n\n".join(
        f"[{d.metadata['title']} ({d.metadata['source']}), page {d.metadata['page']}]\n{d.page_content}"
        for d in results
    )
