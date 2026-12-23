"""Delete my account (R2, Session 39, D-099). Identity + destructive: full rigour.

What must hold, each proven by a test that fails when the rule is broken (planted-bug run: mutants_account_delete.py):
  · every row the user owns is gone (and the test first proves the user HAD rows in every table);
  · another user's data is not touched, byte for byte; a request can't name another user (the id comes from the token);
  · the word DELETE must be typed exactly; the shared demo accounts can't be deleted;
  · data first, login last, safe to retry (D-099 amendment, 2026-12-06): the data is committed BEFORE the login is
    deleted (two real connections prove it: Supabase Auth would otherwise wait on our locks until it timed out); a
    failed login call leaves the data deleted and the profile row, and a retry (even with no data left) works;
  · a failure in the data phase (the database, a table the delete missed) leaves the account exactly as it was;
  · the Supabase secret key goes only in the `apikey` header (also as a bearer only if it is a legacy JWT), never
    appears in a response, a log line or an error, and is read by no file except config.py and auth_admin.py;
  · after a delete, the same token no longer works and cannot bring the profile back;
  · every table that can hold a user's rows is in the delete's list (a schema scan).
No network except a fake Supabase server on 127.0.0.1. Local database only."""

import hashlib
import json
import logging
import re
import threading
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import auth_admin, config
from app.agent import store
from app.api.me import auth_admin as auth_admin_dep
from app.api.me import committer as committer_dep
from app.auth import get_verifier
from app.auth_admin import AuthAdminError, AuthAdminUnavailable, LocalAuthAdmin, SupabaseAuthAdmin, make_auth_admin
from app.db import CONNECT_KWARGS, get_conn
from app.main import app
from app.tools import account, payments
from app.tools import cancel, tracking, wallet, wallet_pay
from app.tools.account import USER_TABLES, delete_account, leftovers
from app.tools.cart import add_to_cart
from app.tools.preferences import save_preference
from tests.conftest import TEST_TIMEOUTS
from tests.test_orders import confirm, item, users  # noqa: F401  (fixtures used by name)
from tests.test_payments import Fake, pay_ok, razorpay_keys  # noqa: F401  (razorpay_keys: an autouse fixture)

client = TestClient(app)
APP = Path(__file__).resolve().parents[1] / "app"
SECRET_KEY = "sb_secret_" + "TESTONLY0123456789"      # made here so no key-shaped literal sits in a line of its own


# ── a fake login service ──────────────────────────────────────────────────────────────────────────────────────────

class FakeAdmin:
    """Records every login deletion it is asked for. `outcome`: "deleted", "not_found", or an exception to raise."""

    def __init__(self, outcome="deleted"):
        self.outcome = outcome
        self.calls: list[uuid.UUID] = []

    def delete_user(self, user_id):
        self.calls.append(user_id)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class DbAdmin(LocalAuthAdmin):
    """The real local behaviour (the login row goes with the transaction), plus a record of the calls."""

    def __init__(self, conn):
        super().__init__(conn)
        self.calls = []

    def delete_user(self, user_id):
        self.calls.append(user_id)
        return super().delete_user(user_id)


# ── building a user who owns something in EVERY table ────────────────────────────────────────────────────────────

