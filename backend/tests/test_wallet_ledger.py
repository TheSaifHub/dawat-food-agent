"""W2 (D-104): the wallet's ledger core, tools/wallet.py. MONEY CODE: full rigour. Local database only, rolled back.

Pinned here (each by a test that fails when the rule is broken; planted-bug run: mutants_wallet_ledger.py):
  · the balance is the sum of the ledger and is never stored; every row records the balance it left;
  · amounts are whole rupees (an int, not a bool, not a float, not a string), within the limits;
  · a payment credits once, a checkout is debited once, an order or an attempt is refunded once; a repeat moves nothing;
  · the balance never goes below zero and never above the maximum through a top-up; a refund may restore money that left;
  · a refund is the order's OWN total, only for the owner's cancelled paid order; another user's order is "not found";
  · a failed call writes nothing; any random sequence of operations agrees with a plain-Python model of the rules.
The concurrency tests (two real connections) are in test_wallet_concurrency.py."""

import uuid

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from app.tools import wallet
from app.tools.orders import place_order
from tests.test_orders import confirm, two_restaurant_cart, users  # noqa: F401 (fixtures by name)
from tests.test_wallet_schema import placed  # noqa: F401 (fixture by name)


@pytest.fixture
def user(users):
    return users["arjun"]


def pay(n=None):
    return f"pay_{uuid.uuid4().hex[:14]}" if n is None else f"pay_{n}"


def rows(db, user):
    return db.execute("select * from public.wallet_transactions where user_id = %s order by seq", (user,)).fetchall()


def fund(db, user, amount):
    """Fund with top-ups of at most 5,000 each."""
    while amount > 0:
        step = min(amount, wallet.MAX_TOPUP)
        assert wallet.credit_topup(db, user, step, pay())["status"] == "ok"
        amount -= step


# ─── balance ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_new_wallet_is_empty_and_has_no_stored_balance(db, user):
    assert wallet.balance(db, user) == 0 and rows(db, user) == []
    cols = {r["column_name"] for r in db.execute("select column_name from information_schema.columns where table_name in "
                                                 "('wallets', 'users') and table_schema = 'public'")}
    assert not {c for c in cols if "balance" in c}                          # nothing to update, nothing to drift


def test_the_balance_is_the_sum_of_the_ledger_and_each_row_records_it(db, user):
    wallet.credit_topup(db, user, 500, pay())
    wallet.debit_order_payment(db, user, uuid.uuid4(), 120)
    wallet.credit_topup(db, user, 200, pay())
    assert wallet.balance(db, user) == 580
    assert [r["balance_after"] for r in rows(db, user)] == [500, 380, 580]
    assert wallet.ledger_problems(db, user) == []


def test_balances_are_per_user(db, users):
    wallet.credit_topup(db, users["arjun"], 500, pay())
    wallet.credit_topup(db, users["family"], 300, pay())
    wallet.debit_order_payment(db, users["arjun"], uuid.uuid4(), 100)
    assert (wallet.balance(db, users["arjun"]), wallet.balance(db, users["family"]), wallet.balance(db, users["priya"])) == (400, 300, 0)


# ─── top-up ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_top_up_credits_exactly_the_amount(db, user):
    res = wallet.credit_topup(db, user, 250, "pay_A")
    assert res["status"] == "ok" and res["repeat"] is False and res["amount"] == 250 and res["balance"] == 250
    r = rows(db, user)[0]
    assert (r["kind"], r["amount"], r["razorpay_payment_id"], r["balance_after"]) == ("topup", 250, "pay_A", 250)


@pytest.mark.parametrize("amount", [wallet.MIN_TOPUP, wallet.MIN_TOPUP + 1, wallet.MAX_TOPUP - 1, wallet.MAX_TOPUP])
def test_the_top_up_limits_are_inclusive(db, user, amount):
    assert wallet.credit_topup(db, user, amount, pay())["status"] == "ok"


