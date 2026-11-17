"""Tests for tickets.py: prepare, confirm, cancel (decision D10: writes need the employee's confirmation).

The rule under test: raise_ticket only PREPARES a ticket. Nothing reaches the ticket system until the
signed-in employee confirms, and only that employee can confirm, once, before it expires.
"""
import pytest

import backends
import tickets

PRIYA = {"id": "priya", "name": "Priya Shah", "department": "sde", "groups": []}
MARCUS = {"id": "marcus", "name": "Marcus Lee", "department": "lnd", "groups": ["people-managers"]}
FIONA = {"id": "fiona", "name": "Fiona Grant", "department": "fps", "groups": []}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def system():
    return backends.FakeTicketSystem()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def desk(system, clock):
    ids = iter(f"p{i}" for i in range(1, 100))
    return tickets.TicketDesk(system, clock=clock, id_factory=lambda: next(ids), ttl_seconds=600, max_pending=3)


# ---- prepare: no side effects ----
def test_prepare_creates_no_ticket(desk, system):
    pending = desk.prepare(PRIYA, "it", "My laptop will not start")
    assert system.tickets == []
    assert pending.employee_id == "priya" and pending.department == "it"
    assert pending.owner == "it-servicedesk"  # from the registry's ticket_owner
    assert pending.summary == "My laptop will not start"


def test_prepared_ticket_is_listed_as_pending_for_its_employee_only(desk):
    desk.prepare(PRIYA, "it", "a")
    assert [p.summary for p in desk.pending_for(PRIYA)] == ["a"]
    assert desk.pending_for(MARCUS) == []


def test_unknown_department_is_rejected(desk):
    with pytest.raises(ValueError, match="payroll"):
        desk.prepare(PRIYA, "payroll", "x")


def test_a_members_only_department_is_not_available_to_outsiders(desk):
    with pytest.raises(ValueError, match="not available"):
        desk.prepare(PRIYA, "fps", "x")  # same access rule as search (D25)


def test_a_members_only_employee_can_raise_a_ticket_for_their_own_department(desk):
    assert desk.prepare(FIONA, "fps", "x").department == "fps"


@pytest.mark.parametrize("summary", ["", "   "])
def test_empty_summary_is_rejected(desk, summary):
    with pytest.raises(ValueError, match="summary"):
        desk.prepare(PRIYA, "it", summary)


def test_overlong_summary_is_rejected(desk):
    with pytest.raises(ValueError, match="summary"):
        desk.prepare(PRIYA, "it", "x" * 501)


def test_an_employee_cannot_stack_up_unlimited_pending_tickets(desk):
    for i in range(3):
        desk.prepare(PRIYA, "it", f"t{i}")
    with pytest.raises(ValueError, match="pending"):
        desk.prepare(PRIYA, "it", "one too many")
    desk.prepare(MARCUS, "hr", "other employees are not affected")


# ---- confirm ----
def test_confirm_creates_exactly_one_ticket(desk, system):
    pending = desk.prepare(PRIYA, "it", "My laptop will not start")
    ticket = desk.confirm(PRIYA, pending.id)
    assert system.tickets == [ticket]
    assert (ticket.employee_id, ticket.department, ticket.owner) == ("priya", "it", "it-servicedesk")
    assert ticket.summary == "My laptop will not start"
    assert desk.pending_for(PRIYA) == []


def test_confirm_works_only_once(desk, system):
    pending = desk.prepare(PRIYA, "it", "x")
    desk.confirm(PRIYA, pending.id)
    with pytest.raises(LookupError):
        desk.confirm(PRIYA, pending.id)
    assert len(system.tickets) == 1


def test_another_employee_cannot_confirm_my_ticket(desk, system):
    pending = desk.prepare(PRIYA, "it", "x")
    with pytest.raises(PermissionError):
        desk.confirm(MARCUS, pending.id)
    assert system.tickets == []
    assert desk.confirm(PRIYA, pending.id)  # still there for its owner


def test_unknown_pending_id_is_an_error(desk):
    with pytest.raises(LookupError):
        desk.confirm(PRIYA, "nope")


def test_an_expired_pending_ticket_cannot_be_confirmed(desk, system, clock):
    pending = desk.prepare(PRIYA, "it", "x")
    clock.now += 601
    with pytest.raises(LookupError, match="expired"):
        desk.confirm(PRIYA, pending.id)
    assert system.tickets == []


def test_a_ticket_confirmed_just_before_expiry_still_works(desk, system, clock):
    pending = desk.prepare(PRIYA, "it", "x")
    clock.now += 599
    desk.confirm(PRIYA, pending.id)
    assert len(system.tickets) == 1


def test_expired_tickets_do_not_count_against_the_pending_limit(desk, clock):
    for i in range(3):
        desk.prepare(PRIYA, "it", f"t{i}")
    clock.now += 601
    desk.prepare(PRIYA, "it", "fresh")  # does not raise


def test_expired_tickets_are_not_listed(desk, clock):
    desk.prepare(PRIYA, "it", "x")
    clock.now += 601
    assert desk.pending_for(PRIYA) == []


# ---- cancel ----
def test_cancel_discards_the_pending_ticket(desk, system):
    pending = desk.prepare(PRIYA, "it", "x")
    desk.cancel(PRIYA, pending.id)
    with pytest.raises(LookupError):
        desk.confirm(PRIYA, pending.id)
    assert system.tickets == []


def test_another_employee_cannot_cancel_my_ticket(desk):
    pending = desk.prepare(PRIYA, "it", "x")
    with pytest.raises(PermissionError):
        desk.cancel(MARCUS, pending.id)
    assert len(desk.pending_for(PRIYA)) == 1
