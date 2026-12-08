"""W2 (D-104): the wallet against TWO OR MORE REAL CONNECTIONS (money code: no double spend, no double credit).

One-connection tests cannot show a race: each thread here opens its own connection, takes a barrier so they start together,
runs one wallet call in its own transaction and commits. The rows are really COMMITTED into the local test database, so each
test removes its user afterwards (the ledger goes with the account; local database only, D-052).
Planted bugs: mutants_wallet_ledger.py (a version of the code without the lock must fail these)."""

import threading
import uuid

import psycopg
import pytest

from app import config
from app.db import CONNECT_KWARGS
from app.tools import wallet
from app.tools.users import ensure_user

OPTIONS = "-c lock_timeout=8000 -c statement_timeout=30000"
ROUNDS = 4                                   # every race is repeated: a lock that is only sometimes missing still shows


def connect(**kw):
    return psycopg.connect(config.DATABASE_URL, options=OPTIONS, **CONNECT_KWARGS, **kw)


def make_user(name):
    uid = uuid.uuid4()
    with connect(autocommit=True) as c:
        c.execute("insert into auth.users (id) values (%s)", (uid,))
        assert ensure_user(c, uid, name) is not None
    return uid


def remove_user(uid):
    with connect() as c:                                     # ONE transaction: the ledger's foreign keys are checked at commit
        # Guard (Saif, 2026-12-08): delete only a user THIS test created. Anything else aborts and nothing is removed.
        row = c.execute("select display_name, is_demo from public.users where user_id = %s", (uid,)).fetchone()
        assert row is not None and row["display_name"].startswith("Wallet Race") and not row["is_demo"],             f"refusing to delete {uid}: not a wallet-race test user"
        c.execute("delete from public.payment_attempts where user_id = %s", (uid,))
        c.execute("delete from public.carts where user_id = %s", (uid,))
        c.execute("delete from public.users where user_id = %s", (uid,))
        c.execute("delete from auth.users where id = %s", (uid,))


@pytest.fixture
def owner():
    uid = make_user("Wallet Race")
    try:
        yield uid
    finally:
        remove_user(uid)


@pytest.fixture
def two_owners():
    a, b = make_user("Wallet Race A"), make_user("Wallet Race B")
    try:
        yield a, b
    finally:
        remove_user(a)
        remove_user(b)


