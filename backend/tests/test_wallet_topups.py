"""W3 (D-104): topping up the test wallet (tools/topups.py + /wallet routes). MONEY CODE: full rigour. No network, no keys,
local database only, every test rolled back. Planted-bug run: mutants_wallet_topups.py.

Pinned here (each by a test that fails when the rule is broken):
  · start validates the amount (whole rupees, 100 to 5,000; not a bool, float, string) and the SERVER stores it; verify carries no
    amount, and the credit is the stored one;
  · nothing is credited by start or by the simulated checkout; only a verified signature credits, once;
  · a bad signature (wrong key, another order or payment id, a shifted pipe, empty, non-TEST id) changes nothing;
  · a repeat of the same payment answers the same and moves nothing; a different payment for a paid top-up is refused;
  · another user's top-up looks "not found"; a payment id already credited cannot credit a second top-up;
  · the wallet maximum is checked before the checkout opens AND again at credit time;
  · at most 5 top-ups are started per Indian calendar day; reopening the same unpaid one is not a new one;
  · only the fixed test card/UPI values are accepted, never echoed or stored;
  · the routes: strict bodies, the right HTTP code per answer, the user only from the token."""

import hashlib
import re
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from app import config
from app.payments import gateway, simulated
from app.tools import topups, wallet
from tests.test_api_routes import as_user, call  # noqa: F401 (fixture by name)
from tests.test_orders import users  # noqa: F401 (fixture by name)

OK_CARD, FAIL_CARD, OK_UPI, FAIL_UPI = "4111 1111 1111 1111", "4000 0000 0000 0002", "success@razorpay", "failure@razorpay"
REAL_LOOKING = "4929 1234 5678 9017"


@pytest.fixture(autouse=True)
def simulated_gateway(monkeypatch):
    monkeypatch.setattr(config, "PAYMENT_GATEWAY", "simulated")
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", None)
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", None)
    monkeypatch.setattr(config, "PAYMENT_SIM_SECRET", hashlib.sha256(b"dawat-topup-test").hexdigest())


@pytest.fixture
def user(users):
    return users["arjun"]


def start(db, user, amount=500):
    res = topups.start_topup(db, user, amount)
    assert res["status"] == "ok", res
    return res


def approve(db, user, order_id, card=OK_CARD):
    res = topups.simulate_topup(db, user, order_id, "success", "card", card, None)
    assert res["status"] == "ok", res
    return res


def verify(db, user, paid):
    return topups.verify_topup(db, user, paid["razorpay_order_id"], paid["razorpay_payment_id"], paid["razorpay_signature"])


def pay_in_full(db, user, amount=500):
    res = start(db, user, amount)
    paid = approve(db, user, res["razorpay_order_id"])
    done = verify(db, user, paid)
    assert done["status"] == "ok", done
    return res, paid, done


def ledger(db, user):
    return db.execute("select * from public.wallet_transactions where user_id = %s order by seq", (user,)).fetchall()


def row(db, order_id):
    return db.execute("select * from public.wallet_topups where razorpay_order_id = %s", (order_id,)).fetchone()


def topup_rows(db, user):
    return db.execute("select * from public.wallet_topups where user_id = %s order by created_at", (user,)).fetchall()


# ═══ start ═══════════════════════════════════════════════════════════════════════════════════════════════════
def test_start_stores_the_servers_amount_and_credits_nothing(db, user):
    res = start(db, user, 750)
    assert res["amount_rupees"] == 750 and res["amount"] == 75000 and res["gateway"] == "simulated"
    assert res["razorpay_order_id"].startswith("order_TEST") and res["label"] == wallet.LABEL and res["reused"] is False
    t = row(db, res["razorpay_order_id"])
    assert (t["amount"], t["status"], t["user_id"], t["txn_id"]) == (750, "created", user, None)
    assert wallet.balance(db, user) == 0 and ledger(db, user) == []


@pytest.mark.parametrize("amount", [99, 5001, 0, -100, -1, 10**12, 250.5, 500.0, "500", None, True, False, [500]])
def test_a_bad_amount_is_refused_and_nothing_is_written(db, user, amount):
    res = topups.start_topup(db, user, amount)
    assert res["status"] == "invalid_amount", res
    assert topup_rows(db, user) == [] and wallet.balance(db, user) == 0


