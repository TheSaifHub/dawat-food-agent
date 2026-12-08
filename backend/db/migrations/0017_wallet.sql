-- ════════════════════════════════════════════════════════════════════════════════════════════════════════════
-- 0017 · The test wallet: an append-only ledger, top-up attempts, and wallet-paid orders   (W1, D-104)
--
-- TEST MONEY ONLY ("Test wallet. No real money."). Whole rupees, like the rest of the money code (D-061).
-- A balance is never stored: balance = sum(amount) over a user's ledger rows. Rows are only ever INSERTED. The database
-- itself refuses to update or delete one, refuses an insert whose balance_after is not (previous balance + amount),
-- refuses a negative balance, and serialises every insert for one user on that user's `wallets` row. The tools layer
-- (tools/wallet.py) does the same checks first; these are the second layer, so they hold even if a code path forgets.
-- Additive only: three new tables, one new orders column, one orders check relaxed (see the end). Local databases first;
-- Supabase only after Saif approves.
-- ════════════════════════════════════════════════════════════════════════════════════════════════════════════

-- The lock row: one per user, holds NO balance. Every ledger insert takes it FOR UPDATE.
create table if not exists public.wallets (
  user_id    uuid primary key references public.users (user_id) on delete cascade,
  created_at timestamptz not null default now()
);

create table if not exists public.wallet_topups (
  topup_id            uuid primary key default gen_random_uuid(),
  user_id             uuid not null references public.users (user_id) on delete cascade,
  razorpay_order_id   text not null unique,
  amount              integer not null check (amount between 100 and 5000),   -- set by the server, never by the client
  status              text not null default 'created' check (status in ('created', 'paid', 'failed', 'expired')),
  razorpay_payment_id text,
  txn_id              uuid,                                                   -- the ledger row that credited it
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  check ((status = 'paid') = (txn_id is not null)),
  check (status <> 'paid' or razorpay_payment_id is not null)
);
create unique index if not exists wallet_topups_payment_idx on public.wallet_topups (razorpay_payment_id)
  where razorpay_payment_id is not null;
create index if not exists wallet_topups_user_day_idx on public.wallet_topups (user_id, created_at);
create or replace trigger wallet_topups_touch
  before update on public.wallet_topups for each row execute function public.touch_updated_at();

create table if not exists public.wallet_transactions (
  txn_id              uuid primary key default gen_random_uuid(),
  seq                 bigint generated always as identity,                  -- the order rows were written in (created_at ties inside one transaction)
  user_id             uuid not null references public.users (user_id) on delete cascade,
  amount              integer not null check (amount <> 0),                  -- signed whole rupees
  kind                text not null check (kind in ('topup', 'order_payment', 'refund', 'demo_credit', 'adjustment')),
  razorpay_payment_id text,                                                  -- topup
  checkout_id         uuid,                                                  -- order_payment
  order_id            uuid references public.orders (order_id) deferrable initially deferred,                 -- refund of an order
  payment_attempt_id  uuid references public.payment_attempts (attempt_id) deferrable initially deferred,     -- refund of an unfulfilled payment
  balance_after       integer not null check (balance_after >= 0),
  created_at          timestamptz not null default now(),
  -- sign rules by kind
  check (kind not in ('topup', 'refund', 'demo_credit') or amount > 0),
  check (kind <> 'order_payment' or amount < 0),
  -- each kind carries exactly the reference that makes it unrepeatable
  check (kind <> 'topup' or razorpay_payment_id is not null),
  check (kind <> 'order_payment' or checkout_id is not null),
  check (kind <> 'refund' or ((order_id is not null) <> (payment_attempt_id is not null)))
);
create index if not exists wallet_transactions_user_idx on public.wallet_transactions (user_id, seq);
-- a payment credits once, ever; a checkout is paid once; an order (or an unfulfilled payment) is refunded once
create unique index if not exists wallet_txn_topup_once on public.wallet_transactions (razorpay_payment_id) where kind = 'topup';
create unique index if not exists wallet_txn_checkout_once on public.wallet_transactions (checkout_id) where kind = 'order_payment';
create unique index if not exists wallet_txn_refund_order_once on public.wallet_transactions (order_id) where kind = 'refund' and order_id is not null;
create unique index if not exists wallet_txn_refund_attempt_once on public.wallet_transactions (payment_attempt_id) where kind = 'refund' and payment_attempt_id is not null;

