-- CampusPilot — Supabase schema
-- Run this once in your Supabase project: Dashboard -> SQL Editor -> New query -> paste -> Run.
--
-- Every row is scoped by user_id (an anonymous per-browser UUID), so one
-- student's plan never shows up for another student. Row Level Security is ON
-- with no public policies: only the server-side service-role key (set as a
-- Render env var, never in code or chat) can read/write these tables.

create table if not exists public.cp_tasks (
    id bigint generated always as identity primary key,
    user_id text not null,
    title text not null,
    course text not null,
    due_date date not null,
    estimated_minutes integer not null,
    remaining_minutes integer not null,
    energy text not null default 'Medium',
    priority text not null default 'Normal',
    status text not null default 'Todo',
    notes text not null default '',
    created_at text not null default '',
    completed_at text not null default ''
);

create table if not exists public.cp_schedule_blocks (
    id bigint generated always as identity primary key,
    user_id text not null,
    block_date date not null,
    start_time text not null,
    end_time text not null,
    title text not null,
    course text not null,
    block_type text not null,
    task_id bigint,
    energy text not null default 'Medium',
    status text not null default 'Planned',
    rationale text not null default ''
);

create table if not exists public.cp_profiles (
    user_id text primary key,
    student_name text not null,
    term_name text not null,
    daily_study_cap_minutes integer not null,
    session_length_minutes integer not null,
    break_minutes integer not null,
    preferred_window text not null,
    day_start text not null,
    day_end text not null,
    fixed_commitments jsonb not null default '[]'::jsonb
);

create table if not exists public.cp_agent_logs (
    id bigint generated always as identity primary key,
    user_id text not null,
    timestamp text not null,
    engine text not null,
    user_prompt text not null,
    summary text not null,
    tool_calls jsonb not null default '[]'::jsonb
);

create index if not exists cp_tasks_user_idx on public.cp_tasks (user_id);
create index if not exists cp_blocks_user_idx on public.cp_schedule_blocks (user_id);
create index if not exists cp_logs_user_idx on public.cp_agent_logs (user_id);

alter table public.cp_tasks enable row level security;
alter table public.cp_schedule_blocks enable row level security;
alter table public.cp_profiles enable row level security;
alter table public.cp_agent_logs enable row level security;
-- No policies on purpose: anon/authenticated keys get nothing.
-- The CampusPilot server uses the service-role key, which bypasses RLS.

-- Accounts + sessions (login feature). Passwords are PBKDF2 hashes, session
-- tokens are stored only as SHA-256 hashes. Guest mode needs no rows here:
-- guests keep using their anonymous per-browser UUID as user_id.
create table if not exists public.cp_users (
    user_id text primary key,
    email text not null unique,
    password_hash text not null,
    created_at text not null default ''
);

create table if not exists public.cp_sessions (
    token_hash text primary key,
    user_id text not null,
    expires_at text not null,
    created_at text not null default ''
);

create index if not exists cp_sessions_user_idx on public.cp_sessions (user_id);

alter table public.cp_users enable row level security;
alter table public.cp_sessions enable row level security;
-- No policies on purpose, same as above: service-role only.
