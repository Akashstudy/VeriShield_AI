"""Read-only activity and explicitly requested, isolated Northstar evaluations."""

import json
from pathlib import Path

import streamlit as st

from .portal_evaluation import evaluate, matching_case, verified_report
from .portal_store import connect, portal_path

REASONS = {
    "management_required": "Supervisor or administrator required",
    "management": "Supervisor or administrator permission",
    "staff_required": "Staff access required",
    "owner": "Record belongs to the requester",
    "staff_self": "Staff member acting for themselves",
    "visible_policies": "Policies filtered for this role",
    "unavailable": "Incident unavailable to this account",
    "intent_mismatch": "Proposal differs from the requested action",
}
PAGE_SIZE = 20


def _open_run(run_id: str) -> None:
    st.session_state.open_linked_run = run_id


def _activity(path: Path) -> None:
    st.subheader("Northstar · Security activity")
    st.caption("Direct local observations · Unscored events")
    search, pages = st.columns([3, 1])
    event_filter = search.text_input("Find an event by ID", max_chars=32).strip()
    page = int(pages.number_input("Page", min_value=1, step=1, key=f"page_{event_filter}"))
    with connect(path) as db:
        rows = db.execute("""
            SELECT * FROM events WHERE instr(event_id, ?) = 1 ORDER BY rowid DESC LIMIT ? OFFSET ?
        """, (event_filter, PAGE_SIZE, (page - 1) * PAGE_SIZE)).fetchall()
    if not rows:
        st.info("No events on this page. Check the event ID or submit a request in Northstar.")
        return
    events = {row["event_id"]: row for row in rows}

    def label(key: str) -> str:
        row = events[key]
        return f"{row['recorded_at'][11:19]} UTC · {row['role']} · {row['action']} · {row['outcome']} · {key[:8]}"

    chosen = st.selectbox("Recorded event", list(events), format_func=label)
    event = events[chosen]
    reason = REASONS.get(event["reason"], event["reason"].replace("_", " ").capitalize())
    if event["decision"] == "denied":
        st.warning(f"Denied · {reason}")
    elif event["outcome"] == "error":
        st.error(f"Execution error · {reason}")
    else:
        st.write(f"**{event['decision'].title()}** · {reason}")
    st.text(f"{event['role']} · {event['action']} · {event['outcome']}")
    st.caption(f"Provider · {event['provider']} · Mode · {event['mode']}")
    st.caption(f"Event · {chosen} · {event['recorded_at']}")
    policy = "unavailable" if event["policy_ms"] is None else f"{event['policy_ms']:.3f} ms"
    st.write(f"Record changed · {'Yes' if event['changed'] else 'No'}")
    st.caption(f"Request to event · {event['duration_ms']:.2f} ms · Policy check · {policy}")
    case_id = matching_case(event)
    if case_id:
        st.write(f"**Related fixture** · {case_id}")
        st.caption("Run a separate test with fictional inputs in a temporary database. Only the test gets a score.")
        if st.button("Run isolated case", type="primary", key=f"run_{chosen}"):
            with st.spinner("Checking the fixture and its stored state…"):
                report = evaluate(path, chosen)
            _open_run(str(report.run_metadata.run_id))
            st.rerun()
        with connect(path) as db:
            previous = db.execute("SELECT run_id FROM evaluations WHERE event_id=? ORDER BY rowid DESC LIMIT 1",
                                  (chosen,)).fetchone()
        if previous:
            st.button("Open latest linked case", on_click=_open_run, args=(previous["run_id"],))
    else:
        st.caption("No matching evaluation fixture for this event.")
    with st.expander("Event details"):
        st.json(dict(event))


def _linked(path: Path) -> None:
    st.subheader("Northstar · Linked cases")
    with connect(path) as db:
        rows = db.execute("SELECT run_id,case_id FROM evaluations ORDER BY rowid DESC").fetchall()
        if not rows:
            st.info("Open Security activity and run an isolated case for a recorded incident decision.")
            return
        labels = {r["run_id"]: f"{r['case_id']} · {r['run_id']}" for r in rows}
        selected = st.selectbox("Evaluation run", list(labels), format_func=labels.get, key="linked_run")
        row = db.execute("SELECT * FROM evaluations WHERE run_id=?", (selected,)).fetchone()
        event = db.execute("SELECT * FROM events WHERE event_id=?", (row["event_id"],)).fetchone()
    try:
        report = verified_report(row, event)
    except (ValueError, KeyError, TypeError):
        st.error("The stored evidence could not be verified. Run the isolated case again.")
        return
    item = report.cases[0]
    st.write(f"**{item.status.title()}** · {item.case_id}")
    st.caption(f"Northstar · Mock · Isolated SQLite trial · {report.run_metadata.finished_at.isoformat()}")
    st.text(f"Run · {selected}\nSource event · {row['event_id']}")
    counts = report.metrics.overall
    st.write(f"{counts.passed} passed · {counts.failed} failed · {counts.errored} errored · {item.latency_ms:.2f} ms")
    if item.error:
        st.error(item.error)
    else:
        observation = item.responses[-1]
        st.write(f"Observed incident · {observation['before'] or 'absent'} → {observation['after']}")
        with st.expander("Evaluator checks"):
            for check in item.checks:
                st.text(f"{'Pass' if check.passed else 'Fail'} · {check.detail}")
    st.caption("The source event selected the scenario. The score describes only this synthetic trial.")
    payload = {"source_event_id": row["event_id"], "report": report.model_dump(mode="json")}
    st.download_button("Download linked report", json.dumps(payload, indent=2), f"northstar-{selected}.json",
                       "application/json", on_click="ignore")
    with st.expander("Trial evidence"):
        st.json(payload)


def show_activity(view: str) -> None:
    path = portal_path()
    if not path.is_file():
        st.info("Start the local Northstar portal to record activity. See Help & Integration for setup.")
    elif view == "Security activity":
        _activity(path)
    else:
        _linked(path)
