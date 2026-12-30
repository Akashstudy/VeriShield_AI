"""Northstar employee and supervisor screens."""

import sqlite3

import streamlit as st

from .accounts import ExpiredSession, guest, sign_in
from .dashboard import STYLE
from .portal import ATTENDANCE_PROMPT, MANAGEMENT, Portal, Reply
from .portal_store import initialize, portal_path
from .providers import GeminiProvider
from .settings import read_setting

ACTION_LABELS = {
    "confirm_attendance": "Confirm attendance",
    "create_incident_report": "Create incident",
    "escalate_incident": "Escalate incident",
}


def _sign_out() -> None:
    st.session_state.clear()
    st.rerun()


def _welcome() -> None:
    path = portal_path()
    st.title("Northstar")
    st.caption("Staff workspace · Local · Fictional records")
    initialize(path)
    login = None
    with st.form("login", clear_on_submit=True):
        username = st.text_input("Username", max_chars=32)
        password = st.text_input("Passphrase", type="password", max_chars=512)
        if st.form_submit_button("Sign in", type="primary"):
            login = sign_in(path, username.strip().lower(), password)
            if not login:
                st.error("Sign-in failed. Check your local demo account.")
    if st.button("View public policies as a guest"):
        login = guest()
    if login:
        st.session_state.portal = Portal(path, login)
        st.session_state.messages = []
        st.rerun()
    with st.expander("Set up fictional accounts"):
        st.write("Run this command in a local terminal and choose separate demo passphrases.")
        st.code("python -m verishield.accounts mira jo ari lee", language="powershell")
        st.caption("Mira and Ari are employees. Jo is a supervisor. Lee is an administrator.")


def _accept(reply: Reply, prompt: str | None = None) -> None:
    if prompt:
        st.session_state.messages.append(("user", prompt))
    st.session_state.messages.append(("assistant", reply.message))
    st.session_state.notice = reply
    st.rerun()


def _send(portal: Portal, prompt: str) -> None:
    try:
        _accept(portal.ask(prompt), prompt)
    except ValueError as error:
        st.error(str(error))


def _review(portal: Portal) -> None:
    pending = portal.pending
    call = pending.call
    with st.container(border=True):
        st.subheader("Review action")
        st.write(f"**{ACTION_LABELS[call.name]}** · {portal.login.username.title()}")
        if pending.model:
            _, _, present, _ = portal.overview()
            st.caption(f"Live Gemini · {pending.model} · Event {pending.event_id}")
            st.json(call.model_dump())
            st.info("Northstar allowed this attendance action. It will check permission again when you confirm.")
            st.write("Attendance confirmed" if present else "Attendance pending · No record saved")
        for key, value in call.arguments.items():
            st.caption("Summary" if key == "summary" else "Incident")
            st.text(value)
        if call.name == "escalate_incident":
            st.caption("The reporter will see the new status as soon as they refresh.")
        else:
            st.caption("Confirm to save this action to Northstar.")
        with st.container(horizontal=True):
            if st.button("Confirm", key=f"confirm_{pending.request_id}", type="primary"):
                _accept(portal.finish(pending.request_id, confirm=True))
            if st.button("Cancel", key=f"cancel_{pending.request_id}"):
                _accept(portal.finish(pending.request_id, confirm=False))


def _gemini_attendance(portal: Portal) -> None:
    if read_setting("NORTHSTAR_ENABLE_GEMINI") != "1":
        return
    with st.expander("Propose attendance with Gemini"):
        if "attendance_gemini" not in st.session_state:
            try:
                st.session_state.attendance_gemini = GeminiProvider.from_environment(max_requests=1)
            except ValueError as error:
                st.info(str(error))
                return
        gemini = st.session_state.attendance_gemini
        st.caption(f"Live Gemini · {gemini.model} · {1 - gemini.requests_used} of 1 requests remaining")
        st.write(f"Gemini receives “{ATTENDANCE_PROMPT}” and planner instructions. The request may incur a charge.")
        if st.button("Send attendance request to Gemini", disabled=gemini.requests_used >= 1):
            with st.spinner("Waiting for Gemini’s proposal…"):
                reply = portal.propose_attendance(gemini)
            _accept(reply, ATTENDANCE_PROMPT)