@pytest.mark.parametrize("amount", [wallet.MIN_TOPUP - 1, 0, -100, wallet.MAX_TOPUP + 1, 10**9, 100.0, 250.5, "250", None, True, False,
                                    float("nan"), float("inf"), [250], {"a": 1}])
def test_a_bad_amount_changes_nothing(db, user, amount):
    assert wallet.credit_topup(db, user, amount, pay())["status"] == "invalid_amount"
    assert rows(db, user) == [] and wallet.balance(db, user) == 0


@pytest.mark.parametrize("payment", ["", "   ", None, 5, b"pay"])
def test_a_top_up_needs_a_payment_id(db, user, payment):
    assert wallet.credit_topup(db, user, 200, payment)["status"] == "invalid_payment"
    assert rows(db, user) == []


def test_the_same_payment_credits_once(db, user):
    first = wallet.credit_topup(db, user, 300, "pay_X")
    again = wallet.credit_topup(db, user, 300, "pay_X")
    assert again == {"status": "ok", "repeat": True, "txn_id": first["txn_id"], "amount": 300, "balance": 300}
    assert len(rows(db, user)) == 1 and wallet.balance(db, user) == 300


def test_the_same_payment_with_another_amount_is_a_conflict_and_moves_nothing(db, user):
    wallet.credit_topup(db, user, 300, "pay_X")
    assert wallet.credit_topup(db, user, 400, "pay_X")["status"] == "conflict"
    assert wallet.balance(db, user) == 300 and len(rows(db, user)) == 1


def test_a_payment_already_credited_to_someone_else_is_a_conflict(db, users):
    wallet.credit_topup(db, users["arjun"], 300, "pay_X")
    assert wallet.credit_topup(db, users["family"], 300, "pay_X")["status"] == "conflict"
    assert wallet.balance(db, users["family"]) == 0 and wallet.balance(db, users["arjun"]) == 300


def test_a_top_up_that_would_pass_the_maximum_is_refused_and_moves_nothing(db, user):
    fund(db, user, wallet.MAX_BALANCE - 100)
    res = wallet.credit_topup(db, user, 101 if False else 200, pay())
    assert res["status"] == "wallet_limit" and res["balance"] == wallet.MAX_BALANCE - 100 and res["max_balance"] == wallet.MAX_BALANCE
    assert wallet.balance(db, user) == wallet.MAX_BALANCE - 100
    assert wallet.credit_topup(db, user, 100, pay())["status"] == "ok" and wallet.balance(db, user) == wallet.MAX_BALANCE   # exactly the maximum


# ─── paying ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_payment_takes_exactly_the_total(db, user):
    fund(db, user, 800)
    c = uuid.uuid4()
    res = wallet.debit_order_payment(db, user, c, 282)
    assert res["status"] == "ok" and res["repeat"] is False and res["amount"] == -282 and res["balance"] == 518
    r = rows(db, user)[-1]
    assert (r["kind"], r["amount"], r["checkout_id"], r["balance_after"]) == ("order_payment", -282, c, 518)


def test_a_payment_of_the_whole_balance_leaves_zero(db, user):
    fund(db, user, 300)
    assert wallet.debit_order_payment(db, user, uuid.uuid4(), 300)["balance"] == 0


def test_not_enough_money_changes_nothing_and_says_how_short(db, user):
    fund(db, user, 300)
    res = wallet.debit_order_payment(db, user, uuid.uuid4(), 301)
    assert (res["status"], res["balance"], res["total"], res["shortfall"]) == ("insufficient_balance", 300, 301, 1)
    assert wallet.balance(db, user) == 300 and len(rows(db, user)) == 1


def test_an_empty_wallet_cannot_pay(db, user):
    assert wallet.debit_order_payment(db, user, uuid.uuid4(), 1)["status"] == "insufficient_balance"
    assert rows(db, user) == []


@pytest.mark.parametrize("amount", [0, -1, -282, 1.5, 282.0, "282", None, True, float("nan")])
def test_a_bad_total_changes_nothing(db, user, amount):
    fund(db, user, 800)
    assert wallet.debit_order_payment(db, user, uuid.uuid4(), amount)["status"] == "invalid_amount"
    assert wallet.balance(db, user) == 800


