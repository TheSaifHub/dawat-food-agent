"""Planted-bug runner for the wallet schema (W1, D-104).

    .venv\Scripts\python backend\tests\mutants_wallet_schema.py

Each mutant breaks ONE database rule in a SCRATCH copy of the local test database (dawat_mut, created from dawat_test as
a template and dropped afterwards), runs tests/test_wallet_schema.py against it and expects a failure. dawat_test itself
is never changed. Local only (D-052): the scratch name is built from the local test DSN and the run refuses anything else."""

import os
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.localdb import is_local, require_test_dsn  # noqa: E402

SCRATCH = "dawat_mut"
TESTS = ["backend/tests/test_wallet_schema.py"]


def drop_constraint(table, *fragments):
    """Drop the check constraint(s) on `table` whose definition contains every fragment."""
    cond = " and ".join(f"pg_get_constraintdef(oid) like '%{f.replace(chr(39), chr(39) * 2)}%'" for f in fragments)
    return (f"do $$ declare c record; begin for c in select conname from pg_constraint where conrelid = 'public.{table}'::regclass "
            f"and contype = 'c' and {cond} loop execute format('alter table public.{table} drop constraint %I', c.conname); end loop; end $$")


def guard(body):
    return f"""create or replace function public.wallet_transactions_guard_insert() returns trigger language plpgsql set search_path = '' as $$
declare previous integer; begin
  insert into public.wallets (user_id) values (new.user_id) on conflict do nothing;
  {body} return new; end $$"""


