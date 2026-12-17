"""Test wallet routes (W3, D-104): TEST MONEY ONLY. Signed-in only; the user id comes only from the token.

GET  /wallet                    → balance (the sum of the ledger), recent rows, limits, top-ups left today
POST /wallet/topup/start        {amount}  → a gateway order for exactly that amount; the server stores the amount
POST /wallet/topup/simulate     {razorpay_order_id, outcome, method, card_number | upi_id}  → the SIMULATED checkout step
POST /wallet/topup/verify       {razorpay_order_id, razorpay_payment_id, razorpay_signature}  → signature first, then the credit
When ENV=production the three /wallet/topup/* routes answer 404 (GET /wallet and wallet payment stay).
Bodies are strict (extra fields refused). verify carries NO amount: the credit is the amount the server stored at start.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import Field, StrictInt, StrictStr

from app.api.cart import Body
from app.api.deps import Conn, CurrentUser, not_in_production, respond
from app.tools import topups

router = APIRouter(prefix="/wallet", tags=["wallet"])
Text = Annotated[StrictStr, Field(min_length=1, max_length=120)]


class StartTopup(Body):
    amount: StrictInt                 # a whole number; the tool checks the range and answers invalid_amount


class SimulateTopup(Body):
    razorpay_order_id: Text
    outcome: Text
    method: Text
    card_number: Annotated[StrictStr | None, Field(max_length=25)] = None
    upi_id: Annotated[StrictStr | None, Field(max_length=60)] = None


class VerifyTopup(Body):
    razorpay_order_id: Text
    razorpay_payment_id: Text
    razorpay_signature: Text


@router.get("")
def get_wallet(user: CurrentUser, conn: Conn, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return respond(topups.wallet_status(conn, user.user_id, limit))


@router.post("/topup/start", dependencies=[Depends(not_in_production)])
def start(user: CurrentUser, conn: Conn, body: StartTopup):
    return respond(topups.start_topup(conn, user.user_id, body.amount), write=True)


@router.post("/topup/simulate", dependencies=[Depends(not_in_production)])
def simulate(user: CurrentUser, conn: Conn, body: SimulateTopup):
    return respond(topups.simulate_topup(conn, user.user_id, body.razorpay_order_id, body.outcome, body.method,
                                         body.card_number, body.upi_id), write=True)


@router.post("/topup/verify", dependencies=[Depends(not_in_production)])
def verify(user: CurrentUser, conn: Conn, body: VerifyTopup):
    return respond(topups.verify_topup(conn, user.user_id, body.razorpay_order_id, body.razorpay_payment_id,
                                       body.razorpay_signature), write=True)
