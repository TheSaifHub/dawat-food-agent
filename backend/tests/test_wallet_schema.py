"""W1 (D-104): the database's own wallet rules. This is the SECOND layer: tools/wallet.py (W2) checks first, and these
constraints and triggers hold even if some code path forgets. Raw SQL on purpose. Local database only, rolled back.

What the database must refuse, each pinned by a test (planted bugs: mutants_wallet_schema.py)."""

import uuid

import psycopg
import pytest

from app.tools.orders import place_order
from tests.test_orders import confirm, order_count, two_restaurant_cart, users  # noqa: F401 (fixtures by name)

Check = psycopg.errors.CheckViolation
Unique = psycopg.errors.UniqueViolation


def balance(db, user):
    return db.execute("select coalesce(sum(amount), 0)::int as b from public.wallet_transactions where user_id = %s", (user,)).fetchone()["b"]


def add(db, user, amount, kind, *, after=None, **refs):
    """Insert a ledger row by hand. `after` defaults to the right balance_after; pass it to lie."""
    cols = {"user_id": user, "amount": amount, "kind": kind, "balance_after": balance(db, user) + amount if after is None else after, **refs}
    return db.execute(f"insert into public.wallet_transactions ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) returning txn_id",
                      tuple(cols.values())).fetchone()["txn_id"]


def topup(db, user, amount, pay=None):
    return add(db, user, amount, "topup", razorpay_payment_id=pay or f"pay_{uuid.uuid4().hex[:14]}")


def refused(db, error, fn):
    with pytest.raises(error), db.transaction():
        fn()


@pytest.fixture
def user(users):
    return users["arjun"]


@pytest.fixture
def placed(db, users, two_restaurant_cart):
    """Priya's two-restaurant cart, confirmed and placed (payment pending): (owner, checkout_id, [order ids])."""
    shown = confirm(db, users["priya"])
    res = place_order(db, users["priya"], shown["cart_id"])
    return users["priya"], res["checkout_id"], [o["order_id"] for o in res["orders"]]


# ─── the ledger adds up ───────────────────────────────────────────────────────────────────────────────────────
def test_a_correct_row_is_accepted_and_balances_add_up(db, user):
    topup(db, user, 500)
    add(db, user, -200, "order_payment", checkout_id=uuid.uuid4())
    assert balance(db, user) == 300
    rows = db.execute("select balance_after from public.wallet_transactions where user_id = %s order by seq", (user,)).fetchall()
    assert sorted(r["balance_after"] for r in rows) == [300, 500]


def test_a_wrong_balance_after_is_refused(db, user):
    topup(db, user, 500)
    for lie in (0, 499, 501, 1000):
        refused(db, Check, lambda lie=lie: add(db, user, 100, "topup", after=lie, razorpay_payment_id=f"pay_{lie}"))
    assert balance(db, user) == 500


def test_a_debit_that_would_make_the_balance_negative_is_refused(db, user):
    topup(db, user, 100)
    refused(db, Check, lambda: add(db, user, -101, "order_payment", after=-1, checkout_id=uuid.uuid4()))
    refused(db, Check, lambda: add(db, user, -101, "order_payment", after=0, checkout_id=uuid.uuid4()))
    assert balance(db, user) == 100


def test_a_debit_to_exactly_zero_is_allowed(db, user):
    topup(db, user, 100)
    add(db, user, -100, "order_payment", checkout_id=uuid.uuid4())
    assert balance(db, user) == 0


def test_a_zero_amount_is_refused(db, user):
    refused(db, Check, lambda: add(db, user, 0, "adjustment", after=0))


def test_one_users_rows_do_not_count_for_another(db, users):
    topup(db, users["arjun"], 500)
    topup(db, users["family"], 300)
    assert (balance(db, users["arjun"]), balance(db, users["family"])) == (500, 300)
    refused(db, Check, lambda: add(db, users["family"], 100, "topup", after=600, razorpay_payment_id="pay_x"))      # arjun's 500 is not family's


# ─── sign rules and references by kind ─────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("kind, refs", [("topup", {"razorpay_payment_id": "pay_neg"}), ("demo_credit", {}),
                                        ("refund", {"order_id": "ORDER"})])
def test_credit_kinds_must_be_positive(db, users, kind, refs, placed):
    owner, _, orders = placed
    topup(db, owner, 500)
    refs = {k: (orders[0] if v == "ORDER" else v) for k, v in refs.items()}
    refused(db, Check, lambda: add(db, owner, -50, kind, **refs))


def test_an_order_payment_must_be_negative(db, user):
    refused(db, Check, lambda: add(db, user, 50, "order_payment", checkout_id=uuid.uuid4()))


def test_an_adjustment_may_go_either_way(db, user):
    topup(db, user, 500)
    add(db, user, -100, "adjustment")
    add(db, user, 40, "adjustment")
    assert balance(db, user) == 440


