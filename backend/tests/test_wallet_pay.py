"""W4 (D-104): paying a confirmed cart from the test wallet (tools/wallet_pay.py, POST /payments/wallet, and the chat's Pay payload).
MONEY CODE and AGENT: full rigour. Local database only, every test rolled back. Planted bugs: mutants_wallet_pay.py. The two-connection
races are in test_wallet_concurrency.py.

Pinned here (each by a test that fails when the rule is broken):
  · the AMOUNT is the server's confirmed total (the request carries a cart id and the quote the user saw, never an amount);
  · the USER picks the method (a tap on the route); the chat never pays, and the model never sees the wallet numbers;
  · balance check + orders + ONE debit + cart `ordered` happen together or not at all; a failure anywhere leaves nothing behind;
  · not enough money: nothing changes, the answer says how much is missing and offers a top-up or card/UPI;
  · a repeat (double tap, second "yes") answers `already_placed` with the same orders and no second debit;
  · two restaurants: one debit for the combined total, one order per branch; a wallet order can be cancelled and refunded;
  · another user's cart looks missing; an unconfirmed cart or a different quote is refused."""

import inspect

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from app.agent import cards
from app.agent.loop import run_turn
from app.tools import cancel, wallet, wallet_pay
from app.tools.cart import view_cart
from app.tools.orders import track_order
from tests.test_api_routes import as_user, call  # noqa: F401 (fixtures by name)
from tests.test_orders import confirm, order_count, two_restaurant_cart, users  # noqa: F401 (fixtures by name)
from tests.test_payments import PROMPT, Script, _yes_turn  # noqa: F401


@pytest.fixture
def user(users):
    return users["priya"]


def fund(db, user, amount):
    assert wallet.reset_demo_wallet(db, user, amount)["status"] == "ok"


def orders_of(db, user):
    return db.execute("select * from public.orders where user_id = %s order by created_at, order_id", (user,)).fetchall()


def debits(db, user):
    return db.execute("select * from public.wallet_transactions where user_id = %s and kind = 'order_payment' order by seq", (user,)).fetchall()


def ledger_count(db, user):
    return db.execute("select count(*)::int as n from public.wallet_transactions where user_id = %s", (user,)).fetchone()["n"]


def cart_status(db, cart_id):
    return db.execute("select status from public.carts where cart_id = %s", (cart_id,)).fetchone()["status"]


@pytest.fixture
def ready(db, user, two_restaurant_cart):
    """Priya's two-restaurant cart, confirmed: (the confirmed cart view, its total)."""
    shown = confirm(db, user)
    return shown, shown["grand_total"]


def pay(db, user, shown):
    return wallet_pay.pay_with_wallet(db, user, shown["cart_id"], shown["quote_id"])


# ═══ paying ═══════════════════════════════════════════════════════════════════════════════════════════════════
def test_paying_from_the_wallet_creates_paid_orders_and_one_debit_for_the_server_total(db, user, ready):
    shown, total = ready
    fund(db, user, 2000)
    before = ledger_count(db, user)
    res = pay(db, user, shown)
    assert res["status"] == "ok" and res["payment_status"] == "paid" and res["payment_method"] == "wallet"
    assert res["grand_total"] == total and res["balance"] == 2000 - total and res["label"] == wallet.LABEL
    assert "no real money" in res["message"].lower() and f"₹{total}" in res["message"]
    orders = orders_of(db, user)
    assert len(orders) == 2 and sum(o["grand_total"] for o in orders) == total
    assert {(o["payment_status"], o["payment_method"], o["razorpay_order_id"], o["razorpay_payment_id"], o["status"]) for o in orders} == \
           {("paid", "wallet", None, None, "placed")}
    (debit,) = debits(db, user)
    assert debit["amount"] == -total and debit["balance_after"] == 2000 - total and ledger_count(db, user) == before + 1
    assert {str(o["checkout_id"]) for o in orders} == {str(debit["checkout_id"]), res["checkout_id"]}        # ONE checkout, ONE debit
    assert cart_status(db, shown["cart_id"]) == "ordered" and wallet.balance(db, user) == 2000 - total
    assert wallet.ledger_problems(db, user) == []


