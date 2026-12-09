"""W5 (D-104): cancelling an order, with the refund going to the test wallet (tools/cancel.py, POST /orders/{id}/cancel), and
the `needs_refund` payments that now also credit the wallet. MONEY CODE: full rigour. Local database only, rolled back.
Planted-bug run: mutants_wallet_cancel.py. The two-real-connection races are in test_wallet_concurrency.py.

Pinned here (each by a test that fails when the rule is broken):
  · the owner can cancel a paid order while it is Placed or Confirmed (before Preparing: 135 s); never later;
  · the refund is the order's OWN grand_total, once, to the wallet, whatever the payment method; the route has no body to trust;
  · a repeat (double tap, retry) answers the same with `repeat: True` and refunds nothing more;
  · another user's order looks missing; a sample order, an unpaid order and a cancelled-already order are not re-cancelled;
  · a refund that cannot be made leaves the order exactly as it was (no half cancel);
  · a cancelled order never progresses again; tracking says how long the cancel window has left;
  · a card payment that could not become an order (`needs_refund`) goes back to the wallet once."""

import hashlib
import re
import uuid

import pytest

from app import config
from app.tools import cancel, payments, tracking, wallet
from app.tools.cart import remove_from_cart
from app.tools.orders import place_order, track_order
from tests.test_api_routes import as_user, call  # noqa: F401 (fixtures by name)
from tests.test_orders import confirm, two_restaurant_cart, users  # noqa: F401 (fixtures by name)

OK_CARD = "4111 1111 1111 1111"


@pytest.fixture(autouse=True)
def simulated_gateway(monkeypatch):
    monkeypatch.setattr(config, "PAYMENT_GATEWAY", "simulated")
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", None)
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", None)
    monkeypatch.setattr(config, "PAYMENT_SIM_SECRET", hashlib.sha256(b"dawat-cancel-test").hexdigest())


def pay_cart(db, user, shown):
    started = payments.start_payment(db, user, shown["cart_id"])
    assert started["status"] == "ok", started
    approved = payments.simulate_payment(db, user, started["razorpay_order_id"], "success", "card", OK_CARD, None)
    done = payments.verify_payment(db, user, started["razorpay_order_id"], approved["razorpay_payment_id"], approved["razorpay_signature"])
    assert done["status"] == "ok", done
    return done


@pytest.fixture
def paid(db, users, two_restaurant_cart):
    """Priya's two-restaurant cart, confirmed and PAID by the simulated gateway: (user, [two paid orders], checkout total)."""
    done = pay_cart(db, users["priya"], confirm(db, users["priya"]))
    assert len(done["orders"]) == 2 and all(o["payment_status"] == "paid" for o in done["orders"])
    return users["priya"], done["orders"], done["grand_total"]


def age(db, order_id, seconds):
    db.execute("update public.orders set created_at = now() - make_interval(secs => %s) where order_id = %s", (seconds, order_id))
    db.execute("""update public.order_status_events e set created_at = o.created_at from public.orders o
                  where e.order_id = o.order_id and o.order_id = %s and e.status = 'placed'""", (order_id,))      # the "placed" moment moves with it


def order(db, order_id):
    return db.execute("select status, payment_status, grand_total from public.orders where order_id = %s", (order_id,)).fetchone()


def events(db, order_id):
    return [e["status"] for e in db.execute("select status from public.order_status_events where order_id = %s order by created_at, event_id",
                                            (order_id,)).fetchall()]


def refunds(db, user):
    return db.execute("select * from public.wallet_transactions where user_id = %s and kind = 'refund' order by seq", (user,)).fetchall()


# ═══ the happy path ══════════════════════════════════════════════════════════════════════════════════════════
def test_cancelling_a_placed_order_refunds_its_own_total_to_the_wallet(db, paid):
    user, orders, _ = paid
    first = orders[0]
    res = cancel.cancel_order(db, user, first["order_id"])
    assert res["status"] == "ok" and res["repeat"] is False and res["refund"] == first["total"] and res["balance"] == first["total"]
    assert res["order_number"] == first["order_number"] and res["label"] == wallet.LABEL
    assert "no real money" in res["message"].lower() and res["order_status"] == "cancelled" and res["payment_status"] == "refunded"
    o = order(db, first["order_id"])
    assert (o["status"], o["payment_status"]) == ("cancelled", "refunded")
    assert events(db, first["order_id"])[-1] == "cancelled" and events(db, first["order_id"]).count("cancelled") == 1
    (r,) = refunds(db, user)
    assert (r["amount"], str(r["order_id"]), r["balance_after"]) == (first["total"], first["order_id"], first["total"])
    assert wallet.balance(db, user) == first["total"] and wallet.ledger_problems(db, user) == []


