"""QC rules for the lead follow-up SOP.

Every rule is a PURE function: same input -> same output, no database,
no network, no reading the clock. `now` is passed in. That is what makes
them easy to test, and it is why a daily job can be re-run safely.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

RULE_VERSION = 1                 # bump when rule logic changes; stored on each finding
FIRST_CONTACT_SLA = timedelta(hours=24)
MIN_NOTE_CHARS = 10
ESCALATION_THRESHOLD = 3         # R4: this many counted violations => "needs review"
ESCALATION_WINDOW_WEEKDAYS = 7   # R4: window length in weekdays; weekends are not counted


@dataclass(frozen=True)
class Lead:
    id: int
    client_id: int
    va_name: str
    created_at: datetime
    first_contact_at: datetime | None
    note: str | None
    status: str
    exception_reason: str | None


@dataclass(frozen=True)
class Finding:
    lead_id: int
    rule: str
    evidence: str


def _require_aware(*values: datetime | None) -> None:
    # Comparing naive and aware datetimes raises; silently assuming a zone is worse.
    for v in values:
        if v is not None and v.tzinfo is None:
            raise ValueError("timezone-aware datetimes required")


def check_r1_first_contact(lead: Lead, now: datetime) -> Finding | None:
    """R1: first contact within 24h of lead creation (unless an approved exception exists)."""
    _require_aware(lead.created_at, lead.first_contact_at, now)
    if (lead.exception_reason or "").strip():
        return None
    due = lead.created_at + FIRST_CONTACT_SLA
    if lead.first_contact_at is None:
        if now > due:
            return Finding(lead.id, "R1", f"No contact yet. Created {lead.created_at:%Y-%m-%d %H:%M} UTC, due {due:%Y-%m-%d %H:%M} UTC.")
        return None                      # still inside the window: pending, not a failure
    if lead.first_contact_at > due:      # exactly 24h is allowed
        hours = (lead.first_contact_at - lead.created_at).total_seconds() / 3600
        return Finding(lead.id, "R1", f"First contact after {hours:.1f}h (limit 24h). Created {lead.created_at:%Y-%m-%d %H:%M} UTC, contacted {lead.first_contact_at:%Y-%m-%d %H:%M} UTC.")
    return None


def check_r2_note(lead: Lead, now: datetime) -> Finding | None:
    """R2: once a lead is contacted, the VA must leave a meaningful note."""
    if lead.first_contact_at is None:
        return None
    text = (lead.note or "").strip()
    if len(text) < MIN_NOTE_CHARS:
        return Finding(lead.id, "R2", f"Note has {len(text)} characters (minimum {MIN_NOTE_CHARS}): {text!r}")
    return None


def check_r3_status(lead: Lead, now: datetime) -> Finding | None:
    """R3: once a lead is contacted, status must no longer be 'new'."""
    if lead.first_contact_at is not None and lead.status == "new":
        return Finding(lead.id, "R3", "Contact recorded but status is still 'new'.")
    return None


@dataclass(frozen=True)
class Escalation:
    """R4 result: a VA who crossed the weekly violation threshold."""
    va_name: str
    violation_count: int
    window_start: date               # first weekday of the window (inclusive)
    window_end: date                 # last weekday of the window (inclusive)
    evidence: str


def weekday_index(d: date) -> int:
    """Running count of weekdays (Mon-Fri) up to and including `d`.

    Saturday and Sunday share the index of the Friday before them, so a weekend
    adds nothing to any distance measured in weekdays. Monday 0001-01-01 is day 0.
    """
    n = d.toordinal() - 1
    return (n // 7) * 5 + min(n % 7, 4)


def _date_of_weekday_index(idx: int) -> date:
    weeks, dow = divmod(idx, 5)
    return date.fromordinal(weeks * 7 + dow + 1)


def check_r4_escalation(va_name: str, violation_times: Iterable[datetime], now: datetime) -> Escalation | None:
    """R4: a VA with 3+ violations in the last 7 weekdays needs review.

    `violation_times` are the timestamps of this VA's violations that still count;
    the caller must already have dropped WITHDRAWN findings. The window is the 7
    weekdays ending on `now`'s UTC date, weekends skipped. So a violation on
    Wednesday and one on the Wednesday after are both inside one window
    (Wed Thu Fri Mon Tue Wed = 6 weekdays), even though they are 7 calendar days apart.
    A weekend violation is counted on the Friday before it. Future-dated ones are ignored.
    """
    _require_aware(now, *violation_times)
    today = weekday_index(now.astimezone(timezone.utc).date())
    first = today - (ESCALATION_WINDOW_WEEKDAYS - 1)
    count = sum(
        1 for t in violation_times
        if first <= weekday_index(t.astimezone(timezone.utc).date()) <= today
    )
    if count < ESCALATION_THRESHOLD:
        return None
    start, end = _date_of_weekday_index(first), _date_of_weekday_index(today)
    return Escalation(
        va_name, count, start, end,
        f"{count} violations in the last {ESCALATION_WINDOW_WEEKDAYS} weekdays "
        f"({start:%Y-%m-%d} to {end:%Y-%m-%d}, weekends skipped, withdrawn findings excluded).",
    )


RULE_TEXT = {
    "R1": "First contact with a new lead must happen within 24 hours of lead creation, unless an approved exception is recorded on the lead.",
    "R2": "After first contact the VA must leave a note of at least 10 characters.",
    "R3": "After first contact the lead status must no longer be 'new'.",
    "R4": "A VA with 3 or more violations in the last 7 weekdays (weekends not counted, withdrawn findings excluded) is marked 'needs review'.",
}

# R1-R3 are per-lead and produce findings. R4 is per-VA and is evaluated by qc.run after them.
RULES = (check_r1_first_contact, check_r2_note, check_r3_status)


def check_lead(lead: Lead, now: datetime) -> list[Finding]:
    return [f for rule in RULES if (f := rule(lead, now)) is not None]