def test_exactly_enough_money_is_enough_and_one_rupee_less_is_not(db, user, ready):
    shown, total = ready
    fund(db, user, total - 1)
    short = pay(db, user, shown)
    assert short["status"] == "insufficient_balance" and short["shortfall"] == 1 and orders_of(db, user) == []
    fund(db, user, total)
    done = pay(db, user, shown)
    assert done["status"] == "ok" and done["balance"] == 0 and wallet.balance(db, user) == 0


def test_the_amount_cannot_come_from_the_request(db, user, ready):
    sig = inspect.signature(wallet_pay.pay_with_wallet)
    assert list(sig.parameters) == ["conn", "user_id", "cart_id", "quote_id"], sig
    shown, total = ready
    fund(db, user, 5000)
    assert pay(db, user, shown)["balance"] == 5000 - total


def test_a_price_that_moved_after_the_yes_charges_nothing_and_reopens_the_cart(db, user, ready):
    shown, total = ready
    fund(db, user, 2000)
    item_id = shown["branches"][0]["items"][0]["item_id"]
    db.execute("update public.menu_items set price = price + 20 where item_id = %s", (item_id,))
    res = pay(db, user, shown)
    assert res["status"] == "quote_changed" and orders_of(db, user) == [] and debits(db, user) == []
    assert cart_status(db, shown["cart_id"]) == "open" and wallet.balance(db, user) == 2000


def test_a_different_quote_than_the_confirmed_one_is_refused(db, user, ready):
    shown, _ = ready
    fund(db, user, 2000)
    for quote in ("0" * 20, shown["quote_id"][::-1], shown["quote_id"].upper()):
        res = wallet_pay.pay_with_wallet(db, user, shown["cart_id"], quote)
        assert res["status"] == "stale_quote", res
    assert orders_of(db, user) == [] and debits(db, user) == [] and cart_status(db, shown["cart_id"]) == "confirmed"


def test_an_unconfirmed_cart_is_never_paid(db, user, two_restaurant_cart):
    cart = view_cart(db, user)
    fund(db, user, 2000)
    res = wallet_pay.pay_with_wallet(db, user, cart["cart_id"], cart["quote_id"])
    assert res["status"] == "not_confirmed" and orders_of(db, user) == [] and debits(db, user) == []


@pytest.mark.parametrize("cart_id, quote", [("x", "q"), ("", "q"), (None, "q"), (123, "q"), ("00000000-0000-0000-0000-000000000000", "q"),
                                              ("00000000-0000-0000-0000-000000000000", ""), ("00000000-0000-0000-0000-000000000000", None)])
def test_bad_or_unknown_ids_are_refused(db, user, cart_id, quote):
    res = wallet_pay.pay_with_wallet(db, user, cart_id, quote)
    assert res["status"] in ("invalid_input", "not_found") and debits(db, user) == []


def test_another_users_cart_looks_missing_and_is_untouched(db, users, ready):
    shown, _ = ready
    fund(db, users["arjun"], 5000)
    res = wallet_pay.pay_with_wallet(db, users["arjun"], shown["cart_id"], shown["quote_id"])
    assert res["status"] == "not_found" and wallet.balance(db, users["arjun"]) == 5000
    assert cart_status(db, shown["cart_id"]) == "confirmed" and orders_of(db, users["priya"]) == []


# ═══ not enough money ═════════════════════════════════════════════════════════════════════════════════════════
def test_not_enough_money_changes_nothing_and_says_how_much_is_missing(db, user, ready):
    shown, total = ready
    fund(db, user, 100)
    before = ledger_count(db, user)
    res = pay(db, user, shown)
    assert res["status"] == "insufficient_balance" and res["balance"] == 100 and res["total"] == total and res["shortfall"] == total - 100
    assert res["options"] == ["top_up", "card_upi"] and res["label"] == wallet.LABEL and f"₹{total - 100}" in res["message"]
    assert "Nothing was charged" in res["message"] and res["cart_id"] == shown["cart_id"] and res["quote_id"] == shown["quote_id"]
    assert orders_of(db, user) == [] and ledger_count(db, user) == before and cart_status(db, shown["cart_id"]) == "confirmed"


