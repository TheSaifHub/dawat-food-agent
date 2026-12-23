"""Razorpay checkout in TEST MODE (v1.1 feature 6, D-116). MONEY CODE: full rigour, no network, ever.

Saif's rules (2026-12-22), each proven here by a test that fails when the rule is broken (planted bugs in
scripts/mutants_razorpay_checkout.py):
  · only rzp_test_ keys: the server refuses to START with any other key id;
  · the amount comes from OUR database: start sends Razorpay the server's total in paise; verify sends no amount;
  · verify checks the signature AND fetches the payment from Razorpay (captured, this order, the STORED amount, INR)
    before anything is marked paid; an authorized payment is captured for the stored amount first;
  · one payment counts only once (a repeat answers "already paid"; another payment for the same order, the same payment
    for another order or for a top-up, another user's order: refused);
  · closed checkout, failed payment, wrong amount: nothing marked paid, a clear status;
  · behind RAZORPAY_CHECKOUT, OFF by default: the four routes are 404 and the answers the v1.0 apps read are unchanged;
  · the secret never appears in an answer or a log line.
Razorpay is replaced by FakeRazorpay (below), which signs with a throwaway test secret that is not a Razorpay key.
"""

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

from app import config
from app.payments import gateway, razorpay
from app.tools import payments, topups, wallet
from app.tools.cart import add_to_cart, view_cart
from tests.test_api_routes import as_user, call  # noqa: F401 (fixture by name)
from tests.test_orders import confirm, item, two_restaurant_cart, users  # noqa: F401 (fixtures by name)

REAL_CONFIRM = razorpay.confirm_payment          # conftest replaces it with "ok" for older tests; these use the real one
KEY = "rzp_" + "test_FEATURE6KEY01"               # built at run time: no key-shaped literal in the source
LIVE_SHAPED = "rzp_" + "li" + "ve_FEATURE6KEY01"
SECRET = hashlib.sha256(b"dawat-feature6-test").hexdigest()[:32]
RZP = gateway.RAZORPAY
BACKEND = Path(__file__).resolve().parent.parent


class FakeRazorpay:
    """Razorpay's three calls (create order, fetch payment, capture), with its own table of orders and payments."""

    def __init__(self):
        self.orders: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.down = False
        self.capture_down = False

    def _check(self, kid, secret):
        assert kid == KEY and secret == SECRET, "the calls must use the configured test key pair"

    def post(self, url, body, kid, secret):
        self._check(kid, secret)
        self.calls.append(("POST", url, body))
        if url == razorpay.API_ORDERS:
            if self.down:
                raise razorpay.RazorpayError("Razorpay could not be reached (URLError)")
            oid = f"order_Rz{len(self.orders) + 1:012d}"
            self.orders[oid] = {"amount": body["amount"], "currency": body["currency"]}
            return {"id": oid, "entity": "order", "amount": body["amount"], "currency": body["currency"], "status": "created"}
        m = re.fullmatch(re.escape(razorpay.API_PAYMENTS) + r"/(pay_\w+)/capture", url)
        assert m, url
        if self.capture_down:
            raise razorpay.RazorpayError("Razorpay answered HTTP 502")
        p = self.payments[m.group(1)]
        if p["status"] == "authorized" and body == {"amount": p["amount"], "currency": p["currency"]}:
            p["status"] = "captured"
        return dict(p)

    def get(self, url, kid, secret):
        self._check(kid, secret)
        self.calls.append(("GET", url))
        if self.down:
            raise razorpay.RazorpayError("Razorpay could not be reached (TimeoutError)")
        pid = url.rsplit("/", 1)[1]
        if pid not in self.payments:
            raise razorpay.RazorpayError("Razorpay answered HTTP 400")
        return dict(self.payments[pid])

    def pay(self, order_id, *, status="captured", amount=None, currency="INR", for_order=None, pid=None):
        """A payment the user made in checkout. Returns the three values checkout hands back (signed like Razorpay)."""
        pid = pid or f"pay_Rz{len(self.payments) + 1:012d}"
        order = self.orders.get(order_id, {"amount": 0, "currency": "INR"})
        self.payments[pid] = {"id": pid, "entity": "payment", "order_id": for_order or order_id, "status": status,
                              "amount": order["amount"] if amount is None else amount, "currency": currency, "captured": status == "captured"}
        return {"razorpay_order_id": order_id, "razorpay_payment_id": pid,
                "razorpay_signature": razorpay.sign(order_id, pid, SECRET)}

    def fetches(self):
        return [c for c in self.calls if c[0] == "GET"]


@pytest.fixture
def rzp(monkeypatch):
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", KEY)
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", SECRET)
    monkeypatch.setattr(config, "RAZORPAY_CHECKOUT", True)
    monkeypatch.setattr(config, "PAYMENT_GATEWAY", "simulated")      # as on Render: the v1.0 routes stay simulated
    monkeypatch.setattr(config, "PAYMENT_SIM_SECRET", hashlib.sha256(b"dawat-feature6-sim").hexdigest())
    monkeypatch.setattr(razorpay, "confirm_payment", REAL_CONFIRM)
    fake = FakeRazorpay()
    monkeypatch.setattr(razorpay, "_post", fake.post)
    monkeypatch.setattr(razorpay, "_get", fake.get)
    return fake


