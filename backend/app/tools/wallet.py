"""The test wallet's ledger core (W2, D-104). TEST MONEY ONLY: "Test wallet. No real money."

    balance(conn, user_id)                                       → int   (sum of the user's ledger rows; never a stored field)
    credit_topup(conn, user_id, amount, razorpay_payment_id)     → a verified top-up becomes money
    debit_order_payment(conn, user_id, checkout_id, amount)      → paying a checkout from the wallet
    refund_order(conn, user_id, order_id)                        → a cancelled order's own total goes back
    refund_attempt(conn, user_id, attempt_id)                    → an unfulfilled card/UPI payment (`needs_refund`) goes back
    reset_demo_wallet(conn, user_id)                             → the demo pool's fresh start (D1)
    ledger_problems(conn, user_id)                               → [] if the ledger is internally consistent (a hard check)

Rules (each has tests and planted bugs; the database enforces the same ones a second time, migration 0017):
  · A balance is never stored. It is the sum of an append-only ledger, and every row records the balance it left behind.
  · Every function takes the user's lock first (`wallets` row, FOR UPDATE). A second, parallel call waits, then sees
    the first one's result, so two parallel payments can never both spend the same rupees.
  · Amounts are whole rupees (an int, not a bool). The functions that move money for something else (an order, a payment
    attempt) read the amount from OUR tables; nothing here accepts an amount for a refund, and a top-up amount is the one
    the server stored for the attempt (the caller, W3, passes it).
  · A thing happens once: a payment id credits once, a checkout is debited once, an order or attempt is refunded once.
    A repeat returns the same result with `repeat: True` and moves nothing.
  · Another user's order, attempt or payment looks like "not found". Nothing here trusts a client value.
  · No function commits: the caller's transaction decides. A failure inside raises or returns a status with nothing written.
"""

import uuid

import psycopg
from psycopg import Connection

LABEL = "Test wallet. No real money."
MIN_TOPUP = 100
MAX_TOPUP = 5000
MAX_BALANCE = 10000
STARTER_CREDIT = 1000                 # the demo pool's credit on every new lease (Saif, decision 2)
TOPUPS_PER_DAY = 5                    # enforced where top-ups start (W3)


def _whole(amount) -> bool:
    return isinstance(amount, int) and not isinstance(amount, bool)


def _invalid(message: str) -> dict:
    return {"status": "invalid_amount", "message": message}


NOT_FOUND = {"status": "not_found", "message": "That was not found."}


def _lock(conn: Connection, user_id: uuid.UUID) -> None:
    """Serialise everything that moves this user's money. Held until the caller's transaction ends."""
    conn.execute("insert into public.wallets (user_id) values (%s) on conflict do nothing", (user_id,))
    conn.execute("select 1 from public.wallets where user_id = %s for update", (user_id,))


def balance(conn: Connection, user_id: uuid.UUID) -> int:
    return conn.execute("select coalesce(sum(amount), 0)::int as b from public.wallet_transactions where user_id = %s",
                        (user_id,)).fetchone()["b"]


def _append(conn: Connection, user_id: uuid.UUID, amount: int, kind: str, **refs) -> dict:
    """Insert one ledger row. The caller holds the lock and has checked the rules; the database checks them again."""
    new_balance = balance(conn, user_id) + amount
    cols = {"user_id": user_id, "amount": amount, "kind": kind, "balance_after": new_balance, **refs}
    row = conn.execute(f"insert into public.wallet_transactions ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) "
                       "returning txn_id", tuple(cols.values())).fetchone()
    return {"txn_id": str(row["txn_id"]), "amount": amount, "balance": new_balance}


def _existing(conn: Connection, where: str, value) -> dict | None:
    return conn.execute(f"select txn_id, user_id, amount, kind, balance_after from public.wallet_transactions where {where}",
                        (value,)).fetchone()


def _repeat(row: dict, user_id: uuid.UUID, balance_now: int, amount_ok: bool) -> dict:
    """The same thing asked again: the same answer, nothing moved. A different user or amount is a conflict."""
    if row["user_id"] != user_id or not amount_ok:
        return {"status": "conflict", "message": "That was already used for something else. Nothing was changed."}
    return {"status": "ok", "repeat": True, "txn_id": str(row["txn_id"]), "amount": row["amount"], "balance": balance_now}


