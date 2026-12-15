"""R4 weekly escalation: 3+ counted violations in the last 7 weekdays => needs review.

Calendar used below (2026): Mon Nov 30 | Tue Dec 1 .. Fri Dec 4 | Sat Dec 5, Sun Dec 6 |
Mon Dec 7 .. Fri Dec 11 | Sat Dec 12, Sun Dec 13 | Mon Dec 14, Tue Dec 15
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from qc import run
from qc.rules import ESCALATION_THRESHOLD, RULE_TEXT, check_r4_escalation, weekday_index

UTC = timezone.utc
WED_DEC_9 = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
MON_DEC_14 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
TUE_DEC_15 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def at(day: int, hour: int = 10, month: int = 12) -> datetime:
    return datetime(2026, month, day, hour, 0, tzinfo=UTC)


def check(times, now=WED_DEC_9):
    return check_r4_escalation("Ravi", times, now)


# ---- threshold ----------------------------------------------------------------

def test_threshold_is_three():
    assert ESCALATION_THRESHOLD == 3


@pytest.mark.parametrize("n", [0, 1, 2])
def test_below_threshold_is_not_escalated(n):
    assert check([at(9)] * n) is None


def test_exactly_three_is_escalated():
    e = check([at(9), at(8), at(7)])
    assert e is not None and e.violation_count == 3


def test_more_than_three_reports_the_full_count():
    assert check([at(9)] * 5).violation_count == 5


def test_several_violations_on_the_same_day_all_count():
    assert check([at(9, 9), at(9, 10), at(9, 11)]) is not None


# ---- weekday window -------------------------------------------------------------

def test_weekday_index_weekend_adds_nothing():
    fri, sat, sun, mon = (weekday_index(date(2026, 12, d)) for d in (11, 12, 13, 14))
    assert fri == sat == sun
    assert mon == fri + 1


def test_wednesday_to_next_wednesday_is_inside_the_window():
    # The agreed edge case: two violations Wed..Tue, the third on the next Wednesday.
    first = at(2)                              # Wed Dec 2
    assert WED_DEC_9 - first > timedelta(days=7)     # a calendar 7-day window would drop it
    assert check([first, at(8), at(9)]) is not None  # weekday window keeps it


def test_window_start_is_inclusive_and_one_weekday_earlier_is_out():
    # now = Wed Dec 9 -> window Tue Dec 1 .. Wed Dec 9 (7 weekdays)
    assert check([at(1), at(8), at(9)]) is not None
    assert check([at(30, month=11), at(8), at(9)]) is None      # Mon Nov 30 is the 8th weekday back


def test_weekends_are_skipped_when_counting_back():
    # now = Mon Dec 14 -> window Fri Dec 4 .. Mon Dec 14 (skips Dec 5-6 and 12-13)
    assert MON_DEC_14 - at(4) > timedelta(days=7)               # calendar would drop Fri Dec 4
    assert check([at(4), at(10), at(14)], MON_DEC_14) is not None
    assert check([at(3), at(10), at(14)], MON_DEC_14) is None   # Thu Dec 3 is one weekday too old


def test_weekend_violation_counts_as_the_friday_before():
    assert check([at(5), at(8), at(9)]) is not None             # Sat Dec 5 -> Fri Dec 4, inside Dec 1..9
    assert check([at(5), at(10), at(14)], MON_DEC_14) is not None   # Fri Dec 4 still inside Dec 4..14
    assert check([at(5), at(10), at(15)], TUE_DEC_15) is None       # window now starts Mon Dec 7


def test_run_on_a_weekend_uses_the_fridays_window():
    sat = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)             # window Thu Dec 3 .. Fri Dec 11
    assert check([at(3), at(10), at(11)], sat) is not None
    assert check([at(2), at(10), at(11)], sat) is None


def test_future_violations_are_ignored():
    assert check([at(9), at(8), at(10)]) is None                # Thu Dec 10 is after now


def test_timestamps_are_compared_in_utc():
    # Mon Dec 7 02:00 IST is Sun Dec 6 20:30 UTC -> counted as Friday Dec 4, which is outside
    # Tue Dec 15's window (starts Mon Dec 7). Reading it in local time would wrongly keep it.
    ist = timezone(timedelta(hours=5, minutes=30))
    early = datetime(2026, 12, 7, 2, 0, tzinfo=ist)
    assert check([early, at(14), at(15)], TUE_DEC_15) is None


def test_naive_datetime_is_rejected():
    with pytest.raises(ValueError):
        check([datetime(2026, 12, 9, 10, 0)] * 3)
    with pytest.raises(ValueError):
        check([at(9)] * 3, now=datetime(2026, 12, 9, 12, 0))


# ---- result ------------------------------------------------------------------

def test_result_describes_va_count_and_window():
    e = check([at(9), at(8), at(7)])
    assert (e.va_name, e.violation_count) == ("Ravi", 3)
    assert (e.window_start, e.window_end) == (date(2026, 12, 1), date(2026, 12, 9))
    assert "3 violations" in e.evidence and "2026-12-01" in e.evidence


def test_same_input_same_output():
    times = [at(9), at(8), at(7)]
    assert check(times) == check(times)


def test_rule_is_documented():
    assert "R4" in RULE_TEXT


# ---- run.process_escalations (SQL is faked: checks filtering and what gets saved) ----------

class FakeCursor:
    def __init__(self, rows):
        self.rows, self.executed, self.rowcount = rows, [], 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        self.executed.append((" ".join(sql.split()), params))

    def fetchall(self):
        return self.rows


class FakeConn:
    def __init__(self, rows):
        self.cur = FakeCursor(rows)

    def cursor(self):
        return self.cur


def test_process_escalations_saves_only_vas_over_the_threshold():
    rows = [{"va_name": "Ravi", "created_at": at(d)} for d in (7, 8, 9)]
    rows += [{"va_name": "Asha", "created_at": at(9)}, {"va_name": "Asha", "created_at": at(8)}]
    conn = FakeConn(rows)
    assert run.process_escalations(conn, 42, WED_DEC_9) == 1
    inserts = [p for sql, p in conn.cur.executed if sql.startswith("insert into va_escalations")]
    assert len(inserts) == 1
    assert inserts[0][:3] == (42, "Ravi", 3)


def test_process_escalations_query_skips_withdrawn_findings():
    conn = FakeConn([])
    assert run.process_escalations(conn, 1, WED_DEC_9) == 0
    select_sql = conn.cur.executed[0][0]
    assert "f.state <> 'WITHDRAWN'" in select_sql
    assert not any(sql.startswith("insert") for sql, _ in conn.cur.executed)


def test_schema_declares_the_escalation_table_idempotently():
    from pathlib import Path
    schema = (Path(__file__).resolve().parent.parent / "schema.sql").read_text()
    assert "create table if not exists va_escalations" in schema
    assert "unique (run_id, va_name)" in schema
