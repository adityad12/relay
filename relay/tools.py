"""The tools the language model is allowed to call (decisions D4, D9, D10).

Two rules, both visible in the code below:
  1. No tool takes an employee id or groups. Identity comes from `get_employee()`, which the APP supplies and
     which is read at call time (D9). The model cannot ask for someone else's data.
  2. There is no tool that confirms or cancels a ticket. `raise_ticket` only prepares one; the app confirms it
     after the employee clicks (D10, see tickets.py).
Tool problems are returned as text ("Error: ...") so the model can read them and adjust, not crash the loop.
"""
from typing import Any, Callable

from langchain_core.tools import tool

import retrieval
import web as web_mod
from ingest import load_registry

MAX_WEB_QUERY = 200


def build_model_tools(
    store: Any,
    desk: Any,
    hr: Any,
    get_employee: Callable[[], dict],
    max_distance: float | None = retrieval.MAX_DISTANCE,
    web: Any = None,
    registry: dict | None = None,
) -> list:
    """Build the tools around the real or fake dependencies they are given (dependency injection, D16).

    `web` is an optional web-search provider (see web.py). Without one, the model gets three tools; with one, a fourth.
    """
    registry = registry or load_registry()

    @tool
    def search_docs(query: str, department: str) -> str:
        """Search the company's documents. `department` is the id of ONE department to search (for example "hr" or
        "it"); company-wide documents are always included. Returns passages labelled with title, file and page.
        If you get "No relevant passages found.", the documents do not contain an answer."""
        employee = get_employee()
        try:
            return retrieval.search_docs(store, query, department, employee, max_distance=max_distance)
        except ValueError as err:
            return f"Error: {err}. Departments you may search: {', '.join(retrieval.allowed_departments(employee, registry))}"

    @tool
    def get_leave_balance() -> str:
        """Look up the signed-in employee's OWN leave balance (annual and sick days remaining).
        Takes no arguments: it can only ever return the balance of the person asking."""
        employee = get_employee()
        try:
            record = hr.leave_balance(employee["id"])
        except LookupError as err:
            return f"Error: {err}"
        return (
            f"{employee['name']}: {record['annual_days_remaining']} days of annual leave remaining "
            f"({record['carried_over_days']} carried over from last year), "
            f"{record['sick_days_remaining']} days of sick leave remaining."
        )

    @tool
    def raise_ticket(department: str, summary: str) -> str:
        """Prepare a support ticket for a department, on behalf of the signed-in employee. This does NOT create the
        ticket: the employee must confirm it first. After calling this, tell the employee what you prepared and that
        they need to confirm it. `summary` is a short plain-English description of the problem."""
        employee = get_employee()
        try:
            pending = desk.prepare(employee, department, summary)
        except ValueError as err:
            return f"Error: {err}. Departments you may use: {', '.join(retrieval.allowed_departments(employee, registry))}"
        return (
            f"Prepared ticket {pending.id} for {department}: {pending.summary!r}. It is NOT created yet: "
            f"ask the employee to confirm it (they will see a Confirm button)."
        )

    tools = [search_docs, get_leave_balance, raise_ticket]
    if web is None:
        return tools

    @tool
    def web_search(query: str, department: str) -> str:
        """Search the public web for GENERAL guidance, only when the company documents do not contain the answer.
        Only available for departments that may use general knowledge (IT). Use a short generic query: never include
        company names, people's names or anything from internal documents. Returns results with URLs: cite them as
        markdown links, for example [Title](url)."""
        employee = get_employee()
        known = {d["id"]: d for d in registry["departments"]}
        if department not in known:
            return f"Error: Unknown department {department!r}"
        if department not in retrieval.allowed_departments(employee, registry):
            return f"Error: Department {department!r} is not available to {employee['department']!r} employees"
        if known[department]["answer_policy"] != "documents_then_general":  # registry-driven, not hard-coded to IT
            return f"Error: web search is not available for {department} questions; answer only from the company documents"
        query = query.strip()
        if not query or len(query) > MAX_WEB_QUERY:
            return f"Error: the web query must be between 1 and {MAX_WEB_QUERY} characters"
        lowered = query.lower()
        if any(part in lowered for part in [employee["id"], *employee["name"].lower().split()] if len(part) >= 3):
            return "Error: do not put people's names or ids in a web search; use a short generic query"
        results = web.search(query)
        return web_mod.format_results(results) if results else "No web results found."

    return [*tools, web_search]