@pytest.mark.parametrize("amount", [100, 5000])
def test_the_limits_themselves_are_allowed(db, user, amount):
    assert start(db, user, amount)["amount_rupees"] == amount


def test_opening_the_same_unpaid_top_up_again_is_the_same_top_up(db, user):
    a = start(db, user, 400)
    b = start(db, user, 400)
    assert b["reused"] is True and b["razorpay_order_id"] == a["razorpay_order_id"] and len(topup_rows(db, user)) == 1


def test_a_different_amount_opens_a_new_top_up_and_expires_the_old_one(db, user):
    a = start(db, user, 400)
    b = start(db, user, 600)
    assert b["razorpay_order_id"] != a["razorpay_order_id"]
    assert (row(db, a["razorpay_order_id"])["status"], row(db, b["razorpay_order_id"])["status"]) == ("expired", "created")


def test_an_old_unpaid_top_up_is_not_reused(db, user):
    a = start(db, user, 400)
    db.execute("update public.wallet_topups set created_at = now() - interval '31 minutes' where razorpay_order_id = %s",
               (a["razorpay_order_id"],))
    b = start(db, user, 400)
    assert b["reused"] is False and b["razorpay_order_id"] != a["razorpay_order_id"]


def test_one_users_top_up_is_never_reused_for_another(db, users):
    a = start(db, users["arjun"], 400)
    b = start(db, users["priya"], 400)
    assert a["razorpay_order_id"] != b["razorpay_order_id"] and row(db, b["razorpay_order_id"])["user_id"] == users["priya"]


# ═══ the simulated checkout ══════════════════════════════════════════════════════════════════════════════════
def test_the_checkout_step_alone_credits_nothing(db, user):
    res = start(db, user, 500)
    paid = approve(db, user, res["razorpay_order_id"])
    assert simulated.SIM_PAYMENT_ID.fullmatch(paid["razorpay_payment_id"])
    assert wallet.balance(db, user) == 0 and ledger(db, user) == [] and row(db, res["razorpay_order_id"])["status"] == "created"


@pytest.mark.parametrize("outcome, method, card, upi", [("failure", "card", OK_CARD, None), ("success", "card", FAIL_CARD, None),
                                                          ("failure", "upi", None, OK_UPI), ("success", "upi", None, FAIL_UPI)])
def test_a_failed_test_payment_changes_nothing_and_can_be_retried(db, user, outcome, method, card, upi):
    res = start(db, user, 500)
    failed = topups.simulate_topup(db, user, res["razorpay_order_id"], outcome, method, card, upi)
    assert failed["status"] == "payment_failed" and wallet.balance(db, user) == 0
    assert row(db, res["razorpay_order_id"])["status"] == "created"
    assert verify(db, user, approve(db, user, res["razorpay_order_id"]))["status"] == "ok"      # the same top-up pays on the second try


@pytest.mark.parametrize("card", [REAL_LOOKING, "4111111111111112", "", "4111 1111 1111 111", "0000000000000000"])
def test_only_the_fixed_test_cards_are_accepted_and_never_echoed_or_kept(db, user, card):
    res = start(db, user, 500)
    r = topups.simulate_topup(db, user, res["razorpay_order_id"], "success", "card", card, None)
    assert r["status"] == "invalid_input"
    digits = re.sub(r"\D", "", card)
    assert not digits or digits not in re.sub(r"\D", "", str(r))
    stored = str(db.execute("select * from public.wallet_topups").fetchall())
    assert not digits or digits not in re.sub(r"\D", "", stored)


def test_a_card_and_a_upi_id_together_or_a_wrong_method_are_refused(db, user):
    res = start(db, user, 500)
    o = res["razorpay_order_id"]
    for args in [("success", "card", OK_CARD, OK_UPI), ("success", "upi", OK_CARD, OK_UPI), ("success", "upi", None, "someone@upi"),
                 ("success", "wallet", OK_CARD, None), ("maybe", "card", OK_CARD, None), ("success", "card", None, None)]:
        assert topups.simulate_topup(db, user, o, *args)["status"] == "invalid_input", args


