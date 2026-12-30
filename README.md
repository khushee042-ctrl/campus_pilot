# CampusPilot — 3D Academic Studio & Adaptive Replanning Agent

An academic task planner and adaptive study-replanning agent built in Python + Three.js (plus an optional Streamlit interface). CampusPilot prioritizes assignments, builds a 5-day time-blocked schedule around recurring classes, and dynamically replans via tool-calling when your day changes.

---

## Project Architecture

```mermaid
flowchart LR
    Web3D["3D Web Studio (web/ + Three.js)"] -->|REST JSON| Server["Zero-Dependency Server (server.py)"]
    StreamlitUI["Optional Streamlit UI (app.py, ui/)"] --> Agent
    Server --> Agent["CampusPilotAgent (core/agent.py)"]
    Server --> Storage["SQLite Persistence (core/storage.py)"]
    Agent -->|Tool calls| Storage
    Agent -->|Constraint solve| Scheduler["Priority & Time-Block Engine (core/scheduler.py)"]
    Agent -->|Gemini SDK or REST| Gemini["Google Gemini API"]
    Agent -->|Offline fallback| Heuristic["Deterministic Intent Router"]
    Storage --> ICS["iCalendar Export (core/exporter.py)"]
```

### 2-Person Team Split

- **Member 1 — AI & Backend (`core/`, `server.py`)**
  - `core/models.py` — Domain dataclasses (`Task`, `ScheduleBlock`, `StudentProfile`, `FixedCommitment`).
  - `core/storage.py` — SQLite schema, CRUD operations, and mid-semester demo seeding.
  - `core/scheduler.py` — Transparent urgency/priority scoring and constraint-aware slot allocation.
  - `core/agent.py` — Gemini tool-calling agent (works via official SDK or built-in stdlib REST) with a local heuristic fallback.
  - `core/exporter.py` — `.ics` calendar export for Google Calendar and Apple Calendar.
  - `server.py` — Zero-install Python `ThreadingHTTPServer` serving the 3D frontend and JSON API.

- **Member 2 — 3D Web Studio & Interface (`web/`, optional `app.py`)**
  - `web/scene3d.js` — Interactive Three.js 3D study desk diorama (walnut desk, 5-day tactile planner board, course-colored study blocks, articulated brass desk lamp, camera presets, raycast selection).
  - `web/app.js` & `web/styles.css` — Warm Editorial / Paper & Ink drawer synchronized bi-directionally with the 3D desk.

---

## Quickstart (Zero-Install 3D Web Studio)

```bash
cd campus-pilot

# Optional: add GEMINI_API_KEY in .env (or enter it in the Setup tab)
cp .env.example .env

python3 server.py --port 8080
```

Open `http://127.0.0.1:8080` on this device, or use the printed `http://<LAN-IP>:8080` URL on any other phone connected to the same Wi-Fi or hotspot. (Use `--host 127.0.0.1` to restrict to localhost only.)

### Optional Streamlit Version

```bash
pip install -r requirements.txt
streamlit run app.py
```

### Running Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Database: Supabase (optional) + per-user isolation

Two ways in, both with fully separate data:

- **Guest mode:** one tap, no account. The browser gets an anonymous UUID
  (stored in `localStorage`, sent as the `X-CampusPilot-User` header) and all
  tasks, schedule blocks, profile and agent logs are scoped to it.
- **Account:** email + password sign-up / log-in. Passwords are stored only
  as PBKDF2-HMAC-SHA256 hashes with per-user salts; the server issues an
  opaque session token (only its SHA-256 hash is stored, 30-day expiry,
  logout invalidates it). Data is scoped to the account id, so the same plan
  follows the student across devices. Signing up from guest mode moves the
  guest plan into the new account; logging out returns to the guest plan,
  which is kept untouched. No email verification wall — judges can use guest
  mode instantly or create an account in seconds.

One student's plan never shows up for another student, on either backend:

- **SQLite (default, zero setup):** local file, used automatically when no
  Supabase env vars are set. Fine for local runs and demos.
- **Supabase (Postgres):** persistent cloud database, recommended for the
  deployed site (Render's free disk resets on redeploy).

### Enable Supabase

1. Create a free project at [supabase.com](https://supabase.com).
2. In the Supabase dashboard open **SQL Editor**, paste the contents of
   `supabase/schema.sql`, and click **Run** (creates `cp_tasks`,
   `cp_schedule_blocks`, `cp_profiles`, `cp_agent_logs`, plus `cp_users` /
   `cp_sessions` for accounts, all with RLS enabled). Re-run the file after
   updating CampusPilot — it is safe to run again (`create table if not
   exists`). Until Supabase is connected, accounts live in the local SQLite
   file, which on Render resets on redeploy — connect Supabase before real
   students rely on their accounts.
3. In **Project Settings → API**, copy the **Project URL** and the
   **service_role** key.
4. Set them as environment variables — locally in `.env`, on Render in the
   service's **Environment** tab:
   - `SUPABASE_URL` = the Project URL
   - `SUPABASE_SERVICE_ROLE_KEY` = the service_role key (server-side only —
     never commit it or paste it in chat)
5. Redeploy / restart. `GET /api/state` reports `"database": "supabase"`.
   If Supabase is ever unreachable, the server falls back to SQLite so the
   demo keeps running.