def test_only_the_cancelled_order_is_touched_in_a_two_restaurant_checkout(db, paid):
    user, (a, b), total = paid
    cancel.cancel_order(db, user, a["order_id"])
    assert (order(db, b["order_id"])["status"], order(db, b["order_id"])["payment_status"]) == ("placed", "paid")
    assert wallet.balance(db, user) == a["total"]
    cancel.cancel_order(db, user, b["order_id"])
    assert wallet.balance(db, user) == total == a["total"] + b["total"] and len(refunds(db, user)) == 2


def test_a_confirmed_order_can_still_be_cancelled(db, paid):
    user, (a, _), _ = paid
    age(db, a["order_id"], 100)                                  # after 60 s the order is Confirmed
    res = cancel.cancel_order(db, user, a["order_id"])
    assert res["status"] == "ok" and events(db, a["order_id"])[-2:] == ["confirmed", "cancelled"]
    assert order(db, a["order_id"])["status"] == "cancelled"


def test_the_last_second_before_preparing_is_still_allowed(db, paid):
    user, (a, _), _ = paid
    age(db, a["order_id"], tracking.CANCEL_BEFORE_S - 1)
    assert cancel.cancel_order(db, user, a["order_id"])["status"] == "ok"


@pytest.mark.parametrize("seconds, expected_status", [(tracking.CANCEL_BEFORE_S + 1, "preparing"), (230, "picked_up"),
                                                       (280, "on_the_way"), (400, "delivered")])
def test_from_preparing_on_it_is_too_late_and_nothing_changes(db, paid, seconds, expected_status):
    user, (a, _), _ = paid
    age(db, a["order_id"], seconds)
    res = cancel.cancel_order(db, user, a["order_id"])
    assert res["status"] == "not_cancellable" and "no longer be cancelled" in res["message"]
    o = order(db, a["order_id"])
    assert (o["status"], o["payment_status"]) == (expected_status, "paid")          # the clock moved it on; the cancel did not
    assert "cancelled" not in events(db, a["order_id"]) and refunds(db, user) == [] and wallet.balance(db, user) == 0


def test_the_window_is_the_status_not_a_guess(db, paid):
    user, (a, _), _ = paid
    assert tracking.CANCEL_BEFORE_S == dict(tracking.SCHEDULE)["preparing"] == 135
    age(db, a["order_id"], tracking.CANCEL_BEFORE_S)             # exactly when Preparing is due
    assert cancel.cancel_order(db, user, a["order_id"])["status"] == "not_cancellable"


# ═══ repeats, owners and kinds of order ═══════════════════════════════════════════════════════════════════════
def test_a_repeated_cancel_answers_the_same_and_refunds_once(db, paid):
    user, (a, _), _ = paid
    first = cancel.cancel_order(db, user, a["order_id"])
    for _ in range(3):
        again = cancel.cancel_order(db, user, a["order_id"])
        assert again["status"] == "ok" and again["repeat"] is True and again["refund"] == first["refund"]
    assert len(refunds(db, user)) == 1 and wallet.balance(db, user) == a["total"] and events(db, a["order_id"]).count("cancelled") == 1


def test_a_cancelled_order_cannot_be_cancelled_again_after_the_window_either(db, paid):
    user, (a, _), _ = paid
    cancel.cancel_order(db, user, a["order_id"])
    age(db, a["order_id"], 400)
    again = cancel.cancel_order(db, user, a["order_id"])
    assert again["status"] == "ok" and again["repeat"] is True and len(refunds(db, user)) == 1


def test_another_users_order_looks_missing_and_is_untouched(db, users, paid):
    user, (a, _), _ = paid
    assert cancel.cancel_order(db, users["arjun"], a["order_id"])["status"] == "not_found"
    assert (order(db, a["order_id"])["status"], refunds(db, user), wallet.balance(db, users["arjun"])) == ("placed", [], 0)
    assert cancel.cancel_order(db, user, a["order_id"])["status"] == "ok"        # the owner still can


@pytest.mark.parametrize("bad", ["x", "", "DW1042", "0" * 5, None, 12, str(uuid.uuid4()), "../" * 3])
def test_a_bad_or_unknown_id_is_not_found(db, users, bad):
    assert cancel.cancel_order(db, users["priya"], bad)["status"] == "not_found"


