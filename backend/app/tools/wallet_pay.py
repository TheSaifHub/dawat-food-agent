"""Paying a confirmed cart from the test wallet (W4, D-104). TEST MONEY ONLY: "Test wallet. No real money."

    wallet_options(conn, user_id, total)             → read-only: what the wallet can do for a total (balance, covers, shortfall, top-up hint)
    pay_with_wallet(conn, user_id, cart_id, quote_id) → the ONE transaction: locks, checks, orders created paid, one debit, cart ordered

Who decides what (Saif, 2026-12-09):
  · The USER chooses the method, by tapping "Pay from wallet" in the app. The model never chooses, never calls this, and never sees
    the wallet numbers (they are added to the app's payment payload by code, not to any tool result the model reads).
  · The AMOUNT is always the server's confirmed total: the cart's own confirmed quote, recomputed from the database. The request
    carries a cart id and the quote id the user was shown (so the payment is for what they confirmed), and nothing else.

One locked transaction, in this order (the order matters: cart first, then wallet, then orders; card verification and cancel use the
same order, so none of them can deadlock with this):
  1. lock the user's cart row, then the user's wallet row (a second tap or a second "yes" waits here);
  2. the same confirmation gate every way of ordering shares (the cart must be the user's, confirmed, quote unchanged), plus the quote
     id from the request must be the confirmed one;
  3. the balance must cover the total, else NOTHING changes and the answer says how much is missing and offers a top-up or card/UPI;
  4. inside a savepoint: orders are created PAID (one per restaurant, one checkout), the cart becomes `ordered`, and ONE debit for the
     combined total is written for that checkout. Any failure rolls the savepoint back: no order without money, no money without orders.
A repeat finds the cart already ordered and answers `already_placed` with the same orders: no second debit (the ledger's unique key on
the checkout is the database's second layer).
"""

import math
import uuid

from psycopg import Connection

from app.tools import wallet
from app.tools.orders import NOT_FOUND, _uuid, confirmed_cart_gate, place_order

LABEL = wallet.LABEL


class _Undo(Exception):
    def __init__(self, answer: dict):
        self.answer = answer


def wallet_options(conn: Connection, user_id: uuid.UUID, total: int) -> dict:
    """What the wallet can do for `total` rupees. Read only; for the app's Pay buttons. The model never sees this."""
    balance = wallet.balance(conn, user_id)
    covers = balance >= total
    short = 0 if covers else total - balance
    room = wallet.MAX_BALANCE - balance
    suggested = max(wallet.MIN_TOPUP, math.ceil(short / 100) * 100) if short else None
    if suggested is not None and (suggested > wallet.MAX_TOPUP or suggested > room):
        suggested = None                                       # no single top-up could cover it: card/UPI is the way
    return {"label": LABEL, "balance": balance, "total": total, "covers": covers, "shortfall": short,
            "balance_after": balance - total if covers else None, "suggested_topup": suggested,
            "min_topup": wallet.MIN_TOPUP, "max_topup": wallet.MAX_TOPUP}


def pay_with_wallet(conn: Connection, user_id: uuid.UUID, cart_id, quote_id) -> dict:
    cid = _uuid(cart_id)
    if cid is None:
        return {"status": "invalid_input", "message": "cart_id must be the cart_id from the payment step."}
    if not isinstance(quote_id, str) or not quote_id:
        return {"status": "invalid_input", "message": "quote_id must be the quote_id the user confirmed."}
    mine = conn.execute("select cart_id from public.carts where cart_id = %s and user_id = %s for update", (cid, user_id)).fetchone()
    if mine is None:
        return dict(NOT_FOUND)
    wallet._lock(conn, user_id)
    answer, cart, current = confirmed_cart_gate(conn, user_id, str(cid))
    if answer is not None:
        return answer
    if cart["confirmed_quote"] != quote_id:
        return {"status": "stale_quote", "cart": current,
                "message": "That is not the summary the user confirmed. Nothing was charged and nothing was ordered."}
    total = current["grand_total"]
    options = wallet_options(conn, user_id, total)
    if not options["covers"]:
        return {"status": "insufficient_balance", "balance": options["balance"], "total": total, "shortfall": options["shortfall"],
                "suggested_topup": options["suggested_topup"], "min_topup": wallet.MIN_TOPUP, "max_topup": wallet.MAX_TOPUP,
                "label": LABEL, "options": ["top_up", "card_upi"], "cart_id": str(cid), "quote_id": quote_id,
                "message": f"The test wallet has ₹{options['balance']} and this order is ₹{total}: ₹{options['shortfall']} is missing. "
                           "Nothing was charged and nothing was ordered. Add money to the test wallet, or pay by card or UPI."}
    try:
        with conn.transaction():
            placed = place_order(conn, user_id, str(cid), wallet=True)
            if placed["status"] != "ok" or placed["grand_total"] != total:
                raise _Undo({"status": "not_confirmed", "message": "The order could not be placed, so nothing was charged. Please try again."})
            debit = wallet.debit_order_payment(conn, user_id, placed["checkout_id"], total)
            if debit["status"] != "ok":
                raise _Undo({**debit, "message": "The wallet payment could not be made, so no order was placed. Nothing was charged."})
    except _Undo as undo:
        return undo.answer
    return {**placed, "payment_status": "paid", "payment_method": "wallet", "balance": debit["balance"], "label": LABEL,
            "message": f"Paid ₹{total} from the test wallet and the order is placed (test money, no real money). "
                       f"The wallet balance is ₹{debit['balance']}. Share the order numbers and totals exactly as given."}