def test_each_kind_needs_its_reference(db, users, placed):
    owner, checkout, orders = placed
    topup(db, owner, 500)
    refused(db, Check, lambda: add(db, owner, 100, "topup"))                                      # no payment id
    refused(db, Check, lambda: add(db, owner, -100, "order_payment"))                             # no checkout id
    refused(db, Check, lambda: add(db, owner, 100, "refund"))                                     # neither order nor attempt
    refused(db, Check, lambda: add(db, owner, 100, "refund", order_id=orders[0], payment_attempt_id=uuid.uuid4()))   # both


# ─── a thing happens once ─────────────────────────────────────────────────────────────────────────────────────
def test_a_payment_credits_once_even_for_another_user(db, users):
    topup(db, users["arjun"], 500, pay="pay_ONE")
    refused(db, Unique, lambda: topup(db, users["arjun"], 500, pay="pay_ONE"))
    refused(db, Unique, lambda: topup(db, users["family"], 500, pay="pay_ONE"))
    assert balance(db, users["arjun"]) == 500 and balance(db, users["family"]) == 0


def test_a_checkout_is_paid_once(db, user):
    topup(db, user, 1000)
    c = uuid.uuid4()
    add(db, user, -100, "order_payment", checkout_id=c)
    refused(db, Unique, lambda: add(db, user, -100, "order_payment", checkout_id=c))
    assert balance(db, user) == 900


def test_an_order_is_refunded_once(db, users, placed):
    owner, _, orders = placed
    add(db, owner, 100, "refund", order_id=orders[0])
    refused(db, Unique, lambda: add(db, owner, 100, "refund", order_id=orders[0]))
    add(db, owner, 100, "refund", order_id=orders[1])                                             # another order is a different refund
    assert balance(db, owner) == 200


def test_a_payment_attempt_is_refunded_once(db, users, placed):
    owner, _, _ = placed
    attempt = db.execute("""insert into public.payment_attempts (user_id, cart_id, quote_id, amount, razorpay_order_id,
                            razorpay_payment_id, status) select user_id, cart_id, 'q', 100, 'order_x', 'pay_a', 'needs_refund'
                            from public.carts where user_id = %s limit 1 returning attempt_id""", (owner,)).fetchone()["attempt_id"]
    add(db, owner, 100, "refund", payment_attempt_id=attempt)
    refused(db, Unique, lambda: add(db, owner, 100, "refund", payment_attempt_id=attempt))


# ─── the maximum ──────────────────────────────────────────────────────────────────────────────────────────────
def test_a_topup_cannot_take_the_balance_above_ten_thousand(db, user):
    topup(db, user, 5000)
    topup(db, user, 5000)
    assert balance(db, user) == 10000
    refused(db, Check, lambda: topup(db, user, 1))
    refused(db, Check, lambda: add(db, user, 1, "demo_credit"))


def test_a_refund_may_exceed_the_maximum_because_it_returns_money_that_left(db, users, placed):
    owner, _, orders = placed
    topup(db, owner, 5000)
    topup(db, owner, 5000)
    add(db, owner, -100, "order_payment", checkout_id=uuid.uuid4())
    topup(db, owner, 100)
    add(db, owner, 100, "refund", order_id=orders[0])
    assert balance(db, owner) == 10100


# ─── append-only ──────────────────────────────────────────────────────────────────────────────────────────────
def test_a_ledger_row_cannot_be_updated(db, user):
    t = topup(db, user, 500)
    for column, value in (("amount", 5000), ("balance_after", 5000), ("kind", "adjustment"), ("user_id", uuid.uuid4())):
        refused(db, (Check, psycopg.errors.ForeignKeyViolation),
                lambda c=column, v=value: db.execute(f"update public.wallet_transactions set {c} = %s where txn_id = %s", (v, t)))
    assert balance(db, user) == 500


def test_a_ledger_row_cannot_be_deleted(db, user):
    t = topup(db, user, 500)
    refused(db, Check, lambda: db.execute("delete from public.wallet_transactions where txn_id = %s", (t,)))
    refused(db, Check, lambda: db.execute("delete from public.wallet_transactions where user_id = %s", (user,)))
    assert balance(db, user) == 500


def test_the_ledger_cannot_be_truncated(db, user):
    topup(db, user, 500)
    db.execute("set constraints all immediate")                                   # pending deferred checks would block TRUNCATE itself
    refused(db, Check, lambda: db.execute("truncate public.wallet_transactions"))


def test_deleting_the_account_removes_the_ledger_with_it(db):
    uid = uuid.uuid4()
    db.execute("insert into auth.users (id) values (%s)", (uid,))
    db.execute("insert into public.users (user_id, display_name) values (%s, 'Wallet Test')", (uid,))
    topup(db, uid, 500)
    db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, 'order_gone', 200)", (uid,))
    db.execute("delete from public.users where user_id = %s", (uid,))
    for table in ("wallet_transactions", "wallet_topups", "wallets"):
        assert db.execute(f"select count(*) as n from public.{table} where user_id = %s", (uid,)).fetchone()["n"] == 0


# ─── top-up attempts ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("amount", [-100, 0, 1, 99, 5001, 100000])
def test_a_topup_attempt_outside_100_to_5000_is_refused(db, user, amount):
    refused(db, Check, lambda: db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, %s, %s)",
                                          (user, f"order_{amount}", amount)))


