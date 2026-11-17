"""Two-step ticket creation: prepare, then confirm (decision D10: writes need the employee's confirmation).

How the guarantee works:
  - `prepare` only records a *pending* ticket in memory. The ticket system is never touched.
  - `confirm` is what creates the ticket. It is NOT a tool the model can call: the app calls it when the
    employee clicks Confirm. So a model cannot confirm on its own, whatever it is told.
  - Only the employee who prepared a pending ticket can confirm or cancel it, once, before it expires.
Employee identity always comes from the app (decision D9), never from the model.
"""
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable

import retrieval
from ingest import load_registry

MAX_SUMMARY_LENGTH = 500


@dataclass(frozen=True)
class PendingTicket:
    id: str
    employee_id: str
    department: str
    owner: str
    summary: str
    expires_at: float


class TicketDesk:
    def __init__(
        self,
        ticket_system: Any,
        registry: dict | None = None,
        clock: Callable[[], float] = time.time,          # injectable so tests can move time
        id_factory: Callable[[], str] = lambda: uuid.uuid4().hex[:8],
        ttl_seconds: float = 900,                        # how long a pending ticket stays confirmable
        max_pending: int = 3,                            # per employee, so a model can't flood the queue
    ):
        self._system = ticket_system
        self._registry = registry or load_registry()
        self._clock = clock
        self._new_id = id_factory
        self._ttl = ttl_seconds
        self._max_pending = max_pending
        self._pending: dict[str, PendingTicket] = {}

    # ---- prepare: no side effects on the ticket system ----
    def prepare(self, employee: dict, department: str, summary: str) -> PendingTicket:
        summary = summary.strip()
        if not summary:
            raise ValueError("A ticket needs a summary")
        if len(summary) > MAX_SUMMARY_LENGTH:
            raise ValueError(f"The ticket summary is too long (max {MAX_SUMMARY_LENGTH} characters)")

        known = {d["id"]: d for d in self._registry["departments"]}
        if department not in known:
            raise ValueError(f"Unknown department {department!r}. Valid: {sorted(known)}")
        if department not in retrieval.allowed_departments(employee, self._registry):  # same rule as search (D25)
            raise ValueError(f"Department {department!r} is not available to {employee['department']!r} employees")

        if len(self.pending_for(employee)) >= self._max_pending:  # also drops expired ones first
            raise ValueError(f"You already have {self._max_pending} pending tickets; confirm or cancel one first")

        pending = PendingTicket(
            id=self._new_id(), employee_id=employee["id"], department=department,
            owner=known[department]["ticket_owner"], summary=summary, expires_at=self._clock() + self._ttl,
        )
        self._pending[pending.id] = pending
        return pending

    def pending_for(self, employee: dict) -> list[PendingTicket]:
        self._drop_expired()
        return [p for p in self._pending.values() if p.employee_id == employee["id"]]

    # ---- confirm / cancel: called by the app, never by the model ----
    def confirm(self, employee: dict, pending_id: str):
        pending = self._owned(employee, pending_id)
        del self._pending[pending_id]  # single use: a second confirm finds nothing
        return self._system.create(pending.employee_id, pending.department, pending.owner, pending.summary)

    def cancel(self, employee: dict, pending_id: str) -> None:
        self._owned(employee, pending_id)
        del self._pending[pending_id]

    # ---- internals ----
    def _owned(self, employee: dict, pending_id: str) -> PendingTicket:
        """The live pending ticket `pending_id` if it belongs to `employee`; otherwise raise."""
        not_found = LookupError(f"No pending ticket {pending_id!r} (unknown, expired or already used)")
        pending = self._pending.get(pending_id)
        if pending is None:
            raise not_found
        if pending.employee_id != employee["id"]:
            raise PermissionError("That pending ticket belongs to another employee")  # left in place for its owner
        if self._clock() >= pending.expires_at:
            del self._pending[pending_id]
            raise not_found
        return pending

    def _drop_expired(self) -> None:
        now = self._clock()
        for pending_id in [i for i, p in self._pending.items() if now >= p.expires_at]:
            del self._pending[pending_id]
