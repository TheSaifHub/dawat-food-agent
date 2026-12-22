"""Topping up the test wallet (W3, D-104). TEST MONEY ONLY: "Test wallet. No real money."

    start_topup(conn, user_id, amount)                                  → a gateway order for exactly that amount, stored by the server
    simulate_topup(conn, user_id, order_id, outcome, method, card, upi) → the simulated gateway's checkout step (D-062)
    verify_topup(conn, user_id, order_id, payment_id, signature)        → checks the signature, THEN credits the ledger, once
    wallet_status(conn, user_id)                                        → balance, limits and how many top-ups are left today

The same shape as paying for a cart (tools/payments.py), on purpose: one gateway switch, one signature rule, one set of fixed
test instruments. What is different is only what a verified payment does: it adds a row to the wallet ledger.

Rules (each has tests and planted bugs):
  · The amount is checked (a whole number of rupees, ₹100 to ₹5,000) and then STORED BY THE SERVER. Verify credits the stored
    amount; the request carries no amount at all.
  · Nothing is credited before the signature checks out. A bad signature changes nothing (no mark an attacker could use).
  · A top-up that would take the wallet above ₹10,000 is refused BEFORE any checkout opens, and checked again under the user's
    lock at credit time (two top-ups started together). A payment that arrives at a full wallet adds nothing, the attempt is
    closed as `failed`, and the user is told plainly.
  · At most 5 top-ups are started per user per Indian calendar day. Opening the same unpaid top-up again is not a new one.
  · Another user's order id looks like "not found". A paid attempt repeated with the same payment id answers the same, once.
"""

import logging
import uuid

from psycopg import Connection

from app.payments import gateway, simulated
from app.tools import wallet

log = logging.getLogger("dawat.wallet")

ATTEMPT_TTL_MINUTES = 30            # an unpaid top-up older than this is not reused

NOT_CONFIGURED = {"status": "payments_not_configured",
                  "message": "Test payments are not set up on this server. Nothing was charged and nothing was added."}
UNAVAILABLE = {"status": "payment_unavailable",
               "message": "Payments are not available right now. Nothing was charged and nothing was added. Please try again in a minute."}
NOT_FOUND = {"status": "not_found", "message": "No such top-up for this user."}
SIM_FAILED = {"status": "payment_failed",
              "message": "The test payment failed. Nothing was charged and nothing was added to the wallet; you can try again."}

# "today" is the Indian calendar day, because that is the user's day (Saif approved 5 a day on 2026-12-07, and the Indian day on
# 2026-12-09). The moment it is "today" at is ONE value, `ref`, passed in: the database's now() in real use, a fixed instant in
# the tests, so the day logic is tested at any hour (a UTC-day bug is caught whatever time the tests run).
_TODAY = "date_trunc('day', %s::timestamptz at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'"


def _ref(conn: Connection, now) -> object:
    return conn.execute("select coalesce(%s::timestamptz, now()) as t", (now,)).fetchone()["t"]


def _started_today(conn: Connection, user_id: uuid.UUID, ref) -> int:
    return conn.execute(f"select count(*)::int as n from public.wallet_topups where user_id = %s and created_at >= {_TODAY}",
                        (user_id, ref)).fetchone()["n"]


def wallet_status(conn: Connection, user_id: uuid.UUID, limit: int = 20, *, now=None) -> dict:
    """GET /wallet: the ledger view plus the top-up allowance. Read only. `now` is for tests (a fixed instant)."""
    view = wallet.get_wallet(conn, user_id, limit)
    left = max(0, wallet.TOPUPS_PER_DAY - _started_today(conn, user_id, _ref(conn, now)))
    answer = {**view, "topups_left_today": left, "topups_per_day": wallet.TOPUPS_PER_DAY}
    # Feature 6: the new app may offer Add money through Razorpay. Absent when off, so a v1.0 app sees exactly the old answer.
    if gateway.checkout_available():
        answer["razorpay_topup"] = True
    return answer


