# Design decisions (be ready to defend each one)

| # | Decision | Why | Trade-off / what I'd change at scale |
|---|----------|-----|--------------------------------------|
| D1 | Rules are **pure Python functions**, not LLM calls | Deterministic, free, testable, same answer on re-run | Can't judge nuance (is a note *useful*?). That would need an LLM judge, with cost and variance |
| D2 | `now` is **passed in**, never read inside a rule | Lets tests pin time and check the exact 24h boundary | One extra argument |
| D3 | Timezone-aware datetimes only; naive ones raise | US client + IST team: silent zone guesses cause wrong findings | Stricter inputs |
| D4 | **One finding per (lead, rule)**, `UNIQUE` + `ON CONFLICT DO NOTHING` | Re-running the job is safe; it never duplicates or resets a DISPUTED finding | A finding does not auto-close when the VA later fixes the lead. Next step: re-evaluate OPEN findings each run and close them |
| D5 | **One transaction per client**; a failing client is logged, others continue | One bad client must not block everyone's report | Exit code 1 and run status `partial` so the failure stays visible |
| D6 | Zero leads checked exits with **code 2** | An empty run looks like success but usually means broken data access | Needs an alert channel wired to the exit code |
| D7 | Rule version stored on each finding | Explains why an old finding exists after a rule changes | Extra column |
| D8 | Postgres (Supabase) with the **session pooler** (port 5432) | JD names Postgres/Supabase; the direct connection is IPv6-only on the free plan, so GitHub Actions needs the pooler | Session pooler holds a connection per client; fine for a batch job |
| D9 | Approved `exception_reason` skips R1 only | An exception to the contact deadline shouldn't excuse a missing note | Free-text reason is not validated; a real system would use an approvals table |

| D10 | Agent **proposes**, code **decides** (`qc/dispute.py`) | A model can be wrong or tricked by text in a client message or VA note. Code checks the verdict is valid, quotes exist verbatim in the data, and WITHDRAWN only stands if the rule re-evaluated now passes | Some legitimate withdrawals become NEEDS_HUMAN. Safe default: a person decides |
| D11 | Rules in code, the agent only handles disputes | Cheap, repeatable daily checks; the agent is used where judgement and plain-language replies help | Agent runs via Claude Code locally, not in the deployed job |
| D12 | Teams via a Workflows **webhook** card, posted once (`notified_at`) | Simple, one-way, no app registration | At-least-once delivery: a crash between post and update can repeat a message. Replies are not read back; that needs Microsoft Graph or a bot |
| D13 | `python -m qc.migrate` applies `schema.sql` (idempotent) | Same tool locally, in CI and for a fresh database | No version history. A real project would use a migration tool (Alembic, Supabase migrations) |
| D14 | Claude Code permissions: allow only `qc.dispute` commands, deny reading `.env` | Least privilege for the agent; deny rules are enforced, instructions in prompts are not | Deny rules cover Claude's own tools, not every way a shell could read a file |
| D15 | **R4 weekly escalation** is per VA, not per lead: 3+ findings in the last 7 **weekdays** => "needs review" | A pattern across leads is a coaching signal that no single-lead rule can see. Weekends are skipped so a Friday-to-Tuesday stretch is not diluted by days nobody works | Date used is when the bot raised the finding (`created_at`, UTC), not the lead date. A weekend date counts as the Friday before it. No public-holiday calendar yet |
| D16 | R4 is a pure function; `qc.run` feeds it and saves a **snapshot per run** (`va_escalations`, unique per run + VA) | Same testability as R1-R3 (D1, D2). A VA drops off the list on its own when findings age out or are WITHDRAWN, with no stale state to clean up | History is one row per run. WITHDRAWN findings are filtered in SQL; DISPUTED ones still count until a verdict says otherwise |

## Known limitations (say these before they are asked)
- Sample SOP and data are invented. Real SOPs would be turned into rules by the decision-tree step.
- "Meaningful note" is only a length check (R2).
- Findings do not auto-close yet (D4).
- R4 does not post to Teams yet; it is shown at the top of the dashboard only.
- R4 treats public holidays as normal weekdays.