def verify_cart(db, user, v):
    return payments.verify_payment(db, user, v["razorpay_order_id"], v["razorpay_payment_id"], v["razorpay_signature"], gw=RZP)


def verify_topup(db, user, v):
    return topups.verify_topup(db, user, v["razorpay_order_id"], v["razorpay_payment_id"], v["razorpay_signature"], gw=RZP)


def attempt(db, order_id):
    return db.execute("select * from public.payment_attempts where razorpay_order_id = %s", (order_id,)).fetchone()


def topup_row(db, order_id):
    return db.execute("select * from public.wallet_topups where razorpay_order_id = %s", (order_id,)).fetchone()


def orders_of_cart(db, cart_id):
    return db.execute("select count(*) as n from public.orders where cart_id = %s", (cart_id,)).fetchone()["n"]


def cart_status(db, cart_id):
    return db.execute("select status from public.carts where cart_id = %s", (cart_id,)).fetchone()["status"]


@pytest.fixture
def cart_started(db, users, two_restaurant_cart, rzp):
    shown = confirm(db, users["priya"])
    res = payments.start_payment(db, users["priya"], shown["cart_id"], gw=RZP)
    assert res["status"] == "ok", res
    return shown, res


# ═══ confirm_payment: Razorpay's own record decides the money side (no database) ═════════════════════════════
def record(status="captured", amount=50000, currency="INR", order_id="order_A1", pid="pay_B2"):
    return {"id": pid, "order_id": order_id, "status": status, "amount": amount, "currency": currency}


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", KEY)
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", SECRET)


def confirm_with(answer, *, capture=None):
    captured = []

    def post(url, body, kid, secret):
        captured.append((url, body))
        if capture is None:
            pytest.fail("an already-captured or refused payment must not be captured")
        return capture
    return REAL_CONFIRM("order_A1", "pay_B2", 50000, get=lambda url, kid, secret: answer, post=post), captured


def test_a_captured_payment_of_our_order_for_our_amount_is_ok(keys):
    assert confirm_with(record())[0] == "ok"


@pytest.mark.parametrize("answer", [
    record(amount=49900), record(amount=50100), record(amount="50000"), record(amount=50000.0), record(amount=True), record(amount=None),
    record(currency="USD"), record(currency=None), record(order_id="order_Other"), record(pid="pay_Other"),
    {"status": "captured"}, {},
])
def test_any_other_amount_currency_order_or_payment_is_a_mismatch(keys, answer):
    assert confirm_with(answer)[0] == "mismatch"


@pytest.mark.parametrize("status, expected", [("failed", "failed"), ("refunded", "failed"), ("created", "pending"),
                                              ("something_new", "failed"), (None, "failed")])
def test_a_payment_that_is_not_captured_is_never_ok(keys, status, expected):
    assert confirm_with(record(status=status))[0] == expected


def test_an_authorized_payment_is_captured_for_the_stored_amount_then_ok(keys):
    result, posts = confirm_with(record(status="authorized"), capture=record(status="captured"))
    assert result == "ok"
    assert posts == [(f"{razorpay.API_PAYMENTS}/pay_B2/capture", {"amount": 50000, "currency": "INR"})]


@pytest.mark.parametrize("capture", [record(status="authorized"), record(status="captured", amount=1), {}])
def test_a_capture_that_does_not_end_captured_for_our_amount_is_pending(keys, capture):
    assert confirm_with(record(status="authorized"), capture=capture)[0] == "pending"


def test_true_is_not_one_paisa(keys):
    """Python says True == 1: the amount must be a real whole number, not a true/false that happens to compare equal."""
    answer = {"id": "pay_B2", "order_id": "order_A1", "status": "captured", "amount": True, "currency": "INR"}
    assert REAL_CONFIRM("order_A1", "pay_B2", 1, get=lambda *a: answer) == "mismatch"


def test_a_capture_that_fails_is_pending_and_a_fetch_that_fails_is_unavailable(keys):
    def down(*a):
        raise razorpay.RazorpayError("Razorpay answered HTTP 502")
    assert REAL_CONFIRM("order_A1", "pay_B2", 50000, get=lambda *a: record(status="authorized"), post=down) == "pending"
    assert REAL_CONFIRM("order_A1", "pay_B2", 50000, get=down) == "unavailable"
    assert REAL_CONFIRM("order_A1", "pay_B2", 50000, get=lambda *a: ["not", "a", "dict"]) == "unavailable"


def test_a_malformed_payment_id_is_never_sent_to_razorpay(keys):
    assert REAL_CONFIRM("order_A1", "pay_../../orders", 50000, get=lambda *a: pytest.fail("no request")) == "mismatch"


