"""Planted-bug runner for the wallet ledger core (W2, D-104).

    .venv\Scripts\python backend\tests\mutants_wallet_ledger.py

Each mutant changes ONE thing in app/tools/wallet.py (never a test), runs the ledger and concurrency tests and expects a
failure; the file is always put back and compared byte for byte. The database's own rules are broken separately in
mutants_wallet_schema.py. Local test database only."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "backend" / "app" / "tools" / "wallet.py"
TESTS = ["backend/tests/test_wallet_ledger.py", "backend/tests/test_wallet_concurrency.py"]

MUTANTS = [
    ("lock: no lock is taken", 'conn.execute("select 1 from public.wallets where user_id = %s for update", (user_id,))', "pass"),
    ("lock: the wallet row is not even created", 'conn.execute("insert into public.wallets (user_id) values (%s) on conflict do nothing", (user_id,))', "pass"),
    ("balance: counts every user's rows", 'from public.wallet_transactions where user_id = %s",\n                        (user_id,)).fetchone()["b"]',
     'from public.wallet_transactions where %s is not null",\n                        (user_id,)).fetchone()["b"]'),
    ("append: the new balance ignores the old one", "new_balance = balance(conn, user_id) + amount", "new_balance = amount"),
    ("amount: a bool is accepted", "isinstance(amount, int) and not isinstance(amount, bool)", "isinstance(amount, int)"),
    ("amount: a float is accepted", "isinstance(amount, int) and not isinstance(amount, bool)", "isinstance(amount, (int, float)) and not isinstance(amount, bool)"),
    ("topup: no range check", "if not _whole(amount) or not MIN_TOPUP <= amount <= MAX_TOPUP:", "if not _whole(amount):"),
    ("topup: the minimum is 99", "MIN_TOPUP = 100", "MIN_TOPUP = 99"),
    ("topup: the maximum is 5001", "MAX_TOPUP = 5000", "MAX_TOPUP = 5001"),
    ("topup: a payment id is not required", 'if not isinstance(razorpay_payment_id, str) or not razorpay_payment_id.strip():', "if False:"),
    ("topup: a repeat is not recognised", 'seen = _existing(conn, "kind = \'topup\' and razorpay_payment_id = %s", razorpay_payment_id)', "seen = None"),
    ("topup: no wallet maximum", "if now + amount > MAX_BALANCE:", "if False:"),
    ("topup: the maximum is exclusive", "if now + amount > MAX_BALANCE:", "if now + amount >= MAX_BALANCE:"),
    ("topup: the maximum counts the wrong sum", "if now + amount > MAX_BALANCE:", "if amount > MAX_BALANCE:"),
    ("topup: the cross-user race is not handled", "    try:\n        with conn.transaction():\n            done = _append(conn, user_id, amount, \"topup\", razorpay_payment_id=razorpay_payment_id)\n    except psycopg.errors.UniqueViolation:                       # the same payment credited to ANOTHER user at the same moment\n        return {\"status\": \"conflict\", \"message\": \"That payment was already used. Nothing was changed.\"}",
     "    done = _append(conn, user_id, amount, \"topup\", razorpay_payment_id=razorpay_payment_id)"),
    ("repeat: another amount is accepted as the same", "if row[\"user_id\"] != user_id or not amount_ok:", "if row[\"user_id\"] != user_id:"),
    ("repeat: another user is accepted as the same", "if row[\"user_id\"] != user_id or not amount_ok:", "if not amount_ok:"),
    ("repeat: the repeat flag is missing", '"status": "ok", "repeat": True,', '"status": "ok", "repeat": False,'),
    ("debit: zero is allowed", "if not _whole(amount) or amount <= 0:", "if not _whole(amount) or amount < 0:"),
    ("debit: no check for enough money", "    if now < amount:", "    if False:"),
    ("debit: the last rupee is refused", "    if now < amount:", "    if now <= amount:"),
    ("debit: the shortfall is wrong", '"shortfall": amount - now', '"shortfall": amount'),
    ("debit: the balance in the answer is the total", '"insufficient_balance", "balance": now', '"insufficient_balance", "balance": amount'),
    ("debit: a repeat is not recognised", 'seen = _existing(conn, "kind = \'order_payment\' and checkout_id = %s", checkout)', "seen = None"),
    ("debit: the amount is positive", '_append(conn, user_id, -amount, "order_payment"', '_append(conn, user_id, amount, "order_payment"'),
    ("debit: the checkout id is not validated", "    try:\n        checkout = uuid.UUID(str(checkout_id))\n    except ValueError:\n        return {\"status\": \"invalid_checkout\", \"message\": \"That checkout is not valid.\"}",
     "    checkout = checkout_id"),
    ("refund order: another user's order is found", '"where order_id = %s and user_id = %s for update", (oid, user_id)', '"where order_id = %s and %s is not null for update", (oid, user_id)'),
    ("refund order: it need not be cancelled", 'if order["status"] != "cancelled" or order["payment_status"] not in ("paid", "refunded"):', 'if order["payment_status"] not in ("paid", "refunded"):'),
    ("refund order: it need not be paid", 'if order["status"] != "cancelled" or order["payment_status"] not in ("paid", "refunded"):', 'if order["status"] != "cancelled":'),
    ("refund order: the amount is the items only", '_append(conn, user_id, order["grand_total"], "refund", order_id=oid)', '_append(conn, user_id, order["grand_total"] - 1, "refund", order_id=oid)'),
    ("refund order: a repeat is not recognised", 'seen = _existing(conn, "kind = \'refund\' and order_id = %s", oid)', "seen = None"),
    # ("refund order: the order is not locked") is EQUIVALENT in W2: the user's wallet lock already serialises every refund. The order
    # row lock is for the race with a cancel and is tested with W5.
    ("refund attempt: another user's attempt is found", 'where attempt_id = %s and user_id = %s "', 'where attempt_id = %s and %s is not null "'),
    ("refund attempt: any status is refunded", 'if attempt["status"] != "needs_refund":', "if False:"),
    ("refund attempt: the amount is wrong", '_append(conn, user_id, attempt["amount"], "refund"', '_append(conn, user_id, attempt["amount"] + 1, "refund"'),
    ("refund attempt: a repeat is not recognised", 'seen = _existing(conn, "kind = \'refund\' and payment_attempt_id = %s", aid)', "seen = None"),
    ("reset: the old balance is kept", "    if now:\n        _append(conn, user_id, -now, \"adjustment\")\n", "    pass\n"),
    ("reset: the starter is ignored", '_append(conn, user_id, starter, "demo_credit")', '_append(conn, user_id, STARTER_CREDIT + 1, "demo_credit")'),
    ("reset: any starter is accepted", "if not _whole(starter) or not 0 < starter <= MAX_BALANCE:", "if not _whole(starter):"),
    ("view: the label is not there", 'LABEL = "Test wallet. No real money."', 'LABEL = ""'),
    ("view: oldest first", "order by seq desc limit", "order by seq limit"),
    ("view: the limit is ignored", "limit %s\"\"\", (user_id, max(1, min(limit, 100)))", "limit %s\"\"\", (user_id, 100)"),
    ("view: everyone's rows", "where user_id = %s order by seq desc", "where %s is not null order by seq desc"),
    ("check: a broken chain is not reported", 'if r["balance_after"] != running:', "if False:"),
    ("check: a negative balance is not reported", "        if running < 0:", "        if False:"),
    ("check: a row without its source is not reported", 'if r["kind"] in source and source[r["kind"]] is None:', "if False:"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    original = TARGET.read_bytes()
    text = original.decode("utf-8")
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")

    def run():
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8")
        return r.returncode, (r.stdout.strip().splitlines() or [""])[-1]

    missed, notapplied = [], []
    try:
        code, tail = run()
        print(f"baseline: {'PASS' if code == 0 else 'FAIL'}  {tail}")
        if code:
            return 1
        only = sys.argv[1:]
        for name, old, new in MUTANTS:
            if only and not any(o in name for o in only):
                continue
            if text.count(old) != 1:
                notapplied.append(name)
                print(f"NOT APPLIED ({text.count(old)} matches) {name}")
                continue
            mutated = text.replace(old, new)
            TARGET.write_bytes((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
            code, tail = run()
            TARGET.write_bytes(original)
            print(f"{'caught' if code else 'MISSED'} {name}   [{tail}]")
            if not code:
                missed.append(name)
    finally:
        TARGET.write_bytes(original)
    assert TARGET.read_bytes() == original
    print(f"\n{len(MUTANTS) - len(missed) - len(notapplied)} of {len(MUTANTS)} caught; missed: {missed or 'none'}; not applied: {notapplied or 'none'}")
    return 1 if missed or notapplied else 0


if __name__ == "__main__":
    sys.exit(main())
