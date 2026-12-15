# VA QC Bot

A small, working version of an AI-assisted quality-control pipeline: it audits virtual-assistant (VA) work against an SOP every day, posts findings to Microsoft Teams, and handles client disputes with an agent whose answers are validated by code.

**Live demo:** https://va-qc-bot-atvxttq5rimfnbdammgkk7.streamlit.app (read-only dashboard, demo data)

**Demo SOP (invented):** contact every new lead within 24h, leave a note, update the status. **R4:** a VA with 3+ violations in the last 7 weekdays (weekends skipped, withdrawn findings excluded) is marked *needs review* and shown at the top of the dashboard.

```mermaid
flowchart LR
  SOP[SOP] --> RULES[Rules in Python<br/>R1 R2 R3 + R4 weekly escalation]
  DB[(Postgres / Supabase<br/>leads)] --> RUN[qc.run daily]
  RULES --> RUN
  RUN --> F[(qc_findings<br/>unique per lead+rule)]
  F --> TEAMS[qc.notify<br/>Teams Adaptive Card]
  TEAMS --> DISP[Client disputes]
  DISP --> AGENT[Claude Code subagent<br/>proposes verdict]
  AGENT --> CHECK{qc.dispute apply<br/>validates}
  CHECK --> F
  F --> DASH[Streamlit dashboard<br/>read-only]
  CRON[GitHub Actions cron] --> RUN
```

## Quickstart (Windows PowerShell)
```
python -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then put your DATABASE_URL in .env
python -m qc.migrate --seed   # tables + demo data (seed DELETES existing rows)
python -m qc.run              # audit: 8 findings, and Ravi is flagged by R4 (3 violations)
python -m qc.run              # run again: 0 new (idempotent)
python -m qc.notify --dry-run # print the Teams card JSON
streamlit run dashboard.py    # dashboard
python -m pytest -q           # tests
```

## Dispute demo
```
python -m qc.dispute add 1 "We called the lead at 9am, please withdraw"
claude        # then: Use the dispute-responder agent on dispute 1
python -m qc.dispute list
```
The agent proposes a verdict; `qc/dispute.py` accepts it only if the quotes exist verbatim in the data and WITHDRAWN is backed by a re-run of the rule. See `DECISIONS.md`.

## Layout
| Path | Purpose |
|---|---|
| `qc/rules.py` | pure rule functions (R1-R3 per lead, R4 per VA) |
| `qc/run.py` | daily job: per-client transaction, idempotent, exit codes |
| `qc/notify.py`, `qc/teams.py` | Teams card, posted once, retry with backoff |
| `qc/dispute.py` | dispute log, agent context, verdict validation |
| `.claude/` | subagent and permissions (deny reading `.env`) |
| `.github/workflows/daily-qc.yml` | weekday schedule 09:00 IST, tests first |
| `dashboard.py` | read-only Streamlit view |
| `DECISIONS.md` | every design decision with trade-offs |

Secrets: `DATABASE_URL` and `TEAMS_WEBHOOK_URL` come from environment variables, never from the repo.