def test_the_real_fetch_sends_basic_auth_a_get_and_a_timeout_and_errors_never_carry_the_secret(keys, monkeypatch):
    seen = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(record()).encode()

    def fake_open(req, timeout):
        seen.update(url=req.full_url, method=req.get_method(), auth=req.get_header("Authorization"), timeout=timeout)
        return Resp()
    monkeypatch.setattr(razorpay.urllib.request, "urlopen", fake_open)
    assert razorpay.fetch_payment("pay_B2")["id"] == "pay_B2"
    import base64
    assert seen == {"url": f"{razorpay.API_PAYMENTS}/pay_B2", "method": "GET", "timeout": razorpay.TIMEOUT_S,
                    "auth": "Basic " + base64.b64encode(f"{KEY}:{SECRET}".encode()).decode()}

    def boom(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, f"bad key {SECRET}", {}, None)
    monkeypatch.setattr(razorpay.urllib.request, "urlopen", boom)
    with pytest.raises(razorpay.RazorpayError) as e:
        razorpay.fetch_payment("pay_B2")
    assert SECRET not in str(e.value) and KEY not in str(e.value)


# ═══ live keys: refused at start-up and at every use ═════════════════════════════════════════════════════════
def test_refuse_live_keys_refuses_anything_but_a_test_key():
    config.refuse_live_keys(None)
    config.refuse_live_keys(KEY)
    for bad in (LIVE_SHAPED, "rzp_" + "test", "RZP_" + "TEST_ABC", " " + KEY, "anything"):
        with pytest.raises(RuntimeError):
            config.refuse_live_keys(bad)
    with pytest.raises(RuntimeError) as e:
        config.refuse_live_keys(LIVE_SHAPED)
    assert LIVE_SHAPED not in str(e.value)                       # the key itself is never printed


def test_the_server_does_not_start_with_a_live_key_and_does_not_print_it():
    env = {**os.environ, "RAZORPAY_KEY_ID": LIVE_SHAPED, "RAZORPAY_KEY_SECRET": "x" * 24}
    r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode != 0
    assert "Refusing to start" in r.stderr and LIVE_SHAPED not in r.stderr + r.stdout


def test_the_server_starts_with_a_test_key():
    env = {**os.environ, "RAZORPAY_KEY_ID": KEY, "RAZORPAY_KEY_SECRET": "x" * 24}
    r = subprocess.run([sys.executable, "-c", "import app.config"], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr


def test_a_live_key_set_later_is_still_refused_at_use(rzp, monkeypatch):
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", LIVE_SHAPED)
    with pytest.raises(razorpay.PaymentsNotConfigured):
        RZP.key_id()
    assert gateway.checkout_available() is False


# ═══ the switch: OFF by default, and then the server is exactly what the v1.0 apps know ═════════════════════
def test_the_switch_is_off_by_default():
    env = {**os.environ, "RAZORPAY_CHECKOUT": ""}          # blank, so a "1" in this PC's backend/.env can't answer for the default
    code = "from app import config; print(config.RAZORPAY_CHECKOUT)"
    r = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "False", r.stderr


@pytest.mark.parametrize("path, body", [
    ("/payments/razorpay/start", {"cart_id": "00000000-0000-0000-0000-000000000000"}),
    ("/payments/razorpay/verify", {"razorpay_order_id": "order_A", "razorpay_payment_id": "pay_B", "razorpay_signature": "a" * 64}),
    ("/wallet/razorpay/start", {"amount": 500}),
    ("/wallet/razorpay/verify", {"razorpay_order_id": "order_A", "razorpay_payment_id": "pay_B", "razorpay_signature": "a" * 64}),
])
def test_with_the_switch_off_the_routes_do_not_exist_even_signed_in(as_user, monkeypatch, path, body):
    monkeypatch.setattr(config, "RAZORPAY_CHECKOUT", False)
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", KEY)
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", SECRET)
    r = call("post", path, as_user["priya"], json=body)
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}


def test_with_the_switch_off_the_v1_answers_are_unchanged(db, users, two_restaurant_cart, monkeypatch):
    monkeypatch.setattr(config, "PAYMENT_GATEWAY", "simulated")
    monkeypatch.setattr(config, "RAZORPAY_KEY_ID", KEY)
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", SECRET)
    monkeypatch.setattr(config, "RAZORPAY_CHECKOUT", False)
    shown = confirm(db, users["priya"])
    start = payments.start_payment(db, users["priya"], shown["cart_id"])
    assert "razorpay" not in start and start["gateway"] == "simulated"
    assert set(start) == {"status", "key_id", "razorpay_order_id", "amount", "amount_rupees", "currency", "cart_id",
                          "quote_id", "attempt_id", "reused", "name", "gateway", "description", "message"}
    status = topups.wallet_status(db, users["priya"])
    assert "razorpay_topup" not in status


