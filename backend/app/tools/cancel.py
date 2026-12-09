"""Cancelling an order, with the refund going to the test wallet (W5, D-104). TEST MONEY ONLY: "Test wallet. No real money."

    cancel_order(conn, user_id, order_id)

Who and when (Saif, 2026-12-07): the signed-in owner, while the order is Placed or Confirmed, i.e. anything before Preparing
(about 135 seconds on the simulated schedule). The window is read from the order's STATUS after the progress events that are
due have been written (tracking.advance), under the order's row lock, so a cancel and the clock can never both win.

One transaction (a savepoint, so a failure leaves nothing half done):
    lock the user's wallet, then the order row → check → status `cancelled` + payment_status `refunded` + a `cancelled`
    status event → the refund row in the ledger, for the order's OWN grand_total (read from our table; nothing here accepts
    an amount). A repeat (double tap, retry, two parallel calls) finds the order already cancelled and returns the same
    answer with `repeat: True`; the ledger's unique key on order_id means a second refund can never exist.

Never cancellable: someone else's order (looks "not found"), a sample order of a demo account, an unpaid order, an order that
is Preparing or later, a delivered order. Refunds always go to the wallet, whatever the payment method (Saif, decision 5).
There is no cancel tool for the agent (no token room): cancel is a button on the order screen.
"""

import uuid

from psycopg import Connection

from app.tools import tracking, wallet
from app.tools.orders import NOT_FOUND, order_number

CANCELLABLE = ("placed", "confirmed")


class _Undo(Exception):
    """Raised inside the savepoint to roll everything back and carry the answer out."""

    def __init__(self, answer: dict):
        self.answer = answer


def _not_cancellable(message: str) -> dict:
    return {"status": "not_cancellable", "message": message}


def cancel_order(conn: Connection, user_id: uuid.UUID, order_id) -> dict:
    try:
        oid = uuid.UUID(str(order_id))
    except ValueError:
        return dict(NOT_FOUND)
    wallet._lock(conn, user_id)                                   # same lock order as every wallet call: wallet first, then the order
    o = conn.execute("""select order_id, order_no, status, payment_status, is_sample, grand_total from public.orders
                        where order_id = %s and user_id = %s for update""", (oid, user_id)).fetchone()
    if o is None:
        return dict(NOT_FOUND)
    if o["status"] == "cancelled":                                # a repeat: the same answer, no second refund (the ledger refuses one)
        again = wallet.refund_order(conn, user_id, oid)
        if again["status"] == "ok":
            return _done(o, again, repeat=True)
        return _not_cancellable("This order was cancelled. Nothing more was changed.")
    if o["is_sample"]:
        return _not_cancellable("This is a sample order. It can't be cancelled.")
    if o["payment_status"] != "paid":
        return _not_cancellable("Only a paid order can be cancelled.")
    tracking.advance(conn, user_id, oid)                          # write the progress that is already due, then read the true status
    status = conn.execute("select status from public.orders where order_id = %s", (oid,)).fetchone()["status"]
    if status not in CANCELLABLE:
        return _not_cancellable("This order is already being prepared, so it can no longer be cancelled.")
    try:
        with conn.transaction():
            conn.execute("update public.orders set status = 'cancelled', payment_status = 'refunded' where order_id = %s", (oid,))
            conn.execute("insert into public.order_status_events (order_id, status) values (%s, 'cancelled')", (oid,))
            refund = wallet.refund_order(conn, user_id, oid)
            if refund["status"] != "ok":
                raise _Undo(_not_cancellable("The refund could not be made, so the order was not cancelled. Nothing was changed."))
    except _Undo as undo:
        return undo.answer
    return _done(o, refund, repeat=False)


def _done(order: dict, refund: dict, *, repeat: bool) -> dict:
    number = order_number(order["order_no"])
    amount = order["grand_total"]
    return {"status": "ok", "repeat": repeat, "order_id": str(order["order_id"]), "order_number": number,
            "order_status": "cancelled", "payment_status": "refunded", "refund": amount, "balance": refund["balance"],
            "label": wallet.LABEL,
            "message": f"Order {number} was cancelled. ₹{amount} was added to your test wallet (balance ₹{refund['balance']}). "
                       "Test money: no real money moved."}