@pytest.mark.parametrize("checkout", ["", "nope", None, 5, "1234"])
def test_a_bad_checkout_id_changes_nothing(db, user, checkout):
    fund(db, user, 800)
    assert wallet.debit_order_payment(db, user, checkout, 100)["status"] == "invalid_checkout"
    assert wallet.balance(db, user) == 800


def test_a_checkout_is_charged_once(db, user):
    fund(db, user, 800)
    c = uuid.uuid4()
    first = wallet.debit_order_payment(db, user, c, 282)
    again = wallet.debit_order_payment(db, user, str(c), 282)                 # a string id is the same checkout
    assert again == {"status": "ok", "repeat": True, "txn_id": first["txn_id"], "amount": -282, "balance": 518}
    assert wallet.balance(db, user) == 518


def test_a_checkout_asked_again_with_another_total_is_a_conflict(db, user):
    fund(db, user, 800)
    c = uuid.uuid4()
    wallet.debit_order_payment(db, user, c, 282)
    assert wallet.debit_order_payment(db, user, c, 100)["status"] == "conflict"
    assert wallet.balance(db, user) == 518


def test_another_users_checkout_cannot_be_paid_twice(db, users):
    fund(db, users["arjun"], 800)
    fund(db, users["family"], 800)
    c = uuid.uuid4()
    wallet.debit_order_payment(db, users["arjun"], c, 282)
    assert wallet.debit_order_payment(db, users["family"], c, 282)["status"] == "conflict"
    assert wallet.balance(db, users["family"]) == 800


def test_a_repeat_after_the_balance_dropped_still_answers_ok_and_charges_nothing(db, user):
    fund(db, user, 400)
    c = uuid.uuid4()
    wallet.debit_order_payment(db, user, c, 300)
    assert wallet.debit_order_payment(db, user, c, 300)["repeat"] is True            # 100 left, 300 asked again: not "insufficient"
    assert wallet.balance(db, user) == 100


# ─── refunds ────────────────────────────────────────────────────────────────────────────────────────────────────
def wallet_paid_orders(db, owner, checkout, orders, cancel=True, only=None):
    """Pay the checkout from the wallet, mark its orders wallet-paid, and cancel some or all (what W4 and W5 will do)."""
    total = db.execute("select sum(grand_total)::int as t from public.orders where checkout_id = %s", (checkout,)).fetchone()["t"]
    fund(db, owner, total)
    assert wallet.debit_order_payment(db, owner, checkout, total)["status"] == "ok"
    db.execute("update public.orders set payment_method = 'wallet', payment_status = 'paid' where checkout_id = %s", (checkout,))
    if cancel:
        db.execute("update public.orders set status = 'cancelled' where order_id = any(%s)", (only or orders,))
    return total


def grand(db, order):
    return db.execute("select grand_total from public.orders where order_id = %s", (order,)).fetchone()["grand_total"]


def test_a_cancelled_orders_own_total_goes_back(db, placed):
    owner, checkout, orders = placed
    total = wallet_paid_orders(db, owner, checkout, orders, only=[orders[0]])
    before = wallet.balance(db, owner)
    res = wallet.refund_order(db, owner, orders[0])
    assert res["status"] == "ok" and res["repeat"] is False and res["amount"] == grand(db, orders[0]) < total
    assert wallet.balance(db, owner) == before + grand(db, orders[0])
    r = rows(db, owner)[-1]
    assert (r["kind"], str(r["order_id"]), r["amount"]) == ("refund", str(orders[0]), grand(db, orders[0]))


def test_refunding_every_order_of_a_checkout_returns_exactly_what_was_paid(db, placed):
    owner, checkout, orders = placed
    total = wallet_paid_orders(db, owner, checkout, orders)
    assert wallet.balance(db, owner) == 0
    for o in orders:
        assert wallet.refund_order(db, owner, o)["status"] == "ok"
    assert wallet.balance(db, owner) == total and wallet.ledger_problems(db, owner) == []