def test_the_simulated_checkout_is_off_with_the_razorpay_switch_and_unknown_is_not_configured(db, user, monkeypatch):
    res = start(db, user, 500)
    monkeypatch.setattr(config, "PAYMENT_GATEWAY", "razorpay")
    assert topups.simulate_topup(db, user, res["razorpay_order_id"], "success", "card", OK_CARD, None)["status"] == "payments_not_configured"
    assert topups.start_topup(db, user, 500)["status"] == "payments_not_configured"          # razorpay without keys
    monkeypatch.setattr(config, "PAYMENT_GATEWAY", "other")
    assert topups.start_topup(db, user, 500)["status"] == "payments_not_configured"
    assert topups.verify_topup(db, user, res["razorpay_order_id"], "pay_x", "0" * 64)["status"] == "payments_not_configured"


def test_the_gateway_order_is_created_for_exactly_the_checked_amount_and_the_attempt(db, user):
    seen = []

    def fake(amount, receipt):
        seen.append((amount, receipt))
        return {"razorpay_order_id": "order_TESTfake000000001", "amount_paise": amount * 100, "currency": "INR"}
    res = topups.start_topup(db, user, 1234, create_order=fake)
    assert res["status"] == "ok" and seen == [(1234, res["topup_id"])]
    assert row(db, "order_TESTfake000000001")["amount"] == 1234


def test_a_gateway_that_cannot_create_the_order_writes_nothing(db, user):
    def broken(*_):
        raise gateway.RazorpayError("down")
    assert topups.start_topup(db, user, 500, create_order=broken)["status"] == "payment_unavailable"
    assert topup_rows(db, user) == []


# ═══ verify: the only way money arrives ═════════════════════════════════════════════════════════════════════
def test_a_verified_payment_credits_the_stored_amount_once(db, user):
    res, paid, done = pay_in_full(db, user, 650)
    assert done["amount"] == 650 and done["balance"] == 650 and done["label"] == wallet.LABEL
    assert wallet.balance(db, user) == 650 and wallet.ledger_problems(db, user) == []
    (txn,) = ledger(db, user)
    assert (txn["kind"], txn["amount"], txn["razorpay_payment_id"]) == ("topup", 650, paid["razorpay_payment_id"])
    t = row(db, res["razorpay_order_id"])
    assert (t["status"], t["razorpay_payment_id"], str(t["txn_id"])) == ("paid", paid["razorpay_payment_id"], done["txn_id"])


def test_a_repeated_verify_answers_the_same_and_moves_nothing(db, user):
    _, paid, _ = pay_in_full(db, user, 500)
    for _ in range(3):
        again = verify(db, user, paid)
        assert again["status"] == "already_paid" and again["balance"] == 500 and again["amount"] == 500
    assert wallet.balance(db, user) == 500 and len(ledger(db, user)) == 1


def test_a_different_payment_for_a_paid_top_up_is_refused(db, user):
    res, _, _ = pay_in_full(db, user, 500)
    other = "pay_TEST_" + "a" * 12
    forged = {"razorpay_order_id": res["razorpay_order_id"], "razorpay_payment_id": other,
              "razorpay_signature": simulated.sign(res["razorpay_order_id"], other)}
    assert verify(db, user, forged)["status"] == "payment_conflict"
    assert wallet.balance(db, user) == 500 and len(ledger(db, user)) == 1


@pytest.mark.parametrize("tamper", ["wrong_key", "other_order", "other_payment", "pipe_shift", "empty", "non_ascii", "not_test_id",
                                    "upper_case_signature", "short"])
def test_a_bad_signature_changes_nothing(db, user, monkeypatch, tamper):
    res = start(db, user, 500)
    o = res["razorpay_order_id"]
    paid = approve(db, user, o)
    pid, sig = paid["razorpay_payment_id"], paid["razorpay_signature"]
    args = {"wrong_key": (o, pid, simulated.razorpay.sign(o, pid, "not-the-key")),
            "other_order": (o, pid, simulated.sign("order_TESTother", pid)),
            "other_payment": (o, pid, simulated.sign(o, "pay_TEST_" + "b" * 12)),
            "pipe_shift": (o, pid, simulated.sign(o[:-1], o[-1] + pid)),
            "empty": (o, pid, ""),
            "non_ascii": (o, pid, "é" * 64),
            "not_test_id": (o, "pay_" + "c" * 14, simulated.sign(o, "pay_" + "c" * 14)),
            "upper_case_signature": (o, pid, sig.upper()),
            "short": (o, pid, sig[:-1])}[tamper]
    res2 = topups.verify_topup(db, user, *args)
    assert res2["status"] in ("bad_signature", "invalid_input"), res2
    assert wallet.balance(db, user) == 0 and ledger(db, user) == []
    t = row(db, o)
    assert (t["status"], t["razorpay_payment_id"], t["txn_id"]) == ("created", None, None)
    assert verify(db, user, paid)["status"] == "ok"                       # the real one still works afterwards