def test_with_the_switch_on_the_new_app_is_told_it_may_offer_razorpay(db, users, two_restaurant_cart, rzp):
    shown = confirm(db, users["priya"])
    start = payments.start_payment(db, users["priya"], shown["cart_id"])            # the route every app calls on the Pay screen
    assert start["razorpay"] is True and start["gateway"] == "simulated" and start["razorpay_order_id"].startswith("order_TEST")
    assert topups.wallet_status(db, users["priya"])["razorpay_topup"] is True
    assert rzp.calls == []                                                             # opening the Pay screen never calls Razorpay


def test_switch_on_without_keys_offers_nothing(db, users, rzp, monkeypatch):
    monkeypatch.setattr(config, "RAZORPAY_KEY_SECRET", None)
    assert "razorpay_topup" not in topups.wallet_status(db, users["priya"])
    assert gateway.checkout_available() is False


# ═══ paying for the cart ════════════════════════════════════════════════════════════════════════════════════
def test_start_creates_a_razorpay_order_for_the_servers_total_in_paise(db, users, cart_started, rzp):
    shown, res = cart_started
    assert rzp.calls[0][0:2] == ("POST", razorpay.API_ORDERS)
    assert rzp.calls[0][2]["amount"] == shown["grand_total"] * 100 and rzp.calls[0][2]["currency"] == "INR"
    assert res["amount_rupees"] == shown["grand_total"] and res["amount"] == shown["grand_total"] * 100
    assert res["key_id"] == KEY and res["gateway"] == "razorpay" and res["razorpay_order_id"].startswith("order_Rz")
    assert SECRET not in json.dumps(res)
    assert attempt(db, res["razorpay_order_id"])["amount"] == shown["grand_total"]


def test_start_twice_reuses_the_razorpay_order_and_never_a_simulated_one(db, users, two_restaurant_cart, rzp):
    shown = confirm(db, users["priya"])
    sim = payments.start_payment(db, users["priya"], shown["cart_id"])                 # the Pay screen opened (simulated)
    a = payments.start_payment(db, users["priya"], shown["cart_id"], gw=RZP)
    b = payments.start_payment(db, users["priya"], shown["cart_id"], gw=RZP)
    assert sim["razorpay_order_id"].startswith("order_TEST") and not a["razorpay_order_id"].startswith("order_TEST")
    assert b["reused"] is True and b["razorpay_order_id"] == a["razorpay_order_id"]
    assert len([c for c in rzp.calls if c[1] == razorpay.API_ORDERS]) == 1
    again = payments.start_payment(db, users["priya"], shown["cart_id"])               # the Pay screen opened again
    assert again["razorpay_order_id"].startswith("order_TEST")                         # the simulated path never hands out a Razorpay order


def test_a_paid_checkout_creates_the_orders_once(db, users, cart_started, rzp):
    shown, res = cart_started
    v = rzp.pay(res["razorpay_order_id"])
    done = verify_cart(db, users["priya"], v)
    assert done["status"] == "ok" and done["payment_status"] == "paid" and orders_of_cart(db, shown["cart_id"]) == 2
    assert done["grand_total"] == shown["grand_total"]
    assert attempt(db, res["razorpay_order_id"])["status"] == "paid"
    assert len(rzp.fetches()) == 1
    again = verify_cart(db, users["priya"], v)
    assert again["status"] == "already_paid" and orders_of_cart(db, shown["cart_id"]) == 2


def test_an_authorized_payment_is_captured_then_the_orders_are_made(db, users, cart_started, rzp):
    shown, res = cart_started
    v = rzp.pay(res["razorpay_order_id"], status="authorized")
    assert verify_cart(db, users["priya"], v)["status"] == "ok"
    assert rzp.payments[v["razorpay_payment_id"]]["status"] == "captured"
    capture = [c for c in rzp.calls if c[1].endswith("/capture")]
    assert capture == [("POST", f"{razorpay.API_PAYMENTS}/{v['razorpay_payment_id']}/capture",
                        {"amount": shown["grand_total"] * 100, "currency": "INR"})]


@pytest.mark.parametrize("change, status", [
    ({"amount": 100}, "payment_mismatch"),                    # Razorpay says another amount was paid
    ({"currency": "USD"}, "payment_mismatch"),
    ({"for_order": "order_Rz999999999999"}, "payment_mismatch"),   # the payment belongs to another order
    ({"status": "created"}, "payment_pending"),
    ({"status": "failed"}, "payment_failed"),
    ({"status": "refunded"}, "payment_failed"),
])
def test_when_razorpay_disagrees_nothing_is_marked_paid(db, users, cart_started, rzp, change, status):
    shown, res = cart_started
    v = rzp.pay(res["razorpay_order_id"], **change)
    out = verify_cart(db, users["priya"], v)
    assert out["status"] == status, out
    a = attempt(db, res["razorpay_order_id"])
    assert (a["status"], a["razorpay_payment_id"]) == ("created", None)
    assert orders_of_cart(db, shown["cart_id"]) == 0 and cart_status(db, shown["cart_id"]) == "confirmed"
    assert wallet.balance(db, users["priya"]) == 0


