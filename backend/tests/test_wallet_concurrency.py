"""W2 (D-104): the wallet against TWO OR MORE REAL CONNECTIONS (money code: no double spend, no double credit).

One-connection tests cannot show a race: each thread here opens its own connection, takes a barrier so they start together,
runs one wallet call in its own transaction and commits. The rows are really COMMITTED into the local test database, so each
test removes its user afterwards (the ledger goes with the account; local database only, D-052).
Planted bugs: mutants_wallet_ledger.py (a version of the code without the lock must fail these)."""

import hashlib
import threading
import time
import uuid

import psycopg
import pytest

from app import config
from app.db import CONNECT_KWARGS
from app.payments import simulated
from app.tools import cancel, payments, topups, tracking, wallet, wallet_pay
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
        assert row is not None and row["display_name"].startswith("Wallet Race") and not row["is_demo"], \
        f"refusing to delete {uid}: not a wallet-race test user"
        c.execute("delete from public.payment_attempts where user_id = %s", (uid,))
        c.execute("delete from public.orders where user_id = %s", (uid,))          # before the carts they point at (W5)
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


# ═══ W3: top-ups ═════════════════════════════════════════════════════════════════════════════════════════════
@pytest.fixture
def simulated_gateway(monkeypatch):
    monkeypatch.setattr(config, "PAYMENT_GATEWAY", "simulated")
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", None)
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", None)
    monkeypatch.setattr(config, "PAYMENT_SIM_SECRET", hashlib.sha256(b"dawat-race-test").hexdigest())


def open_topup(uid, amount):
    with connect(autocommit=True) as c:
        res = topups.start_topup(c, uid, amount)
    assert res["status"] == "ok", res
    return res["razorpay_order_id"]


def signed(order_id, payment_id):
    return order_id, payment_id, simulated.sign(order_id, payment_id)


def test_two_parallel_verifies_of_one_top_up_credit_once(owner, simulated_gateway):
    for i in range(ROUNDS):
        before = check(owner)[0]
        args = signed(open_topup(owner, 400 + i), f"pay_TEST_{i:012d}")
        res = race([lambda conn: topups.verify_topup(conn, owner, *args)] * 3)
        assert statuses(res) == ["already_paid", "already_paid", "ok"]
        assert check(owner)[0] == before + 400 + i and check(owner)[1] == []


def test_the_same_payment_on_two_users_top_ups_credits_one_of_them(two_owners, simulated_gateway):
    a, b = two_owners
    for i in range(ROUNDS):
        pay = f"pay_TEST_{i + 50:012d}"
        oa, ob = open_topup(a, 500), open_topup(b, 500)
        res = race([lambda conn: topups.verify_topup(conn, a, *signed(oa, pay)), lambda conn: topups.verify_topup(conn, b, *signed(ob, pay))])
        assert statuses(res) == ["conflict", "ok"]
    assert check(a)[0] + check(b)[0] == 500 * ROUNDS


def test_parallel_starts_never_pass_five_a_day(owner, simulated_gateway):
    res = race([lambda conn, i=i: topups.start_topup(conn, owner, 100 + i * 100) for i in range(8)])
    assert statuses(res).count("ok") == 5 and statuses(res).count("topup_limit") == 3
    with connect(autocommit=True) as c:
        assert c.execute("select count(*)::int as n from public.wallet_topups where user_id = %s", (owner,)).fetchone()["n"] == 5


def test_parallel_starts_of_the_same_amount_open_one_top_up(owner, simulated_gateway):
    res = race([lambda conn: topups.start_topup(conn, owner, 300)] * 4)
    assert len({r["razorpay_order_id"] for r in res}) == 1 and sorted(r["reused"] for r in res) == [False, True, True, True]


def test_two_top_ups_racing_for_the_last_room_only_one_fits(owner, simulated_gateway):
    fund(owner, 9000)
    orders = [open_topup(owner, 600)]
    with connect(autocommit=True) as c:                       # a second top-up for the same room, opened before the first is paid
        c.execute("update public.wallet_topups set status = 'created' where razorpay_order_id = %s", (orders[0],))
        c.execute("""insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, 'order_TESTsecond', 600)""", (owner,))
    orders.append("order_TESTsecond")
    res = race([lambda conn, o=o, i=i: topups.verify_topup(conn, owner, *signed(o, f"pay_TEST_{i + 80:012d}")) for i, o in enumerate(orders)])
    assert statuses(res) == ["ok", "wallet_limit"]
    assert check(owner)[:2] == (9600, [])