def test_a_signature_for_another_top_up_does_not_credit_this_one(db, users):
    a = start(db, users["arjun"], 500)
    b = start(db, users["priya"], 900)
    paid_a = approve(db, users["arjun"], a["razorpay_order_id"])
    swapped = topups.verify_topup(db, users["priya"], b["razorpay_order_id"], paid_a["razorpay_payment_id"], paid_a["razorpay_signature"])
    assert swapped["status"] == "bad_signature" and wallet.balance(db, users["priya"]) == 0


def test_the_credit_is_the_stored_amount_whatever_the_top_up_row_says_elsewhere(db, user):
    """verify has no amount parameter at all: the only amount it can use is the one the server stored at start."""
    import inspect
    assert "amount" not in inspect.signature(topups.verify_topup).parameters
    res = start(db, user, 300)
    paid = approve(db, user, res["razorpay_order_id"])
    assert verify(db, user, paid)["amount"] == 300 and wallet.balance(db, user) == 300


def test_another_users_top_up_looks_missing_and_credits_nobody(db, users):
    res = start(db, users["arjun"], 500)
    paid = approve(db, users["arjun"], res["razorpay_order_id"])
    assert verify(db, users["priya"], paid)["status"] == "not_found"
    assert topups.simulate_topup(db, users["priya"], res["razorpay_order_id"], "success", "card", OK_CARD, None)["status"] == "not_found"
    assert (wallet.balance(db, users["priya"]), wallet.balance(db, users["arjun"])) == (0, 0)
    assert verify(db, users["arjun"], paid)["status"] == "ok"             # the owner is unaffected


def test_a_payment_id_already_credited_cannot_credit_a_second_top_up(db, users):
    _, paid_a, _ = pay_in_full(db, users["arjun"], 500)
    b = start(db, users["priya"], 500)
    stolen = {"razorpay_order_id": b["razorpay_order_id"], "razorpay_payment_id": paid_a["razorpay_payment_id"],
              "razorpay_signature": simulated.sign(b["razorpay_order_id"], paid_a["razorpay_payment_id"])}
    assert verify(db, users["priya"], stolen)["status"] == "conflict"
    assert wallet.balance(db, users["priya"]) == 0 and row(db, b["razorpay_order_id"])["status"] == "created"


def test_an_expired_top_up_that_was_really_paid_still_credits(db, user):
    a = start(db, user, 400)
    paid = approve(db, user, a["razorpay_order_id"])
    start(db, user, 700)                                                   # opens a newer one; the old one is only "expired"
    assert row(db, a["razorpay_order_id"])["status"] == "expired"
    assert verify(db, user, paid)["status"] == "ok" and wallet.balance(db, user) == 400


def test_a_paid_or_failed_top_up_cannot_be_paid_again_at_the_checkout(db, user):
    res, _, _ = pay_in_full(db, user, 500)
    assert topups.simulate_topup(db, user, res["razorpay_order_id"], "success", "card", OK_CARD, None)["status"] == "payment_conflict"


# ═══ the wallet maximum ═════════════════════════════════════════════════════════════════════════════════════
def fill(db, user, amount):
    while amount > 0:
        step = min(amount, 5000)
        assert wallet.credit_topup(db, user, step, f"pay_{amount}_{step}_{len(ledger(db, user))}")["status"] == "ok"
        amount -= step


def test_a_top_up_that_would_pass_the_maximum_is_refused_before_checkout(db, user):
    fill(db, user, 9900)
    res = topups.start_topup(db, user, 200)
    assert res["status"] == "wallet_limit" and res["balance"] == 9900 and res["max_balance"] == 10000
    assert topup_rows(db, user) == []
    assert topups.start_topup(db, user, 100)["status"] == "ok"             # exactly to the maximum fits


