"""FAKE company systems that Relay's tools talk to (decisions D4, D5: fake backends while learning).

The tools only use the methods below. To go live, write classes with the same methods that call the
company's real HR and ticketing systems; nothing else changes.
"""
from dataclasses import dataclass
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).resolve().parent
FAKE_HR_PATH = BASE_DIR / "fake_hr.yaml"


class FakeHRSystem:
    """Leave balances, keyed by employee id."""

    def __init__(self, records: dict[str, dict]):
        self._records = records

    @classmethod
    def from_file(cls, path: Path = FAKE_HR_PATH) -> "FakeHRSystem":
        return cls(yaml.safe_load(path.read_text(encoding="utf-8"))["leave"])

    def leave_balance(self, employee_id: str) -> dict:
        if employee_id not in self._records:
            raise LookupError(f"No leave record for employee {employee_id!r}")
        return dict(self._records[employee_id])  # a copy: callers can't edit the HR data


@dataclass(frozen=True)
class Ticket:
    id: str
    employee_id: str
    department: str
    owner: str  # the department's ticket_owner mailbox from registry.yaml
    summary: str
    status: str = "open"


class FakeTicketSystem:
    """Stores tickets in memory. The ONLY place a ticket is created; TicketDesk calls it after confirmation."""

    def __init__(self):
        self.tickets: list[Ticket] = []

    def create(self, employee_id: str, department: str, owner: str, summary: str) -> Ticket:
        ticket = Ticket(f"TKT-{len(self.tickets) + 1:04d}", employee_id, department, owner, summary)
        self.tickets.append(ticket)
        return ticket

    def for_employee(self, employee_id: str) -> list[Ticket]:
        return [t for t in self.tickets if t.employee_id == employee_id]