def build_account(db, user_id, *, dish_area="madhapur"):
    """Cart → confirmed → payment attempt → paid orders (items, status events); then a new open cart with an item, a
    saved preference, a conversation with messages and a trace, and a per-user daily chat count."""
    class UniqueFake(Fake):                                  # one order id per user (the base fake repeats "order_Fake001")
        def __call__(self, amount_rupees, receipt):
            out = super().__call__(amount_rupees, receipt)
            out["razorpay_order_id"] += user_id.hex[:8]
            return out
    fake = UniqueFake()
    biryani = item(db, "Hi-Tech Bawarchi", "Chicken Dum Biryani", dish_area)
    sandwich = item(db, "Chick King", "Paneer Tikka Sandwich", dish_area)
    assert add_to_cart(db, user_id, *biryani)["status"] == "ok"
    assert add_to_cart(db, user_id, *sandwich)["status"] == "ok"
    shown = confirm(db, user_id)
    res = payments.start_payment(db, user_id, shown["cart_id"], create_order=fake)
    assert res["status"] == "ok", res
    paid = pay_ok(db, user_id, res["razorpay_order_id"], payment_id=f"pay_{uuid.uuid4().hex[:10]}")
    assert paid["status"] == "ok", paid
    # a rating of a dish they received (feature 2B): the first order, delivered. Demo accounts can't have one.
    first = paid["orders"][0]["order_id"]
    db.execute("update public.orders set created_at = now() - interval '400 seconds' where order_id = %s", (first,))
    tracking.advance(db, user_id, uuid.UUID(first))
    db.execute("""insert into public.dish_ratings (user_id, order_id, dish_id, stars) select %s, i.order_id, m.dish_id, 4
                  from public.order_items i join public.menu_items m using (item_id) join public.users u on u.user_id = %s
                  where i.order_id = %s and not u.is_demo""", (user_id, user_id, first))
    # the wallet (W8): a top-up row and its credit, a wallet-paid order that is cancelled and refunded (a ledger row pointing at an
    # order), and a card payment that became a refund (a ledger row pointing at a payment attempt)
    assert wallet.credit_topup(db, user_id, 1000, f"pay_topup_{user_id.hex[:10]}")["status"] == "ok"
    db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, %s, 200)", (user_id, f"order_t{user_id.hex[:10]}"))
    assert add_to_cart(db, user_id, *biryani)["status"] == "ok"
    assert add_to_cart(db, user_id, *sandwich)["status"] == "ok"                 # two restaurants: 2 orders from one cart (orders != carts)
    shown = confirm(db, user_id)
    walled = wallet_pay.pay_with_wallet(db, user_id, shown["cart_id"], shown["quote_id"])
    assert walled["status"] == "ok", walled
    assert cancel.cancel_order(db, user_id, walled["orders"][0]["order_id"])["status"] == "ok"
    assert add_to_cart(db, user_id, *biryani)["status"] == "ok"
    shown = confirm(db, user_id)
    attempt = payments.start_payment(db, user_id, shown["cart_id"], create_order=fake)
    assert attempt["status"] == "ok", attempt
    db.execute("update public.payment_attempts set status = 'needs_refund', razorpay_payment_id = %s where razorpay_order_id = %s",
               (f"pay_nr_{user_id.hex[:10]}", attempt["razorpay_order_id"]))
    got = db.execute("select attempt_id from public.payment_attempts where razorpay_order_id = %s", (attempt["razorpay_order_id"],)).fetchone()
    assert wallet.refund_attempt(db, user_id, got["attempt_id"])["status"] == "ok"
    assert add_to_cart(db, user_id, *biryani)["status"] == "ok"                  # a fresh open cart with an item
    assert save_preference(db, user_id, "diet", "vegetarian", source="settings")["status"] == "ok"
    conv = db.execute("insert into public.conversations (user_id) values (%s) returning conversation_id", (user_id,)).fetchone()["conversation_id"]
    mid = db.execute("insert into public.messages (conversation_id, role, content) values (%s, 'user', 'hello') returning message_id",
                     (conv,)).fetchone()["message_id"]
    db.execute("""insert into public.agent_traces (conversation_id, message_id, step, tool_name, arguments, result_summary, ok, latency_ms)
                  values (%s, %s, 1, 'search_dishes', '{}', '{}', true, 5)""", (conv, mid))
    db.execute("insert into public.chat_user_daily_usage (user_id, day, count) values (%s, (now() at time zone 'America/Los_Angeles')::date, 4)", (user_id,))
    return {t: n for t, n in ((t, db.execute(sql, (user_id,)).fetchone()["n"]) for t, sql in USER_TABLES.items())}


def snapshot(db, user_id) -> dict:
    """Everything one user owns, as (table → a digest of its rows), so 'untouched' means byte for byte."""
    out = {}
    queries = {
        "users": "select * from public.users where user_id = %(u)s",
        "addresses": "select * from public.addresses where user_id = %(u)s",
        "user_preferences": "select * from public.user_preferences where user_id = %(u)s",
        "carts": "select * from public.carts where user_id = %(u)s",
        "cart_items": "select i.* from public.cart_items i join public.carts c using (cart_id) where c.user_id = %(u)s",
        "orders": "select * from public.orders where user_id = %(u)s",
        "order_items": "select i.* from public.order_items i join public.orders o using (order_id) where o.user_id = %(u)s",
        "order_status_events": "select e.* from public.order_status_events e join public.orders o using (order_id) where o.user_id = %(u)s",
        "payment_attempts": "select * from public.payment_attempts where user_id = %(u)s",
        "conversations": "select * from public.conversations where user_id = %(u)s",
        "messages": "select m.* from public.messages m join public.conversations c using (conversation_id) where c.user_id = %(u)s",
        "agent_traces": "select t.* from public.agent_traces t join public.conversations c using (conversation_id) where c.user_id = %(u)s",
        "chat_user_daily_usage": "select * from public.chat_user_daily_usage where user_id = %(u)s",
        "dish_ratings": "select * from public.dish_ratings where user_id = %(u)s",
        "auth": "select id from auth.users where id = %(u)s",
    }
    for name, sql in queries.items():
        rows = sorted(json.dumps(r, default=str, sort_keys=True) for r in db.execute(sql, {"u": user_id}).fetchall())
        out[name] = hashlib.sha256("\n".join(rows).encode()).hexdigest() + f":{len(rows)}"
    return out