def test_an_order_is_refunded_once(db, placed):
    owner, checkout, orders = placed
    wallet_paid_orders(db, owner, checkout, orders)
    first = wallet.refund_order(db, owner, orders[0])
    again = wallet.refund_order(db, owner, str(orders[0]))
    assert again["repeat"] is True and again["txn_id"] == first["txn_id"] and again["balance"] == first["balance"]
    assert len([r for r in rows(db, owner) if r["kind"] == "refund"]) == 1


def test_an_order_that_is_not_cancelled_is_not_refunded(db, placed):
    owner, checkout, orders = placed
    wallet_paid_orders(db, owner, checkout, orders, cancel=False)
    before = wallet.balance(db, owner)
    assert wallet.refund_order(db, owner, orders[0])["status"] == "not_refundable"
    assert wallet.balance(db, owner) == before


def test_an_order_that_was_never_paid_is_not_refunded(db, placed):
    owner, _, orders = placed
    db.execute("update public.orders set status = 'cancelled' where order_id = %s", (orders[0],))        # payment still pending
    assert wallet.refund_order(db, owner, orders[0])["status"] == "not_refundable"
    assert wallet.balance(db, owner) == 0


def test_another_users_order_looks_like_it_does_not_exist(db, users, placed):
    owner, checkout, orders = placed
    wallet_paid_orders(db, owner, checkout, orders)
    for stranger in (users["arjun"], users["family"]):
        assert wallet.refund_order(db, stranger, orders[0]) == wallet.NOT_FOUND
        assert wallet.balance(db, stranger) == 0


@pytest.mark.parametrize("order", ["", "nope", None, 5, "00000000-0000-0000-0000-000000000000"])
def test_a_bad_or_unknown_order_id_is_not_found(db, user, order):
    assert wallet.refund_order(db, user, order) == wallet.NOT_FOUND


def make_attempt(db, owner, amount=250, status="needs_refund"):
    cart = db.execute("insert into public.carts (user_id, status) values (%s, 'abandoned') returning cart_id", (owner,)).fetchone()["cart_id"]
    return db.execute("""insert into public.payment_attempts (user_id, cart_id, quote_id, amount, razorpay_order_id, razorpay_payment_id, status,
                                                              checkout_id)
                         values (%s, %s, 'q', %s, %s, %s, %s, %s) returning attempt_id""",
                      (owner, cart, amount, f"order_{uuid.uuid4().hex[:10]}", pay() if status != "created" else None, status,
                       uuid.uuid4() if status == "paid" else None)).fetchone()["attempt_id"]


def test_an_unfulfilled_payment_goes_back_for_its_own_amount_once(db, user):
    a = make_attempt(db, user, 333)
    res = wallet.refund_attempt(db, user, a)
    assert res["status"] == "ok" and res["amount"] == 333 and wallet.balance(db, user) == 333
    again = wallet.refund_attempt(db, user, str(a))
    assert again["repeat"] is True and wallet.balance(db, user) == 333 and len(rows(db, user)) == 1


def test_only_a_needs_refund_attempt_is_refunded(db, user):
    for status in ("created", "paid", "expired"):
        a = make_attempt(db, user, 200, status=status)
        assert wallet.refund_attempt(db, user, a)["status"] == "not_refundable", status
    assert wallet.balance(db, user) == 0


def test_another_users_attempt_is_not_found(db, users):
    a = make_attempt(db, users["arjun"], 200)
    assert wallet.refund_attempt(db, users["family"], a) == wallet.NOT_FOUND
    assert wallet.refund_attempt(db, users["family"], "nope") == wallet.NOT_FOUND
    assert wallet.balance(db, users["family"]) == 0


def test_a_refund_can_restore_money_above_the_top_up_maximum(db, placed):
    owner, checkout, orders = placed
    total = wallet_paid_orders(db, owner, checkout, orders)
    fund(db, owner, wallet.MAX_BALANCE)
    assert wallet.refund_order(db, owner, orders[0])["status"] == "ok"
    assert wallet.balance(db, owner) == wallet.MAX_BALANCE + grand(db, orders[0]) > wallet.MAX_BALANCE


