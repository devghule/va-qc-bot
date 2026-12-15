-- VA QC Bot schema (Postgres / Supabase). Safe to run more than once.

create table if not exists clients (
  id   serial primary key,
  name text unique not null
);

-- One row per lead a VA (virtual assistant) is responsible for.
create table if not exists leads (
  id               serial primary key,
  client_id        int  not null references clients(id),
  va_name          text not null,
  created_at       timestamptz not null,
  first_contact_at timestamptz,
  note             text,
  status           text not null default 'new'
                   check (status in ('new','contacted','qualified','closed')),
  exception_reason text,   -- approved reason to skip the 24h rule
  check (first_contact_at is null or first_contact_at >= created_at)
);
create index if not exists leads_client_idx on leads(client_id);

-- One row per execution of the daily QC job.
create table if not exists qc_runs (
  id            serial primary key,
  started_at    timestamptz not null default now(),
  finished_at   timestamptz,
  leads_checked int,
  findings_new  int,
  status        text not null default 'running'
                check (status in ('running','ok','partial','failed')),
  error         text
);

-- One row per (lead, rule) violation. UNIQUE makes re-runs idempotent.
create table if not exists qc_findings (
  id            serial primary key,
  lead_id       int  not null references leads(id),
  rule          text not null,
  rule_version  int  not null,
  evidence      text not null,
  state         text not null default 'OPEN'
                check (state in ('OPEN','DISPUTED','UPHELD','WITHDRAWN')),
  first_seen_run int references qc_runs(id),
  created_at    timestamptz not null default now(),
  unique (lead_id, rule)
);
-- Added in Stage 2: set when the finding has been posted to the client's Teams channel.
alter table qc_findings add column if not exists notified_at timestamptz;
create index if not exists findings_state_idx on qc_findings(state);

-- Client team disagreements and the response agent's verdict (used in Stage 2).
create table if not exists disputes (
  id              serial primary key,
  finding_id      int  not null references qc_findings(id),
  client_message  text not null,
  verdict         text check (verdict in ('UPHELD','WITHDRAWN','NEEDS_HUMAN')),
  reasoning       text,
  evidence_quotes jsonb,
  created_at      timestamptz not null default now()
);

-- R4 weekly escalation: one row per (run, VA) who needed review in that run.
-- A snapshot per run, so a VA drops off the list by itself once violations age out or are withdrawn.
create table if not exists va_escalations (
  id              serial primary key,
  run_id          int  not null references qc_runs(id),
  va_name         text not null,
  violation_count int  not null,
  window_start    date not null,
  window_end      date not null,
  evidence        text not null,
  created_at      timestamptz not null default now(),
  unique (run_id, va_name)
);
