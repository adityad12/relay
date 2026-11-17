"""Tests for backends.py: the FAKE HR and ticket systems Relay's tools talk to (decisions D4, D5)."""
import pytest

import backends
import search_page


def test_every_fake_employee_has_a_leave_record():
    hr = backends.FakeHRSystem.from_file()
    for employee_id in search_page.load_employees():
        record = hr.leave_balance(employee_id)
        assert {"annual_days_remaining", "sick_days_remaining", "carried_over_days"} <= record.keys()


def test_leave_records_differ_between_employees():
    hr = backends.FakeHRSystem.from_file()
    assert hr.leave_balance("priya") != hr.leave_balance("marcus")


def test_unknown_employee_is_an_error():
    with pytest.raises(LookupError, match="ghost"):
        backends.FakeHRSystem.from_file().leave_balance("ghost")


def test_returned_leave_record_is_a_copy():
    hr = backends.FakeHRSystem({"a": {"annual_days_remaining": 5, "sick_days_remaining": 1, "carried_over_days": 0}})
    hr.leave_balance("a")["annual_days_remaining"] = 999
    assert hr.leave_balance("a")["annual_days_remaining"] == 5


def test_ticket_system_assigns_sequential_ids_and_stores_tickets():
    system = backends.FakeTicketSystem()
    first = system.create("priya", "it", "it-servicedesk", "Laptop will not start")
    second = system.create("marcus", "hr", "hr-helpdesk", "Question about leave")
    assert (first.id, second.id) == ("TKT-0001", "TKT-0002")
    assert first.status == "open" and first.owner == "it-servicedesk"
    assert system.tickets == [first, second]


def test_tickets_can_be_listed_per_employee():
    system = backends.FakeTicketSystem()
    system.create("priya", "it", "it-servicedesk", "a")
    system.create("marcus", "hr", "hr-helpdesk", "b")
    system.create("priya", "hr", "hr-helpdesk", "c")
    assert [t.summary for t in system.for_employee("priya")] == ["a", "c"]
