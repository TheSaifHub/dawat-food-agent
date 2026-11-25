"""Planted-bug runner for "order my usual" (Session 33).

    .venv\\Scripts\\python backend\\tests\\mutants_usual.py

Each mutant changes ONE thing in the app code (never a test), runs the related tests and expects a failure; the file is
always put back (try/finally) and checked byte for byte. Tests roll back their own rows. No provider is called.
Some consent-related mutants are masked by a second layer on purpose (the wrapper AND the tool both check); those are
listed with a note and judged by whether the other layer still refuses."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
TESTS = ["backend/tests/test_usual.py", "backend/tests/test_multi_restaurant.py"]

HEAD = "having bool_and(payment_status = 'paid') and not bool_or(is_sample) and not bool_or(status = 'cancelled')"
MUTANTS = [
    # (name, file, old, new)
    ("history: any checkout, paid or not", "tools/usual.py", HEAD, "having true"),
    ("history: one paid order is enough (bool_or)", "tools/usual.py", "having bool_and(payment_status = 'paid') and", "having bool_or(payment_status = 'paid') and"),
    ("history: refunded/failed checkouts allowed", "tools/usual.py", "bool_and(payment_status = 'paid') and not bool_or(is_sample)", "not bool_or(is_sample)"),
    ("history: sample orders allowed", "tools/usual.py", "and not bool_or(is_sample) ", ""),
    ("history: cancelled checkouts allowed", "tools/usual.py", " and not bool_or(status = 'cancelled')", ""),
    ("history: the OLDEST checkout", "tools/usual.py", "order by placed_at desc, checkout_id limit 1", "order by placed_at asc, checkout_id limit 1"),
    ("history: another user's orders", "tools/usual.py", "from public.orders where user_id = %s\n        group by checkout_id",
     "from public.orders where user_id <> %s\n        group by checkout_id"),
    ("history: lines read without the user", "tools/usual.py", "where o.user_id = %s and o.checkout_id = %s order by r.name",
     "where o.user_id is not null and %s is not null and o.checkout_id = %s order by r.name"),
    ("diet: a saved vegetarian gets meat", "tools/usual.py", 'if veg_only and not ln["is_veg"]:', "if False:"),
    ("build: nothing available still replaces the cart", "tools/usual.py", "if added == 0:", "if False:"),
    ("build: replace does not clear the old cart", "tools/usual.py",
     'conn.execute("delete from public.cart_items where cart_id = %s", (cart["cart_id"],))', "pass"),
    ("build: a cart with items is replaced without replace=true", "tools/usual.py", "if occupied and not replace and not preview:", "if False:"),
    ("build: replace needs no yes (tool layer; the wrapper also checks)", "tools/usual.py", 'if said["consent"] != "yes":\n            return {"status": "no_clear_yes", "consent": said, "cart": current,',
     'if False:\n            return {"status": "no_clear_yes", "consent": said, "cart": current,'),
    ("build: the preview is saved", "tools/usual.py", "        if preview:\n            raise Rollback(tx)", "        if False:\n            raise Rollback(tx)"),
    ("build: lines skip the normal add path (always 'ok')", "tools/usual.py",
     'status = cart_tools.add_to_cart(conn, user_id, ln["item_id"], ln["branch_id"], ln["qty"])["status"]', 'status = "ok"'),
    ("wrapper: no replace card first", "agent/tools.py", '        if not a.get("replace"):\n            return {"status": "cart_not_empty", "cart": current, cards.RESULT_KEY: fresh,',
     '        if False:\n            return {"status": "cart_not_empty", "cart": current, cards.RESULT_KEY: fresh,'),
    ("wrapper: any plan card will do", "agent/tools.py", 'card["plan_id"] != fresh["plan_id"] or ', ""),
    ("wrapper: a card for old prices still works", "agent/tools.py", ' or card["card_id"] != fresh["card_id"] or not card["replace"]:', ' or not card["replace"]:'),
    ("wrapper: the card need not be a replace card", "agent/tools.py", 'or card["card_id"] != fresh["card_id"] or not card["replace"]:', 'or card["card_id"] != fresh["card_id"]:'),
    ("wrapper: no card needed at all", "agent/tools.py", 'if not card or card["plan_id"] != fresh["plan_id"]', 'if False and card["plan_id"] != fresh["plan_id"]'),
    ("wrapper: the diet is not passed", "agent/tools.py", "needs_replace, user_message=ctx.user_message, diet=diet)", "needs_replace, user_message=ctx.user_message, diet=None)"),
    ("wrapper: no order card at the end", "agent/tools.py", 'result = {**result, cards.RESULT_KEY: card,\n                      "message": "The usual is in the cart.',
     'result = {**result,\n                      "message": "The usual is in the cart.'),
    ("loop: the usual's adds are not in the ledger", "agent/loop.py", 'add_attempts += result["_attempts"]', "pass"),
    ("loop: a one-item usual shows no ledger", "agent/loop.py", "force=usual_turn)", "force=False)"),
    ("loop: the busy reply forgets the usual's cart", "agent/loop.py", '"add_plan_to_cart", "build_usual")', '"add_plan_to_cart")'),
    ("ledger: force shows even with no attempts", "agent/ledger.py", "if force and attempts:", "if force:"),
    ("ledger: diet reason missing", "agent/ledger.py", '    "diet_blocked": "not vegetarian, and your saved diet is vegetarian",\n', ""),
    ("ledger: never forced", "agent/ledger.py", "if force and attempts:\n        return True", "if False:\n        return True"),
]


# Missed on purpose, each with the reason another check still refuses (verified: removing ALL the card checks together,
# "wrapper: no card needed at all", IS caught).
EQUIVALENT = {
    "history: lines read without the user": "checkout_id is a uuid that belongs to one user, and the checkout was already picked from THIS user's orders",
    "wrapper: no replace card first": "the card check right after it still returns cart_not_empty with the card when no card was shown",
    "wrapper: any plan card will do": "card_id is a hash of the whole card including plan_id, and is still compared",
    "wrapper: the card need not be a replace card": "card_id is a hash of the whole card including replace, and is still compared",
    "ledger: force shows even with no attempts": "ledger.build() already returns None when there are no attempts",
}


def run_tests() -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=ROOT,
                       capture_output=True, text=True, timeout=900)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]


def main() -> int:
    ok, last = run_tests()
    print(f"baseline: {'PASS' if ok else 'FAIL'}  {last}")
    if not ok:
        return 2
    missed = []
    for name, rel, old, new in MUTANTS:
        path = APP / rel
        original = path.read_bytes()
        text = original.decode("utf-8")
        crlf = "\r\n" in text
        probe = text.replace("\r\n", "\n")
        if probe.count(old) != 1:
            print(f"SKIP   {name}: the text to change appears {probe.count(old)} times")
            missed.append(name + " (not applied)")
            continue
        mutated = probe.replace(old, new)
        path.write_bytes((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
        try:
            passed, last = run_tests()
        finally:
            path.write_bytes(original)
        assert path.read_bytes() == original
        print(f"{'MISSED' if passed else 'caught'} {name}   [{last}]")
        if passed:
            missed.append(name)
    real = [m for m in missed if m not in EQUIVALENT]
    same = [m for m in missed if m in EQUIVALENT]
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; {len(same)} equivalent (another check still refuses): "
          f"{same or 'none'}; MISSED: {real or 'none'}")
    return 1 if real else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