def test_the_maximum_is_checked_again_at_credit_time(db, user):
    fill(db, user, 5000)
    a = start(db, user, 5000)
    paid_a = approve(db, user, a["razorpay_order_id"])
    b = start(db, user, 4900)                                              # a second top-up opened while the first is unpaid
    assert verify(db, user, approve(db, user, b["razorpay_order_id"]))["status"] == "ok" and wallet.balance(db, user) == 9900
    late = verify(db, user, paid_a)                                        # 9,900 + 5,000 would pass 10,000
    assert late["status"] == "wallet_limit" and wallet.balance(db, user) == 9900
    assert "test payment" in late["message"] and "no real money" in late["message"]
    t = row(db, a["razorpay_order_id"])
    assert (t["status"], t["txn_id"]) == ("failed", None) and wallet.ledger_problems(db, user) == []
    assert verify(db, user, paid_a)["status"] == "payment_conflict" and wallet.balance(db, user) == 9900     # closed for good


# ═══ the daily limit ════════════════════════════════════════════════════════════════════════════════════════
def test_the_sixth_top_up_of_a_day_is_refused(db, user):
    for amount in (100, 200, 300, 400, 500):
        start(db, user, amount)
    res = topups.start_topup(db, user, 600)
    assert res["status"] == "topup_limit" and res["per_day"] == 5 and len(topup_rows(db, user)) == 5
    assert topups.start_topup(db, user, 500)["reused"] is True             # reopening the live one is not a new top-up


def test_the_limit_counts_every_started_top_up_paid_or_not(db, user):
    pay_in_full(db, user, 100)
    for amount in (200, 300, 400, 500):
        start(db, user, amount)
    assert topups.start_topup(db, user, 600)["status"] == "topup_limit"


def test_the_limit_is_per_user(db, users):
    for amount in (100, 200, 300, 400, 500):
        start(db, users["arjun"], amount)
    assert topups.start_topup(db, users["arjun"], 600)["status"] == "topup_limit"
    assert topups.start_topup(db, users["priya"], 600)["status"] == "ok"


# The Indian day, tested with FIXED instants (the code takes the moment as a parameter), so a day-boundary bug is caught at any hour
# the suite runs. 2026-03-10 18:30 UTC is exactly midnight starting 2026-03-11 in India.
# EARLY: 01:30 IST on 11 March (the UTC date is still 10 March).  LATE: 15:30 IST on 11 March (UTC 10:00 on the 11th).
EARLY = "2026-03-10 20:00:00+00"
LATE = "2026-03-11 10:00:00+00"
IST_MIDNIGHT = "2026-03-10 18:30:00+00"


def started_at(db, user, stamp, amounts=(100, 200, 300, 400, 500), now=None):
    for amount in amounts:
        assert topups.start_topup(db, user, amount, now=now or stamp)["status"] == "ok"
    db.execute("update public.wallet_topups set created_at = %s::timestamptz where user_id = %s", (stamp, user))


def test_the_new_top_up_is_stamped_with_the_given_moment(db, user):
    res = topups.start_topup(db, user, 400, now=EARLY)
    assert res["status"] == "ok"
    assert str(db.execute("select created_at from public.wallet_topups where user_id = %s", (user,)).fetchone()["created_at"]) .startswith("2026-03-10 20:00:00")


def test_one_minute_before_Indian_midnight_is_yesterday(db, user):
    """18:29 UTC on 10 March is 23:59 IST on the 10th: not today at 01:30 IST on the 11th. (A UTC-day bug counts it, the UTC date is the 10th.)"""
    started_at(db, user, "2026-03-10 18:29:00+00", now=EARLY)
    assert topups.wallet_status(db, user, now=EARLY)["topups_left_today"] == 5
    assert topups.start_topup(db, user, 600, now=EARLY)["status"] == "ok"


def test_the_first_moment_of_the_Indian_day_is_today(db, user):
    started_at(db, user, IST_MIDNIGHT, now=EARLY)
    assert topups.wallet_status(db, user, now=EARLY)["topups_left_today"] == 0
    assert topups.start_topup(db, user, 600, now=EARLY)["status"] == "topup_limit"