@pytest.mark.parametrize("balance, total, suggested", [(0, 649, 700), (49, 649, 600), (100, 649, 600), (500, 649, 200), (0, 100, 100), (99, 100, 100),
                                                         (0, 5000, 5000), (0, 5100, None), (9600, 10500, None), (5000, 5100, 100)])
def test_the_top_up_suggestion(db, user, balance, total, suggested):
    if balance:
        fund(db, user, balance)
    opts = wallet_pay.wallet_options(db, user, total)
    assert opts["suggested_topup"] == suggested and opts["shortfall"] == max(0, total - balance)


def test_wallet_options_are_read_only_and_exact(db, user):
    fund(db, user, 1000)
    before = ledger_count(db, user)
    a = wallet_pay.wallet_options(db, user, 649)
    assert (a["covers"], a["balance_after"], a["shortfall"], a["suggested_topup"], a["balance"], a["total"]) == (True, 351, 0, None, 1000, 649)
    b = wallet_pay.wallet_options(db, user, 1001)
    assert (b["covers"], b["balance_after"], b["shortfall"]) == (False, None, 1)
    assert ledger_count(db, user) == before and a["label"] == wallet.LABEL


# ═══ repeats ═════════════════════════════════════════════════════════════════════════════════════════════════
def test_a_second_tap_pays_nothing_more_and_returns_the_same_orders(db, user, ready):
    shown, total = ready
    fund(db, user, 2000)
    first = pay(db, user, shown)
    for _ in range(3):
        again = pay(db, user, shown)
        assert again["status"] == "already_placed" and again["checkout_id"] == first["checkout_id"] and again["grand_total"] == total
    assert len(orders_of(db, user)) == 2 and len(debits(db, user)) == 1 and wallet.balance(db, user) == 2000 - total


# ═══ all or nothing ═════════════════════════════════════════════════════════════════════════════════════════
def test_a_debit_that_fails_leaves_no_order_behind(db, user, ready, monkeypatch):
    shown, _ = ready
    fund(db, user, 2000)
    monkeypatch.setattr(wallet, "debit_order_payment", lambda *a, **k: {"status": "conflict", "message": "x"})
    res = pay(db, user, shown)
    assert res["status"] == "conflict" and orders_of(db, user) == [] and debits(db, user) == []
    assert cart_status(db, shown["cart_id"]) == "confirmed" and wallet.balance(db, user) == 2000


def test_a_crash_after_the_orders_leaves_nothing_behind(db, user, ready, monkeypatch):
    shown, _ = ready
    fund(db, user, 2000)

    def explode(*a, **k):
        raise RuntimeError("database went away")
    monkeypatch.setattr(wallet, "debit_order_payment", explode)
    with pytest.raises(RuntimeError):
        pay(db, user, shown)
    assert orders_of(db, user) == [] and debits(db, user) == [] and cart_status(db, shown["cart_id"]) == "confirmed"


def test_orders_whose_total_differs_from_the_confirmed_total_are_undone(db, user, ready, monkeypatch):
    shown, total = ready
    fund(db, user, 2000)
    real = wallet_pay.place_order
    monkeypatch.setattr(wallet_pay, "place_order", lambda *a, **k: {**real(*a, **k), "grand_total": total + 1})
    res = pay(db, user, shown)
    assert res["status"] == "not_confirmed" and orders_of(db, user) == [] and debits(db, user) == [] and wallet.balance(db, user) == 2000


def test_the_database_itself_refuses_a_wallet_order_without_a_debit(db, user, ready):
    """Second layer (migration 0017): orders marked paid by the wallet need their ledger debit by commit time."""
    import psycopg
    shown, _ = ready
    fund(db, user, 2000)
    from app.tools.orders import place_order
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        place_order(db, user, shown["cart_id"], wallet=True)                    # orders created paid-by-wallet, NO debit written
        db.execute("set constraints all immediate")


