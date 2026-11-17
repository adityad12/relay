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


def build_model_tools(
    store: Any,
    desk: Any,
    hr: Any,
    get_employee: Callable[[], dict],
    max_distance: float | None = retrieval.MAX_DISTANCE,
) -> list:
    """Build the three tools around the real or fake dependencies they are given (dependency injection, D16)."""

    @tool
    def search_docs(query: str, department: str) -> str:
        """Search the company's documents. `department` is the id of ONE department to search (for example "hr" or
        "it"); company-wide documents are always included. Returns passages labelled with title, file and page.
        If you get "No relevant passages found.", the documents do not contain an answer."""
        try:
            return retrieval.search_docs(store, query, department, get_employee(), max_distance=max_distance)
        except ValueError as err:
            return f"Error: {err}"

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
        try:
            pending = desk.prepare(get_employee(), department, summary)
        except ValueError as err:
            return f"Error: {err}"
        return (
            f"Prepared ticket {pending.id} for {department}: {pending.summary!r}. It is NOT created yet: "
            f"ask the employee to confirm it (they will see a Confirm button)."
        )

    return [search_docs, get_leave_balance, raise_ticket]