# ═══ W5: cancelling ══════════════════════════════════════════════════════════════════════════════════════════
def make_paid_order(uid, age_s=0.0):
    """One committed, PAID order for a wallet-race user, built with the same rows the tools write (raw SQL, one transaction)."""
    with connect() as c:
        item = c.execute("""select m.item_id, d.name, m.price, d.is_veg, b.branch_id from public.menu_items m
                            join public.dishes d using (dish_id) join public.branches b using (restaurant_id) where m.is_available and b.open_for_demo
                            order by m.item_id limit 1""").fetchone()
        area = c.execute("select area_id from public.areas order by area_id limit 1").fetchone()["area_id"]
        cart = c.execute("insert into public.carts (user_id, status) values (%s, 'open') returning cart_id", (uid,)).fetchone()["cart_id"]
        c.execute("insert into public.cart_items (cart_id, item_id, branch_id, qty) values (%s, %s, %s, 1)", (cart, item["item_id"], item["branch_id"]))
        c.execute("update public.carts set status = 'confirmed', confirmed_at = now(), confirmed_quote = %s, confirmed_total = %s where cart_id = %s",
                  ("a" * 20, item["price"], cart))
        order = c.execute("""insert into public.orders (checkout_id, user_id, cart_id, branch_id, items_total, delivery_fee, taxes, grand_total,
                                                        delivery_area_id, delivery_lat, delivery_lon, payment_status, razorpay_order_id,
                                                        razorpay_payment_id, created_at)
                             values (%s, %s, %s, %s, %s, 0, 0, %s, %s, 17.40, 78.40, 'paid', 'order_TESTrace', %s, now() - make_interval(secs => %s))
                             returning order_id, grand_total""",
                          (uuid.uuid4(), uid, cart, item["branch_id"], item["price"], item["price"], area, f"pay_TEST_{uuid.uuid4().hex[:12]}",
                           age_s)).fetchone()
        c.execute("insert into public.order_items (order_id, item_id, dish_name, unit_price, qty, is_veg) values (%s, %s, %s, %s, 1, %s)",
                  (order["order_id"], item["item_id"], item["name"], item["price"], item["is_veg"]))
        c.execute("insert into public.order_status_events (order_id, status, created_at) values (%s, 'placed', now() - make_interval(secs => %s))",
                  (order["order_id"], age_s))
        c.execute("update public.carts set status = 'ordered' where cart_id = %s", (cart,))
    return order["order_id"], order["grand_total"]


def order_state(oid):
    with connect(autocommit=True) as c:
        o = c.execute("select status, payment_status from public.orders where order_id = %s", (oid,)).fetchone()
        n = c.execute("select count(*)::int as n from public.wallet_transactions where order_id = %s and kind = 'refund'", (oid,)).fetchone()["n"]
    return o["status"], o["payment_status"], n


def test_parallel_cancels_of_one_order_refund_once(owner):
    for _ in range(ROUNDS):
        oid, total = make_paid_order(owner)
        before = check(owner)[0]
        res = race([lambda conn: cancel.cancel_order(conn, owner, oid)] * 3)
        assert statuses(res) == ["ok", "ok-repeat", "ok-repeat"]
        assert order_state(oid) == ("cancelled", "refunded", 1) and check(owner)[0] == before + total and check(owner)[1] == []


CLOCK_RACE_OFFSETS = (0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.45, 0.6)        # seconds BEFORE the 135 s boundary the order is aged to
CLOCK_RACE_REPEATS = 3


