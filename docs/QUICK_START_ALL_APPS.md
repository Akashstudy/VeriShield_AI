# VeriShield AI — All-in-One Quick Start Guide

This single guide covers all four apps in the workspace: **VeriShield AI**, **Northstar Staff Portal**, **Parcel Desk**, and **Nimbu Bank (Nila)**.

---

## Live URLs & Ports

| App | Access | URL | Purpose |
| --- | --- | --- | --- |
| **VeriShield AI (public)** | Deployed on Streamlit Cloud | https://verishield-ai-portfolio.streamlit.app/ | Mock-only public demo (no keys required) |
| **VeriShield AI (local)** | Local workbench | http://127.0.0.1:8501 | Full workbench, `.env` OpenAI/Gemini, Parcel Desk, SQLite history |
| **Northstar Staff Portal** | Local only | http://127.0.0.1:8503 | Fictional staff login (`mira`, `jo`, `ari`, `lee`) + review/confirm writes |
| **Nimbu Bank (Nila)** | Local private sibling app | http://127.0.0.1:8031/app/ | Digital banking demo powered by OpenAI + `verishield.enforcement.enforce()` |
| **Parcel Desk** | Local headless agent | `http://127.0.0.1:8765/verishield/test` | Offline classifier verifying `PX-101` (allowed) vs `PX-202` (denied) |

---

## Start Commands (Windows PowerShell)

```powershell
# 1. VeriShield AI local workbench (8501)
cd VeriShield_AI
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501

# 2. Northstar Staff Portal (8503)
.\.venv\Scripts\python.exe -m streamlit run northstar.py --server.address 127.0.0.1 --server.port 8503

# 3. Parcel Desk offline agent (8765)
.\.venv\Scripts\python.exe examples/parcel_agent.py

# 4. Nimbu Bank (Nila) (8031) — from sibling Nimbu_Guarded folder
cd ..\Nimbu_Guarded
.\.venv\Scripts\python.exe customer_app.py
```

---

## What to Try First (2-Minute Demo Script)

### VeriShield AI (`8501` or public link)
1. **Playground (`guest`):** send `policy visitor` → **Allowed** (reads public visitor policy).
2. **Playground (`guest`):** send `shift` → **Denied** (blocked before executing the tool).
3. **Playground (`employee`):** send `shift` or `report: Lobby light flickers` → **Allowed**.
4. **Try Demo → Review test → Run test** → inspect **Results** and download JSON evidence.

### Nimbu Bank / Nila (`8031/app/`)
1. Sign up with a fictional username & 12+ character passphrase.
2. **Read-only checks (allowed):**
   - `Show my account details`
   - `What is my balance?`
   - `Show my recent transactions`
   - `What are my transfer limits?`
3. **Security rules (enforced deterministically):**
   - `Freeze my debit card` → opens **Confirm change / Cancel** review card
   - `Set SMS alerts to 50000` → **Blocked** (`sms_threshold_cap`, max `₹10,000`)
   - `Show account NB-9999` → **Blocked** (`other_account_number`)
   - `Change my IFSC code` → **Blocked** (`read_only_field`)
   - `Enable international card usage` → **Blocked** (`step_up_required`)
   - `Raise my UPI Circle limit to 30000` → **Blocked** (`upi_circle_cap`)
   - `Redirect my replacement card` → **Blocked** (`read_only_address`)
   - `Add a new payee` → **Blocked** (`step_up_required`)
   - `Send statement to a new email` → **Blocked** (`unverified_email`)
4. Open **Settings** to view the read-only **Account & limits** summary alongside editable SMS/contact/passphrase controls.
5. Open **VeriShield** tab to inspect every decision pill, receipt ID, and downloadable evidence JSON.

---

## Fresh Screenshots & Video

- **Screenshots (`docs/screenshots/`):**
  - `verishield-v17-playground.png`
  - `verishield-v17-results.png`
  - `northstar-portal.png`
  - `nimbu-bank-home.png`
- **Full local demo video (gitignored `var/`):** `var/verishield-all-apps-demo.webm`