@pytest.fixture
def victim(db, users):  # noqa: F811
    """A real (non-demo) account that owns rows in every table. Priya's seeded profile, made non-demo for this test only."""
    db.execute("update public.users set is_demo = false where user_id = %s", (users["priya"],))
    counts = build_account(db, users["priya"])
    assert all(counts[t] > 0 for t in USER_TABLES), f"the test account must own rows in every table: {counts}"
    return users["priya"]


@pytest.fixture
def bystander(db, users):  # noqa: F811
    """Another account with rows everywhere. It must come out of every delete exactly as it went in."""
    db.execute("update public.users set is_demo = false where user_id = %s", (users["arjun"],))   # a real account, so a delete-everyone bug would hit it
    counts = build_account(db, users["arjun"], dish_area="madhapur")
    assert all(counts[t] > 0 for t in USER_TABLES), counts
    return users["arjun"]


# ── the delete itself ─────────────────────────────────────────────────────────────────────────────────────────────

def test_everything_the_user_owns_is_deleted_and_the_login_is_asked_for_once(db, victim):
    admin = DbAdmin(db)
    owned = {t: db.execute(sql, (victim,)).fetchone()["n"] for t, sql in USER_TABLES.items()}
    assert owned["carts"] == 3 and owned["orders"] == 4                         # different on purpose: a count read from the wrong delete shows
    res = delete_account(db, victim, "DELETE", admin)
    assert res["status"] == "deleted"
    assert res["deleted"]["orders"] == owned["orders"] and res["deleted"]["payment_attempts"] == owned["payment_attempts"]
    assert leftovers(db, victim) == {}
    assert db.execute("select count(*) as n from auth.users where id = %s", (victim,)).fetchone()["n"] == 0
    assert admin.calls == [victim]
    assert res["deleted"]["orders"] == 4 and res["deleted"]["payment_attempts"] == 2 and res["deleted"]["profile"] == 1
    assert res["deleted"]["login"] == 1


def test_another_users_data_is_untouched_byte_for_byte(db, victim, bystander):
    before = snapshot(db, bystander)
    global_before = db.execute("select * from public.chat_daily_usage order by day").fetchall()
    ref_before = db.execute("select (select count(*) from public.menu_items) a, (select count(*) from public.branches) b").fetchone()
    assert delete_account(db, victim, "DELETE", DbAdmin(db))["status"] == "deleted"
    assert snapshot(db, bystander) == before
    assert db.execute("select * from public.chat_daily_usage order by day").fetchall() == global_before   # the shared counter stays
    assert db.execute("select (select count(*) from public.menu_items) a, (select count(*) from public.branches) b").fetchone() == ref_before
    assert leftovers(db, bystander)                                                                  # and they still own things


def test_a_delete_never_names_another_user_the_login_call_gets_exactly_the_token_user(db, victim, bystander):
    admin = DbAdmin(db)
    delete_account(db, victim, "DELETE", admin)
    assert admin.calls == [victim] and bystander not in admin.calls


@pytest.mark.parametrize("word", ["", "delete", "Delete", " DELETE", "DELETE ", "DELETE\n", "DELET", "DELETEE", "YES", "dELETE", None, 1, True, ["DELETE"]])
def test_only_the_exact_word_works_and_nothing_is_touched_otherwise(db, victim, word):
    before = snapshot(db, victim)
    admin = FakeAdmin()
    res = delete_account(db, victim, word, admin)
    assert res["status"] == "invalid_input" and "DELETE" in res["message"]
    assert admin.calls == [] and snapshot(db, victim) == before


def test_the_shared_demo_accounts_cannot_be_deleted(db, users):  # noqa: F811
    counts = build_account(db, users["arjun"])               # arjun is a seeded demo account (is_demo)
    assert db.execute("select is_demo from public.users where user_id = %s", (users["arjun"],)).fetchone()["is_demo"]
    before = snapshot(db, users["arjun"])
    admin = FakeAdmin()
    res = delete_account(db, users["arjun"], "DELETE", admin)
    assert res["status"] == "demo_account" and admin.calls == [] and snapshot(db, users["arjun"]) == before
    assert counts["orders"] > 0


# ── the wallet (W8) ───────────────────────────────────────────────────────────────────────────────────────────────

def wallet_rows(db, user_id):
    return {t: db.execute(f"select count(*) as n from public.{t} where user_id = %s", (user_id,)).fetchone()["n"]
            for t in ("wallets", "wallet_topups", "wallet_transactions")}


def test_the_test_account_really_has_every_kind_of_ledger_row(db, victim):
    kinds = {r["kind"] for r in db.execute("select kind from public.wallet_transactions where user_id = %s", (victim,)).fetchall()}
    assert {"topup", "order_payment", "refund"} <= kinds
    refs = db.execute("""select count(*) filter (where order_id is not null) as by_order,
                                count(*) filter (where payment_attempt_id is not null) as by_attempt
                         from public.wallet_transactions where user_id = %s and kind = 'refund'""", (victim,)).fetchone()
    assert refs["by_order"] == 1 and refs["by_attempt"] == 1                 # both foreign keys the ledger has are exercised
    assert all(n > 0 for n in wallet_rows(db, victim).values())