MUTANTS = [
    ("the insert guard is gone", "drop trigger wallet_transactions_insert_guard on public.wallet_transactions"),
    ("the guard does not check balance_after", guard("")),
    ("the guard checks balance_after but takes no lock and allows any maximum",
     guard("select coalesce(sum(amount), 0) into previous from public.wallet_transactions where user_id = new.user_id; "
           "if new.balance_after <> previous + new.amount then raise exception 'x' using errcode = 'check_violation'; end if;")),
    ("the guard has no maximum for top-ups",
     guard("perform 1 from public.wallets where user_id = new.user_id for update; "
           "select coalesce(sum(amount), 0) into previous from public.wallet_transactions where user_id = new.user_id; "
           "if new.balance_after <> previous + new.amount then raise exception 'x' using errcode = 'check_violation'; end if;")),
    ("the guard counts every user's rows",
     guard("perform 1 from public.wallets where user_id = new.user_id for update; "
           "select coalesce(sum(amount), 0) into previous from public.wallet_transactions; "
           "if new.balance_after <> previous + new.amount then raise exception 'x' using errcode = 'check_violation'; end if; "
           "if new.kind in ('topup', 'demo_credit') and new.balance_after > 10000 then raise exception 'x' using errcode = 'check_violation'; end if;")),
    ("the maximum applies to refunds too",
     guard("perform 1 from public.wallets where user_id = new.user_id for update; "
           "select coalesce(sum(amount), 0) into previous from public.wallet_transactions where user_id = new.user_id; "
           "if new.balance_after <> previous + new.amount then raise exception 'x' using errcode = 'check_violation'; end if; "
           "if new.balance_after > 10000 then raise exception 'x' using errcode = 'check_violation'; end if;")),
    ("a row can be updated", "drop trigger wallet_transactions_no_update on public.wallet_transactions"),
    ("a row can be deleted", "drop trigger wallet_transactions_no_delete on public.wallet_transactions"),
    ("the ledger can be truncated", "drop trigger wallet_transactions_no_truncate on public.wallet_transactions"),
    ("deleting an account is refused", "create or replace function public.wallet_transactions_refuse_change() returns trigger language plpgsql "
     "set search_path = '' as $$ begin raise exception 'x' using errcode = 'check_violation'; end $$"),
    ("a delete is allowed for any user", "create or replace function public.wallet_transactions_refuse_change() returns trigger language plpgsql "
     "set search_path = '' as $$ begin if tg_op = 'DELETE' then return old; end if; raise exception 'x' using errcode = 'check_violation'; end $$"),
    ("a payment can credit twice", "drop index public.wallet_txn_topup_once"),
    ("a checkout can be paid twice", "drop index public.wallet_txn_checkout_once"),
    ("an order can be refunded twice", "drop index public.wallet_txn_refund_order_once"),
    ("an attempt can be refunded twice", "drop index public.wallet_txn_refund_attempt_once"),
    ("zero amounts are allowed", drop_constraint("wallet_transactions", "amount <> 0")),
    ("a negative top-up is allowed", drop_constraint("wallet_transactions", "amount > 0")),
    ("a positive order payment is allowed", drop_constraint("wallet_transactions", "amount < 0")),
    ("a top-up without a payment id is allowed", drop_constraint("wallet_transactions", "<> 'topup'::text")),
    ("an order payment without a checkout is allowed", drop_constraint("wallet_transactions", "<> 'order_payment'::text", "checkout_id IS NOT NULL")),
    ("a refund can point at nothing or at both", drop_constraint("wallet_transactions", "payment_attempt_id")),
    ("a negative balance_after is allowed", drop_constraint("wallet_transactions", "balance_after >= 0")),
    ("any top-up amount is allowed", drop_constraint("wallet_topups", "amount >= 100")),
    ("a paid attempt needs no ledger row", drop_constraint("wallet_topups", "txn_id IS NOT NULL")),
    ("a paid attempt needs no payment id", drop_constraint("wallet_topups", "status <> 'paid'::text", "razorpay_payment_id IS NOT NULL")),
    ("a Razorpay payment can complete two attempts", "drop index public.wallet_topups_payment_idx"),
    ("RLS is off on the ledger", "alter table public.wallet_transactions disable row level security"),
    ("the browser roles may read the ledger", "grant select on public.wallet_transactions to anon"),
    ("the browser roles may read the top-ups", "grant select, insert on public.wallet_topups to authenticated"),
    ("any payment method is allowed", drop_constraint("orders", "payment_method")),
    ("a paid card order needs no Razorpay ids", "alter table public.orders drop constraint orders_paid_has_payment"),
    ("a wallet order needs no debit (trigger gone)", "drop trigger orders_wallet_debit_check on public.orders"),
    ("a wallet order needs no debit (function accepts)", "create or replace function public.orders_wallet_needs_debit() returns trigger language plpgsql "
     "set search_path = '' as $$ begin return null; end $$"),
    ("any debit of the user backs a wallet order", "create or replace function public.orders_wallet_needs_debit() returns trigger language plpgsql "
     "set search_path = '' as $$ begin if new.payment_method = 'wallet' and new.payment_status in ('paid', 'refunded') and not exists "
     "(select 1 from public.wallet_transactions where user_id = new.user_id and kind = 'order_payment') then raise exception 'x' using errcode = 'check_violation'; end if; return null; end $$"),
    ("any user's debit backs a wallet order", "create or replace function public.orders_wallet_needs_debit() returns trigger language plpgsql "
     "set search_path = '' as $$ begin if new.payment_method = 'wallet' and new.payment_status in ('paid', 'refunded') and not exists "
     "(select 1 from public.wallet_transactions where kind = 'order_payment' and checkout_id = new.checkout_id) then raise exception 'x' using errcode = 'check_violation'; end if; return null; end $$"),
    ("the wallet-order check runs only on insert", "drop trigger orders_wallet_debit_check on public.orders; create constraint trigger orders_wallet_debit_check "
     "after insert on public.orders deferrable initially deferred for each row execute function public.orders_wallet_needs_debit()"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    dsn = require_test_dsn()
    scratch = make_conninfo(dsn, dbname=SCRATCH)
    admin_dsn = make_conninfo(dsn, dbname="postgres")
    assert is_local(scratch), "refusing: not a local database"

    def guard_template():
        """Abort unless dawat_test's wallet tables are empty (the scratch copy must not carry anyone's rows), and drop only
        a database that is named exactly dawat_mut."""
        assert SCRATCH == "dawat_mut", "refusing: the scratch database name changed"
        with psycopg.connect(make_conninfo(dsn, dbname="dawat_test"), autocommit=True) as t:
            n = t.execute("select (select count(*) from public.wallet_transactions) + (select count(*) from public.wallet_topups)"
                          " + (select count(*) from public.wallets) as n").fetchone()[0]
        assert n == 0, f"refusing: dawat_test holds {n} wallet rows"

    def rebuild():
        guard_template()
        with psycopg.connect(admin_dsn, autocommit=True) as a:
            a.execute(sql.SQL("drop database if exists {}").format(sql.Identifier(SCRATCH)))
            a.execute(sql.SQL("create database {} template dawat_test").format(sql.Identifier(SCRATCH)))

    def run(env_dsn):
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=ROOT,
                           env={**os.environ, "TEST_DATABASE_URL": env_dsn}, capture_output=True, text=True, encoding="utf-8")
        tail = (r.stdout.strip().splitlines() or [""])[-1]
        return r.returncode, tail

    missed = []
    try:
        rebuild()
        code, tail = run(scratch)
        print(f"baseline: {'PASS' if code == 0 else 'FAIL'}  {tail}")
        if code:
            return 1
        for name, mutation in MUTANTS:
            rebuild()
            with psycopg.connect(scratch, autocommit=True) as c:
                c.execute(mutation)
            code, tail = run(scratch)
            print(f"{'caught' if code else 'MISSED'} {name}   [{tail}]")
            if not code:
                missed.append(name)
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as a:
            a.execute(sql.SQL("drop database if exists {}").format(sql.Identifier(SCRATCH)))
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; missed: {missed or 'none'}")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
