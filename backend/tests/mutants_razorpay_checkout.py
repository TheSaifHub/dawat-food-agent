"""Planted-bug runner for v1.1 feature 6, Razorpay checkout in TEST MODE (D-116).

    .venv\Scripts\python backend\tests\mutants_razorpay_checkout.py [name fragment ...]

Each mutant changes ONE thing in ONE app file (never a test), runs tests/test_razorpay_checkout.py and expects a failure; the file
is always put back and compared byte for byte. Local test database only, no network (the tests use a fake Razorpay)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
RZ, GW, CFG = APP / "payments" / "razorpay.py", APP / "payments" / "gateway.py", APP / "config.py"
PAY, TOP, ROUTE = APP / "tools" / "payments.py", APP / "tools" / "topups.py", APP / "api" / "razorpay_checkout.py"
TESTS = ["backend/tests/test_razorpay_checkout.py"]

SIG = "if not gw.verify_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):"

M = [  # (file, name, old, new)
    # the signature AND the fetch, before anything is marked paid
    (PAY, "cart: the signature is not checked", SIG, "if False:"),
    (TOP, "top-up: the signature is not checked", SIG, "if False:"),
    (PAY, "cart: Razorpay is not asked (signature only)", 'confirmed = gw.confirm_payment(razorpay_order_id, razorpay_payment_id, a["amount"] * 100)', 'confirmed = "ok"'),
    (TOP, "top-up: Razorpay is not asked (signature only)", 'confirmed = gw.confirm_payment(razorpay_order_id, razorpay_payment_id, t["amount"] * 100)', 'confirmed = "ok"'),
    (PAY, "cart: Razorpay's answer is ignored", 'if confirmed != "ok":\n        return dict(NOT_CONFIRMED', 'if False:\n        return dict(NOT_CONFIRMED'),
    (TOP, "top-up: Razorpay's answer is ignored", 'if confirmed != "ok":\n        return dict(CONFIRM_ANSWERS', 'if False:\n        return dict(CONFIRM_ANSWERS'),
    (PAY, "cart: the expected amount is rupees, not paise", 'razorpay_payment_id, a["amount"] * 100)', 'razorpay_payment_id, a["amount"])'),
    (TOP, "top-up: the expected amount is rupees, not paise", 'razorpay_payment_id, t["amount"] * 100)', 'razorpay_payment_id, t["amount"])'),
    # what "a payment of OUR order for OUR amount" means
    (RZ, "the amount is not compared", " and amount == paise)", ")"),
    (RZ, "the currency is not compared", ' and p.get("currency") == CURRENCY', ""),
    (RZ, "the order id is not compared", 'p.get("order_id") == order_id and ', ""),
    (RZ, "the payment id is not compared", 'p.get("id") == payment_id and ', ""),
    (RZ, "a text or true/false amount is accepted", "isinstance(amount, int) and not isinstance(amount, bool) and ", ""),
    (RZ, "authorized counts as paid without a capture", 'if status == "captured":', 'if status in ("captured", "authorized"):'),
    (RZ, "the capture's answer is not checked", 'return "ok" if _is_ours(c, payment_id, order_id, expected_paise) and c.get("status") == "captured" else "pending"', 'return "ok"'),
    (RZ, "a failed capture counts as paid", '            log.warning("payment capture failed: %s", e)\n            return "pending"', '            log.warning("payment capture failed: %s", e)\n            return "ok"'),
    (RZ, "a created payment counts as paid", 'if status == "created":\n        return "pending"', 'if status == "created":\n        return "ok"'),
    (RZ, "failed or refunded counts as paid", 'return "failed"                                   # failed, refunded', 'return "ok"                                   # failed, refunded'),
    (RZ, "Razorpay unreachable counts as paid", '        log.warning("payment fetch failed: %s", e)\n        return "unavailable"', '        log.warning("payment fetch failed: %s", e)\n        return "ok"'),
    (RZ, "a malformed payment id is sent to Razorpay", '    if not isinstance(payment_id, str) or PAYMENT_ID.fullmatch(payment_id) is None:\n        raise ValueError("not a payment id")\n', ""),
    (RZ, "the secret goes into a log line", 'log.warning("payment fetch failed: %s", e)', 'log.warning("payment fetch failed: %s %s", e, _secret())'),
    # one payment counts once; each gateway keeps to its own attempts
    (GW, "the Razorpay path may reuse a simulated attempt", 'return " and razorpay_order_id not like %s", (SIM_ORDER_LIKE,)', 'return "", ()'),
    (GW, "the simulated path may hand out a Razorpay order", 'return " and razorpay_order_id like %s", (SIM_ORDER_LIKE,)', 'return "", ()'),
    (GW, "a simulated pay_TEST_ id is accepted on the Razorpay path", ' and not payment_id.startswith("pay_TEST_")', ""),
    (PAY, "cart verify may find a simulated attempt", 'own, own_args = ("", ()) if gw is not gateway.RAZORPAY else gateway.order_filter(gw)\n    a = conn', 'own, own_args = ("", ())\n    a = conn'),
    (TOP, "top-up verify may find a simulated top-up", 'own, own_args = ("", ()) if gw is not gateway.RAZORPAY else gateway.order_filter(gw)\n    t = conn', 'own, own_args = ("", ())\n    t = conn'),
    (TOP, "a Razorpay top-up is opened on the configured gateway", "made = (create_order or gw.create_order)(amount, str(topup_id))", "made = (create_order or gateway.create_order)(amount, str(topup_id))"),
    # live keys and the switch
    (CFG, "the server starts with a live key", "if key_id is not None and not key_id.startswith(TEST_KEY_PREFIX):", "if False:"),
    (CFG, "the switch is ON by default", 'os.getenv("RAZORPAY_CHECKOUT")) or "0")', 'os.getenv("RAZORPAY_CHECKOUT")) or "1")'),
    (ROUTE, "the routes ignore the switch", '    if not config.RAZORPAY_CHECKOUT:\n        raise HTTPException(404', '    if False:\n        raise HTTPException(404'),
    (ROUTE, "the cart route uses the configured (simulated) gateway", "body.cart_id, gw=gateway.RAZORPAY)", "body.cart_id)"),
    (GW, "the app is told Razorpay is there without test keys", "    try:\n        razorpay.key_id()\n    except PaymentsNotConfigured:\n        return False\n    return True", "    return True"),
    (PAY, "the v1.0 start answer always carries the new field", "if gw is not gateway.RAZORPAY and gateway.checkout_available():", "if gw is not gateway.RAZORPAY:"),
    # the callback page
    (ROUTE, "return: the signature shape is not checked", "and s is not None and razorpay.SIGNATURE.fullmatch(s)):", "and s is not None):"),
    (ROUTE, "return: the order id shape is not checked", "if (o is not None and razorpay.ORDER_ID.fullmatch(o) and p", "if (o is not None and p"),
    (ROUTE, "return: a simulated pay_TEST_ id is passed on", 'PAYMENT_ID = re.compile(r"^pay_[A-Za-z0-9]{1,40}$")', 'PAYMENT_ID = re.compile(r"^pay_\\w{1,40}$")'),
    (ROUTE, "return: a field sent twice is accepted", "return v[0] if v and len(v) == 1 else None", "return v[0] if v else None"),
    (ROUTE, "return: any error code is echoed", 'code if ERROR_CODE.fullmatch(code) else "UNKNOWN"', "code"),
    (ROUTE, "return: the metadata order id is not checked", 'if isinstance(order, str) and razorpay.ORDER_ID.fullmatch(order):', "if isinstance(order, str):"),
    (ROUTE, "return: the size limit is gone", "        if len(raw) > MAX_RETURN_BYTES:\n            return return_page({\"type\": \"error\"})\n", ""),
    (ROUTE, "return: any content type is read", 'if not request.headers.get("content-type", "").lower().startswith("application/x-www-form-urlencoded"):', "if False:"),
    (ROUTE, "return: no Content-Security-Policy", '"Content-Security-Policy": f"default-src', '"X-Old-Policy": f"default-src'),
    (ROUTE, "return: the page is cacheable", '"Cache-Control": "no-store"', '"Cache-Control": "public"'),
    (TOP, "the v1.0 wallet answer always carries the new field", "    if gateway.checkout_available():\n        answer[\"razorpay_topup\"] = True", "    if True:\n        answer[\"razorpay_topup\"] = True"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    only = sys.argv[1:]
    originals = {f: f.read_bytes() for f in {m[0] for m in M}}

    def run(tests):
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.returncode, ((r.stdout or "").strip().splitlines() or [""])[-1]

    missed, notapplied, done = [], [], 0
    try:
        code, tail = run(TESTS)
        print(f"baseline: {'PASS' if code == 0 else 'FAIL'}  {tail}", flush=True)
        if code:
            return 1
        for f, name, old, new in M:
            if only and not any(o in name for o in only):
                continue
            raw = originals[f]
            text = raw.decode("utf-8")
            crlf = "\r\n" in text
            text = text.replace("\r\n", "\n")
            if text.count(old) != 1:
                notapplied.append(name)
                print(f"NOT APPLIED ({text.count(old)} matches) {name}", flush=True)
                continue
            mutated = text.replace(old, new)
            f.write_bytes((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
            try:
                code, tail = run(TESTS)
            finally:
                f.write_bytes(raw)
            done += 1
            print(f"{'caught' if code else 'MISSED'} {name}   [{tail}]", flush=True)
            if not code:
                missed.append(name)
    finally:
        for f, raw in originals.items():
            f.write_bytes(raw)
    assert all(f.read_bytes() == raw for f, raw in originals.items())
    print(f"\n{done - len(missed)} of {done} caught; missed: {missed or 'none'}; not applied: {notapplied or 'none'}", flush=True)
    return 1 if missed or notapplied else 0


if __name__ == "__main__":
    sys.exit(main())