def test_the_whole_wallet_goes_with_the_account_and_another_users_wallet_is_untouched(db, victim, bystander):
    other, before = snapshot(db, bystander), wallet_rows(db, bystander)
    ledger_before = db.execute("select * from public.wallet_transactions where user_id = %s order by seq", (bystander,)).fetchall()
    assert delete_account(db, victim, "DELETE", DbAdmin(db))["status"] == "deleted"
    assert wallet_rows(db, victim) == {"wallets": 0, "wallet_topups": 0, "wallet_transactions": 0}
    assert wallet_rows(db, bystander) == before and snapshot(db, bystander) == other
    assert db.execute("select * from public.wallet_transactions where user_id = %s order by seq", (bystander,)).fetchall() == ledger_before
    assert wallet.ledger_problems(db, bystander) == [] and wallet.balance(db, bystander) > 0


def test_a_failed_login_delete_still_leaves_no_wallet_and_a_retry_works(db, victim):
    assert delete_account(db, victim, "DELETE", FakeAdmin(AuthAdminError("down")))["status"] == "login_not_deleted"
    assert wallet_rows(db, victim) == {"wallets": 0, "wallet_topups": 0, "wallet_transactions": 0}
    assert delete_account(db, victim, "DELETE", DbAdmin(db))["status"] == "deleted" and leftovers(db, victim) == {}


def test_a_database_failure_after_the_wallet_goes_brings_the_wallet_back(db, victim):
    """The wallet is deleted first. If a later step fails, the whole transaction rolls back and the ledger is whole again."""
    before_rows, balance = wallet_rows(db, victim), wallet.balance(db, victim)
    db.execute("""create function public.block_user_delete() returns trigger language plpgsql as
                  $$ begin raise exception 'planted failure'; end $$""")
    db.execute("create trigger block_user_delete before delete on public.addresses for each row execute function public.block_user_delete()")
    with pytest.raises(psycopg.errors.RaiseException):
        delete_account(db, victim, "DELETE", FakeAdmin())
    db.execute("drop trigger block_user_delete on public.addresses")
    assert wallet_rows(db, victim) == before_rows and wallet.balance(db, victim) == balance and wallet.ledger_problems(db, victim) == []


def test_the_allowance_is_for_one_user_only_and_only_for_deleting(db, victim, bystander):
    """The database lets a ledger row go only for the id named in the setting; updates stay refused (truncate: its own test below)."""
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():                   # no setting: refused
        db.execute("delete from public.wallet_transactions where user_id = %s", (victim,))
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():                   # the setting names the OTHER user: refused
        db.execute("select set_config('dawat.deleting_account', %s, true)", (str(bystander),))
        db.execute("delete from public.wallet_transactions where user_id = %s", (victim,))
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():                   # an update is never allowed, setting or not
        db.execute("select set_config('dawat.deleting_account', %s, true)", (str(victim),))
        db.execute("update public.wallet_transactions set amount = amount where user_id = %s", (victim,))
    assert wallet_rows(db, victim)["wallet_transactions"] > 0 and wallet_rows(db, bystander)["wallet_transactions"] > 0
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():                   # the setting names the victim: the victim's rows AND
        db.execute("select set_config('dawat.deleting_account', %s, true)", (str(victim),))   # the bystander's in one statement fail together
        db.execute("delete from public.wallet_transactions where user_id in (%s, %s)", (victim, bystander))
    assert wallet_rows(db, victim)["wallet_transactions"] > 0 and wallet_rows(db, bystander)["wallet_transactions"] > 0
    with db.transaction():                                                                  # and for the victim alone it works
        db.execute("select set_config('dawat.deleting_account', %s, true)", (str(victim),))
        db.execute("delete from public.wallet_transactions where user_id = %s", (victim,))
    assert wallet_rows(db, victim)["wallet_transactions"] == 0 and wallet_rows(db, bystander)["wallet_transactions"] > 0


@pytest.mark.parametrize("setting", [None, "00000000-0000-0000-0000-000000000001"])
def test_truncate_is_refused_even_with_the_allowance_open(db, setting):
    """A separate connection (the test transaction has deferred events pending, and Postgres refuses TRUNCATE before our trigger runs
    then), rolled back whatever happens. One account deletion must never be able to wipe everyone's ledger."""
    with psycopg.connect(config.DATABASE_URL, options=TEST_TIMEOUTS, **CONNECT_KWARGS) as other:
        try:
            if setting:
                other.execute("select set_config('dawat.deleting_account', %s, true)", (setting,))
            with pytest.raises(psycopg.errors.CheckViolation, match="append-only"):
                other.execute("truncate public.wallet_transactions")
        finally:
            other.rollback()


