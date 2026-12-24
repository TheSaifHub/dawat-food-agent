"""Planted bugs for Session 47 (the quantity read from the user's own message, the cart guard, and the no-list pick reply): each
mutant breaks ONE thing and expects its tests to fail. Every file is put back byte for byte.

    .venv\\Scripts\\python backend\\tests\\mutants_user_quantity_budget_picks.py"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
DISHES, TOOLS = APP / "tools" / "dishes.py", APP / "agent" / "tools.py"
CHAT, LOOP, PICKS = APP / "api" / "chat.py", APP / "agent" / "loop.py", APP / "agent" / "picks.py"
TESTS = ["backend/tests/test_user_quantity_budget.py", "backend/tests/test_picks.py", "backend/tests/test_picks_api.py"]

MUTANTS = [
    ("the user's own message is never read (search)", DISHES, "        said = _users_quantity_budget(ref, idx, area_score, area_exact, user_text, query)", "        said = None"),
    ("the wrapper does not hand the user's message to the search", TOOLS, 'said = {"user_text": ctx.user_message}', "said = {}"),
    ("the model's max_price beats the user's own budget", DISHES, "            user_qty, price_max = said\n", "            user_qty, price_max = said[0], (max_price or said[1])\n"),
    ("the message need not be about the dish searched (search)", DISHES, "    if not (_tokens(\" \".join(uu.words)) & _tokens(lang.to_core(query))):\n        return None\n    return q, b\n", "    return q, b\n"),
    ("a quantity of 1 in the message counts as a total (search)", DISHES, "q > 1 and isinstance(b, int) and not isinstance(b, bool) and b > 0):\n        return None\n    if not (_tokens", "q >= 1 and isinstance(b, int) and not isinstance(b, bool) and b > 0):\n        return None\n    if not (_tokens"),
    ("a quantity of 1 in the message counts as a total (guard)", DISHES, "q > 1 and isinstance(b, int) and not isinstance(b, bool) and b > 0):\n        return None\n    return q, b, _tokens", "q >= 1 and isinstance(b, int) and not isinstance(b, bool) and b > 0):\n        return None\n    return q, b, _tokens"),
    ("a message with no budget still takes over the limit (search)", DISHES, "q, b = uu.quantity, uu.max_price\n    if not (isinstance(q, int) and not isinstance(q, bool) and q > 1 and isinstance(b, int) and not isinstance(b, bool) and b > 0):\n        return None\n    if not (_tokens", "q, b = uu.quantity, uu.max_price\n    if not (isinstance(q, int) and not isinstance(q, bool) and q > 1):\n        return None\n    b = b or 0\n    if not (_tokens"),
    ("the user's message becomes a tool argument", TOOLS, '"max_spice": MAX_SPICE, "max_price": MAX_PRICE, "category": CATEGORY}, ("query",)),\n         _search_dishes),', '"max_spice": MAX_SPICE, "max_price": MAX_PRICE, "category": CATEGORY, "user_text": _text("x")}, ("query",)),\n         _search_dishes),'),
    ("the cart guard is switched off", TOOLS, "    if over := _over_budget_add(ctx, a):", "    if False and (over := _over_budget_add(ctx, a)):"),
    ("the cart guard prices one item, not the quantity added", TOOLS, 'total = each * a["qty"]', "total = each"),
    ("the cart guard refuses a total exactly at the budget", TOOLS, "    if total <= budget:\n        return None", "    if total < budget:\n        return None"),
    ("the cart guard applies to any dish", TOOLS, 'or not words & set(re.findall(r"\\w+", row["name"].lower())):', "or False:"),
    ("the cart guard's price comes from the model's own number", TOOLS, 'each = int(row["price"])', 'each = int(a.get("price") or 1)'),
    ("a refused over-budget add can be repeated in the same turn", LOOP, ', "over_budget_for_quantity"})', "})"),
    ("a pick phrase with no list is not code-answered", PICKS, 'NO_MODEL_REASONS = ("stale", "no_list")', 'NO_MODEL_REASONS = ("stale",)'),
    ("a bare digit with no list is code-answered too", PICKS, 'if parsed["kind"] == "number" and parsed["marked"]:\n            if older_list_exists', 'if parsed["kind"] == "number":\n            if older_list_exists'),
    ("the no-list pick still spends a daily message (route check off)", CHAT, "        said = picks.resolve(store.load_history(conn, conversation_id) if conversation_id is not None else [],", "        said = None and picks.resolve(store.load_history(conn, conversation_id) if conversation_id is not None else [],"),
    ("the no-list pick takes the daily slots", CHAT, "store.user_count_today(conn, user.user_id)", "store.take_chat_slots_counted(conn, user.user_id, config.CHAT_DAILY_CAP, allowed)[1]"),
    ("a pick phrase with no list is code-answered even with the switch off", PICKS, "def enabled() -> bool:\n    \"\"\"The feature switch (app.config.NUMBERED_PICKS, off by default). Read at call time so tests can turn it on.\"\"\"\n    from app import config\n    return bool(config.NUMBERED_PICKS)", "def enabled() -> bool:\n    return True"),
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