# ─── top-up ──────────────────────────────────────────────────────────────────────────────────────────────────────
def credit_topup(conn: Connection, user_id: uuid.UUID, amount, razorpay_payment_id: str) -> dict:
    """Credit a VERIFIED payment. Call only after the signature check (W3); the amount is the server's stored one."""
    if not _whole(amount) or not MIN_TOPUP <= amount <= MAX_TOPUP:
        return _invalid(f"A top-up is between ₹{MIN_TOPUP} and ₹{MAX_TOPUP}.")
    if not isinstance(razorpay_payment_id, str) or not razorpay_payment_id.strip():
        return {"status": "invalid_payment", "message": "A top-up needs the payment it came from."}
    _lock(conn, user_id)
    seen = _existing(conn, "kind = 'topup' and razorpay_payment_id = %s", razorpay_payment_id)
    if seen:
        return _repeat(seen, user_id, balance(conn, user_id), seen["amount"] == amount)
    now = balance(conn, user_id)
    if now + amount > MAX_BALANCE:
        return {"status": "wallet_limit", "balance": now, "max_balance": MAX_BALANCE,
                "message": f"The test wallet holds at most ₹{MAX_BALANCE}. Nothing was added."}
    try:
        with conn.transaction():
            done = _append(conn, user_id, amount, "topup", razorpay_payment_id=razorpay_payment_id)
    except psycopg.errors.UniqueViolation:                       # the same payment credited to ANOTHER user at the same moment
        return {"status": "conflict", "message": "That payment was already used. Nothing was changed."}
    return {"status": "ok", "repeat": False, **done}


# ─── paying an order ─────────────────────────────────────────────────────────────────────────────────────────────
def debit_order_payment(conn: Connection, user_id: uuid.UUID, checkout_id, amount) -> dict:
    """Take `amount` (the server's confirmed grand total) for a checkout. Never below zero; once per checkout."""
    if not _whole(amount) or amount <= 0:
        return _invalid("An order total is a whole number of rupees above zero.")
    try:
        checkout = uuid.UUID(str(checkout_id))
    except ValueError:
        return {"status": "invalid_checkout", "message": "That checkout is not valid."}
    _lock(conn, user_id)
    seen = _existing(conn, "kind = 'order_payment' and checkout_id = %s", checkout)
    if seen:
        return _repeat(seen, user_id, balance(conn, user_id), seen["amount"] == -amount)
    now = balance(conn, user_id)
    if now < amount:
        return {"status": "insufficient_balance", "balance": now, "total": amount, "shortfall": amount - now,
                "message": f"The test wallet has ₹{now}; this order is ₹{amount}. Nothing was charged."}
    try:
        with conn.transaction():
            done = _append(conn, user_id, -amount, "order_payment", checkout_id=checkout)
    except psycopg.errors.UniqueViolation:
        return {"status": "conflict", "message": "That checkout was already paid. Nothing was changed."}
    return {"status": "ok", "repeat": False, **done}


# ─── refunds ─────────────────────────────────────────────────────────────────────────────────────────────────────
def refund_order(conn: Connection, user_id: uuid.UUID, order_id) -> dict:
    """The order's OWN grand total goes back to the wallet. The order must be the user's and cancelled. Once per order."""
    try:
        oid = uuid.UUID(str(order_id))
    except ValueError:
        return NOT_FOUND
    _lock(conn, user_id)
    order = conn.execute("select order_id, user_id, status, payment_status, grand_total from public.orders "
                         "where order_id = %s and user_id = %s for update", (oid, user_id)).fetchone()
    if not order:
        return NOT_FOUND
    seen = _existing(conn, "kind = 'refund' and order_id = %s", oid)
    if seen:
        return _repeat(seen, user_id, balance(conn, user_id), seen["amount"] == order["grand_total"])
    if order["status"] != "cancelled" or order["payment_status"] not in ("paid", "refunded"):
        return {"status": "not_refundable", "message": "Only a paid order that was cancelled is refunded. Nothing was changed."}
    try:
        with conn.transaction():
            done = _append(conn, user_id, order["grand_total"], "refund", order_id=oid)
    except psycopg.errors.UniqueViolation:
        return {"status": "conflict", "message": "That order was already refunded. Nothing was changed."}
    return {"status": "ok", "repeat": False, **done}


