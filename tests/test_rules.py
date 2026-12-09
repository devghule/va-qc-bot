from datetime import datetime, timedelta, timezone

import pytest

from qc.rules import Lead, check_lead, check_r1_first_contact, check_r2_note, check_r3_status

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
H = timedelta(hours=1)
GOOD_NOTE = "Called, interested, visit Friday"


def lead(created_h_ago=50, contact_after_h=2, note=GOOD_NOTE, status="contacted", exception=None):
    created = NOW - created_h_ago * H
    contact = None if contact_after_h is None else created + contact_after_h * H
    return Lead(1, 1, "Asha", created, contact, note, status, exception)


def rules_of(l):
    return sorted(f.rule for f in check_lead(l, NOW))


def test_clean_lead_has_no_findings():
    assert rules_of(lead()) == []


def test_exactly_24h_is_allowed():
    assert check_r1_first_contact(lead(contact_after_h=24), NOW) is None


def test_one_second_over_24h_fails():
    l = lead()
    l = Lead(l.id, l.client_id, l.va_name, l.created_at, l.created_at + 24 * H + timedelta(seconds=1), l.note, l.status, None)
    assert check_r1_first_contact(l, NOW).rule == "R1"


def test_never_contacted_and_overdue_fails():
    assert rules_of(lead(contact_after_h=None, status="new", note=None)) == ["R1"]


def test_never_contacted_but_not_due_is_pending():
    assert rules_of(lead(created_h_ago=5, contact_after_h=None, status="new", note=None)) == []


def test_exception_skips_r1():
    assert rules_of(lead(contact_after_h=None, status="new", note=None, exception="Client asked to wait")) == []


def test_blank_exception_does_not_count():
    assert rules_of(lead(contact_after_h=None, status="new", note=None, exception="   ")) == ["R1"]


def test_exception_does_not_skip_other_rules():
    assert rules_of(lead(contact_after_h=2, note="", exception="approved")) == ["R2"]


@pytest.mark.parametrize("note", [None, "", "   ", "called", "x"])
def test_short_or_missing_note_fails_r2(note):
    assert check_r2_note(lead(note=note), NOW).rule == "R2"


def test_note_not_required_before_contact():
    assert check_r2_note(lead(contact_after_h=None, note=None, status="new", created_h_ago=5), NOW) is None


def test_status_new_after_contact_fails_r3():
    assert check_r3_status(lead(status="new"), NOW).rule == "R3"


def test_status_new_without_contact_is_fine_for_r3():
    assert check_r3_status(lead(contact_after_h=None, status="new", created_h_ago=5, note=None), NOW) is None


def test_multiple_violations_reported_together():
    assert rules_of(lead(contact_after_h=30, note="x")) == ["R1", "R2"]


def test_naive_datetime_is_rejected():
    l = lead()
    naive = Lead(l.id, l.client_id, l.va_name, l.created_at.replace(tzinfo=None), None, None, "new", None)
    with pytest.raises(ValueError):
        check_r1_first_contact(naive, NOW)


def test_same_input_same_output():
    l = lead(contact_after_h=30, note="x")
    assert check_lead(l, NOW) == check_lead(l, NOW)