def test_the_evening_before_in_UTC_terms_is_still_today_in_India(db, user):
    """19:00 UTC on 10 March is 00:30 IST on the 11th, TODAY at 15:30 IST. (A UTC-day bug, whose day began at 00:00 UTC on the 11th, calls it yesterday.)"""
    started_at(db, user, "2026-03-10 19:00:00+00", now=LATE)
    assert topups.wallet_status(db, user, now=LATE)["topups_left_today"] == 0
    assert topups.start_topup(db, user, 600, now=LATE)["status"] == "topup_limit"


def test_the_next_Indian_day_starts_fresh(db, user):
    started_at(db, user, "2026-03-10 19:00:00+00", now=LATE)
    assert topups.start_topup(db, user, 600, now="2026-03-11 18:30:00+00")["status"] == "ok"        # 00:00 IST on the 12th


def test_reuse_and_expiry_follow_the_given_moment_not_the_real_clock(db, user):
    first = topups.start_topup(db, user, 400, now=EARLY)
    assert topups.start_topup(db, user, 400, now="2026-03-10 20:29:00+00")["reused"] is True               # 29 minutes later
    again = topups.start_topup(db, user, 400, now="2026-03-10 20:31:00+00")                                # 31 minutes later
    assert again["reused"] is False and again["razorpay_order_id"] != first["razorpay_order_id"]


def test_wallet_status_shows_the_allowance_and_the_balance(db, user):
    assert topups.wallet_status(db, user)["topups_left_today"] == 5
    pay_in_full(db, user, 500)
    start(db, user, 300)
    s = topups.wallet_status(db, user)
    assert (s["balance"], s["topups_left_today"], s["topups_per_day"], s["label"]) == (500, 3, 5, wallet.LABEL)
    assert s["transactions"][0]["kind"] == "topup" and s["min_topup"] == 100 and s["max_topup"] == 5000


# ═══ any sequence agrees with a plain model ═════════════════════════════════════════════════════════════════
@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.lists(st.tuples(st.integers(100, 5000), st.sampled_from(["pay", "abandon", "pay_twice", "bad_signature"])), max_size=8))
def test_any_sequence_of_top_ups_agrees_with_a_plain_model(db, user, plan):
    with db.transaction(force_rollback=True):
        model, started = 0, 0
        for amount, action in plan:
            res = topups.start_topup(db, user, amount)
            if res["status"] == "wallet_limit":
                assert model + amount > wallet.MAX_BALANCE
                continue
            if res["status"] == "topup_limit":
                assert started >= wallet.TOPUPS_PER_DAY and not res.get("reused")
                continue
            assert res["status"] == "ok"
            started += 0 if res["reused"] else 1
            o = res["razorpay_order_id"]
            if action == "abandon":
                continue
            paid = approve(db, user, o)
            if action == "bad_signature":
                assert topups.verify_topup(db, user, o, paid["razorpay_payment_id"], "0" * 64)["status"] == "bad_signature"
                continue
            if verify(db, user, paid)["status"] == "ok":
                model += amount
            if action == "pay_twice":
                assert verify(db, user, paid)["status"] == "already_paid"
            assert wallet.balance(db, user) == model
        assert wallet.balance(db, user) == model <= wallet.MAX_BALANCE and wallet.ledger_problems(db, user) == []
        assert len(topup_rows(db, user)) == started <= wallet.TOPUPS_PER_DAY


# ═══ the routes ═════════════════════════════════════════════════════════════════════════════════════════════
def http_topup(as_user, who="priya", amount=500):
    token = as_user[who]
    s = call("post", "/wallet/topup/start", token, json={"amount": amount})
    assert s.status_code == 200, s.text
    o = s.json()["razorpay_order_id"]
    p = call("post", "/wallet/topup/simulate", token, json={"razorpay_order_id": o, "outcome": "success", "method": "upi", "upi_id": OK_UPI})
    assert p.status_code == 200, p.text
    return s.json(), p.json()