def test_a_cancel_racing_the_clock_ends_in_exactly_one_consistent_state(owner):
    """The order turns Preparing at 135 s. Cancelling a hair before the boundary while the clock runs either cancels AND refunds
    (the cancel got the order lock first), or is too late and refunds nothing (the clock's Preparing was written first). Never a
    refunded order that kept moving, never a cancelled order without its refund. The order is aged to several offsets just under
    the boundary and the outcomes are COUNTED: the test fails if only one of them ever happens, because then it is not a race."""
    outcomes = {"cancelled": 0, "too_late": 0}
    for delta in CLOCK_RACE_OFFSETS * CLOCK_RACE_REPEATS:
        oid, total = make_paid_order(owner, age_s=tracking.CANCEL_BEFORE_S - delta)
        before = check(owner)[0]
        res = race([lambda conn: cancel.cancel_order(conn, owner, oid), lambda conn: tracking.advance(conn, owner, oid)])
        status, payment, refunds = order_state(oid)
        cancelled = status == "cancelled"
        assert (payment, refunds) == (("refunded", 1) if cancelled else ("paid", 0)), (status, payment, refunds, res[0])
        assert res[0]["status"] == ("ok" if cancelled else "not_cancellable"), res[0]
        assert check(owner)[0] == before + (total if cancelled else 0) and check(owner)[1] == []
        outcomes["cancelled" if cancelled else "too_late"] += 1
    print(f"cancel vs clock race outcomes: {outcomes}")
    assert outcomes["cancelled"] > 0 and outcomes["too_late"] > 0, outcomes


def test_a_cancel_of_someone_elses_order_does_nothing_even_in_a_race(two_owners):
    a, b = two_owners
    oid, _ = make_paid_order(a)
    res = race([lambda conn: cancel.cancel_order(conn, b, oid), lambda conn: cancel.cancel_order(conn, a, oid)])
    assert statuses(res) == ["not_found", "ok"] and order_state(oid) == ("cancelled", "refunded", 1) and check(b)[0] == 0


def test_a_cancel_racing_a_direct_refund_never_deadlocks(owner):
    """Every wallet call takes the wallet lock BEFORE the order row. A cancel that took the order first would deadlock with
    wallet.refund_order (which locks wallet, then order): the database kills one of them and the test sees an exception."""
    for _ in range(ROUNDS * 2):
        oid, total = make_paid_order(owner)
        res = race([lambda conn: cancel.cancel_order(conn, owner, oid), lambda conn: wallet.refund_order(conn, owner, oid)])
        assert res[0]["status"] == "ok" and res[1]["status"] in ("not_refundable", "ok")
        status, payment, refunds = order_state(oid)
        assert (status, payment, refunds) == ("cancelled", "refunded", 1) and check(owner)[1] == []


# ═══ W4: paying from the wallet ══════════════════════════════════════════════════════════════════════════════
def make_confirmed_cart(uid, two=True):
    """A committed, CONFIRMED cart for a wallet-race user, built with the real cart tools (own connection, autocommit)."""
    from app.tools.cart import add_to_cart, set_delivery, view_cart
    from app.tools.orders import confirm_cart
    from tests.test_orders import item
    with connect(autocommit=True) as c:
        first = set_delivery(c, uid, area="Madhapur")
        assert first["status"] == "ok", first
        assert add_to_cart(c, uid, *item(c, "Hi-Tech Bawarchi", "Chicken Dum Biryani", "madhapur"))["status"] == "ok"
        if two:
            assert add_to_cart(c, uid, *item(c, "Chick King", "Paneer Tikka Sandwich", "madhapur"))["status"] == "ok"
        cart = view_cart(c, uid)
        assert confirm_cart(c, uid, cart["cart_id"], cart["quote_id"], source="website")["status"] == "ok"
    return cart


def wallet_orders(uid):
    with connect(autocommit=True) as c:
        rows = c.execute("select checkout_id, payment_method, payment_status, grand_total from public.orders where user_id = %s", (uid,)).fetchall()
        debits = c.execute("select amount, checkout_id from public.wallet_transactions where user_id = %s and kind = 'order_payment'", (uid,)).fetchall()
    return rows, debits


def test_parallel_wallet_payments_of_one_cart_pay_once():
    for _ in range(ROUNDS):
        owner = make_user("Wallet Race")                                 # a fresh user per round: the ledger is append-only
        try:
            cart = make_confirmed_cart(owner)
            fund(owner, 2000)
            total = cart["grand_total"]
            res = race([lambda conn: wallet_pay.pay_with_wallet(conn, owner, cart["cart_id"], cart["quote_id"])] * 3)
            assert statuses(res) == ["already_placed", "already_placed", "ok"]
            orders, debits = wallet_orders(owner)
            assert len(orders) == 2 and len(debits) == 1 and debits[0]["amount"] == -total
            assert {o["checkout_id"] for o in orders} == {debits[0]["checkout_id"]}
            assert check(owner)[0] == 2000 - total and check(owner)[1] == []
        finally:
            remove_user(owner)


