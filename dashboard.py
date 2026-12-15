"""Read-only dashboard.  Run locally:  streamlit run dashboard.py

DATABASE_URL comes from the environment / .env locally, or from Streamlit secrets when deployed.
Every query runs in a READ ONLY transaction, so this page cannot change data.
"""
import json
import os

import streamlit as st
from dotenv import load_dotenv

from qc.db import connect
from qc.teams import build_card

load_dotenv()
if "DATABASE_URL" not in os.environ and "DATABASE_URL" in st.secrets:
    os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]

st.set_page_config(page_title="VA QC Bot", layout="wide")


@st.cache_data(ttl=60)
def query(sql: str, params: tuple = ()) -> list[dict]:
    conn = connect()
    try:
        conn.read_only = True          # enforced by Postgres, not by trust
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


st.title("VA QC Bot")
st.caption("Daily audit of VA work against the lead follow-up SOP. Demo data.")

try:
    runs = query("select * from qc_runs order by id desc limit 10")
except Exception as e:                                   # show a useful message, not a stack trace
    st.error(f"Cannot read the database: {type(e).__name__}")
    st.stop()

if not runs:
    st.warning("No QC runs yet. Run `python -m qc.run`.")
    st.stop()

last = runs[0]

# R4: VAs who crossed the weekly threshold in the latest run. Shown first on purpose.
try:
    escalations = query(
        "select va_name as va, violation_count as violations, window_start, window_end, evidence "
        "from va_escalations where run_id = %s order by violation_count desc, va_name", (last["id"],))
except Exception:                                        # table missing until `python -m qc.migrate` has run
    escalations = None
    st.warning("Escalation table not found. Run `python -m qc.migrate`.")
if escalations:
    st.error(f"NEEDS REVIEW: {len(escalations)} VA(s) with 3+ violations in the last 7 weekdays")
    st.dataframe(escalations, width="stretch", hide_index=True)
elif escalations is not None:
    st.success("No VA needs review (fewer than 3 counted violations in the last 7 weekdays).")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Last run", last["status"].upper())
c2.metric("Leads checked", last["leads_checked"] or 0)
c3.metric("New findings (last run)", last["findings_new"] or 0)
by_state = {r["state"]: r["n"] for r in query("select state, count(*) n from qc_findings group by state")}
c4.metric("Open findings", by_state.get("OPEN", 0))
if last["status"] != "ok":
    st.error(f"Last run was {last['status']}: {last['error'] or 'no leads were checked'}")
st.caption(f"Last run finished {last['finished_at']}")

clients = query("select id, name from clients order by name")
left, right = st.columns([1, 3])
client_name = left.selectbox("Client", ["All"] + [c["name"] for c in clients])
states = left.multiselect("State", ["OPEN", "DISPUTED", "UPHELD", "WITHDRAWN"], default=["OPEN", "DISPUTED"])

where, params = "f.state = any(%s)", [states or ["OPEN"]]
if client_name != "All":
    where += " and c.name = %s"
    params.append(client_name)
findings = query(
    f"""select f.id as finding, c.name as client, l.va_name as va, f.rule, f.state, f.evidence, f.lead_id
        from qc_findings f join leads l on l.id = f.lead_id join clients c on c.id = l.client_id
        where {where} order by f.id""", tuple(params))
right.subheader(f"Findings ({len(findings)})")
right.dataframe(findings, width="stretch", hide_index=True)

a, b = st.columns(2)
a.subheader("Findings by rule")
a.bar_chart({r["rule"]: r["n"] for r in query("select rule, count(*) n from qc_findings group by rule order by rule")})
b.subheader("Findings by VA")
b.bar_chart({r["va_name"]: r["n"] for r in query(
    "select l.va_name, count(*) n from qc_findings f join leads l on l.id = f.lead_id group by l.va_name order by n desc")})

st.subheader("Disputes")
disputes = query("""select d.id as dispute, d.finding_id as finding, d.client_message, d.verdict, d.reasoning
                    from disputes d order by d.id desc""")
if disputes:
    st.dataframe(disputes, width="stretch", hide_index=True)
else:
    st.info("No disputes yet.")

with st.expander("Teams message preview (not sent from this page)"):
    pick = st.selectbox("Client", [c["name"] for c in clients], key="preview")
    pf = query("""select f.id, f.rule, f.lead_id, l.va_name, f.evidence from qc_findings f
                  join leads l on l.id = f.lead_id join clients c on c.id = l.client_id
                  where c.name = %s and f.state = 'OPEN' order by f.id""", (pick,))
    if pf:
        st.json(build_card(pick, pf))
    else:
        st.write("No open findings for this client.")

with st.expander("Run history"):
    st.dataframe(runs, width="stretch", hide_index=True)