@pytest.mark.parametrize("name", ["orders", "payment_attempts"])
def test_a_missing_delete_line_fails_loudly_and_changes_nothing(db, victim, monkeypatch, name):
    """If a delete statement is ever removed the delete stops with an error and rolls back; it never reports a count of 0. For these two
    tables the foreign keys fail first (the carts delete is refused); the count lookup is a second layer with no default."""
    before = snapshot(db, victim)
    monkeypatch.setattr(account, "_DELETES", tuple(q for q in account._DELETES if f"public.{name} " not in q))
    admin, commits = FakeAdmin(), []
    with pytest.raises((KeyError, psycopg.errors.ForeignKeyViolation)):
        delete_account(db, victim, "DELETE", admin, commit=lambda: commits.append(1))
    assert admin.calls == [] and commits == [] and snapshot(db, victim) == before


def test_the_setting_is_gone_after_the_delete(db, victim):
    assert delete_account(db, victim, "DELETE", DbAdmin(db))["status"] == "deleted"
    # set_config(..., true) is transaction-local: in the real route the commit clears it; here it is cleared when the savepoint ends
    # because the delete ran inside one, but a fresh read must not show another account's id as "being deleted"
    assert db.execute("select current_setting('dawat.deleting_account', true) as v").fetchone()["v"] in (None, "", str(victim))


def test_only_the_account_delete_ever_sets_the_allowance():
    hits = sorted(str(p.relative_to(APP)).replace("\\", "/") for p in APP.rglob("*.py") if "deleting_account" in p.read_text(encoding="utf-8"))
    assert hits == ["tools/account.py"], hits


# ── a half-failed delete leaves nothing broken ────────────────────────────────────────────────────────────────────

def test_when_the_login_cannot_be_deleted_the_data_is_gone_the_profile_stays_and_a_retry_works(db, victim, bystander):
    other = snapshot(db, bystander)
    broken = FakeAdmin(AuthAdminError("could not reach Supabase Auth (URLError)"))
    res = delete_account(db, victim, "DELETE", broken)
    assert res["status"] == "login_not_deleted" and "data has been deleted" in res["message"] and "try again" in res["message"]
    assert broken.calls == [victim]
    assert leftovers(db, victim) == {"users": 1}                                          # only the profile row is left
    assert db.execute("select count(*) as n from auth.users where id = %s", (victim,)).fetchone()["n"] == 1   # the login too
    assert snapshot(db, bystander) == other
    assert delete_account(db, victim, "DELETE", DbAdmin(db))["status"] == "deleted"        # the retry goes through
    assert leftovers(db, victim) == {} and snapshot(db, bystander) == other


def test_when_the_database_fails_midway_nothing_is_deleted_nothing_is_committed_and_the_login_is_never_asked(db, victim):
    before = snapshot(db, victim)
    db.execute("""create function public.block_user_delete() returns trigger language plpgsql as
                  $$ begin raise exception 'planted failure'; end $$""")
    db.execute("create trigger block_user_delete before delete on public.addresses for each row execute function public.block_user_delete()")
    admin, commits = FakeAdmin(), []
    with pytest.raises(psycopg.errors.RaiseException):
        delete_account(db, victim, "DELETE", admin, commit=lambda: commits.append(1))
    db.execute("drop trigger block_user_delete on public.addresses")
    assert admin.calls == [] and commits == [] and snapshot(db, victim) == before           # the orders and payments came back too


def test_a_table_the_delete_missed_makes_it_refuse_and_roll_back(db, victim, monkeypatch):
    before = snapshot(db, victim)
    monkeypatch.setitem(USER_TABLES, "a_table_nobody_deletes", "select 1 as n where %s is not null")             # always "has a row left"
    admin, commits = FakeAdmin(), []
    with pytest.raises(RuntimeError, match="left rows behind"):
        delete_account(db, victim, "DELETE", admin, commit=lambda: commits.append(1))
    assert admin.calls == [] and commits == [] and snapshot(db, victim) == before


def test_a_login_that_was_already_gone_counts_as_deleted(db, victim):
    res = delete_account(db, victim, "DELETE", FakeAdmin("not_found"))
    assert res["status"] == "deleted" and res["deleted"]["login"] == 0 and leftovers(db, victim) == {}


def test_the_local_login_table_reports_an_already_missing_login_as_not_found(db, victim):
    class GoneTwice(DbAdmin):                       # the login row is removed just before our own delete looks for it
        def delete_user(self, user_id):
            super().delete_user(user_id)
            return super().delete_user(user_id)
    res = delete_account(db, victim, "DELETE", GoneTwice(db))
    assert res["status"] == "deleted" and res["deleted"]["login"] == 0 and leftovers(db, victim) == {}