def test_a_sample_order_cannot_be_cancelled(db, paid):
    user, (a, _), _ = paid
    db.execute("update public.orders set is_sample = true where order_id = %s", (a["order_id"],))
    res = cancel.cancel_order(db, user, a["order_id"])
    assert res["status"] == "not_cancellable" and order(db, a["order_id"])["status"] == "placed" and refunds(db, user) == []


def test_an_unpaid_order_cannot_be_cancelled_for_a_refund(db, users, two_restaurant_cart):
    shown = confirm(db, users["priya"])
    made = place_order(db, users["priya"], shown["cart_id"])               # payment pending: only the sample code path makes these
    oid = made["orders"][0]["order_id"]
    res = cancel.cancel_order(db, users["priya"], oid)
    assert res["status"] == "not_cancellable" and order(db, oid)["status"] == "placed" and wallet.balance(db, users["priya"]) == 0


def test_the_refund_is_the_orders_total_even_when_the_wallet_already_holds_money(db, paid):
    user, (a, b), _ = paid
    assert wallet.credit_topup(db, user, 1000, "pay_before")["status"] == "ok"
    res = cancel.cancel_order(db, user, b["order_id"])
    assert res["refund"] == b["total"] and res["balance"] == 1000 + b["total"]


def test_a_card_paid_order_refunds_to_the_wallet_not_back_to_the_card(db, paid):
    user, (a, _), _ = paid
    assert db.execute("select payment_method from public.orders where order_id = %s", (a["order_id"],)).fetchone()["payment_method"] == "card_upi"
    assert cancel.cancel_order(db, user, a["order_id"])["status"] == "ok" and wallet.balance(db, user) == a["total"]


# ═══ all or nothing ══════════════════════════════════════════════════════════════════════════════════════════
def test_a_refund_that_cannot_be_made_leaves_the_order_as_it_was(db, paid, monkeypatch):
    user, (a, _), _ = paid
    monkeypatch.setattr(wallet, "refund_order", lambda *args, **kw: {"status": "conflict", "message": "x"})
    res = cancel.cancel_order(db, user, a["order_id"])
    assert res["status"] == "not_cancellable" and "not cancelled" in res["message"]
    o = order(db, a["order_id"])
    assert (o["status"], o["payment_status"]) == ("placed", "paid") and "cancelled" not in events(db, a["order_id"]) and refunds(db, user) == []


def test_a_crash_inside_the_cancel_leaves_nothing_half_done(db, paid, monkeypatch):
    user, (a, _), _ = paid

    def explode(*args, **kw):
        raise RuntimeError("database went away")
    monkeypatch.setattr(wallet, "refund_order", explode)
    with pytest.raises(RuntimeError):
        cancel.cancel_order(db, user, a["order_id"])
    o = order(db, a["order_id"])
    assert (o["status"], o["payment_status"]) == ("placed", "paid") and "cancelled" not in events(db, a["order_id"]) and refunds(db, user) == []


# ═══ tracking ═══════════════════════════════════════════════════════════════════════════════════════════════
def test_a_cancelled_order_never_progresses_again(db, paid):
    user, (a, b), _ = paid
    cancel.cancel_order(db, user, a["order_id"])
    age(db, a["order_id"], 500)
    assert tracking.advance(db, user, a["order_id"]) == 0
    t = track_order(db, user, a["order_id"])
    assert t["order_status"] == "cancelled" and t["payment_status"] == "refunded" and t["rider"] is None and t["next_update_in_s"] is None
    assert [e["status"] for e in t["timeline"]][-1] == "cancelled" and t["cancellable_for_s"] is None
    assert track_order(db, user, b["order_id"])["order_status"] in ("placed", "confirmed")      # the sibling order is unaffected


def test_tracking_says_how_long_the_cancel_window_has_left(db, paid):
    user, (a, _), _ = paid
    left = track_order(db, user, a["order_id"])["cancellable_for_s"]
    assert left is not None and tracking.CANCEL_BEFORE_S - 5 <= left <= tracking.CANCEL_BEFORE_S
    age(db, a["order_id"], 100)
    assert 30 <= track_order(db, user, a["order_id"])["cancellable_for_s"] <= 36
    age(db, a["order_id"], tracking.CANCEL_BEFORE_S + 5)
    assert track_order(db, user, a["order_id"])["cancellable_for_s"] is None