def start_topup(conn: Connection, user_id: uuid.UUID, amount, *, create_order=None, now=None, gw=gateway) -> dict:
    """Open (or reopen) a top-up for exactly `amount` rupees. `create_order` and `now` (a fixed instant) are for tests. `gw`:
    the configured gateway, or gateway.RAZORPAY for the Razorpay checkout routes (feature 6)."""
    if not wallet._whole(amount) or not wallet.MIN_TOPUP <= amount <= wallet.MAX_TOPUP:
        return wallet._invalid(f"A top-up is between ₹{wallet.MIN_TOPUP} and ₹{wallet.MAX_TOPUP}.")
    try:
        key = gw.key_id()
    except gateway.PaymentsNotConfigured:
        return dict(NOT_CONFIGURED)
    wallet._lock(conn, user_id)                                        # two parallel starts wait here
    ref = _ref(conn, now)
    own, own_args = gateway.order_filter(gw)
    live = conn.execute(f"""select topup_id, razorpay_order_id from public.wallet_topups
                            where user_id = %s and status = 'created' and amount = %s
                              and created_at > %s::timestamptz - interval '{ATTEMPT_TTL_MINUTES} minutes'{own}
                            order by created_at desc limit 1""", (user_id, amount, ref, *own_args)).fetchone()
    if live is not None:                                               # opening the same top-up twice is harmless and not a new one
        return _answer(gw, key, live["razorpay_order_id"], amount, live["topup_id"], reused=True)
    now = wallet.balance(conn, user_id)
    if now + amount > wallet.MAX_BALANCE:
        return {"status": "wallet_limit", "balance": now, "max_balance": wallet.MAX_BALANCE,
                "message": f"The test wallet holds at most ₹{wallet.MAX_BALANCE}. It has ₹{now}, so ₹{amount} more does not fit. "
                           "Nothing was charged."}
    if _started_today(conn, user_id, ref) >= wallet.TOPUPS_PER_DAY:
        return {"status": "topup_limit", "per_day": wallet.TOPUPS_PER_DAY,
                "message": f"You can add money to the test wallet {wallet.TOPUPS_PER_DAY} times a day. Try again tomorrow."}
    conn.execute("update public.wallet_topups set status = 'expired' where user_id = %s and status = 'created'", (user_id,))
    topup_id = uuid.uuid4()
    try:
        made = (create_order or gw.create_order)(amount, str(topup_id))
    except gateway.PaymentsNotConfigured:
        return dict(NOT_CONFIGURED)
    except gateway.RazorpayError as e:
        log.warning("top-up order creation failed: %s", e)
        return dict(UNAVAILABLE)
    conn.execute("insert into public.wallet_topups (topup_id, user_id, razorpay_order_id, amount, created_at) values (%s, %s, %s, %s, %s)",
                 (topup_id, user_id, made["razorpay_order_id"], amount, ref))
    return _answer(gw, key, made["razorpay_order_id"], amount, topup_id, reused=False)


def _answer(gw, key: str, razorpay_order_id: str, amount: int, topup_id, *, reused: bool) -> dict:
    return {"status": "ok", "key_id": key, "razorpay_order_id": razorpay_order_id, "amount": amount * 100,
            "amount_rupees": amount, "currency": gateway.CURRENCY, "topup_id": str(topup_id), "reused": reused,
            "name": "Dawat", "gateway": gw.mode(), "label": wallet.LABEL,
            "description": "Test wallet top-up (test payment, no real money)",
            "message": f"Open checkout to add ₹{amount} to the test wallet. This is a test payment; no real money moves."}


def simulate_topup(conn: Connection, user_id: uuid.UUID, razorpay_order_id, outcome, method, card_number=None, upi_id=None) -> dict:
    """The simulated gateway's checkout step for a top-up (D-062): the stand-in for paying in Razorpay's window.
    Fixed test card/UPI values only (anything else is refused and never kept). A success returns the three values for verify."""
    try:
        if gateway.mode() != "simulated":
            return {"status": "payments_not_configured", "message": "The simulated payment gateway is not switched on."}
    except gateway.PaymentsNotConfigured:
        return dict(NOT_CONFIGURED)
    if outcome not in ("success", "failure") or method not in ("card", "upi") or not gateway.ids_look_valid(
            razorpay_order_id, "pay_x", "0" * 64):
        return {"status": "invalid_input", "message": "The payment details are not in the expected form."}
    instrument = simulated.instrument_outcome(method, card_number, upi_id)
    if instrument is None:
        return {"status": "invalid_input",
                "message": "Only the test values are accepted: see the test card and UPI list. Never enter a real card."}
    t = conn.execute("select status from public.wallet_topups where razorpay_order_id = %s and user_id = %s",
                     (razorpay_order_id, user_id)).fetchone()
    if t is None:
        return dict(NOT_FOUND)
    if t["status"] in ("paid", "failed"):
        return {"status": "payment_conflict", "message": "This top-up is already finished."}
    if outcome == "failure" or instrument == "failure":
        return dict(SIM_FAILED)
    payment_id = simulated.new_payment_id()
    return {"status": "ok", "razorpay_order_id": razorpay_order_id, "razorpay_payment_id": payment_id,
            "razorpay_signature": simulated.sign(razorpay_order_id, payment_id),
            "message": "Test payment approved. Now send these three values to /wallet/topup/verify."}


