"""Which payment gateway is in use (D-062): the local simulated one (default) or Razorpay test mode (D-061).

One switch, config.PAYMENT_GATEWAY, for the routes every installed app already uses (/payments/start, /payments/verify,
/wallet/topup/*). The payment tools call only a gateway object, so the routes, the payment_attempts ledger and the
order-creation rules are identical for both. An unknown value means "not configured".

v1.1 feature 6 (D-116): the Razorpay CHECKOUT routes (/payments/razorpay/*, /wallet/razorpay/*) always use `RAZORPAY`
below, whatever PAYMENT_GATEWAY says, so Render can keep the simulated gateway for the v1.0 apps while the new app offers
real test-mode checkout. They exist only when config.RAZORPAY_CHECKOUT is on (OFF by default).

Every gateway answers the same questions: mode, key_id, create_order, ids_look_valid, verify_signature and
confirm_payment (Razorpay: fetch the payment and check it; the simulated gateway: its signature is the whole proof).
"""

from types import SimpleNamespace

from app import config
from app.payments import razorpay, simulated
from app.payments.razorpay import PaymentsNotConfigured, RazorpayError  # noqa: F401 (re-exported)

CURRENCY = razorpay.CURRENCY

# Order ids the simulated gateway makes start with "order_TEST" (simulated.create_order); Razorpay's never mix with them.
SIM_ORDER_LIKE = "order\\_TEST%"


def mode() -> str:
    if config.PAYMENT_GATEWAY not in ("simulated", "razorpay"):
        raise PaymentsNotConfigured("PAYMENT_GATEWAY must be 'simulated' or 'razorpay'.")
    return config.PAYMENT_GATEWAY


def key_id() -> str:
    return simulated.KEY_ID if mode() == "simulated" else razorpay.key_id()


def create_order(amount_rupees: int, receipt: str) -> dict:
    return simulated.create_order(amount_rupees, receipt) if mode() == "simulated" else razorpay.create_order(amount_rupees, receipt)


def ids_look_valid(order_id, payment_id, signature) -> bool:
    return razorpay.ids_look_valid(order_id, payment_id, signature)


def verify_signature(order_id, payment_id, signature) -> bool:
    if mode() == "simulated":
        return simulated.verify_signature(order_id, payment_id, signature)
    return razorpay.verify_signature(order_id, payment_id, signature)


def confirm_payment(order_id: str, payment_id: str, expected_paise: int) -> str:
    """After the signature: is the money side right? Razorpay: ask Razorpay (razorpay.confirm_payment). Simulated: "ok"
    (there is no other record than the signed values; it moves no money)."""
    if mode() == "simulated":
        return "ok"
    return razorpay.confirm_payment(order_id, payment_id, expected_paise)


def _razorpay_ids_look_valid(order_id, payment_id, signature) -> bool:
    """Razorpay checkout never returns the simulated gateway's pay_TEST_ ids."""
    return razorpay.ids_look_valid(order_id, payment_id, signature) and not payment_id.startswith("pay_TEST_")


# The Razorpay checkout gateway (feature 6). Lambdas look the functions up at call time, so a test can replace them.
RAZORPAY = SimpleNamespace(
    mode=lambda: "razorpay",
    key_id=lambda: razorpay.key_id(),
    create_order=lambda amount_rupees, receipt: razorpay.create_order(amount_rupees, receipt),
    ids_look_valid=_razorpay_ids_look_valid,
    verify_signature=lambda order_id, payment_id, signature: razorpay.verify_signature(order_id, payment_id, signature),
    confirm_payment=lambda order_id, payment_id, expected_paise: razorpay.confirm_payment(order_id, payment_id, expected_paise),
    CURRENCY=CURRENCY,
    PaymentsNotConfigured=PaymentsNotConfigured,
    RazorpayError=RazorpayError,
)


def order_filter(gw) -> tuple[str, tuple]:
    """SQL (and its parameter) that keeps each gateway to its OWN attempts when one is reused or looked up: the Razorpay
    checkout never reuses or verifies a simulated order, and the simulated gateway never hands out a Razorpay order."""
    if gw is RAZORPAY:
        return " and razorpay_order_id not like %s", (SIM_ORDER_LIKE,)
    if mode() == "simulated":
        return " and razorpay_order_id like %s", (SIM_ORDER_LIKE,)
    return "", ()


def checkout_available() -> bool:
    """True when the app may offer "Pay with Razorpay" and Add money through Razorpay: the switch is on AND test keys are set."""
    if not config.RAZORPAY_CHECKOUT:
        return False
    try:
        razorpay.key_id()
    except PaymentsNotConfigured:
        return False
    return True
