"""Razorpay checkout routes, TEST MODE only (v1.1 feature 6, D-116). Signed-in only; the user id comes only from the token.

POST /payments/razorpay/start   {cart_id}  → a Razorpay order for the confirmed cart's server-computed total, plus the PUBLIC
                                             test key id that checkout.js needs. No amount is ever accepted from the app.
POST /payments/razorpay/verify  {razorpay_order_id, razorpay_payment_id, razorpay_signature}  → signature, then Razorpay's own
                                             record of the payment (captured, this order, the stored amount, INR), then the orders
POST /wallet/razorpay/start     {amount}   → a Razorpay order for a top-up (₹100 to ₹5,000, the same limits as before)
POST /wallet/razorpay/verify    {the same three values}  → signature, then Razorpay's record, then the credit of the STORED amount

POST /payments/razorpay/return  (NO sign-in; Razorpay's own form POST, see below) → a tiny page that hands the result to the app

All five answer 404 "Not Found" unless RAZORPAY_CHECKOUT=1 (OFF by default), before sign-in and before the body is read, so
with the switch off the server is exactly what the v1.0 apps know. They always use Razorpay (gateway.RAZORPAY), whatever
PAYMENT_GATEWAY says. A live key id stops the server from starting at all (config.refuse_live_keys).
Bodies are strict (extra fields refused). The rules themselves are in app/tools/payments.py and app/tools/topups.py.

Why /return exists: Razorpay says its checkout `handler` "is not supported in WebView environments" and recommends
`redirect: true` with a `callback_url` that accepts a POST (docs: Standard Checkout > WebView, and Callback URL). Android's
WebView never asks the app before a POST navigation, so the app cannot catch that POST itself. This route receives it and
answers with a page whose only script posts the result to the app (window.ReactNativeWebView.postMessage). It writes NOTHING,
reads no database and trusts nothing: it passes on only values of the exact id/signature shapes, and the app then sends them
to the signed-in /verify route, which checks the signature and Razorpay's own record as before.
"""

import base64
import hashlib
import json
import re
from typing import Annotated
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import Field, StrictInt, StrictStr

from app import config
from app.api.cart import Body, Id
from app.api.deps import Conn, CurrentUser, respond
from app.payments import gateway, razorpay
from app.tools import payments, topups

Text = Annotated[StrictStr, Field(min_length=1, max_length=120)]


def razorpay_checkout_on() -> None:
    """Route-level switch: with RAZORPAY_CHECKOUT off these routes do not exist (404, not 403), whoever asks."""
    if not config.RAZORPAY_CHECKOUT:
        raise HTTPException(404, "Not Found")


router = APIRouter(tags=["razorpay"], dependencies=[Depends(razorpay_checkout_on)])


class StartCart(Body):
    cart_id: Id


class StartTopup(Body):
    amount: StrictInt


class Verify(Body):
    razorpay_order_id: Text
    razorpay_payment_id: Text
    razorpay_signature: Text


@router.post("/payments/razorpay/start")
def start_cart(user: CurrentUser, conn: Conn, body: StartCart):
    return respond(payments.start_payment(conn, user.user_id, body.cart_id, gw=gateway.RAZORPAY), write=True)


@router.post("/payments/razorpay/verify")
def verify_cart(user: CurrentUser, conn: Conn, body: Verify):
    return respond(payments.verify_payment(conn, user.user_id, body.razorpay_order_id, body.razorpay_payment_id,
                                           body.razorpay_signature, gw=gateway.RAZORPAY), write=True)


@router.post("/wallet/razorpay/start")
def start_topup(user: CurrentUser, conn: Conn, body: StartTopup):
    return respond(topups.start_topup(conn, user.user_id, body.amount, gw=gateway.RAZORPAY), write=True)


@router.post("/wallet/razorpay/verify")
def verify_topup(user: CurrentUser, conn: Conn, body: Verify):
    return respond(topups.verify_topup(conn, user.user_id, body.razorpay_order_id, body.razorpay_payment_id,
                                       body.razorpay_signature, gw=gateway.RAZORPAY), write=True)


# ── the callback page ────────────────────────────────────────────────────────────────────────────────────────────────
MAX_RETURN_BYTES = 8192                      # Razorpay posts three short fields (or a small error); anything bigger is not it
ERROR_CODE = re.compile(r"^[A-Z_]{1,64}$")
PAYMENT_ID = re.compile(r"^pay_[A-Za-z0-9]{1,40}$")   # a real Razorpay payment id (never the simulator's pay_TEST_)


def return_message(form: dict[str, list[str]]) -> dict:
    """What the page tells the app. Only exact shapes pass; anything else is {"type": "error"}. Pure, for the tests."""
    def one(key):
        v = form.get(key)
        return v[0] if v and len(v) == 1 else None
    o, p, s = one("razorpay_order_id"), one("razorpay_payment_id"), one("razorpay_signature")
    if (o is not None and razorpay.ORDER_ID.fullmatch(o) and p is not None and PAYMENT_ID.fullmatch(p)
            and s is not None and razorpay.SIGNATURE.fullmatch(s)):
        return {"type": "paid", "razorpay_order_id": o, "razorpay_payment_id": p, "razorpay_signature": s}
    code = one("error[code]")
    if code is not None:
        msg = {"type": "failed", "code": code if ERROR_CODE.fullmatch(code) else "UNKNOWN"}
        try:
            meta = json.loads(one("error[metadata]") or "{}")
        except ValueError:
            meta = {}
        order = meta.get("order_id") if isinstance(meta, dict) else None
        if isinstance(order, str) and razorpay.ORDER_ID.fullmatch(order):
            msg["razorpay_order_id"] = order
        return msg
    return {"type": "error"}


def return_page(message: dict) -> HTMLResponse:
    # The message holds only [A-Za-z0-9_] values; `<` is escaped anyway so nothing can close the script.
    literal = json.dumps(json.dumps(message, separators=(",", ":"))).replace("<", "\\u003c")
    script = f"window.ReactNativeWebView&&window.ReactNativeWebView.postMessage({literal});"
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    html = ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Dawat</title></head><body style=\"font-family:sans-serif;padding:24px;color:#050D1A\">"
            "<p>Finishing the test payment. Test payment, no real money.</p>"
            f"<script>{script}</script></body></html>")
    return HTMLResponse(html, headers={
        "Content-Security-Policy": f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'",
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"})


@router.post("/payments/razorpay/return", response_class=HTMLResponse, include_in_schema=True)
async def checkout_return(request: Request):
    """Razorpay's callback_url (no sign-in: it is Razorpay's form POST inside the app's checkout window). Writes nothing."""
    if not request.headers.get("content-type", "").lower().startswith("application/x-www-form-urlencoded"):
        return return_page({"type": "error"})
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_RETURN_BYTES:
            return return_page({"type": "error"})
    try:
        form = parse_qs(raw.decode("utf-8"), keep_blank_values=True, strict_parsing=False, max_num_fields=20)
    except (UnicodeDecodeError, ValueError):
        return return_page({"type": "error"})
    return return_page(return_message(form))