def test_a_wallet_payment_and_another_debit_cannot_both_spend_the_last_rupees():
    for _ in range(ROUNDS):
        owner = make_user("Wallet Race")
        try:
            cart = make_confirmed_cart(owner)
            total = cart["grand_total"]
            fund(owner, total + 50)                                      # enough for the cart OR a 100 debit, never both
            res = race([lambda conn: wallet_pay.pay_with_wallet(conn, owner, cart["cart_id"], cart["quote_id"]),
                        lambda conn: wallet.debit_order_payment(conn, owner, uuid.uuid4(), 100)])
            assert sorted(r["status"] for r in res) == ["insufficient_balance", "ok"], res
            orders, debits = wallet_orders(owner)
            balance, problems, _ = check(owner)
            assert problems == []
            if len(orders) == 2:                                         # the cart won: 50 left, the 100 debit was refused
                assert balance == 50 and [d["amount"] for d in debits] == [-total]
            else:                                                        # the 100 debit won: the cart was refused and is still confirmed
                assert orders == [] and balance == total - 50 and [d["amount"] for d in debits] == [-100]
        finally:
            remove_user(owner)


WALLET_TAP_DELAYS = (0.0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.45, 0.6)         # the wallet tap comes this many seconds after the card payment starts


def test_a_card_payment_and_a_wallet_payment_for_one_cart_make_exactly_one_set_of_orders(simulated_gateway):
    """The user taps the wallet button while a card payment of the same cart is finishing. One wins; the other is never charged
    or is refunded to the wallet. Lock order (cart, then wallet) means they cannot deadlock. The wallet tap is delayed by 0 to 0.6 s so
    that both outcomes happen; the winners are counted and the test fails if only one ever wins. The rules asserted hold for either."""
    winners = {"wallet": 0, "card_upi": 0}
    for delay in WALLET_TAP_DELAYS:
        owner = make_user("Wallet Race")
        try:
            cart = make_confirmed_cart(owner)
            fund(owner, 2000)
            with connect(autocommit=True) as c:
                started = payments.start_payment(c, owner, cart["cart_id"])
                assert started["status"] == "ok", started
                approved = payments.simulate_payment(c, owner, started["razorpay_order_id"], "success", "card", "4111 1111 1111 1111", None)
            res = race([lambda conn: (time.sleep(delay), wallet_pay.pay_with_wallet(conn, owner, cart["cart_id"], cart["quote_id"]))[1],
                        lambda conn: payments.verify_payment(conn, owner, started["razorpay_order_id"], approved["razorpay_payment_id"],
                                                             approved["razorpay_signature"])])
            orders, debits = wallet_orders(owner)
            assert len(orders) == 2 and len({o["checkout_id"] for o in orders}) == 1, (res, orders)
            method = {o["payment_method"] for o in orders}
            assert len(method) == 1 and len(debits) == (1 if method == {"wallet"} else 0), (method, debits)
            assert check(owner)[0] == 2000 and check(owner)[1] == []     # wallet won: the debit, then the card payment refunded; card won: no change
            winners[next(iter(method))] += 1
        finally:
            remove_user(owner)
    print(f"card vs wallet race winners: {winners}")
    assert winners["wallet"] > 0 and winners["card_upi"] > 0, winners      # both outcomes were really exercised


DEADLOCK_DELAYS = tuple(i * 0.004 for i in range(12)) * 2                # the wallet tap comes 0 to 44 ms after the card verify starts (the window is a few ms)