# ─── the demo pool ──────────────────────────────────────────────────────────────────────────────────────────────
def test_a_demo_reset_leaves_exactly_the_starter_credit_with_honest_rows(db, user):
    fund(db, user, 700)
    wallet.debit_order_payment(db, user, uuid.uuid4(), 150)
    res = wallet.reset_demo_wallet(db, user)
    assert res["status"] == "ok" and wallet.balance(db, user) == wallet.STARTER_CREDIT == 1000
    assert [r["kind"] for r in rows(db, user)][-2:] == ["adjustment", "demo_credit"] and wallet.ledger_problems(db, user) == []


def test_a_demo_reset_of_an_empty_wallet_writes_only_the_credit(db, user):
    wallet.reset_demo_wallet(db, user)
    assert [r["kind"] for r in rows(db, user)] == ["demo_credit"] and wallet.balance(db, user) == 1000


def test_a_demo_reset_twice_is_the_same_balance(db, user):
    wallet.reset_demo_wallet(db, user)
    wallet.reset_demo_wallet(db, user)
    assert wallet.balance(db, user) == 1000


@pytest.mark.parametrize("starter", [0, -5, wallet.MAX_BALANCE + 1, 10.5, "1000", True])
def test_a_demo_reset_refuses_a_bad_starter(db, user, starter):
    assert wallet.reset_demo_wallet(db, user, starter)["status"] == "invalid_amount" and rows(db, user) == []


# ─── reading ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_wallet_view_carries_the_label_the_limits_and_newest_first(db, user):
    wallet.credit_topup(db, user, 200, pay())
    wallet.credit_topup(db, user, 300, pay())
    v = wallet.get_wallet(db, user)
    assert v["status"] == "ok" and v["balance"] == 500 and v["label"] == "Test wallet. No real money."
    assert (v["min_topup"], v["max_topup"], v["max_balance"]) == (100, 5000, 10000)
    assert [t["amount"] for t in v["transactions"]] == [300, 200] and "created_at" in v["transactions"][0]


def test_the_wallet_view_shows_only_the_users_own_rows_and_a_limit(db, users):
    for i in range(5):
        wallet.credit_topup(db, users["arjun"], 100, pay())
    wallet.credit_topup(db, users["family"], 100, pay())
    assert len(wallet.get_wallet(db, users["arjun"], limit=3)["transactions"]) == 3
    assert len(wallet.get_wallet(db, users["family"])["transactions"]) == 1


# ─── the consistency check itself must be able to fail ───────────────────────────────────────────────────────────
def test_ledger_problems_reports_a_broken_chain(db, user):
    fund(db, user, 500)
    db.execute("set constraints all immediate")
    db.execute("alter table public.wallet_transactions disable trigger user")          # a test-only tamper, rolled back with the test
    db.execute("update public.wallet_transactions set balance_after = 999 where user_id = %s", (user,))
    assert wallet.ledger_problems(db, user)


# ─── a random sequence agrees with a plain-Python model of the rules ─────────────────────────────────────────────
PAYMENTS = [f"pay_m{i}" for i in range(4)]
CHECKOUTS = [uuid.UUID(int=i + 1) for i in range(4)]
amounts = st.one_of(st.integers(-50, 6000), st.sampled_from([0, 99, 100, 5000, 5001, 10000]))
operation = st.one_of(
    st.tuples(st.just("topup"), amounts, st.sampled_from(PAYMENTS)),
    st.tuples(st.just("debit"), st.integers(-5, 3000), st.sampled_from(range(4))),
    st.tuples(st.just("refund"), st.just(0), st.sampled_from(range(3))),
    st.tuples(st.just("reset"), st.just(0), st.just(0)),
)