def test_the_helper_agrees_with_the_boundaries():
    assert tracking.cancellable_for(0, "placed") == 135 and tracking.cancellable_for(134.2, "confirmed") == 1
    assert tracking.cancellable_for(135, "confirmed") is None and tracking.cancellable_for(10, "preparing") is None
    assert tracking.cancellable_for(10, "cancelled") is None and tracking.cancellable_for(10, "delivered") is None


# ═══ the route ═══════════════════════════════════════════════════════════════════════════════════════════════
def test_the_route_cancels_and_a_repeat_is_the_same_answer(db, as_user, paid):
    user, (a, _), _ = paid
    r = call("post", f"/orders/{a['order_id']}/cancel", as_user["priya"])
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["refund"] == a["total"]
    r2 = call("post", f"/orders/{a['order_id']}/cancel", as_user["priya"])
    assert r2.status_code == 200 and r2.json()["repeat"] is True
    assert call("get", "/wallet", as_user["priya"]).json()["balance"] == a["total"]
    assert call("get", f"/orders/{a['order_id']}", as_user["priya"]).json()["order_status"] == "cancelled"


def test_the_route_has_no_amount_to_trust(db, as_user, paid):
    user, (a, _), _ = paid
    r = call("post", f"/orders/{a['order_id']}/cancel", as_user["priya"], json={"refund": 9999, "amount": 9999})
    assert r.status_code == 200 and r.json()["refund"] == a["total"] and wallet.balance(db, user) == a["total"]


def test_the_route_codes(db, as_user, paid):
    user, (a, b), _ = paid
    assert call("post", f"/orders/{a['order_id']}/cancel", as_user["arjun"]).status_code == 404            # someone else's
    assert call("post", f"/orders/{uuid.uuid4()}/cancel", as_user["priya"]).status_code == 404
    age(db, b["order_id"], 200)
    late = call("post", f"/orders/{b['order_id']}/cancel", as_user["priya"])
    assert late.status_code == 409 and late.json()["status"] == "not_cancellable"
    assert wallet.balance(db, user) == 0


# ═══ a payment that could not become an order goes back to the wallet ═══════════════════════════════════════
def test_needs_refund_payments_credit_the_wallet_once(db, users, two_restaurant_cart):
    user = users["priya"]
    assert wallet.credit_topup(db, user, 300, "pay_before_refund")["status"] == "ok"           # a non-empty wallet: balance != amount
    shown = confirm(db, user)
    started = payments.start_payment(db, user, shown["cart_id"])
    oid = started["razorpay_order_id"]
    approved = payments.simulate_payment(db, user, oid, "success", "card", OK_CARD, None)
    remove_from_cart(db, user, shown["branches"][0]["items"][0]["item_id"])           # the cart changes while the checkout is open
    out = payments.verify_payment(db, user, oid, approved["razorpay_payment_id"], approved["razorpay_signature"])
    assert out["status"] == "needs_refund" and out["amount"] == shown["grand_total"] and out["refunded_to_wallet"] is True
    assert out["balance"] == 300 + shown["grand_total"] and "test wallet" in out["message"] and "no real money" in out["message"]
    for _ in range(2):                                                                # a repeat of the same verify: same answer, no second credit
        again = payments.verify_payment(db, user, oid, approved["razorpay_payment_id"], approved["razorpay_signature"])
        assert again["status"] == "needs_refund" and again["balance"] == 300 + shown["grand_total"]
    (r,) = refunds(db, user)
    assert r["amount"] == shown["grand_total"] and r["payment_attempt_id"] is not None and r["order_id"] is None
    assert wallet.balance(db, user) == 300 + shown["grand_total"] and wallet.ledger_problems(db, user) == []


def test_a_bad_signature_never_refunds_anything(db, users, two_restaurant_cart):
    user = users["priya"]
    shown = confirm(db, user)
    started = payments.start_payment(db, user, shown["cart_id"])
    remove_from_cart(db, user, shown["branches"][0]["items"][0]["item_id"])
    out = payments.verify_payment(db, user, started["razorpay_order_id"], "pay_TEST_" + "a" * 12, "0" * 64)
    assert out["status"] == "bad_signature" and refunds(db, user) == [] and wallet.balance(db, user) == 0


def test_the_cancel_tool_is_not_reachable_from_the_agent():
    """No token room and no chat cancel (decision 9): the agent's tool list has nothing that cancels or refunds."""
    from app.agent.tools import TOOLS
    assert not [n for n in TOOLS if re.search(r"cancel|refund|wallet|topup", n)], sorted(TOOLS)