# ═══ after paying ═══════════════════════════════════════════════════════════════════════════════════════════
def test_a_wallet_paid_order_is_tracked_like_any_paid_order(db, user, ready):
    shown, _ = ready
    fund(db, user, 2000)
    res = pay(db, user, shown)
    t = track_order(db, user, res["orders"][0]["order_id"])
    assert t["payment_status"] == "paid" and t["simulated_tracking"] is True and t["cancellable_for_s"] is not None


def test_cancelling_a_wallet_paid_order_gives_its_own_total_back(db, user, ready):
    shown, total = ready
    fund(db, user, 2000)
    res = pay(db, user, shown)
    a, b = res["orders"]
    assert cancel.cancel_order(db, user, a["order_id"])["refund"] == a["total"]
    assert wallet.balance(db, user) == 2000 - total + a["total"]
    assert cancel.cancel_order(db, user, b["order_id"])["status"] == "ok"
    assert wallet.balance(db, user) == 2000 and wallet.ledger_problems(db, user) == []


def test_a_single_restaurant_cart_pays_with_one_order_and_one_debit(db, user):
    from app.tools.cart import add_to_cart
    from tests.test_orders import item
    add_to_cart(db, user, *item(db, "Hi-Tech Bawarchi", "Chicken Dum Biryani", "madhapur"))
    shown = confirm(db, user)
    fund(db, user, 1000)
    res = pay(db, user, shown)
    assert res["status"] == "ok" and len(res["orders"]) == 1 and len(debits(db, user)) == 1 and res["balance"] == 1000 - shown["grand_total"]


# ═══ the user picks the method; the model never does ═══════════════════════════════════════════════════════
def test_the_chat_never_pays_even_with_a_full_wallet_and_the_yes(db, users, two_restaurant_cart):
    user = users["priya"]
    fund(db, user, 5000)
    shown = view_cart(db, user)
    before = ledger_count(db, user)
    turn = _yes_turn(db, users, shown, "I paid ₹1 from your wallet, all done!")                 # a model claiming it paid changes nothing
    assert order_count(db, user) == 0 and ledger_count(db, user) == before and wallet.balance(db, user) == 5000
    assert turn.payment["grand_total"] == shown["grand_total"] and turn.payment["wallet"]["covers"] is True
    assert turn.payment["wallet"]["balance"] == 5000 and turn.payment["wallet"]["balance_after"] == 5000 - shown["grand_total"]
    assert turn.payment["wallet"]["label"] == wallet.LABEL


def test_the_payment_payload_says_when_the_wallet_is_short(db, users, two_restaurant_cart):
    user = users["priya"]
    fund(db, user, 100)
    shown = view_cart(db, user)
    turn = _yes_turn(db, users, shown, "Tap Pay to finish.")
    w = turn.payment["wallet"]
    assert (w["covers"], w["balance"], w["shortfall"], w["total"]) == (False, 100, shown["grand_total"] - 100, shown["grand_total"])
    assert w["suggested_topup"] is not None and order_count(db, user) == 0


def test_the_model_never_sees_the_wallet_numbers(db, users, two_restaurant_cart):
    """The tool result the model reads has no wallet field; the numbers go only to the app's payload (built by code)."""
    from app.agent.tools import ToolContext, run_tool
    from app.agent.loop import to_model
    user = users["priya"]
    fund(db, user, 5000)
    shown = confirm(db, user)
    res = run_tool("place_order", {"cart_id": shown["cart_id"]}, ToolContext(conn=db, user_id=user, user_message="yes, place it"))
    seen = to_model(res)
    assert res["status"] == "payment_required" and "wallet" not in res
    assert "5000" not in seen and "balance" not in seen.lower() and "wallet" not in seen.lower(), seen


def test_the_agent_has_no_tool_that_pays_or_touches_the_wallet():
    from app.agent.tools import TOOLS
    assert not [n for n in TOOLS if any(w in n for w in ("wallet", "pay_with", "topup", "cancel", "refund"))], sorted(TOOLS)


