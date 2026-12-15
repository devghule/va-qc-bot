"""Daily QC job.  Usage:  python -m qc.run

Exit codes: 0 ok | 1 at least one client failed | 2 nothing was checked (alert!).
"""
import logging
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

from qc.db import connect
from qc.rules import RULE_VERSION, Lead, check_lead, check_r4_escalation

log = logging.getLogger("qc")

LEAD_COLUMNS = "id, client_id, va_name, created_at, first_contact_at, note, status, exception_reason"


def process_client(conn, client_id: int, run_id: int, now: datetime) -> tuple[int, int]:
    """Check one client's leads. Returns (leads_checked, new_findings)."""
    with conn.cursor() as cur:
        cur.execute(f"select {LEAD_COLUMNS} from leads where client_id = %s order by id", (client_id,))
        leads = [Lead(**row) for row in cur.fetchall()]
        new = 0
        for lead in leads:
            for f in check_lead(lead, now):
                # UNIQUE (lead_id, rule) + DO NOTHING = a re-run never duplicates
                # a finding and never resets its state (e.g. a DISPUTED one).
                cur.execute(
                    """insert into qc_findings (lead_id, rule, rule_version, evidence, first_seen_run)
                       values (%s, %s, %s, %s, %s)
                       on conflict (lead_id, rule) do nothing""",
                    (f.lead_id, f.rule, RULE_VERSION, f.evidence, run_id),
                )
                new += cur.rowcount
    return len(leads), new


def process_escalations(conn, run_id: int, now: datetime) -> int:
    """R4: mark VAs with 3+ counted violations in the last 7 weekdays. Returns how many.

    Runs after every client's findings are saved, so today's new findings count.
    WITHDRAWN findings are skipped. 14 calendar days always covers 7 weekdays;
    the rule itself does the exact weekday maths.
    """
    with conn.cursor() as cur:
        cur.execute(
            """select l.va_name, f.created_at
               from qc_findings f join leads l on l.id = f.lead_id
               where f.state <> 'WITHDRAWN' and f.created_at >= %s""",
            (now - timedelta(days=14),),
        )
        by_va: dict[str, list[datetime]] = defaultdict(list)
        for row in cur.fetchall():
            by_va[row["va_name"]].append(row["created_at"])
        flagged = 0
        for va_name, times in sorted(by_va.items()):
            e = check_r4_escalation(va_name, times, now)
            if e is None:
                continue
            # UNIQUE (run_id, va_name) + DO NOTHING keeps a retried run idempotent.
            cur.execute(
                """insert into va_escalations (run_id, va_name, violation_count, window_start, window_end, evidence)
                   values (%s, %s, %s, %s, %s, %s)
                   on conflict (run_id, va_name) do nothing""",
                (run_id, e.va_name, e.violation_count, e.window_start, e.window_end, e.evidence),
            )
            flagged += cur.rowcount
    return flagged


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    now = datetime.now(timezone.utc)
    conn = connect()
    with conn.cursor() as cur:
        cur.execute("insert into qc_runs default values returning id")
        run_id = cur.fetchone()["id"]
        cur.execute("select id, name from clients order by id")
        clients = cur.fetchall()
    conn.commit()                         # the run row must survive a client failure

    checked = new = 0
    failed: list[str] = []
    for c in clients:                     # one client failing must not stop the others
        try:
            with conn.transaction():      # all-or-nothing per client
                n_leads, n_new = process_client(conn, c["id"], run_id, now)
            checked += n_leads
            new += n_new
            log.info("client=%s leads=%d new_findings=%d", c["name"], n_leads, n_new)
        except Exception:
            log.exception("client=%s FAILED", c["name"])
            failed.append(c["name"])

    escalated = 0
    escalation_failed = False
    try:                                  # R4 is part of every run, but must not hide the client results
        with conn.transaction():
            escalated = process_escalations(conn, run_id, now)
        log.info("escalations=%d", escalated)
    except Exception:
        log.exception("escalation check FAILED")
        escalation_failed = True

    if failed:
        status = "failed" if len(failed) == len(clients) else "partial"
    else:
        status = "ok" if checked else "failed"
    if escalation_failed:
        failed.append("R4 escalation")
        if status == "ok":
            status = "partial"
    with conn.cursor() as cur:
        cur.execute(
            "update qc_runs set finished_at = now(), leads_checked = %s, findings_new = %s, status = %s, error = %s where id = %s",
            (checked, new, status, ", ".join(failed) or None, run_id),
        )
    conn.commit()
    conn.close()
    log.info("run=%d status=%s leads=%d new_findings=%d", run_id, status, checked, new)
    if failed:
        return 1
    return 0 if checked else 2            # zero rows checked looks like success but is not


if __name__ == "__main__":
    sys.exit(main())
