"""Planted-bug runner for the fixes after eval pass 2 (Session 41): the ledger names the attempted dish, never
"unknown restaurant", lists a refusal once, and four dishes fit the step budget.

    .venv\Scripts\python backend\tests\mutants_after_pass2.py

Each mutant changes ONE thing in the app code (never a test), runs the related tests and expects a failure; the file
is always put back (try/finally) and checked byte for byte. No provider is called."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
TESTS = ["backend/tests/test_after_pass2_fixes.py", "backend/tests/test_multi_restaurant.py"]

MUTANTS = [
    # (name, file, old, new)
    ("label: back to the 'unknown restaurant' placeholder", "agent/ledger.py",
     'who = ", ".join(x for x in (e.get("restaurant"), e.get("branch_label")) if x)', 'who = e.get("restaurant") or "unknown restaurant"'),
    ("label: parentheses even when nothing is known", "agent/ledger.py",
     '+ (f" ({who})" if who else "")', '+ f" ({who})"'),
    ("name: an unreal item id gets no dish name", "agent/ledger.py", 'if row is None and "__" in item_id:', "if False:"),
    ("name: the restaurant is only shown when the dish was found", "agent/ledger.py", "            if row:\n                facts[\"restaurant\"]",
     "            if row and facts[\"name\"]:\n                facts[\"restaurant\"]"),
    ("name: the dish id is looked up in the wrong column", "agent/ledger.py", '"select name from public.dishes where dish_id = %s"',
     '"select name from public.dishes where name = %s"'),
    ("dedupe: removed", "agent/ledger.py", "entries = dedupe(reconcile(", "entries = (reconcile("),
    ("dedupe: also merges real adds", "agent/ledger.py", 'if e["state"] != "added":\n            key', 'if True:\n            key'),
    ("dedupe: ignores the quantity", "agent/ledger.py", 'e["branch_label"], e["qty"], e["reason"])', 'e["branch_label"], e["reason"])'),
    ("dedupe: merges different dishes of one restaurant", "agent/ledger.py", 'key = (e["name"] or e["item_id"], e["restaurant"],', 'key = (e["restaurant"],'),
    ("budget: one step fewer, so 4 searches + 4 adds no longer fit", "agent/loop.py", "MAX_TOOL_CALLS = 8", "MAX_TOOL_CALLS = 7"),
    ("limit: a 4th restaurant is allowed", "tools/cart.py", "len(in_cart) >= MAX_CART_BRANCHES:", "len(in_cart) >= MAX_CART_BRANCHES + 1:"),
    ("limit: the refusal is not recorded for the ledger", "agent/loop.py",
     'add_attempts.append({"arguments": _arguments_for_trace(call["arguments"]), "status": result.get("status")})', "pass"),
    ("limit: the refusal reason loses its words", "agent/ledger.py", '"too_many_restaurants": f"a cart holds at most {MAX_CART_BRANCHES} restaurants"',
     '"too_many_restaurants": "not added"'),
]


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
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; missed or not applied: {missed or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
