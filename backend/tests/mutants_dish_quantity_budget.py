"""Planted bugs for the quantity budget in search_dishes (a budget with a quantity above 1 is the total): each mutant breaks ONE
thing and expects test_dish_quantity_budget.py to fail. Every file is put back byte for byte.

    .venv\\Scripts\\python backend\\tests\\mutants_dish_quantity_budget.py"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
DISHES, TOOLS = APP / "tools" / "dishes.py", APP / "agent" / "tools.py"
TESTS = ["backend/tests/test_dish_quantity_budget.py"]

MUTANTS = [
    ("the quantity is ignored (the budget stays per item)", DISHES, "    total_mode = qty is not None and price_max is not None", "    total_mode = False"),
    ("a quantity of 1 is also treated as a total", DISHES, "and u.quantity > 1 else user_qty", "and u.quantity >= 1 else user_qty"),
    ("the budget is multiplied instead of the price", DISHES, 'return r["price"] * (qty if total_mode else 1) <= price_max',
     'return r["price"] <= price_max * (qty if total_mode else 1)'),
    ("a total exactly at the budget is refused (off by one)", DISHES, 'return r["price"] * (qty if total_mode else 1) <= price_max',
     'return r["price"] * (qty if total_mode else 1) < price_max'),
    ("a total one rupee over the budget is allowed", DISHES, 'return r["price"] * (qty if total_mode else 1) <= price_max',
     'return r["price"] * (qty if total_mode else 1) <= price_max + 1'),
    ("the per-item price is shown as the total (results)", DISHES, 'results[-1]["total_for_quantity"] = r["price"] * qty',
     'results[-1]["total_for_quantity"] = r["price"]'),
    ("the per-item price is shown as the total (over budget)", DISHES, "    total = each * qty\n", "    total = each\n"),
    ("the cheapest is the dearest", DISHES, "cheapest = min(priced_out, key=", "cheapest = max(priced_out, key="),
    ("the cheapest ignores the veg and spice filters", DISHES, "priced_out = [r for r in rows if keep_but_price(r)] if total_mode else []",
     "priced_out = list(rows) if total_mode else []"),
    ("over-budget with no quantity-based answer for a per-item miss", DISHES, "priced_out = [r for r in rows if keep_but_price(r)] if total_mode else []",
     "priced_out = [r for r in rows if keep_but_price(r)]"),
    ("the new status replaces the one the v1.0 apps know", DISHES, '    out["reason"] = "over_budget_for_quantity"\n',
     '    out["status"] = "over_budget_for_quantity"\n    out["reason"] = "over_budget_for_quantity"\n'),
    ("one_fits is wrong at the edge", DISHES, '"one_fits": each <= budget', '"one_fits": each < budget'),
    ("short_by is the per-item gap", DISHES, '"short_by": total - budget', '"short_by": each - budget'),
    ("the message never quotes the total (both places)", DISHES,
     'f"₹{each} for one, ₹{total} for {qty} (food only; delivery and GST are added at checkout). Say it "\n                      f"plainly: one is ₹{each}, {qty} would be ₹{total}, over their ₹{budget}. Then ask whether to raise "',
     'f"₹{each} for one (food only; delivery and GST are added at checkout). Say it "\n                      f"plainly: one is ₹{each}, over their ₹{budget}. Then ask whether to raise "'),
    ("the message lets the model add something", DISHES, "Add nothing and never present these as within the limit.", ""),
    ("the totals note is missing on a fitting answer", DISHES, '        out["quantity_budget"] = {"quantity": qty, "max_total": price_max}\n', ""),
    ("the model's closed schema is opened (it could pass its own quantity)", TOOLS, '"additionalProperties": False', '"additionalProperties": True'),
]


def run_tests() -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]


def main() -> int:
    ok, last = run_tests()
    print(f"baseline: {'PASS' if ok else 'FAIL'}  {last}")
    if not ok:
        return 2
    missed = []
    for name, path, old, new in MUTANTS:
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
        if passed:
            print(f"MISSED {name}")
            missed.append(name)
        else:
            print(f"caught {name}: {last}")
    ok, last = run_tests()
    print(f"after restore: {'PASS' if ok else 'FAIL'}  {last}")
    print(f"{len(MUTANTS) - len(missed)} of {len(MUTANTS)} planted bugs caught" + (f"; NOT caught: {missed}" if missed else ""))
    return 0 if ok and not missed else 1


if __name__ == "__main__":
    sys.exit(main())