def test_a_card_payment_that_turns_into_a_refund_never_deadlocks_with_a_wallet_payment(simulated_gateway):
    """The hard lock-order case. A card payment was opened for the cart's FIRST summary; the user then edited the cart and
    confirmed it again (a new quote); now the old card payment finishes (it can only become a refund: it takes the CART lock, then
    the WALLET lock to credit the refund) while the user taps Pay from wallet for the new summary (cart lock, then wallet lock).
    Both take the cart first, so they queue instead of deadlocking. A wallet payment that took the wallet first would deadlock here."""
    from app.tools.cart import remove_from_cart, view_cart
    from app.tools.orders import confirm_cart
    for delay in DEADLOCK_DELAYS:
        owner = make_user("Wallet Race")
        try:
            first = make_confirmed_cart(owner)
            fund(owner, 3000)
            with connect(autocommit=True) as c:
                started = payments.start_payment(c, owner, first["cart_id"])
                approved = payments.simulate_payment(c, owner, started["razorpay_order_id"], "success", "card", "4111 1111 1111 1111", None)
                dropped = first["branches"][0]["items"][0]["item_id"]
                assert remove_from_cart(c, owner, dropped)["status"] == "ok"
                second = view_cart(c, owner)
                assert confirm_cart(c, owner, second["cart_id"], second["quote_id"], source="website")["status"] == "ok"
            assert second["quote_id"] != first["quote_id"]
            res = race([lambda conn: payments.verify_payment(conn, owner, started["razorpay_order_id"], approved["razorpay_payment_id"],
                                                             approved["razorpay_signature"]),
                        lambda conn: (time.sleep(delay), wallet_pay.pay_with_wallet(conn, owner, second["cart_id"], second["quote_id"]))[1]])
            assert res[0]["status"] == "needs_refund" and res[0]["refunded_to_wallet"] is True, res[0]
            assert res[1]["status"] == "ok", res[1]
            balance, problems, _ = check(owner)
            assert problems == [] and balance == 3000 - second["grand_total"] + first["grand_total"]
        finally:
            remove_user(owner)


# ═══ W8: deleting an account that owns a wallet, with REAL commits ═══════════════════════════════════════════════
class _LoginAdmin:
    """Stands in for Supabase Auth: says "deleted" and records the call. The data phase before it is the real one."""
    def __init__(self):
        self.calls = []

    def delete_user(self, user_id):
        self.calls.append(user_id)
        return "deleted"


def test_deleting_an_account_with_a_wallet_commits_cleanly_and_leaves_no_allowance_behind():
    """The production order: the data is deleted and COMMITTED while the profile row still exists (the login goes afterwards).
    The ledger rows point at orders and payment attempts through checks made at commit, and the allowance setting must be gone with
    the commit so the same connection can no longer delete anybody's ledger."""
    from app.tools.account import delete_account, leftovers
    victim, other = make_user("Wallet Race A"), make_user("Wallet Race B")
    admin = _LoginAdmin()
    try:
        cart = make_confirmed_cart(victim)
        fund(victim, 2000)
        with connect(autocommit=True) as c:                                      # a wallet-paid order, cancelled and refunded
            paid = wallet_pay.pay_with_wallet(c, victim, cart["cart_id"], cart["quote_id"])
            assert paid["status"] == "ok", paid
            assert cancel.cancel_order(c, victim, paid["orders"][0]["order_id"])["status"] == "ok"
            c.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, %s, 200)", (victim, f"order_w8{victim.hex[:10]}"))
        fund(other, 500)
        other_before = check(other)
        with connect() as c:                                                     # a normal transaction: commit() is a real commit
            res = delete_account(c, victim, "DELETE", admin, commit=c.commit)
            assert res["status"] == "deleted" and admin.calls == [victim], res
            c.commit()
            left = c.execute("select current_setting('dawat.deleting_account', true) as v").fetchone()["v"]
            assert left in (None, ""), f"the allowance survived the commit: {left!r}"
            with pytest.raises(psycopg.errors.CheckViolation):                   # so this connection can no longer delete a ledger row
                c.execute("delete from public.wallet_transactions where user_id = %s", (other,))
            c.rollback()
        with connect(autocommit=True) as c:
            assert leftovers(c, victim) == {}
            for t in ("wallets", "wallet_topups", "wallet_transactions"):
                assert c.execute(f"select count(*) as n from public.{t} where user_id = %s", (victim,)).fetchone()["n"] == 0
        assert check(other) == other_before and check(other)[1] == []           # nobody else's wallet moved
    finally:
        with connect(autocommit=True) as c:
            c.execute("delete from auth.users where id = %s", (victim,))
        remove_user(other)