def test_deleting_twice_is_harmless(db, victim, bystander):
    other = snapshot(db, bystander)
    assert delete_account(db, victim, "DELETE", DbAdmin(db))["status"] == "deleted"
    again = delete_account(db, victim, "DELETE", FakeAdmin("not_found"))
    assert again["status"] == "deleted" and again["deleted"] == {"payment_attempts": 0, "orders": 0, "profile": 0, "login": 0}
    assert snapshot(db, bystander) == other


def test_the_data_is_committed_before_the_login_is_asked_for_and_never_after_a_failed_data_phase(db, victim):
    order = []

    class Spy(FakeAdmin):
        def delete_user(self, user_id):
            order.append("login")
            return super().delete_user(user_id)
    delete_account(db, victim, "DELETE", Spy("deleted"), commit=lambda: order.append("commit"))
    assert order == ["commit", "login"]


def test_an_account_with_only_a_login_left_can_still_be_deleted(db, users):  # noqa: F811
    """The retry case after a half-finished delete where even the profile row is gone."""
    uid = uuid.uuid4()
    db.execute("insert into auth.users (id) values (%s)", (uid,))
    admin = DbAdmin(db)
    res = delete_account(db, uid, "DELETE", admin)
    assert res["status"] == "deleted" and admin.calls == [uid] and res["deleted"]["login"] == 1 and res["deleted"]["profile"] == 0
    assert db.execute("select count(*) as n from auth.users where id = %s", (uid,)).fetchone()["n"] == 0


def test_a_running_chat_turn_is_waited_for_not_raced(db, victim):
    """A chat turn holds the user's advisory lock; the delete asks for the same one, so it waits (here: until the
    test database's 5 s lock timeout) instead of deleting under a running turn."""
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as other:
        with store.user_turn_lock(other, victim):
            with pytest.raises(psycopg.errors.LockNotAvailable):
                delete_account(db, victim, "DELETE", FakeAdmin())
    assert leftovers(db, victim)                                                              # nothing went


# ── completeness: every table that can hold a user's rows is covered ──────────────────────────────────────────────

def test_the_delete_covers_every_table_that_holds_a_users_rows(db):
    direct = {r["table_name"] for r in db.execute(
        "select table_name from information_schema.columns where table_schema = 'public' and column_name = 'user_id'").fetchall()}
    owned, frontier = set(direct), set(direct)
    while frontier:                                                    # tables that hang off an owned table by a foreign key
        rows = db.execute("""select distinct c.conrelid::regclass::text as child from pg_constraint c
                             where c.contype = 'f' and c.confrelid::regclass::text = any(%s)""",
                          ([f"public.{t}" for t in frontier] + list(frontier),)).fetchall()
        children = {r["child"].replace("public.", "").strip('"') for r in rows} - owned
        owned |= children
        frontier = children
    owned = {t for t in owned if not t.startswith("pg_")}
    assert {"wallets", "wallet_topups", "wallet_transactions"} <= owned           # the scan really finds the wallet tables (W8, no allowance)
    assert owned <= set(USER_TABLES), f"tables that can hold a user's rows but are not covered: {owned - set(USER_TABLES)}"


# ── the route ─────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def api(db, verifier, make_token):
    app.dependency_overrides[get_verifier] = lambda: verifier

    def test_db():
        yield db
    app.dependency_overrides[get_conn] = test_db
    app.dependency_overrides[committer_dep] = lambda: (lambda: None)        # the test transaction is never committed
    return make_token


def bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


@contextmanager
def with_admin(admin):
    app.dependency_overrides[auth_admin_dep] = lambda: admin
    try:
        yield admin
    finally:
        app.dependency_overrides.pop(auth_admin_dep, None)


def test_a_signed_in_user_deletes_their_own_account_and_the_token_stops_working(api, db, victim, bystander):
    tok = api(victim)
    other = snapshot(db, bystander)
    with with_admin(DbAdmin(db)) as admin:
        r = client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer(tok))
    assert r.status_code == 200 and r.json()["status"] == "deleted" and admin.calls == [victim]
    assert leftovers(db, victim) == {} and snapshot(db, bystander) == other
    again = client.get("/me", headers=bearer(tok))                      # the old token is still unexpired...
    assert again.status_code == 401 and "no longer exists" in again.json()["detail"]
    assert leftovers(db, victim) == {}                                    # ...and cannot bring the profile back


def test_the_route_commits_between_the_data_and_the_login_and_uses_the_connections_own_commit(api, db, victim):
    order = []
    app.dependency_overrides[committer_dep] = lambda: (lambda: order.append("commit"))

    class Spy(DbAdmin):
        def delete_user(self, user_id):
            order.append("login")
            return super().delete_user(user_id)
    with with_admin(Spy(db)):
        r = client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer(api(victim)))
    assert r.status_code == 200 and order == ["commit", "login"]
    assert committer_dep(db) == db.commit                                  # the real dependency hands over conn.commit


