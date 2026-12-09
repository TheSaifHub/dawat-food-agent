"""Planted-bug runner for W3 (top-ups) and W5 (cancel + refund to the wallet), D-104.

    .venv\Scripts\python backend\tests\mutants_wallet_topups_cancel.py [name fragment ...]

Each mutant changes ONE thing in ONE app file (never a test), runs the wallet tests and expects a failure; the file is always put
back and compared byte for byte. Local test database only. The database's own rules are broken in mutants_wallet_schema.py, the
ledger core in mutants_wallet_ledger.py."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
TOPUPS, CANCEL, TRACK, PAYMENTS, ROUTE, DEPS = (APP / "tools" / "topups.py", APP / "tools" / "cancel.py", APP / "tools" / "tracking.py",
                                               APP / "tools" / "payments.py", APP / "api" / "wallet.py", APP / "api" / "deps.py")
T = "backend/tests/"
WALLET_TESTS = [T + "test_wallet_topups.py", T + "test_wallet_cancel.py", T + "test_wallet_concurrency.py"]
FAST = [T + "test_wallet_topups.py", T + "test_wallet_cancel.py"]

M = [  # (file, name, old, new, tests)
    # ── top-ups: the amount ──
    (TOPUPS, "start: floats and strings are accepted", "if not wallet._whole(amount) or not wallet.MIN_TOPUP <= amount <= wallet.MAX_TOPUP:", "if not wallet.MIN_TOPUP <= amount <= wallet.MAX_TOPUP:", FAST),
    (TOPUPS, "start: no range check", "if not wallet._whole(amount) or not wallet.MIN_TOPUP <= amount <= wallet.MAX_TOPUP:", "if not wallet._whole(amount):", FAST),
    (TOPUPS, "start: the stored amount is not the checked one", '(topup_id, user_id, made["razorpay_order_id"], amount))', '(topup_id, user_id, made["razorpay_order_id"], amount - 1))', FAST),
    (TOPUPS, "start: the gateway order is for another amount", "(create_order or gateway.create_order)(amount, str(topup_id))", "(create_order or gateway.create_order)(amount + 1, str(topup_id))", FAST),
    # ── top-ups: reuse, expiry, limits ──
    (TOPUPS, "start: no lock", "wallet._lock(conn, user_id)                                        # two parallel starts wait here", "pass", WALLET_TESTS),
    (TOPUPS, "start: an open top-up is never reused", "    if live is not None:", "    if False:", FAST),
    (TOPUPS, "start: reuse ignores the amount", "where user_id = %s and status = 'created' and amount = %s", "where user_id = %s and status = 'created' and %s is not null", FAST),
    (TOPUPS, "start: reuse finds another user's", "where user_id = %s and status = 'created' and amount = %s", "where %s is not null and status = 'created' and amount = %s", FAST),
    (TOPUPS, "start: reuse ignores age", "and created_at > %s::timestamptz - interval '{ATTEMPT_TTL_MINUTES} minutes'", "and %s::timestamptz is not null", FAST),
    (TOPUPS, "start: older open top-ups are not expired", "conn.execute(\"update public.wallet_topups set status = 'expired' where user_id = %s and status = 'created'\", (user_id,))", "pass", FAST),
    (TOPUPS, "start: no wallet maximum", "    if now + amount > wallet.MAX_BALANCE:", "    if False:", FAST),
    (TOPUPS, "start: the maximum is exclusive", "    if now + amount > wallet.MAX_BALANCE:", "    if now + amount >= wallet.MAX_BALANCE:", FAST),
    (TOPUPS, "start: no daily limit", "    if _started_today(conn, user_id) >= wallet.TOPUPS_PER_DAY:", "    if False:", FAST),
    (TOPUPS, "start: the daily limit is six", "    if _started_today(conn, user_id) >= wallet.TOPUPS_PER_DAY:", "    if _started_today(conn, user_id) > wallet.TOPUPS_PER_DAY:", FAST),
    (TOPUPS, "start: the day count includes every user", "where user_id = %s and created_at >= {_TODAY}", "where %s is not null and created_at >= {_TODAY}", FAST),
    (TOPUPS, "start: the day is the UTC day (caught at any hour: fixed clock)", "date_trunc('day', %s::timestamptz at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'", "date_trunc('day', %s::timestamptz at time zone 'UTC') at time zone 'UTC'", FAST),
    (TOPUPS, "start: the day is the previous Indian day", "date_trunc('day', %s::timestamptz at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata'", "date_trunc('day', %s::timestamptz at time zone 'Asia/Kolkata') at time zone 'Asia/Kolkata' - interval '1 day'", FAST),
    (TOPUPS, "start: reuse measures age from the real clock", "and created_at > %s::timestamptz - interval '{ATTEMPT_TTL_MINUTES} minutes'", "and created_at > now() - interval '{ATTEMPT_TTL_MINUTES} minutes'", FAST),
    (TOPUPS, "status: the allowance is always five", "left = max(0, wallet.TOPUPS_PER_DAY - _started_today(conn, user_id))", "left = wallet.TOPUPS_PER_DAY", FAST),
    (TOPUPS, "start: the label is missing", '"gateway": gateway.mode(), "label": wallet.LABEL,', '"gateway": gateway.mode(),', FAST),
    # ── top-ups: the checkout step ──
    (TOPUPS, "simulate: any card is accepted", "    if instrument is None:", "    if False:", FAST),
    (TOPUPS, "simulate: a failing test card still succeeds", '    if outcome == "failure" or instrument == "failure":', '    if outcome == "failure":', FAST),
    (TOPUPS, "simulate: another user's top-up is found", 'select status from public.wallet_topups where razorpay_order_id = %s and user_id = %s",\n                     (razorpay_order_id, user_id)).fetchone()', 'select status from public.wallet_topups where razorpay_order_id = %s and %s is not null",\n                     (razorpay_order_id, user_id)).fetchone()', FAST),
    (TOPUPS, "simulate: a paid top-up can be paid again", '    if t["status"] in ("paid", "failed"):', "    if False:", FAST),
    # ── top-ups: verify ──
    (TOPUPS, "verify: the signature is not checked", "    if not gateway.verify_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):", "    if False:", FAST),
    (TOPUPS, "verify: another user's top-up is found", "where razorpay_order_id = %s and user_id = %s for update\"\"\", (razorpay_order_id, user_id)).fetchone()", "where razorpay_order_id = %s and %s is not null for update\"\"\", (razorpay_order_id, user_id)).fetchone()", FAST),
    (TOPUPS, "verify: no lock", "wallet._lock(conn, user_id)                                        # a parallel verify of the same payment waits here, then sees \"paid\"", "pass", WALLET_TESTS),
    (TOPUPS, "verify: the credit is not the stored amount", 'wallet.credit_topup(conn, user_id, t["amount"], razorpay_payment_id)', 'wallet.credit_topup(conn, user_id, t["amount"] - 1, razorpay_payment_id)', FAST),
    (TOPUPS, "verify: a different payment for a paid top-up is accepted", '        if t["razorpay_payment_id"] != razorpay_payment_id:', "        if False:", FAST),
    (TOPUPS, "verify: a closed (failed) top-up can be credited", '    if t["status"] == "failed":', "    if False:", FAST),
    (TOPUPS, "verify: the top-up is not marked paid", "        conn.execute(\"\"\"update public.wallet_topups set status = 'paid', razorpay_payment_id = %s, txn_id = %s\n                        where topup_id = %s\"\"\", (razorpay_payment_id, done[\"txn_id\"], t[\"topup_id\"]))", "        pass", FAST),
    (TOPUPS, "verify: a full wallet does not close the top-up", '    if done["status"] == "wallet_limit":', "    if False:", FAST),
    # ── top-up routes ──
    (ROUTE, "route: the amount may be a string or a float", "    amount: StrictInt ", "    amount: int ", FAST + [T + "test_api_routes.py"]),
    (ROUTE, "route: verify accepts extra fields (an amount)", "class VerifyTopup(Body):\n", "class VerifyTopup(Body):\n    model_config = {\"extra\": \"ignore\"}\n", FAST),
    (DEPS, "codes: the daily limit is a 200", '"topup_limit": 429,', '"topup_limit": 200,', FAST),
    (DEPS, "codes: not cancellable is a 200", '"not_cancellable": 409,', '"not_cancellable": 200,', FAST),
    # ── cancel ──
    (CANCEL, "cancel: another user's order is found", "where order_id = %s and user_id = %s for update\"\"\", (oid, user_id)).fetchone()", "where order_id = %s and %s is not null for update\"\"\", (oid, user_id)).fetchone()", FAST),
    (CANCEL, "cancel: a sample order can be cancelled", '    if o["is_sample"]:', "    if False:", FAST),
    (CANCEL, "cancel: an unpaid order can be cancelled", '    if o["payment_status"] != "paid":', "    if False:", FAST),
    (CANCEL, "cancel: the clock is not advanced first", "    tracking.advance(conn, user_id, oid)", "    pass", FAST),
    (CANCEL, "cancel: Preparing can still be cancelled", 'CANCELLABLE = ("placed", "confirmed")', 'CANCELLABLE = ("placed", "confirmed", "preparing")', FAST),
    (CANCEL, "cancel: only Placed can be cancelled", 'CANCELLABLE = ("placed", "confirmed")', 'CANCELLABLE = ("placed",)', FAST),
    (CANCEL, "cancel: a repeat is not recognised", '    if o["status"] == "cancelled":', "    if False:", FAST),
    (CANCEL, "cancel: a failed refund still cancels", '            if refund["status"] != "ok":', "            if False:", FAST),
    (CANCEL, "cancel: the payment status stays paid", "update public.orders set status = 'cancelled', payment_status = 'refunded' where order_id = %s", "update public.orders set status = 'cancelled' where order_id = %s", FAST),
    (CANCEL, "cancel: no cancelled event", "            conn.execute(\"insert into public.order_status_events (order_id, status) values (%s, 'cancelled')\", (oid,))\n", "", FAST),
    (CANCEL, "cancel: the answer shows another refund", '"refund": amount,', '"refund": amount + 1,', FAST),
    (CANCEL, "cancel: the wallet is not locked first (a deadlock risk, not a wrong result)", "    wallet._lock(conn, user_id)                                   # same lock order as every wallet call: wallet first, then the order", "    pass", WALLET_TESTS),
    # ── tracking ──
    (TRACK, "tracking: the window is one second too long", "age_s >= CANCEL_BEFORE_S", "age_s > CANCEL_BEFORE_S", FAST),
    (TRACK, "tracking: Confirmed is not cancellable", 'status not in ("placed", "confirmed")', 'status not in ("placed",)', FAST),
    (TRACK, "tracking: the window is from another step", 'CANCEL_BEFORE_S = dict(SCHEDULE)["preparing"]', 'CANCEL_BEFORE_S = dict(SCHEDULE)["picked_up"]', FAST),
    # ── a payment that became no order ──
    (PAYMENTS, "payments: needs_refund does not credit the wallet", 'refund = wallet.refund_attempt(conn, user_id, a["attempt_id"])', 'refund = {"status": "conflict"}', FAST),
    (PAYMENTS, "payments: the refund answer shows another balance", '"refunded_to_wallet": True, "balance": refund["balance"],', '"refunded_to_wallet": True, "balance": amount,', FAST),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    only = sys.argv[1:]
    originals = {f: f.read_bytes() for f in {m[0] for m in M}}

    def run(tests):
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout.strip().splitlines() or [""])[-1]

    missed, notapplied, done = [], [], 0
    try:
        code, tail = run(WALLET_TESTS)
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
