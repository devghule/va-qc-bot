"""Post new OPEN findings to each client's Teams channel.

    python -m qc.notify             # post if TEAMS_WEBHOOK_URL is set, else print a preview
    python -m qc.notify --dry-run   # always print the card JSON, never post

A finding is posted once (notified_at). Delivery is at-least-once: if the post
succeeds but the database update fails, the next run posts it again.
"""
import json
import logging
import os
import sys

from dotenv import load_dotenv

from qc.db import connect
from qc.teams import build_card, post_card

log = logging.getLogger("qc")

QUERY = """
select f.id, f.rule, f.lead_id, l.va_name, f.evidence
from qc_findings f join leads l on l.id = f.lead_id
where l.client_id = %s and f.state = 'OPEN' and f.notified_at is null
order by f.id
"""


def main(argv: list[str]) -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ.get("TEAMS_WEBHOOK_URL")
    live = bool(url) and "--dry-run" not in argv
    failed = 0
    with connect() as conn:
        clients = conn.execute("select id, name from clients order by id").fetchall()
        for c in clients:
            try:
                findings = conn.execute(QUERY, (c["id"],)).fetchall()
                if not findings:
                    log.info("client=%s nothing new", c["name"])
                    continue
                card = build_card(c["name"], findings)
                if live:
                    post_card(url, card)
                    conn.execute("update qc_findings set notified_at = now() where id = any(%s)",
                                 ([f["id"] for f in findings],))
                    conn.commit()
                    log.info("client=%s posted %d finding(s)", c["name"], len(findings))
                else:
                    print(json.dumps(card, indent=2))
                    log.info("client=%s PREVIEW only (%d finding(s), not marked as sent)", c["name"], len(findings))
            except Exception:
                conn.rollback()
                log.exception("client=%s FAILED", c["name"])
                failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