def test_razorpay_unreachable_at_verify_writes_nothing_and_a_retry_then_works(db, users, cart_started, rzp):
    shown, res = cart_started
    v = rzp.pay(res["razorpay_order_id"])
    rzp.down = True
    assert verify_cart(db, users["priya"], v)["status"] == "payment_unavailable"
    assert orders_of_cart(db, shown["cart_id"]) == 0 and attempt(db, res["razorpay_order_id"])["status"] == "created"
    rzp.down = False
    assert verify_cart(db, users["priya"], v)["status"] == "ok" and orders_of_cart(db, shown["cart_id"]) == 2


def test_a_bad_signature_changes_nothing_and_razorpay_is_not_even_asked(db, users, cart_started, rzp):
    shown, res = cart_started
    v = rzp.pay(res["razorpay_order_id"])
    out = verify_cart(db, users["priya"], {**v, "razorpay_signature": "0" * 64})
    assert out["status"] == "bad_signature" and rzp.fetches() == [] and orders_of_cart(db, shown["cart_id"]) == 0


def test_a_second_payment_for_a_paid_order_is_refused(db, users, cart_started, rzp):
    shown, res = cart_started
    assert verify_cart(db, users["priya"], rzp.pay(res["razorpay_order_id"]))["status"] == "ok"
    second = rzp.pay(res["razorpay_order_id"])
    assert verify_cart(db, users["priya"], second)["status"] == "payment_conflict"
    assert orders_of_cart(db, shown["cart_id"]) == 2


def test_another_users_order_looks_like_it_does_not_exist(db, users, cart_started, rzp):
    shown, res = cart_started
    v = rzp.pay(res["razorpay_order_id"])
    assert verify_cart(db, users["arjun"], v)["status"] == "not_found" and rzp.fetches() == []
    assert orders_of_cart(db, shown["cart_id"]) == 0


def test_the_razorpay_path_never_completes_a_simulated_attempt(db, users, two_restaurant_cart, rzp):
    shown = confirm(db, users["priya"])
    sim = payments.start_payment(db, users["priya"], shown["cart_id"])
    o = sim["razorpay_order_id"]
    rzp.orders[o] = {"amount": shown["grand_total"] * 100, "currency": "INR"}         # even if Razorpay "agreed" in full
    assert verify_cart(db, users["priya"], rzp.pay(o))["status"] == "not_found"
    assert orders_of_cart(db, shown["cart_id"]) == 0


def test_a_simulated_payment_id_is_refused_on_the_razorpay_path(db, users, cart_started, rzp):
    shown, res = cart_started
    o = res["razorpay_order_id"]
    v = {"razorpay_order_id": o, "razorpay_payment_id": "pay_TEST_abcdef123456", "razorpay_signature": razorpay.sign(o, "pay_TEST_abcdef123456", SECRET)}
    assert verify_cart(db, users["priya"], v)["status"] == "invalid_input"


def test_a_cart_changed_while_paying_means_no_order_and_a_refund_to_the_test_wallet_once(db, users, cart_started, rzp):
    shown, res = cart_started
    v = rzp.pay(res["razorpay_order_id"])
    extra = item(db, "Hi-Tech Bawarchi", "Chicken Dum Biryani", "madhapur")
    add_to_cart(db, users["priya"], *extra)                                            # the cart moved on after the quote
    out = verify_cart(db, users["priya"], v)
    assert out["status"] == "needs_refund" and out["refunded_to_wallet"] is True and orders_of_cart(db, shown["cart_id"]) == 0
    assert wallet.balance(db, users["priya"]) == shown["grand_total"]
    assert verify_cart(db, users["priya"], v)["status"] == "needs_refund"
    assert wallet.balance(db, users["priya"]) == shown["grand_total"]                  # refunded once


def test_a_razorpay_outage_at_start_records_nothing(db, users, two_restaurant_cart, rzp):
    shown = confirm(db, users["priya"])
    rzp.down = True
    assert payments.start_payment(db, users["priya"], shown["cart_id"], gw=RZP)["status"] == "payment_unavailable"
    assert db.execute("select count(*) as n from public.payment_attempts where cart_id = %s", (shown["cart_id"],)).fetchone()["n"] == 0


# ═══ adding money (top-ups) ════════════════════════════════════════════════════════════════════════════════
def test_a_top_up_through_razorpay_credits_the_stored_amount_once(db, users, rzp):
    u = users["arjun"]
    s = topups.start_topup(db, u, 700, gw=RZP)
    assert s["status"] == "ok" and s["gateway"] == "razorpay" and rzp.calls[0][2]["amount"] == 70000
    v = rzp.pay(s["razorpay_order_id"])
    done = verify_topup(db, u, v)
    assert done["status"] == "ok" and done["amount"] == 700 and wallet.balance(db, u) == 700
    again = verify_topup(db, u, v)
    assert again["status"] == "already_paid" and wallet.balance(db, u) == 700
    assert topup_row(db, s["razorpay_order_id"])["status"] == "paid" and wallet.ledger_problems(db, u) == []