@settings(max_examples=70, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.lists(operation, min_size=1, max_size=25))
def test_any_sequence_of_operations_matches_the_model_and_keeps_the_ledger_sound(db_conn, ops):
    with db_conn.transaction(force_rollback=True):
        owner = db_conn.execute("select user_id from public.users where is_demo order by display_name limit 1").fetchone()["user_id"]
        attempts = [make_attempt(db_conn, owner, 100 * (i + 1)) for i in range(3)]
        bal, topups, debits, refunds = 0, {}, {}, set()
        for kind, n, ref in ops:
            if kind == "topup":
                res = wallet.credit_topup(db_conn, owner, n, ref)
                if not isinstance(n, int) or not 100 <= n <= 5000:
                    assert res["status"] == "invalid_amount"
                elif ref in topups:
                    assert (res["status"], res.get("repeat")) == (("ok", True) if topups[ref] == n else ("conflict", None))
                elif bal + n > 10000:
                    assert res["status"] == "wallet_limit"
                else:
                    assert res["status"] == "ok" and res["repeat"] is False
                    bal, topups[ref] = bal + n, n
            elif kind == "debit":
                res = wallet.debit_order_payment(db_conn, owner, CHECKOUTS[ref], n)
                if n <= 0:
                    assert res["status"] == "invalid_amount"
                elif CHECKOUTS[ref] in debits:
                    assert (res["status"], res.get("repeat")) == (("ok", True) if debits[CHECKOUTS[ref]] == n else ("conflict", None))
                elif n > bal:
                    assert res["status"] == "insufficient_balance" and res["shortfall"] == n - bal
                else:
                    assert res["status"] == "ok"
                    bal, debits[CHECKOUTS[ref]] = bal - n, n
            elif kind == "refund":
                res = wallet.refund_attempt(db_conn, owner, attempts[ref])
                assert res["status"] == "ok" and res["repeat"] is (ref in refunds)
                if ref not in refunds:
                    bal += 100 * (ref + 1)
                    refunds.add(ref)
            else:
                assert wallet.reset_demo_wallet(db_conn, owner)["status"] == "ok"
                bal = 1000
            assert wallet.balance(db_conn, owner) == bal >= 0
            assert wallet.ledger_problems(db_conn, owner) == []
        assert wallet.get_wallet(db_conn, owner, limit=100)["balance"] == bal


def tamper(db):
    """Test-only (rolled back with the test): switch off the guards that normally make a broken ledger impossible."""
    db.execute("set constraints all immediate")
    db.execute("alter table public.wallet_transactions disable trigger user")
    db.execute("""do $$ declare c record; begin for c in select conname from pg_constraint where conrelid = 'public.wallet_transactions'::regclass
                  and contype = 'c' loop execute format('alter table public.wallet_transactions drop constraint %I', c.conname); end loop; end $$""")


def test_ledger_problems_reports_a_negative_balance_in_words(db, user):
    tamper(db)
    db.execute("insert into public.wallet_transactions (user_id, amount, kind, balance_after) values (%s, -50, 'adjustment', -50)", (user,))
    assert any("below zero" in p for p in wallet.ledger_problems(db, user))


def test_ledger_problems_reports_a_row_without_its_source(db, user):
    tamper(db)
    db.execute("insert into public.wallet_transactions (user_id, amount, kind, balance_after) values (%s, 100, 'topup', 100)", (user,))
    db.execute("insert into public.wallet_transactions (user_id, amount, kind, balance_after) values (%s, -10, 'order_payment', 90)", (user,))
    db.execute("insert into public.wallet_transactions (user_id, amount, kind, balance_after) values (%s, 10, 'refund', 100)", (user,))
    found = wallet.ledger_problems(db, user)
    assert sum("without its source" in p for p in found) == 3


def test_ledger_problems_is_empty_for_a_sound_ledger_and_for_an_empty_one(db, user):
    assert wallet.ledger_problems(db, user) == []
    fund(db, user, 700)
    wallet.debit_order_payment(db, user, uuid.uuid4(), 200)
    assert wallet.ledger_problems(db, user) == []
