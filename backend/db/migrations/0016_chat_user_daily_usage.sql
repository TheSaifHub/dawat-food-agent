-- ════════════════════════════════════════════════════════════════════════════════════════════════════════════
-- 0016 · A daily count of chat messages PER USER, for the per-user daily cap   (Phase 10 step 3, D-081)
--
-- The global cap (0011) stops the whole demo at N messages a day, so one visitor could use it all. POST /chat now
-- also takes one slot per message from the user's own row, with one atomic statement that only increments while the
-- count is below the cap. The day is the PACIFIC day (Google's free quotas reset at midnight Pacific); the code
-- supplies it, so this table only stores the date.
-- Additive only: one new table. No existing row or column changes.
-- ════════════════════════════════════════════════════════════════════════════════════════════════════════════

create table if not exists public.chat_user_daily_usage (
  user_id    uuid not null references public.users (user_id) on delete cascade,
  day        date not null,                                     -- the Pacific calendar day
  count      integer not null default 0 check (count >= 0),
  updated_at timestamptz not null default now(),
  primary key (user_id, day)
);

-- Backend only (it connects as the table owner); the browser roles get nothing.
alter table public.chat_user_daily_usage enable row level security;
revoke all on public.chat_user_daily_usage from anon, authenticated;