@pytest.mark.parametrize("change, status", [
    ({"amount": 500000}, "payment_mismatch"), ({"amount": 100}, "payment_mismatch"), ({"currency": "USD"}, "payment_mismatch"),
    ({"for_order": "order_Rz999999999999"}, "payment_mismatch"), ({"status": "created"}, "payment_pending"),
    ({"status": "failed"}, "payment_failed"),
])
def test_a_top_up_razorpay_disagrees_with_adds_nothing(db, users, rzp, change, status):
    u = users["arjun"]
    s = topups.start_topup(db, u, 700, gw=RZP)
    out = verify_topup(db, u, rzp.pay(s["razorpay_order_id"], **change))
    assert out["status"] == status and wallet.balance(db, u) == 0
    assert topup_row(db, s["razorpay_order_id"])["status"] == "created"


def test_a_top_up_keeps_its_limits_on_the_razorpay_path(db, users, rzp):
    u = users["arjun"]
    assert topups.start_topup(db, u, 99, gw=RZP)["status"] == "invalid_amount"
    assert topups.start_topup(db, u, 5001, gw=RZP)["status"] == "invalid_amount"
    for step in range(2):
        s = topups.start_topup(db, u, 5000, gw=RZP)
        assert verify_topup(db, u, rzp.pay(s["razorpay_order_id"]))["status"] == "ok"
    assert topups.start_topup(db, u, 100, gw=RZP)["status"] == "wallet_limit"         # ₹10,000 is the most
    assert len([c for c in rzp.calls if c[1] == razorpay.API_ORDERS]) == 2             # refused before Razorpay is asked


def test_a_wallet_filled_while_paying_adds_nothing(db, users, rzp):
    u = users["arjun"]
    s = topups.start_topup(db, u, 3000, gw=RZP)
    wallet.credit_topup(db, u, 5000, "pay_fill_1")
    wallet.credit_topup(db, u, 4000, "pay_fill_2")
    out = verify_topup(db, u, rzp.pay(s["razorpay_order_id"]))
    assert out["status"] == "wallet_limit" and wallet.balance(db, u) == 9000


def test_one_payment_cannot_pay_a_cart_and_a_top_up(db, users, cart_started, rzp):
    shown, res = cart_started
    u = users["priya"]
    t = topups.start_topup(db, u, 500, gw=RZP)
    cart_pay = rzp.pay(res["razorpay_order_id"])
    topup_pay = rzp.pay(t["razorpay_order_id"])
    assert verify_topup(db, u, cart_pay)["status"] == "not_found"                    # a cart's payment is not a top-up's
    assert verify_cart(db, u, topup_pay)["status"] == "not_found"                    # and the other way round
    crossed = {**cart_pay, "razorpay_order_id": t["razorpay_order_id"],
               "razorpay_signature": razorpay.sign(t["razorpay_order_id"], cart_pay["razorpay_payment_id"], SECRET)}
    assert verify_topup(db, u, crossed)["status"] == "payment_mismatch"              # Razorpay says it belongs to the cart's order
    assert wallet.balance(db, u) == 0 and orders_of_cart(db, shown["cart_id"]) == 0


def test_the_razorpay_path_never_completes_a_simulated_top_up(db, users, rzp):
    u = users["arjun"]
    sim = topups.start_topup(db, u, 500)                                               # the simulated gateway (dev builds)
    o = sim["razorpay_order_id"]
    assert o.startswith("order_TEST")
    rzp.orders[o] = {"amount": 50000, "currency": "INR"}                               # even if Razorpay "agreed" in full
    v = rzp.pay(o)
    assert verify_topup(db, u, v)["status"] == "not_found" and wallet.balance(db, u) == 0
    assert topup_row(db, o)["status"] == "created"


def test_another_users_top_up_looks_like_it_does_not_exist(db, users, rzp):
    s = topups.start_topup(db, users["arjun"], 500, gw=RZP)
    assert verify_topup(db, users["priya"], rzp.pay(s["razorpay_order_id"]))["status"] == "not_found"
    assert wallet.balance(db, users["arjun"]) == 0 and wallet.balance(db, users["priya"]) == 0


# ═══ the routes, end to end over HTTP ═══════════════════════════════════════════════════════════════════════
def three(v):
    return {k: v[k] for k in ("razorpay_order_id", "razorpay_payment_id", "razorpay_signature")}


def test_a_whole_cart_payment_over_http(as_user, db, users, two_restaurant_cart, rzp):
    shown = confirm(db, users["priya"])
    s = call("post", "/payments/razorpay/start", as_user["priya"], json={"cart_id": shown["cart_id"]})
    assert s.status_code == 200 and s.json()["key_id"] == KEY and s.json()["amount_rupees"] == shown["grand_total"]
    v = rzp.pay(s.json()["razorpay_order_id"])
    assert call("post", "/payments/razorpay/verify", as_user["priya"], json={**three(v), "amount": 1}).status_code == 422
    r = call("post", "/payments/razorpay/verify", as_user["priya"], json=three(v))
    assert r.status_code == 200 and r.json()["status"] == "ok" and len(r.json()["orders"]) == 2