def test_no_token_means_no_delete(api, db, victim):
    before = snapshot(db, victim)
    with with_admin(FakeAdmin()) as admin:
        assert client.post("/me/delete", json={"confirm": "DELETE"}).status_code == 401
        assert client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer("not-a-token")).status_code == 401
    assert admin.calls == [] and snapshot(db, victim) == before


def test_one_user_cannot_delete_another_by_any_means(api, db, victim, bystander):
    """The id never comes from the request: a body field, a query string, a path or a header is ignored or refused."""
    tok_b = api(bystander)
    before_v = snapshot(db, victim)
    with with_admin(FakeAdmin()) as admin:
        r1 = client.post("/me/delete", json={"confirm": "DELETE", "user_id": str(victim)}, headers=bearer(tok_b))
        r3 = client.post(f"/me/{victim}/delete", json={"confirm": "DELETE"}, headers=bearer(tok_b))
        r2 = client.post(f"/me/delete?user_id={victim}", json={"confirm": "DELETE"}, headers={**bearer(tok_b), "X-User-Id": str(victim)})
    assert r1.status_code == 422 and r3.status_code in (404, 405)
    assert r2.status_code == 200 and admin.calls == [bystander]          # it reached only the CALLER'S own account, whatever else was sent
    assert snapshot(db, victim) == before_v


def test_the_route_refuses_extra_fields_and_wrong_shapes(api, db, victim):
    tok = api(victim)
    before = snapshot(db, victim)
    with with_admin(FakeAdmin()) as admin:
        for body in ({}, {"confirm": 1}, {"confirm": None}, {"confirm": "DELETE", "x": 1}, {"confirm": ["DELETE"]}, "DELETE"):
            assert client.post("/me/delete", json=body, headers=bearer(tok)).status_code == 422
        assert client.post("/me/delete", content="not json", headers={**bearer(tok), "content-type": "application/json"}).status_code == 422
    assert admin.calls == [] and snapshot(db, victim) == before


def test_the_wrong_word_is_a_422_that_touches_nothing(api, db, victim):
    before = snapshot(db, victim)
    with with_admin(FakeAdmin()) as admin:
        r = client.post("/me/delete", json={"confirm": "delete"}, headers=bearer(api(victim)))
    assert r.status_code == 422 and r.json()["status"] == "invalid_input" and admin.calls == [] and snapshot(db, victim) == before


def test_a_demo_account_gets_403(api, db, users):  # noqa: F811
    before = snapshot(db, users["priya"])
    with with_admin(FakeAdmin()) as admin:
        r = client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer(api(users["priya"])))
    assert r.status_code == 403 and r.json()["status"] == "demo_account" and admin.calls == [] and snapshot(db, users["priya"]) == before


def test_a_login_failure_is_a_502_the_data_is_gone_and_the_user_can_retry(api, db, victim):
    tok = api(victim)
    with with_admin(FakeAdmin(AuthAdminError("HTTP 500"))):
        r = client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer(tok))
    assert r.status_code == 502 and r.json()["status"] == "login_not_deleted" and "data has been deleted" in r.json()["message"]
    assert leftovers(db, victim) == {"users": 1}
    assert client.get("/me", headers=bearer(tok)).status_code == 200                      # the login still exists, so still signed in
    with with_admin(DbAdmin(db)):
        assert client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer(tok)).status_code == 200
    assert leftovers(db, victim) == {}


def test_when_deleting_is_not_set_up_the_answer_is_503_and_nothing_is_deleted(api, db, victim, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", None)
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", None)
    monkeypatch.setattr(auth_admin.devauth, "enabled", lambda: False)
    before = snapshot(db, victim)
    r = client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer(api(victim)))
    assert r.status_code == 503 and "Nothing was deleted" in r.json()["detail"] and snapshot(db, victim) == before