-- Before every insert: take the user's lock, then require balance_after = previous balance + amount (and not above the
-- wallet maximum when the money comes from a top-up or the demo credit; a refund may exceed it: it returns money that left).
create or replace function public.wallet_transactions_guard_insert() returns trigger
language plpgsql set search_path = '' as $$
declare
  previous integer;
begin
  insert into public.wallets (user_id) values (new.user_id) on conflict do nothing;
  perform 1 from public.wallets where user_id = new.user_id for update;
  select coalesce(sum(amount), 0) into previous from public.wallet_transactions where user_id = new.user_id;
  if new.balance_after <> previous + new.amount then
    raise exception 'wallet refused: balance_after % is not % + %', new.balance_after, previous, new.amount
      using errcode = 'check_violation';
  end if;
  if new.kind in ('topup', 'demo_credit') and new.balance_after > 10000 then
    raise exception 'wallet refused: a top-up may not take the balance above 10000' using errcode = 'check_violation';
  end if;
  return new;
end $$;
create or replace trigger wallet_transactions_insert_guard
  before insert on public.wallet_transactions for each row execute function public.wallet_transactions_guard_insert();

-- The ledger is append-only. The only way a row goes is with its owner's account (the user row is already gone then).
create or replace function public.wallet_transactions_refuse_change() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'DELETE' and not exists (select 1 from public.users where user_id = old.user_id) then
    return old;
  end if;
  raise exception 'wallet refused: the ledger is append-only (%)', tg_op using errcode = 'check_violation';
end $$;
create or replace trigger wallet_transactions_no_update
  before update on public.wallet_transactions for each row execute function public.wallet_transactions_refuse_change();
create or replace trigger wallet_transactions_no_delete
  before delete on public.wallet_transactions for each row execute function public.wallet_transactions_refuse_change();
create or replace trigger wallet_transactions_no_truncate
  before truncate on public.wallet_transactions for each statement execute function public.wallet_transactions_refuse_change();

-- (The two foreign keys above are checked at COMMIT, so one transaction may delete an account's orders and payment
-- attempts and, with the user row, its ledger; a ledger row can never point at something that is not there.)
-- Backend only (it connects as the table owner); the browser roles get nothing.
alter table public.wallets enable row level security;
alter table public.wallet_topups enable row level security;
alter table public.wallet_transactions enable row level security;
revoke all on public.wallets, public.wallet_topups, public.wallet_transactions from anon, authenticated;

-- ─── orders: how it was paid ────────────────────────────────────────────────────────────────────────────────
alter table public.orders add column if not exists payment_method text not null default 'card_upi'
  check (payment_method in ('card_upi', 'wallet'));

-- A paid order is backed by a Razorpay payment (card/UPI) or by a wallet ledger row (checked below).
alter table public.orders drop constraint if exists orders_paid_has_payment;
alter table public.orders add constraint orders_paid_has_payment
  check (payment_status <> 'paid' or payment_method = 'wallet' or (razorpay_order_id is not null and razorpay_payment_id is not null));

-- Second layer: a wallet order that is marked paid has its debit in the ledger (same checkout), checked at commit, so
-- an order can be inserted first and the debit second inside one transaction, but never orders without money.
create or replace function public.orders_wallet_needs_debit() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.payment_method = 'wallet' and new.payment_status in ('paid', 'refunded') and not exists (
       select 1 from public.wallet_transactions
       where user_id = new.user_id and kind = 'order_payment' and checkout_id = new.checkout_id) then
    raise exception 'order refused: wallet order % has no ledger debit', new.order_id using errcode = 'check_violation';
  end if;
  return null;
end $$;
create constraint trigger orders_wallet_debit_check
  after insert or update on public.orders deferrable initially deferred
  for each row execute function public.orders_wallet_needs_debit();