@pytest.mark.parametrize("amount", [100, 101, 4999, 5000])
def test_a_topup_attempt_inside_the_limits_is_accepted(db, user, amount):
    db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, %s, %s)", (user, f"order_{amount}", amount))


def test_a_paid_attempt_needs_its_ledger_row_and_payment_id_and_vice_versa(db, user):
    db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, 'o1', 200)", (user,))
    refused(db, Check, lambda: db.execute("update public.wallet_topups set status = 'paid' where razorpay_order_id = 'o1'"))
    refused(db, Check, lambda: db.execute("update public.wallet_topups set status = 'paid', razorpay_payment_id = 'p1' where razorpay_order_id = 'o1'"))
    t = topup(db, user, 200, pay="p1")
    refused(db, Check, lambda: db.execute("update public.wallet_topups set status = 'paid', txn_id = %s where razorpay_order_id = 'o1'", (t,)))   # paid, no payment id
    refused(db, Check, lambda: db.execute("update public.wallet_topups set txn_id = %s where razorpay_order_id = 'o1'", (t,)))     # txn without paid
    db.execute("update public.wallet_topups set status = 'paid', razorpay_payment_id = 'p1', txn_id = %s where razorpay_order_id = 'o1'", (t,))


def test_a_razorpay_order_and_payment_belong_to_one_attempt(db, users):
    db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, 'o1', 200)", (users["arjun"],))
    refused(db, Unique, lambda: db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount) values (%s, 'o1', 200)", (users["family"],)))
    t1, t2 = topup(db, users["arjun"], 200, pay="p1"), topup(db, users["family"], 200, pay="p2")
    db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount, status, razorpay_payment_id, txn_id) values (%s, 'o2', 200, 'paid', 'p1', %s)", (users["arjun"], t1))
    refused(db, Unique, lambda: db.execute("insert into public.wallet_topups (user_id, razorpay_order_id, amount, status, razorpay_payment_id, txn_id) values (%s, 'o3', 200, 'paid', 'p1', %s)", (users["family"], t2)))


# ─── the browser roles get nothing ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("table", ["wallets", "wallet_topups", "wallet_transactions"])
def test_rls_is_on_and_the_browser_roles_have_no_rights(db, table):
    on = db.execute("select relrowsecurity from pg_class where oid = %s::regclass", (f"public.{table}",)).fetchone()["relrowsecurity"]
    assert on
    for role in ("anon", "authenticated"):
        for right in ("select", "insert", "update", "delete"):
            assert not db.execute("select has_table_privilege(%s, %s, %s) as p", (role, f"public.{table}", right)).fetchone()["p"], (table, role, right)


# ─── orders: how they were paid ───────────────────────────────────────────────────────────────────────────────
def test_orders_default_to_card_or_upi_and_the_method_is_checked(db, users, placed):
    owner, _, orders = placed
    assert db.execute("select payment_method from public.orders where order_id = %s", (orders[0],)).fetchone()["payment_method"] == "card_upi"
    refused(db, Check, lambda: db.execute("update public.orders set payment_method = 'cash' where order_id = %s", (orders[0],)))


def test_a_card_order_still_needs_its_razorpay_ids_to_be_paid(db, users, placed):
    _, _, orders = placed
    refused(db, Check, lambda: db.execute("update public.orders set payment_status = 'paid' where order_id = %s", (orders[0],)))


def test_a_wallet_order_is_paid_only_with_its_debit_in_the_ledger(db, users, placed):
    owner, checkout, orders = placed
    db.execute("update public.orders set payment_method = 'wallet', payment_status = 'paid' where checkout_id = %s", (checkout,))
    with pytest.raises(Check), db.transaction():                                  # the check runs at commit; force it now
        db.execute("set constraints all immediate")
    topup(db, owner, 5000)
    add(db, owner, -100, "order_payment", checkout_id=checkout)
    db.execute("set constraints all immediate")                                   # now the debit exists: accepted


def test_a_debit_for_another_checkout_does_not_back_a_wallet_order(db, users, placed):
    owner, checkout, _ = placed
    topup(db, owner, 5000)
    add(db, owner, -100, "order_payment", checkout_id=uuid.uuid4())
    db.execute("update public.orders set payment_method = 'wallet', payment_status = 'paid' where checkout_id = %s", (checkout,))
    with pytest.raises(Check), db.transaction():
        db.execute("set constraints all immediate")


def test_a_debit_of_another_user_does_not_back_a_wallet_order(db, users, placed):
    owner, checkout, _ = placed
    topup(db, users["arjun"], 5000)
    add(db, users["arjun"], -100, "order_payment", checkout_id=checkout)
    db.execute("update public.orders set payment_method = 'wallet', payment_status = 'paid' where checkout_id = %s", (checkout,))
    with pytest.raises(Check), db.transaction():
        db.execute("set constraints all immediate")


def test_the_existing_status_progress_rules_still_hold(db, users, placed):
    _, _, orders = placed
    refused(db, Check, lambda: db.execute("update public.orders set status = 'confirmed' where order_id = %s", (orders[0],)))