def test_a_whole_top_up_over_http_and_the_status_codes(as_user, db, users, rzp):
    s = call("post", "/wallet/razorpay/start", as_user["arjun"], json={"amount": 600})
    assert s.status_code == 200
    o = s.json()["razorpay_order_id"]
    wrong = rzp.pay(o, amount=100)
    assert call("post", "/wallet/razorpay/verify", as_user["arjun"], json=three(wrong)).status_code == 422      # payment_mismatch
    pending = rzp.pay(o, status="created")
    assert call("post", "/wallet/razorpay/verify", as_user["arjun"], json=three(pending)).status_code == 409    # payment_pending
    failed = rzp.pay(o, status="failed")
    assert call("post", "/wallet/razorpay/verify", as_user["arjun"], json=three(failed)).status_code == 402     # payment_failed
    ok = rzp.pay(o)
    r = call("post", "/wallet/razorpay/verify", as_user["arjun"], json=three(ok))
    assert r.status_code == 200 and r.json()["balance"] == 600
    for bad in (250.5, "600", True, None):
        assert call("post", "/wallet/razorpay/start", as_user["arjun"], json={"amount": bad}).status_code == 422
    assert call("post", "/wallet/razorpay/start", as_user["arjun"], json={"amount": 600, "user_id": "x"}).status_code == 422


def test_the_razorpay_routes_work_in_production_while_the_simulated_ones_stay_off(as_user, db, users, rzp, monkeypatch):
    monkeypatch.setattr(config, "ENV", "production")
    assert call("post", "/wallet/topup/start", as_user["arjun"], json={"amount": 600}).status_code == 404
    assert call("post", "/wallet/razorpay/start", as_user["arjun"], json={"amount": 600}).status_code == 200


# ═══ the callback page (Razorpay's form POST inside the app's WebView) ════════════════════════════════════════
from fastapi.testclient import TestClient  # noqa: E402
from app.api import razorpay_checkout as rc  # noqa: E402
from app.main import app as the_app  # noqa: E402

web = TestClient(the_app)
FORM = {"content-type": "application/x-www-form-urlencoded"}
GOOD = {"razorpay_order_id": "order_Rz000000000001", "razorpay_payment_id": "pay_Rz000000000001", "razorpay_signature": "a" * 64}


def posted(page: str) -> dict:
    m = re.search(r"postMessage\((\".*?\")\);", page)
    assert m, page
    return json.loads(json.loads(m.group(1)))


def test_the_return_page_hands_the_three_values_to_the_app_and_writes_nothing(rzp, db):
    from urllib.parse import urlencode
    before = db.execute("select (select count(*) from public.payment_attempts) + (select count(*) from public.orders) as n").fetchone()["n"]
    r = web.post("/payments/razorpay/return", content=urlencode(GOOD), headers=FORM)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert posted(r.text) == {"type": "paid", **GOOD}
    assert "script-src 'sha256-" in r.headers["content-security-policy"] and r.headers["cache-control"] == "no-store"
    assert "Test payment, no real money" in r.text
    after = db.execute("select (select count(*) from public.payment_attempts) + (select count(*) from public.orders) as n").fetchone()["n"]
    assert before == after and rzp.calls == []


def test_the_return_page_csp_hash_matches_its_script(rzp):
    import base64
    from urllib.parse import urlencode
    r = web.post("/payments/razorpay/return", content=urlencode(GOOD), headers=FORM)
    script = re.search(r"<script>(.*?)</script>", r.text).group(1)
    assert base64.b64encode(hashlib.sha256(script.encode()).digest()).decode() in r.headers["content-security-policy"]


def test_the_return_route_is_404_when_the_switch_is_off(monkeypatch):
    monkeypatch.setattr(config, "RAZORPAY_CHECKOUT", False)
    from urllib.parse import urlencode
    r = web.post("/payments/razorpay/return", content=urlencode(GOOD), headers=FORM)
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}