CONFIRM_ANSWERS = {
    "mismatch": {"status": "payment_mismatch",
                 "message": "The payment didn't match this top-up (amount or order), so nothing was added. It was a test payment: no real money moved."},
    "pending": {"status": "payment_pending",
                "message": "The payment is still being confirmed, so nothing was added yet. Nothing is lost; try again in a minute."},
    "failed": {"status": "payment_failed",
               "message": "The payment didn't go through, so nothing was added. Nothing was charged; you can try again."},
    "unavailable": UNAVAILABLE,
}


def verify_topup(conn: Connection, user_id: uuid.UUID, razorpay_order_id, razorpay_payment_id, razorpay_signature, *,
                 gw=gateway) -> dict:
    """Check a finished checkout and, only then, credit the wallet with the amount the SERVER stored for this top-up.
    With gateway.RAZORPAY the payment is also fetched from Razorpay and must be captured, for this order, for exactly the
    stored amount, in INR, before anything is credited (feature 6)."""
    if not gw.ids_look_valid(razorpay_order_id, razorpay_payment_id, razorpay_signature):
        return {"status": "invalid_input", "message": "The payment details are not in the expected form."}
    try:
        gw.key_id()
    except gateway.PaymentsNotConfigured:
        return dict(NOT_CONFIGURED)
    wallet._lock(conn, user_id)                                        # a parallel verify of the same payment waits here, then sees "paid"
    own, own_args = ("", ()) if gw is not gateway.RAZORPAY else gateway.order_filter(gw)
    t = conn.execute(f"""select topup_id, amount, status, razorpay_payment_id from public.wallet_topups
                         where razorpay_order_id = %s and user_id = %s{own} for update""",
                     (razorpay_order_id, user_id, *own_args)).fetchone()
    if t is None:
        return dict(NOT_FOUND)
    if not gw.verify_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
        return {"status": "bad_signature",
                "message": "The payment could not be verified, so nothing was added. If money was taken in the test "
                           "checkout, nothing is lost: try again."}
    if t["status"] == "paid":
        if t["razorpay_payment_id"] != razorpay_payment_id:
            return {"status": "payment_conflict", "message": "This top-up was already paid with a different payment. Nothing was added."}
        return {"status": "already_paid", "amount": t["amount"], "balance": wallet.balance(conn, user_id), "label": wallet.LABEL,
                "message": "Already added; nothing new was added."}
    if t["status"] == "failed":
        return {"status": "payment_conflict", "message": "This top-up was closed without adding money. Nothing was added."}

    confirmed = gw.confirm_payment(razorpay_order_id, razorpay_payment_id, t["amount"] * 100)   # the STORED amount, in paise
    if confirmed != "ok":
        return dict(CONFIRM_ANSWERS.get(confirmed, CONFIRM_ANSWERS["mismatch"]))

    done = wallet.credit_topup(conn, user_id, t["amount"], razorpay_payment_id)     # the STORED amount, never the request's
    if done["status"] == "ok":
        conn.execute("""update public.wallet_topups set status = 'paid', razorpay_payment_id = %s, txn_id = %s
                        where topup_id = %s""", (razorpay_payment_id, done["txn_id"], t["topup_id"]))
        return {"status": "ok", "amount": t["amount"], "balance": done["balance"], "txn_id": done["txn_id"], "label": wallet.LABEL,
                "message": f"₹{t['amount']} was added to the test wallet (test payment, no real money). "
                           f"The balance is ₹{done['balance']}."}
    if done["status"] == "wallet_limit":                               # the wallet filled up while this payment was open
        conn.execute("update public.wallet_topups set status = 'failed', razorpay_payment_id = %s where topup_id = %s",
                     (razorpay_payment_id, t["topup_id"]))
        return {**done, "message": f"The test wallet holds at most ₹{wallet.MAX_BALANCE}, so nothing was added. "
                                   "This was a test payment: no real money moved."}
    return done                                                        # conflict / invalid: nothing was written