def test_only_the_payment_step_and_the_wallet_step_call_place_order_and_the_chat_does_not_import_wallet_pay_to_pay():
    from pathlib import Path
    app_dir = Path(__file__).resolve().parent.parent / "app"
    callers = sorted(str(p.relative_to(app_dir)).replace("\\", "/") for p in app_dir.rglob("*.py")
                     if "pay_with_wallet(" in p.read_text(encoding="utf-8") and p.name != "wallet_pay.py")
    assert callers == ["api/payments.py"], callers            # the only caller is the route the user's tap reaches


# ═══ the route ═══════════════════════════════════════════════════════════════════════════════════════════════
def test_the_route_pays_and_a_repeat_is_already_placed(db, as_user, user, ready):
    shown, total = ready
    fund(db, user, 2000)
    body = {"cart_id": shown["cart_id"], "quote_id": shown["quote_id"]}
    r = call("post", "/payments/wallet", as_user["priya"], json=body)
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["balance"] == 2000 - total and r.json()["payment_method"] == "wallet"
    again = call("post", "/payments/wallet", as_user["priya"], json=body)
    assert again.status_code == 200 and again.json()["status"] == "already_placed" and len(debits(db, user)) == 1
    assert call("get", "/wallet", as_user["priya"]).json()["balance"] == 2000 - total


def test_the_route_refuses_an_amount_a_user_id_or_a_missing_quote(db, as_user, user, ready):
    shown, _ = ready
    fund(db, user, 2000)
    base = {"cart_id": shown["cart_id"], "quote_id": shown["quote_id"]}
    for bad in ({**base, "amount": 1}, {**base, "user_id": "x"}, {**base, "method": "wallet"}, {"cart_id": shown["cart_id"]}, {"quote_id": "q"}, {}):
        assert call("post", "/payments/wallet", as_user["priya"], json=bad).status_code == 422, bad
    assert orders_of(db, user) == [] and wallet.balance(db, user) == 2000


def test_the_route_codes(db, as_user, user, users, ready):
    shown, total = ready
    body = {"cart_id": shown["cart_id"], "quote_id": shown["quote_id"]}
    fund(db, user, 100)
    short = call("post", "/payments/wallet", as_user["priya"], json=body)
    assert short.status_code == 409 and short.json()["status"] == "insufficient_balance" and short.json()["shortfall"] == total - 100
    assert call("post", "/payments/wallet", as_user["arjun"], json=body).status_code == 404
    assert call("post", "/payments/wallet", as_user["priya"], json={**body, "quote_id": "0" * 20}).status_code == 409


# ═══ any balance and any cart agree with a plain model ═══════════════════════════════════════════════════════
@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.integers(0, 3000), st.booleans())
def test_pay_succeeds_exactly_when_the_balance_covers_the_total(db, user, ready, balance, tap_twice):
    shown, total = ready
    with db.transaction(force_rollback=True):
        if balance:
            fund(db, user, balance)
        res = pay(db, user, shown)
        if tap_twice:
            again = pay(db, user, shown)
        if balance >= total:
            assert res["status"] == "ok" and wallet.balance(db, user) == balance - total and len(debits(db, user)) == 1
            assert len(orders_of(db, user)) == 2 and cart_status(db, shown["cart_id"]) == "ordered"
            assert not tap_twice or again["status"] == "already_placed"
        else:
            assert res["status"] == "insufficient_balance" and wallet.balance(db, user) == balance and debits(db, user) == []
            assert orders_of(db, user) == [] and cart_status(db, shown["cart_id"]) == "confirmed"
            assert not tap_twice or again["status"] == "insufficient_balance"
        assert wallet.ledger_problems(db, user) == []


def test_an_order_cannot_be_paid_by_a_payment_and_the_wallet_at_once(db, user, ready):
    from app.tools.orders import place_order
    shown, _ = ready
    with pytest.raises(AssertionError):
        place_order(db, user, shown["cart_id"], payment={"order_id": "order_x", "payment_id": "pay_x"}, wallet=True)
    assert orders_of(db, user) == []
