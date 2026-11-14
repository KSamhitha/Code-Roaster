-- Saved roasts for share links. Only the API server reads and writes this table, using the
-- project's secret key (sb_secret_...), which maps to the service_role Postgres role and bypasses RLS.
-- RLS is on with NO policies, so the publishable/anon key and signed-in users can't touch it.

create table if not exists public.roasts (
  id            uuid primary key default gen_random_uuid(),
  created_at    timestamptz not null default now(),
  source_type   text not null check (source_type in ('paste', 'repo')),
  source_ref    text,          -- repo URL for repo roasts, null for pastes
  language      text,
  level         text check (level in ('mild', 'medium', 'savage')),
  code          text,          -- pasted code; null for repo roasts
  files         jsonb,         -- repo file paths; null for pastes
  result        jsonb not null, -- score, categories, roast, issues, verification
  findings      jsonb,
  model         text,
  input_tokens  int,
  output_tokens int,
  cost_usd      numeric,
  latency_ms    int,
  constraint roasts_source_shape check (
    (source_type = 'paste' and code is not null and source_ref is null)
    or (source_type = 'repo' and code is null and source_ref is not null)
  )
);

alter table public.roasts enable row level security;

-- Belt and braces: no table privileges for the public roles either.
revoke all on table public.roasts from anon, authenticated;
-- The secret key bypasses RLS but still needs table grants.
grant select, insert on table public.roasts to service_role;