@pytest.mark.parametrize("form, expected", [
    ({k: [v] for k, v in GOOD.items()}, {"type": "paid", **GOOD}),
    ({**{k: [v] for k, v in GOOD.items()}, "razorpay_signature": ["A" * 64]}, {"type": "error"}),         # not lower-case hex
    ({**{k: [v] for k, v in GOOD.items()}, "razorpay_signature": ["a" * 63]}, {"type": "error"}),
    ({**{k: [v] for k, v in GOOD.items()}, "razorpay_payment_id": ["pay_TEST_abcdef123456"]}, {"type": "error"}),
    ({**{k: [v] for k, v in GOOD.items()}, "razorpay_order_id": ["order_<script>"]}, {"type": "error"}),
    ({**{k: [v] for k, v in GOOD.items()}, "razorpay_order_id": ["order_A", "order_B"]}, {"type": "error"}),  # sent twice
    ({"razorpay_payment_id": ["pay_Rz000000000001"]}, {"type": "error"}),                                    # one field only
    ({"error[code]": ["BAD_REQUEST_ERROR"], "error[description]": ["Payment failed"],
      "error[metadata]": ['{"payment_id":"pay_Rz1","order_id":"order_Rz000000000001"}']},
     {"type": "failed", "code": "BAD_REQUEST_ERROR", "razorpay_order_id": "order_Rz000000000001"}),
    ({"error[code]": ["<img onerror=x>"]}, {"type": "failed", "code": "UNKNOWN"}),
    ({"error[code]": ["GATEWAY_ERROR"], "error[metadata]": ["not json"]}, {"type": "failed", "code": "GATEWAY_ERROR"}),
    ({"error[code]": ["GATEWAY_ERROR"], "error[metadata]": ['{"order_id":"</script>"}']}, {"type": "failed", "code": "GATEWAY_ERROR"}),
    ({}, {"type": "error"}),
])
def test_only_exact_shapes_reach_the_app(form, expected):
    assert rc.return_message(form) == expected


def _good_form(extra=""):
    from urllib.parse import urlencode
    return urlencode(GOOD) + extra


@pytest.mark.parametrize("content, headers", [
    (_good_form(), {"content-type": "application/json"}),          # a valid payment, but not a form post
    (_good_form(), {"content-type": "text/plain"}),
    (_good_form("&pad=" + "b" * 9000), FORM),                       # a valid payment inside an oversized body
    (b"\xff\xfe".decode("latin-1"), FORM),
])
def test_odd_posts_get_the_error_page(rzp, content, headers):
    r = web.post("/payments/razorpay/return", content=content.encode("latin-1"), headers=headers)
    assert r.status_code == 200 and posted(r.text) == {"type": "error"}


def test_nothing_from_the_post_is_echoed_into_the_page(rzp):
    from urllib.parse import urlencode
    evil = urlencode({"error[code]": "X", "error[description]": "</script><script>alert(1)</script>", "razorpay_order_id": "<b>"})
    r = web.post("/payments/razorpay/return", content=evil, headers=FORM)
    assert "alert" not in r.text and "<b>" not in r.text and r.text.count("<script>") == 1


# ═══ the secret: never in an answer, never in a log line ═════════════════════════════════════════════════════
def test_the_secret_is_never_in_an_answer_or_a_log_line(as_user, db, users, two_restaurant_cart, rzp, caplog):
    caplog.set_level(logging.DEBUG)
    shown = confirm(db, users["priya"])
    bodies = []
    s = call("post", "/payments/razorpay/start", as_user["priya"], json={"cart_id": shown["cart_id"]})
    bodies.append(s.text)
    o = s.json()["razorpay_order_id"]
    for v in (rzp.pay(o, amount=1), rzp.pay(o, status="failed"), {**rzp.pay(o), "razorpay_signature": "0" * 64}):
        bodies.append(call("post", "/payments/razorpay/verify", as_user["priya"], json=three(v)).text)
    rzp.down = True
    bodies.append(call("post", "/payments/razorpay/verify", as_user["priya"], json=three(rzp.pay(o))).text)
    bodies.append(call("post", "/wallet/razorpay/start", as_user["priya"], json={"amount": 500}).text)
    rzp.down = False
    bodies.append(call("get", "/wallet", as_user["priya"]).text)
    everything = "\n".join(bodies) + "\n" + caplog.text
    assert SECRET not in everything and "key_secret" not in everything.lower()


# ═══ source rules ════════════════════════════════════════════════════════════════════════════════════════════
def test_nothing_is_credited_or_ordered_before_razorpay_is_asked():
    app = BACKEND / "app"
    t = (app / "tools" / "topups.py").read_text(encoding="utf-8")
    v = t[t.index("def verify_topup"):]
    assert v.index("verify_signature(") < v.index("confirm_payment(") < v.index("credit_topup(")
    p = (app / "tools" / "payments.py").read_text(encoding="utf-8")
    v = p[p.index("def verify_payment"):p.index("def _still_matches")]
    assert v.index("verify_signature(") < v.index("confirm_payment(") < v.index("_still_matches(") < v.index("place_order(")


def test_the_checkout_routes_always_use_razorpay_and_carry_the_switch():
    src = (BACKEND / "app" / "api" / "razorpay_checkout.py").read_text(encoding="utf-8")
    assert src.count("gw=gateway.RAZORPAY") == 4
    assert "dependencies=[Depends(razorpay_checkout_on)]" in src
    ret = src[src.index("async def checkout_return"):]
    for forbidden in ("conn", "Conn", "execute", "credit", "place_order", "verify_payment", "verify_topup"):
        assert forbidden not in ret, f"the return page must write nothing ({forbidden})"