def race(calls):
    """Run every call (a function taking a connection) on its own connection and transaction, all released together."""
    barrier = threading.Barrier(len(calls))
    results = [None] * len(calls)

    def worker(i, call):
        try:
            with connect() as conn:                      # leaving the block commits, or rolls back on an exception
                barrier.wait(timeout=10)
                results[i] = call(conn)
        except BaseException as error:                   # a lock timeout or a database refusal is a failure of the test
            results[i] = error

    threads = [threading.Thread(target=worker, args=(i, c)) for i, c in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    errors = [r for r in results if isinstance(r, BaseException) or r is None]
    assert not errors, errors
    return results


def check(uid):
    with connect(autocommit=True) as c:
        return wallet.balance(c, uid), wallet.ledger_problems(c, uid), c.execute(
            "select count(*) as n from public.wallet_transactions where user_id = %s", (uid,)).fetchone()["n"]


def fund(uid, amount):
    with connect(autocommit=True) as c:
        while amount > 0:
            step = min(amount, 5000)
            assert wallet.credit_topup(c, uid, step, f"pay_{uuid.uuid4().hex[:12]}")["status"] == "ok"
            amount -= step


def statuses(results):
    return sorted(r["status"] + ("-repeat" if r.get("repeat") else "") for r in results)


def test_two_parallel_payments_of_one_checkout_charge_once(owner):
    for _ in range(ROUNDS):
        fund(owner, 300)
        before = check(owner)[0]
        c = uuid.uuid4()
        res = race([lambda conn: wallet.debit_order_payment(conn, owner, c, 200)] * 2)
        assert statuses(res) == ["ok", "ok-repeat"]
        assert check(owner)[0] == before - 200


def test_two_parallel_payments_for_the_last_rupees_only_one_wins(owner):
    fund(owner, 100)
    res = race([lambda conn: wallet.debit_order_payment(conn, owner, uuid.uuid4(), 80),
                lambda conn: wallet.debit_order_payment(conn, owner, uuid.uuid4(), 80)])
    assert statuses(res) == ["insufficient_balance", "ok"]
    assert check(owner)[:2] == (20, [])


def test_many_parallel_payments_never_overspend(owner):
    fund(owner, 100)
    res = race([lambda conn: wallet.debit_order_payment(conn, owner, uuid.uuid4(), 30)] * 8)
    assert statuses(res).count("ok") == 3 and statuses(res).count("insufficient_balance") == 5
    assert check(owner)[:2] == (10, [])


def test_two_parallel_verifies_of_one_payment_credit_once(owner):
    for i in range(ROUNDS):
        before = check(owner)[0]
        p = f"pay_race_{i}"
        res = race([lambda conn: wallet.credit_topup(conn, owner, 400, p)] * 2)
        assert statuses(res) == ["ok", "ok-repeat"]
        assert check(owner)[0] == before + 400


def test_the_same_payment_arriving_for_two_users_credits_one_of_them(two_owners):
    a, b = two_owners
    for i in range(ROUNDS):
        p = f"pay_two_{i}"
        res = race([lambda conn: wallet.credit_topup(conn, a, 400, p), lambda conn: wallet.credit_topup(conn, b, 400, p)])
        assert statuses(res) == ["conflict", "ok"]
    assert check(a)[0] + check(b)[0] == 400 * ROUNDS


def test_parallel_top_ups_cannot_pass_the_maximum(owner):
    fund(owner, 9000)
    res = race([lambda conn, i=i: wallet.credit_topup(conn, owner, 600, f"pay_cap_{i}") for i in range(2)])
    assert statuses(res) == ["ok", "wallet_limit"]
    assert check(owner)[:2] == (9600, [])


def test_two_parallel_refunds_of_one_attempt_refund_once(owner):
    with connect(autocommit=True) as c:
        cart = c.execute("insert into public.carts (user_id, status) values (%s, 'abandoned') returning cart_id", (owner,)).fetchone()["cart_id"]
        attempt = c.execute("""insert into public.payment_attempts (user_id, cart_id, quote_id, amount, razorpay_order_id, razorpay_payment_id, status)
                               values (%s, %s, 'q', 250, 'order_race', 'pay_race', 'needs_refund') returning attempt_id""", (owner, cart)).fetchone()["attempt_id"]
    res = race([lambda conn: wallet.refund_attempt(conn, owner, attempt)] * 3)
    assert statuses(res) == ["ok", "ok-repeat", "ok-repeat"]
    assert check(owner)[:2] == (250, [])


def test_a_mix_of_parallel_credits_and_payments_ends_at_the_sum_of_what_succeeded(owner):
    fund(owner, 500)
    calls = [lambda conn, i=i: wallet.credit_topup(conn, owner, 200, f"pay_mix_{i}") for i in range(4)]
    calls += [lambda conn: wallet.debit_order_payment(conn, owner, uuid.uuid4(), 150) for _ in range(6)]
    res = race(calls)
    credits = sum(200 for r in res[:4] if r["status"] == "ok")
    debits = sum(150 for r in res[4:] if r["status"] == "ok")
    balance, problems, rows = check(owner)
    assert balance == 500 + credits - debits >= 0 and problems == []
    assert rows == 1 + sum(r["status"] == "ok" for r in res)


def test_a_payment_racing_a_demo_reset_keeps_the_chain_sound(owner):
    fund(owner, 700)
    race([lambda conn: wallet.debit_order_payment(conn, owner, uuid.uuid4(), 100), lambda conn: wallet.reset_demo_wallet(conn, owner)])
    balance, problems, _ = check(owner)
    assert problems == [] and balance in (900, 1000)


def test_a_failed_parallel_call_leaves_no_row_behind(owner):
    fund(owner, 100)
    res = race([lambda conn: wallet.debit_order_payment(conn, owner, uuid.uuid4(), 500)] * 3)
    assert statuses(res) == ["insufficient_balance"] * 3
    assert check(owner)[0] == 100 and check(owner)[2] == 1