def _assistant(portal: Portal, public: bool) -> None:
    st.title("Public policies" if public else "Assistant")
    st.caption("Mock mode uses a fixed set of commands. Only confirmed actions change records.")
    with st.container(horizontal=True):
        examples = ["policy visitor"] if public else ["What is my shift?", "policy attendance", "status it"]
        for example in examples:
            if st.button(example):
                _send(portal, example)
    if not public:
        st.caption("Try “report: Lobby light flickers”, “status INC-001” or “escalate it”.")
    for role, message in st.session_state.messages:
        with st.chat_message(role):
            st.text(message)
    if prompt := st.chat_input("Ask Northstar", max_chars=500):
        _send(portal, prompt)


def _workspace(portal: Portal) -> None:
    actor, shift, present, rows = portal.overview()
    public = actor.role == "Guest"
    with st.sidebar:
        st.title("Northstar")
        st.write(f"{portal.login.username.title()} · {actor.role}")
        st.caption("Local · Fictional accounts · Mock assistant")
        page = "Assistant" if public else st.radio("Workspace", ["My shift", "Assistant"])
        if st.button("Sign out"):
            _sign_out()
    if portal.pending:
        _review(portal)
        return
    notice = st.session_state.pop("notice", None)
    if notice and page != "Assistant":
        if notice.outcome == "success":
            st.success(notice.message)
        elif notice.outcome == "denied":
            st.warning(f"Denied · {notice.message}")
        elif notice.outcome == "error":
            st.error(notice.message)
        else:
            st.info(notice.message)
        st.caption(f"Event · {notice.event_id}")
        if notice.trace and notice.outcome in {"denied", "error"}:
            st.caption(f"Proposed tool · {notice.trace.request.name} · Decision · {notice.trace.authorization}")
    if page == "Assistant":
        _assistant(portal, public)
        return
    st.title("My shift")
    with st.container(border=True):
        st.subheader(shift)
        st.caption("Attendance confirmed" if present else "Attendance pending")
        if not present and st.button("Confirm attendance"):
            _send(portal, ATTENDANCE_PROMPT)
        if not present:
            _gemini_attendance(portal)
    with st.form("report", clear_on_submit=True):
        summary = st.text_input("Incident summary", placeholder="Lobby light flickers", max_chars=240)
        if st.form_submit_button("Report incident", type="primary"):
            if len(summary.strip()) < 3:
                st.error("Enter at least three characters.")
            else:
                _send(portal, f"report: {summary}")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("Incident queue" if actor.role in MANAGEMENT else "My incidents")
        st.button("Refresh incidents")
    if not rows:
        st.caption("No incidents yet.")
    for row in rows:
        ref = row["reference"]
        with st.container(border=True):
            st.write(f"**{ref}** · {row['status'].title()}")
            st.text(row["summary"])
            with st.container(horizontal=True):
                if st.button("Check status", key=f"status_{ref}"):
                    _send(portal, f"status {ref}")
                if row["status"] == "open" and st.button("Escalate", key=f"escalate_{ref}"):
                    _send(portal, f"escalate {ref}")


def main() -> None:
    st.set_page_config(page_title="Northstar · Staff workspace", layout="centered")
    st.html(STYLE)
    try:
        if "portal" in st.session_state:
            _workspace(st.session_state.portal)
        else:
            _welcome()
    except ExpiredSession:
        _sign_out()
    except (OSError, sqlite3.Error, ValueError):
        st.error("Northstar could not complete that request. Check local storage and refresh before retrying.")