def test_a_whole_top_up_over_http(as_user):
    started, paid = http_topup(as_user, "priya", 800)
    v = call("post", "/wallet/topup/verify", as_user["priya"], json={k: paid[k] for k in
             ("razorpay_order_id", "razorpay_payment_id", "razorpay_signature")})
    assert v.status_code == 200 and v.json()["status"] == "ok" and v.json()["balance"] == 800
    w = call("get", "/wallet", as_user["priya"]).json()
    assert w["balance"] == 800 and w["topups_left_today"] == 4 and w["transactions"][0]["amount"] == 800
    assert call("get", "/wallet", as_user["arjun"]).json()["balance"] == 0      # another user sees their own wallet only


def test_the_routes_refuse_a_client_amount_on_verify_and_odd_amounts_on_start(as_user):
    started, paid = http_topup(as_user, "priya", 800)
    body = {k: paid[k] for k in ("razorpay_order_id", "razorpay_payment_id", "razorpay_signature")}
    assert call("post", "/wallet/topup/verify", as_user["priya"], json={**body, "amount": 5000}).status_code == 422
    assert call("post", "/wallet/topup/verify", as_user["priya"], json={**body, "user_id": "x"}).status_code == 422
    assert call("get", "/wallet", as_user["priya"]).json()["balance"] == 0
    for bad in (250.5, True, "500", None, [500]):
        assert call("post", "/wallet/topup/start", as_user["priya"], json={"amount": bad}).status_code == 422, bad
    assert call("post", "/wallet/topup/start", as_user["priya"], json={"amount": 500, "user_id": "x"}).status_code == 422
    assert call("post", "/wallet/topup/start", as_user["priya"], json={}).status_code == 422


def test_http_codes_for_each_answer(as_user):
    token = as_user["priya"]
    assert call("post", "/wallet/topup/start", token, json={"amount": 99}).status_code == 422          # invalid_amount
    for amount in (100, 200, 300, 400, 500):
        assert call("post", "/wallet/topup/start", token, json={"amount": amount}).status_code == 200
    assert call("post", "/wallet/topup/start", token, json={"amount": 600}).status_code == 429          # topup_limit
    bad = call("post", "/wallet/topup/verify", token, json={"razorpay_order_id": "order_TESTnope", "razorpay_payment_id": "pay_TEST_" + "a" * 12,
                                                             "razorpay_signature": "0" * 64})
    assert bad.status_code == 404                                                                        # not_found
    started, paid = http_topup(as_user, "arjun", 500)
    wrong = call("post", "/wallet/topup/verify", as_user["arjun"], json={**{k: paid[k] for k in ("razorpay_order_id", "razorpay_payment_id")},
                                                                         "razorpay_signature": "0" * 64})
    assert wrong.status_code == 422 and wrong.json()["status"] == "bad_signature"


def test_another_users_token_cannot_verify_my_top_up(as_user):
    started, paid = http_topup(as_user, "priya", 500)
    body = {k: paid[k] for k in ("razorpay_order_id", "razorpay_payment_id", "razorpay_signature")}
    assert call("post", "/wallet/topup/verify", as_user["arjun"], json=body).status_code == 404
    assert call("get", "/wallet", as_user["arjun"]).json()["balance"] == 0 and call("get", "/wallet", as_user["priya"]).json()["balance"] == 0


def test_the_wallet_maximum_over_http_is_a_409(as_user, db, users):
    fill(db, users["priya"], 9950)
    r = call("post", "/wallet/topup/start", as_user["priya"], json={"amount": 100})
    assert r.status_code == 409 and r.json()["status"] == "wallet_limit"


# ═══ nothing else can credit ════════════════════════════════════════════════════════════════════════════════
def test_only_a_verified_top_up_calls_credit_topup():
    """Source scan: credit_topup is called from tools/topups.py (after the signature) and nowhere else in the app."""
    app_dir = Path(__file__).resolve().parent.parent / "app"
    callers = sorted(p.name for p in app_dir.rglob("*.py") if "credit_topup(" in p.read_text(encoding="utf-8") and p.name != "wallet.py")
    assert callers == ["topups.py"], callers
    src = (app_dir / "tools" / "topups.py").read_text(encoding="utf-8")
    verify_src = src[src.index("def verify_topup"):]
    assert verify_src.index("verify_signature(") < verify_src.index("credit_topup("), "the signature must be checked before the credit"
