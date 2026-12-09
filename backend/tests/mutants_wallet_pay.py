"""Planted-bug runner for W4 (paying from the wallet), D-104.

    .venv\Scripts\python backend\tests\mutants_wallet_pay.py [name fragment ...]

Each mutant changes ONE thing in ONE app file (never a test), runs the W4 tests and expects a failure; the file is always put back and
compared byte for byte. Local test database only."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
PAY, ORDERS, LOOP, ROUTE = APP / "tools" / "wallet_pay.py", APP / "tools" / "orders.py", APP / "agent" / "loop.py", APP / "api" / "payments.py"
T = "backend/tests/"
FAST = [T + "test_wallet_pay.py"]
RACES = [T + "test_wallet_pay.py", T + "test_wallet_concurrency.py"]

M = [  # (file, name, old, new, tests)
    (PAY, "the cart is not locked first", 'where cart_id = %s and user_id = %s for update", (cid, user_id)).fetchone()', 'where cart_id = %s and user_id = %s", (cid, user_id)).fetchone()', RACES),
    (PAY, "another user's cart is found by the first lookup (EQUIVALENT: the gate scopes it again)", 'where cart_id = %s and user_id = %s for update", (cid, user_id)).fetchone()', 'where cart_id = %s and %s is not null for update", (cid, user_id)).fetchone()', FAST),
    (PAY, "the wallet is not locked", "    wallet._lock(conn, user_id)\n    answer, cart, current", "    answer, cart, current", RACES),
    (PAY, "the confirmation gate's answer is ignored", "    if answer is not None:\n        return answer\n    if cart[\"confirmed_quote\"]", "    if False:\n        return answer\n    if cart[\"confirmed_quote\"]", FAST),
    (PAY, "the quote the user saw is not checked", 'if cart["confirmed_quote"] != quote_id:', "if False:", FAST),
    (PAY, "the total is not the confirmed total", 'total = current["grand_total"]\n', 'total = current["grand_total"] - 1\n', FAST),
    (PAY, "the balance is not checked first", 'if not options["covers"]:', "if False:", FAST),
    (PAY, "the shortfall is the whole total", "short = 0 if covers else total - balance", "short = 0 if covers else total", FAST),
    (PAY, "exactly enough is not enough", "covers = balance >= total", "covers = balance > total", FAST),
    (PAY, "the top-up suggestion has no limits", "    if suggested is not None and (suggested > wallet.MAX_TOPUP or suggested > room):", "    if False:", FAST),
    (PAY, "the top-up suggestion ignores the minimum (EQUIVALENT: the minimum is 100 and the rounding step is 100)", "max(wallet.MIN_TOPUP, math.ceil(short / 100) * 100)", "max(0, math.ceil(short / 100) * 100)", FAST),
    (PAY, "a failed debit still keeps the orders", '            if debit["status"] != "ok":', "            if False:", FAST),
    (PAY, "orders of another total are accepted", 'if placed["status"] != "ok" or placed["grand_total"] != total:', 'if placed["status"] != "ok":', FAST),
    (PAY, "the debit is for another amount", 'wallet.debit_order_payment(conn, user_id, placed["checkout_id"], total)', 'wallet.debit_order_payment(conn, user_id, placed["checkout_id"], total - 1)', FAST),
    (PAY, "the debit is for another checkout", 'wallet.debit_order_payment(conn, user_id, placed["checkout_id"], total)', 'wallet.debit_order_payment(conn, user_id, uuid.uuid4(), total)', FAST),
    (PAY, "the answer has no label", '"balance": debit["balance"], "label": LABEL,', '"balance": debit["balance"],', FAST),
    (PAY, "the answer says the card paid", '"payment_status": "paid", "payment_method": "wallet",', '"payment_status": "paid", "payment_method": "card_upi",', FAST),
    (ORDERS, "wallet orders are left pending", '"paid" if is_paid else "pending"', '"paid" if payment else "pending"', FAST),
    (ORDERS, "wallet orders are not marked wallet", "*paid, method)).fetchone()", '*paid, "card_upi")).fetchone()', FAST),
    (ORDERS, "a payment and the wallet may both be given", '    assert not (payment and wallet), "an order is paid by a payment OR by the wallet, never both"\n', "", FAST),
    (ORDERS, "the model gets the wallet numbers in the tool result", '"quote_id": cart["confirmed_quote"],\n            "grand_total": current["grand_total"],', '"quote_id": cart["confirmed_quote"], "wallet": {"balance": 1},\n            "grand_total": current["grand_total"],', FAST),
    (LOOP, "the chat payload has no wallet numbers", '"wallet": wallet_pay.wallet_options(ctx.conn, ctx.user_id, result["grand_total"])}', '"wallet": None}', FAST),
    (LOOP, "the chat payload's wallet numbers are for another total", 'wallet_pay.wallet_options(ctx.conn, ctx.user_id, result["grand_total"])}', 'wallet_pay.wallet_options(ctx.conn, ctx.user_id, result["grand_total"] + 1)}', FAST),
    (ROUTE, "the route accepts extra fields (an amount)", "class WalletPayment(Body):\n", 'class WalletPayment(Body):\n    model_config = {"extra": "ignore"}\n', FAST),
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
        code, tail = run(RACES)
        print(f"baseline: {'PASS' if code == 0 else 'FAIL'}  {tail}", flush=True)
        if code:
            return 1
        for f, name, old, new, tests in M:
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
                code, tail = run(tests)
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