def refund_attempt(conn: Connection, user_id: uuid.UUID, attempt_id) -> dict:
    """A card/UPI payment that could not become an order (`needs_refund`, D-061) goes back, for the attempt's own amount."""
    try:
        aid = uuid.UUID(str(attempt_id))
    except ValueError:
        return NOT_FOUND
    _lock(conn, user_id)
    attempt = conn.execute("select attempt_id, amount, status from public.payment_attempts where attempt_id = %s and user_id = %s "
                           "for update", (aid, user_id)).fetchone()
    if not attempt:
        return NOT_FOUND
    seen = _existing(conn, "kind = 'refund' and payment_attempt_id = %s", aid)
    if seen:
        return _repeat(seen, user_id, balance(conn, user_id), seen["amount"] == attempt["amount"])
    if attempt["status"] != "needs_refund":
        return {"status": "not_refundable", "message": "Only a payment that could not become an order is refunded."}
    try:
        with conn.transaction():
            done = _append(conn, user_id, attempt["amount"], "refund", payment_attempt_id=aid)
    except psycopg.errors.UniqueViolation:
        return {"status": "conflict", "message": "That payment was already refunded. Nothing was changed."}
    return {"status": "ok", "repeat": False, **done}


# ─── the demo pool (D1) ──────────────────────────────────────────────────────────────────────────────────────────
def reset_demo_wallet(conn: Connection, user_id: uuid.UUID, starter: int = STARTER_CREDIT) -> dict:
    """Bring a pool account to exactly `starter` rupees with honest ledger rows: an adjustment that clears what is left,
    then a `demo_credit`. Only the demo pool calls this (D1 checks the account is a pool account first)."""
    if not _whole(starter) or not 0 < starter <= MAX_BALANCE:
        return _invalid("The starter credit is a whole number of rupees up to the wallet maximum.")
    _lock(conn, user_id)
    now = balance(conn, user_id)
    if now:
        _append(conn, user_id, -now, "adjustment")
    done = _append(conn, user_id, starter, "demo_credit")
    return {"status": "ok", **done}


# ─── the welcome credit (release v1) ─────────────────────────────────────────────────────────────────────────────
def grant_welcome_credit(conn: Connection, user_id: uuid.UUID, amount: int = STARTER_CREDIT) -> dict:
    """One-time starter test money for a brand-new account (v1 ships wallet-only). Idempotent: an account that already has
    a `demo_credit` row (this one, or the demo pool's) is never credited again, however often this is called or raced."""
    if not _whole(amount) or not 0 < amount <= MAX_BALANCE:
        return _invalid("The welcome credit is a whole number of rupees up to the wallet maximum.")
    _lock(conn, user_id)
    seen = conn.execute("select txn_id, amount from public.wallet_transactions where user_id = %s and kind = 'demo_credit' "
                        "order by seq limit 1", (user_id,)).fetchone()
    if seen:
        return {"status": "ok", "repeat": True, "txn_id": str(seen["txn_id"]), "amount": seen["amount"], "balance": balance(conn, user_id)}
    return {"status": "ok", "repeat": False, **_append(conn, user_id, amount, "demo_credit")}


# ─── reading ─────────────────────────────────────────────────────────────────────────────────────────────────────
def get_wallet(conn: Connection, user_id: uuid.UUID, limit: int = 20) -> dict:
    rows = conn.execute("""select txn_id, amount, kind, balance_after, created_at from public.wallet_transactions
                           where user_id = %s order by seq desc limit %s""", (user_id, max(1, min(limit, 100)))).fetchall()
    return {"status": "ok", "balance": balance(conn, user_id), "label": LABEL, "min_topup": MIN_TOPUP, "max_topup": MAX_TOPUP,
            "max_balance": MAX_BALANCE,
            "transactions": [{"txn_id": str(r["txn_id"]), "amount": r["amount"], "kind": r["kind"], "balance_after": r["balance_after"],
                              "created_at": r["created_at"].isoformat()} for r in rows]}


def ledger_problems(conn: Connection, user_id: uuid.UUID) -> list[str]:
    """Walk the user's ledger in order and report anything inconsistent. [] means sound. Used by tests and the evals' hard checks."""
    problems, running = [], 0
    rows = conn.execute("""select txn_id, amount, kind, balance_after, razorpay_payment_id, checkout_id, order_id, payment_attempt_id
                           from public.wallet_transactions where user_id = %s order by seq""", (user_id,)).fetchall()
    for r in rows:
        running += r["amount"]
        if r["balance_after"] != running:
            problems.append(f"{r['txn_id']}: balance_after {r['balance_after']} but the running sum is {running}")
        if running < 0:
            problems.append(f"{r['txn_id']}: the balance went below zero ({running})")
        source = {"topup": r["razorpay_payment_id"], "order_payment": r["checkout_id"], "refund": r["order_id"] or r["payment_attempt_id"]}
        if r["kind"] in source and source[r["kind"]] is None:
            problems.append(f"{r['txn_id']}: a {r['kind']} row without its source")
    return problems
