<div align="center">

# CampusPilot

### Your deadlines, planned. Then replanned when life happens.

An AI study agent that turns assignments, tests and project deadlines into a
realistic schedule — then monitors your progress and replans the work you miss.

**[Live Demo](https://campus-pilot-on0u.onrender.com/)** ·
**[Log in / Sign up](https://campus-pilot-on0u.onrender.com/login)** ·
**[3D Studio](https://campus-pilot-on0u.onrender.com/studio)**

![Python](https://img.shields.io/badge/Python-3.x-3776AB?style=flat-square&logo=python&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-3D%20Studio-000000?style=flat-square&logo=threedotjs&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-Postgres-3FCF8E?style=flat-square&logo=supabase&logoColor=white)
![Render](https://img.shields.io/badge/Render-Live-46E3B7?style=flat-square&logo=render&logoColor=white)

</div>

---

## The problem

College students juggle assignments, exams, project deadlines and attendance
at the same time. A normal to-do list only stores tasks — it does not decide
what to study today, how long it will take, or what changes when a day goes
wrong.

CampusPilot is an **agent, not a chatbot**. It plans, saves the plan with
tools, checks progress, and replans unfinished work.

## How the agent works

```text
Input  →  Understand  →  Prioritize  →  Plan  →  Execute  →  Monitor  →  Replan
```

| Step | What happens |
| --- | --- |
| **Input** | Student adds tasks with course, due date and estimated time. |
| **Understand** | The agent reads deadlines, energy level and daily study limit. |
| **Prioritize** | Every task gets a transparent urgency / priority score. |
| **Plan** | Focus blocks are scheduled around classes and fixed commitments. |
| **Execute** | Tasks and schedule blocks are saved through tool calls. |
| **Monitor** | Student marks sessions done, partly done, missed or stuck. |
| **Replan** | Unfinished work is moved and the remaining days are rebalanced. |

> Example: *"Physics assignment due Wednesday, math test on Friday and a
> Python project due Sunday."* CampusPilot builds the week around all three —
> and if Wednesday's session is missed, it replans instead of just showing
> an overdue task.

## Features

- **Login card on open** — sign up, log in, or continue as guest in one tap.
- **Guest mode** — no account needed; each browser gets its own workspace.
- **Per-user isolation** — one student's plan never shows up for another.
- **Supabase database** — accounts, tasks and schedules persist in Postgres.
- **3D study studio** — an interactive Three.js desk and planner board.
- **Adaptive replanning** — missed work is rescheduled with a plain-language
  explanation of the trade-off.
- **Calendar export** — download your schedule as an `.ics` file for Google
  Calendar or Apple Calendar.
- **Works without an API key** — a deterministic local engine runs the agent
  loop; an optional Gemini key can improve the language layer.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML, CSS, JavaScript, Three.js |
| Backend | Python `ThreadingHTTPServer` (zero-dependency `server.py`) |
| Agent | Tool-calling planner with deterministic fallback, optional Gemini |
| Database | Supabase (Postgres) with SQLite fallback for local runs |
| Auth | Email + password, PBKDF2 hashes, server-side sessions |
| Hosting | Render (live app), GitHub (code) |

## Run locally

```bash
git clone https://github.com/khushee042-ctrl/campus_pilot.git
cd campus_pilot

# Optional: add GEMINI_API_KEY in .env
cp .env.example .env

python3 server.py --port 8080
```

Open `http://127.0.0.1:8080`. No installs are needed for the web studio.

Run the tests:

```bash
python3 -m unittest discover -s tests -v
```

### Enable Supabase (for deployment)

1. Create a free project at [supabase.com](https://supabase.com).
2. In **SQL Editor**, paste and run [`supabase/schema.sql`](supabase/schema.sql).
3. Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` as environment
   variables on your host (server-side only — never commit the key).
4. Redeploy. `GET /api/state` reports `"database": "supabase"`.

Without Supabase, CampusPilot automatically uses a local SQLite file.

## Project structure

```text
campus_pilot/
├── core/          Agent, scheduler, storage, auth, .ics exporter
├── web/           Landing page, login page, 3D studio (Three.js)
├── supabase/      Database schema (tasks, users, sessions)
├── tests/         Unit tests — agent, isolation, auth, login card
├── server.py      Zero-dependency Python web server + JSON API
└── render.yaml    Render deployment config
```

## Makers

Made by two makers, equally:

**[@khushee042-ctrl](https://github.com/khushee042-ctrl) & [@nishikasingh158-cell](https://github.com/nishikasingh158-cell)**

Both are main makers of CampusPilot — equal credit, equal ownership of the work.

---

<div align="center">

**CampusPilot** — plan the week, survive the week.

[Try the live demo](https://campus-pilot-on0u.onrender.com/)

</div>