def test_the_response_never_contains_the_key_or_internals(api, db, victim, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", SECRET_KEY)
    with with_admin(FakeAdmin(AuthAdminError(f"internal detail {SECRET_KEY}"))):
        r = client.post("/me/delete", json={"confirm": "DELETE"}, headers=bearer(api(victim)))
    assert SECRET_KEY not in r.text and "internal detail" not in r.text


# ── choosing the login service ───────────────────────────────────────────────────────────────────────────────────

def test_the_local_login_table_is_used_only_in_local_dev_mode(db, monkeypatch):
    monkeypatch.setattr(auth_admin.devauth, "enabled", lambda: True)
    assert isinstance(make_auth_admin(db), LocalAuthAdmin)
    monkeypatch.setattr(auth_admin.devauth, "enabled", lambda: False)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", SECRET_KEY)
    assert isinstance(make_auth_admin(db), SupabaseAuthAdmin)


@pytest.mark.parametrize("url, key", [(None, SECRET_KEY), ("https://x.supabase.co", None), (None, None)])
def test_missing_settings_are_refused_never_defaulted(db, monkeypatch, url, key):
    monkeypatch.setattr(auth_admin.devauth, "enabled", lambda: False)
    monkeypatch.setattr(config, "SUPABASE_URL", url)
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", key)
    with pytest.raises(AuthAdminUnavailable):
        make_auth_admin(db)


# ── the Supabase call, against a fake server ─────────────────────────────────────────────────────────────────────

class _Server:
    def __init__(self, status=200, delay=0.0):
        outer = self
        self.requests = []
        self.status, self.delay = status, delay

        class H(BaseHTTPRequestHandler):
            def do_DELETE(self):                                           # noqa: N802
                outer.requests.append({"method": "DELETE", "path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}})
                if outer.delay:
                    import time
                    time.sleep(outer.delay)
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a):
                pass
        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def server():
    made = []

    def make(**kw):
        s = _Server(**kw)
        made.append(s)
        return s
    yield make
    for s in made:
        s.close()


UID = uuid.UUID("11111111-2222-3333-4444-555555555555")


def test_the_request_is_a_delete_to_the_admin_path_with_the_key_in_apikey_only(server):
    s = server()
    assert SupabaseAuthAdmin(s.url, SECRET_KEY).delete_user(UID) == "deleted"
    (req,) = s.requests
    assert req["method"] == "DELETE" and req["path"] == f"/auth/v1/admin/users/{UID}"
    assert req["headers"]["apikey"] == SECRET_KEY
    assert "authorization" not in req["headers"]                          # sb_secret_ keys are not JWTs: never a bearer token


def test_a_legacy_jwt_service_key_is_also_sent_as_a_bearer(server):
    s = server()
    jwt_like = "eyJ" + "hbGciOiJIUzI1NiJ9.e30.abc"
    SupabaseAuthAdmin(s.url, jwt_like).delete_user(UID)
    assert s.requests[0]["headers"]["apikey"] == jwt_like and s.requests[0]["headers"]["authorization"] == f"Bearer {jwt_like}"


def test_404_means_already_gone(server):
    assert SupabaseAuthAdmin(server(status=404).url, SECRET_KEY).delete_user(UID) == "not_found"


@pytest.mark.parametrize("status", [400, 401, 403, 429, 500, 502, 503])
def test_any_other_answer_is_a_failure_and_never_mentions_the_key(server, status, caplog):
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(AuthAdminError) as e:
            SupabaseAuthAdmin(server(status=status).url, SECRET_KEY).delete_user(UID)
    assert str(status) in str(e.value) and SECRET_KEY not in str(e.value) and SECRET_KEY not in caplog.text


@pytest.mark.parametrize("status", [201, 202, 204])
def test_only_a_200_counts_as_deleted(server, status):
    with pytest.raises(AuthAdminError):
        SupabaseAuthAdmin(server(status=status).url, SECRET_KEY).delete_user(UID)


def test_an_unreachable_server_and_a_slow_one_are_failures(server, monkeypatch):
    with pytest.raises(AuthAdminError) as e:
        SupabaseAuthAdmin("http://127.0.0.1:9", SECRET_KEY).delete_user(UID)             # nothing listens on port 9
    assert SECRET_KEY not in str(e.value)
    monkeypatch.setattr(auth_admin, "TIMEOUT_S", 0.3)
    with pytest.raises(AuthAdminError):
        SupabaseAuthAdmin(server(delay=1.5).url, SECRET_KEY).delete_user(UID)


# ── where the key may live ───────────────────────────────────────────────────────────────────────────────────────

def test_only_config_and_auth_admin_touch_the_secret_key():
    readers = [p.relative_to(APP).as_posix() for p in APP.rglob("*.py") if re.search(r"SUPABASE_SECRET_KEY", p.read_text(encoding="utf-8"))]
    assert sorted(readers) == ["auth_admin.py", "config.py"]
    other_users = [p.relative_to(APP).as_posix() for p in APP.rglob("*.py")
                   if p.name != "config.py" and re.search(r"config\.SUPABASE_SECRET_KEY", p.read_text(encoding="utf-8"))]
    assert other_users == ["auth_admin.py"]


def test_the_key_is_not_in_the_mobile_app():
    mobile = APP.parents[2] / "mobile"
    hits = [str(p) for p in (mobile / "src").rglob("*") if p.is_file() and p.suffix in {".ts", ".tsx", ".js", ".json"}
            and re.search(r"SUPABASE_SECRET|sb_secret_|service_role", p.read_text(encoding="utf-8", errors="ignore"), re.I)]
    assert hits == []


def test_the_delete_code_never_logs_or_returns_a_key_variable():
    src = (APP / "auth_admin.py").read_text(encoding="utf-8")
    for line in src.splitlines():
        if re.search(r"log\.|logger|print\(|raise .*Error\(|return \{", line):
            assert "self._key" not in line and "secret_key" not in line.replace("def __init__", ""), line
    assert "account" not in {m for m in dir(account) if "key" in m.lower()}
