"""Planted-bug runner for the fixes after eval pass 3 (Session 42, D-103).

    .venv\Scripts\python backend\tests\mutants_after_pass3.py            (every item)
    .venv\Scripts\python backend\tests\mutants_after_pass3.py 3 5        (only these items)

Each mutant changes ONE thing in the app code (never a test), runs the related tests and expects a failure; the file
is always put back (try/finally) and checked byte for byte. No provider is called."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
TESTS = ["backend/tests/test_after_pass3_fixes.py", "backend/tests/test_after_pass2_fixes.py",
         "backend/tests/test_multi_restaurant.py", "backend/tests/test_agent_tools.py", "backend/tests/test_prompt_v8.py",
         "backend/tests/test_saved_diet.py"]

ITEMS = {
    "3": [  # the quantity limit comes from a tool result
        ("qty: the maximum is shown to the model again", "agent/tools.py",
         'QTY_ADD = {"type": "integer", "minimum": 1, "description": "How many. Default 1."}',
         'QTY_ADD = {"type": "integer", "minimum": 1, "maximum": 20, "description": "How many. Default 1."}'),
        ("qty: the add tool uses the old schema with a maximum", "agent/tools.py",
         '"qty": QTY_ADD}, ("item_id", "branch_id")),', '"qty": QTY}, ("item_id", "branch_id")),'),
        ("qty: the limit check is removed", "agent/tools.py", 'if a.get("qty", 1) > MAX_QTY:', "if False:"),
        ("qty: off by one (20 is refused)", "agent/tools.py", 'if a.get("qty", 1) > MAX_QTY:', 'if a.get("qty", 1) >= MAX_QTY:'),
        ("qty: off by one (21 is allowed)", "agent/tools.py", 'if a.get("qty", 1) > MAX_QTY:', 'if a.get("qty", 1) > MAX_QTY + 1:'),
        ("qty: the result has no max_qty", "agent/tools.py", '"requested": a["qty"], "max_qty": MAX_QTY,', '"requested": a["qty"],'),
        ("qty: the result has no requested", "agent/tools.py", '"requested": a["qty"], "max_qty": MAX_QTY,', '"max_qty": MAX_QTY,'),
        ("qty: the message tells the model to use the maximum", "agent/tools.py",
         "Do not choose a quantity for them: say the limit and ask how many they want.", "Add the maximum instead."),
        ("qty: the refusal says it added something", "agent/tools.py", '{"status": "qty_limit", "requested"', '{"status": "ok", "requested"'),
        ("ledger: a refused quantity is not listed by code", "agent/ledger.py",
         'if any(a.get("status") == "qty_limit" for a in attempts):', "if False:"),
        ("ledger: every single refusal is listed", "agent/ledger.py",
         "    return len(attempts) >= 2 or (len(attempts) >= 1 and len(branches) >= 2)", "    return len(attempts) >= 1"),
    ],
    "5": [  # a refused ask-the-user call is not repeated; the diet ask says stop; preference tools are offered only when relevant
        ("repeat: the guard is removed", "agent/loop.py", "if call_key in refused:", "if False:"),
        ("repeat: a refusal is never remembered", "agent/loop.py", 'refused[call_key] = result["status"]', "pass"),
        ("repeat: the model still gets tools afterwards", "agent/loop.py", "None if no_more_tools else tools", "tools"),
        ("repeat: no_more_tools is never set", "agent/loop.py", "no_more_tools = True", "no_more_tools = False"),
        ("repeat: the key ignores the arguments", "agent/loop.py",
         'call_key = call["name"] + json.dumps(_arguments_for_trace(call["arguments"]), sort_keys=True, default=str)',
         'call_key = call["name"]'),
        ("repeat: any status is remembered, not only the asking ones", "agent/loop.py",
         'if error is None and result.get("status") in WAIT_FOR_USER:', "if error is None:"),
        ("repeat: confirm_diet is not an asking status", "agent/loop.py", '{"confirm_diet", "confirm_intent",', '{"confirm_intent",'),
        ("repeat: qty_limit is not an asking status", "agent/loop.py", '"qty_limit", "too_many_restaurants"})', '"too_many_restaurants"})'),
        ("diet: the ask_confirm result no longer says stop", "agent/tools.py",
         "for someone else? {CARD_NOTE}\" + DIET_WAIT}", "for someone else? {CARD_NOTE}\"}"),
        ("diet: the first ask no longer says stop", "agent/tools.py", '"Call add_to_cart again only after they answer." + DIET_WAIT}',
         '"Call add_to_cart again only after they answer."}'),
        ("diet: the stop sentence is reversed", "agent/tools.py", "Do NOT call add_to_cart again in this turn", "You may call add_to_cart again in this turn"),
        ("offer: preference tools are always offered", "agent/offer.py", "if not wants_preferences(history, user_message):", "if False:"),
        ("offer: preference tools are never offered", "agent/offer.py", "if not wants_preferences(history, user_message):", "if True:"),
        ("offer: a waiting preference card is ignored", "agent/offer.py", 'card.get("kind") == "preference"', 'card.get("kind") == "nothing"'),
        ("offer: an empty phrase matches every message", "agent/offer.py", 'PREFERENCE_PHRASES = (\n    "remember",', 'PREFERENCE_PHRASES = (\n    "", "remember",'),
        ("offer: the Telugu phrases are gone", "agent/offer.py", '"గుర్తు", "మర్చిపో", "ఎప్పుడూ", "ఎల్లప్పుడూ", "ఇక నుండి", "ఇకపై",', ""),
        ("offer: run_tool does not refuse a hidden tool", "agent/tools.py", "if ctx.offered is not None and name not in ctx.offered:", "if False:"),
        ("offer: the schema list ignores the offered set", "agent/tools.py", "if offered is not None and t.name not in offered:", "if False:"),
        ("offer: the loop sends the full list", "agent/loop.py", "tools = tool_schemas(ctx.offered)", "tools = tool_schemas()"),
        ("offer: the loop gives the tools no offered set", "agent/loop.py", "offered=offer.offered(history, user_message))", "offered=None)"),
    ],
    "1": [  # the quantity to add is required: no silent default of 1
        ("qty: not required any more", "agent/tools.py", '"qty": QTY_ADD}, ("item_id", "branch_id", "qty")),', '"qty": QTY_ADD}, ("item_id", "branch_id")),'),
        ("qty: the description promises a default", "agent/tools.py",
         'QTY_ADD = {"type": "integer", "minimum": 1, "description": "How many."}', 'QTY_ADD = {"type": "integer", "minimum": 1, "description": "How many. Default 1."}'),
        ("qty: the diet card ignores the quantity", "agent/tools.py", 'qty = a["qty"]', "qty = 1"),
        ("qty: the spent counter adds one", "agent/tools.py", 'ctx.spent.get(key, 0) + a["qty"]', "ctx.spent.get(key, 0) + 1"),
        ("qty: the tools layer default changes", "tools/cart.py", "branch_id: str, qty: int = 1) -> dict:", "branch_id: str, qty: int = 2) -> dict:"),
    ],
    "6": [  # a unique short form of a restaurant name is expanded; an ambiguous one is not
        ("names: the short-form pass is removed", "agent/names.py", "    if all_names:", "    if False:"),
        ("names: ambiguity is ignored", "agent/names.py", "starts.get(short) == {words_of(name)}", "words_of(name) in starts.get(short, set())"),
        ("names: another restaurant's full name is expanded", "agent/names.py", "short not in universe and ", ""),
        ("names: short forms of any restaurant, not only those the tools returned", "agent/names.py",
         "unique_short_forms(set(names), all_names)", "unique_short_forms(set(all_names), all_names)"),
        ("names: very short forms are allowed", "agent/names.py", "len(short) >= MIN_LEN and ", ""),
        ("names: lower case is expanded too", "agent/names.py",
         'or not (written[:1].isupper() or written[:1].isdigit()) or " ".join(', 'or " ".join('),
        ("names: a name that goes on is cut", "agent/names.py",
         "if end == tokens[i + k - 1].end() and nxt is not None and nxt.group()[:1].isupper():", "if False:"),
        ("names: the loop does not pass the whole database", "agent/loop.py",
         '[r["name"] for r in get_reference(conn).restaurants.values()])', "None)"),
        ("names: one-word short forms are allowed (both loops)", "agent/names.py", ("for k in range(2, len(words)):\n            short", "for k in range(2, len(words)):\n            starts"), ("for k in range(1, len(words)):\n            short", "for k in range(1, len(words)):\n            starts")),
    ],
    "4": [  # read-only lookups have their own budget (12), apart from the actions (8)
        ("budget: one shared budget again", "agent/loop.py",
         "if (lookups_made >= MAX_LOOKUPS) if is_lookup else (actions_made >= MAX_TOOL_CALLS):", "if calls_made >= MAX_TOOL_CALLS:"),
        ("budget: the lookup budget is 8", "agent/loop.py", "MAX_LOOKUPS = 12 ", "MAX_LOOKUPS = 8 "),
        ("budget: the lookup budget is 13", "agent/loop.py", "MAX_LOOKUPS = 12 ", "MAX_LOOKUPS = 13 "),
        ("budget: the action budget is 9", "agent/loop.py", "MAX_TOOL_CALLS = 8 ", "MAX_TOOL_CALLS = 9 "),
        ("budget: lookups also use the action budget", "agent/loop.py",
         "lookups_made + is_lookup, actions_made + (not is_lookup)", "lookups_made + is_lookup, actions_made + 1"),
        ("budget: actions also use the lookup budget", "agent/loop.py",
         "lookups_made + is_lookup, actions_made + (not is_lookup)", "lookups_made + 1, actions_made + (not is_lookup)"),
        ("budget: add_to_cart is called a lookup", "agent/loop.py", '"get_preferences", "track_order"})', '"get_preferences", "track_order", "add_to_cart"})'),
        ("budget: view_cart is called an action", "agent/loop.py", '"plan_meal", "view_cart", ', '"plan_meal", '),
        ("budget: place_order is called a lookup", "agent/loop.py", '"get_preferences", "track_order"})', '"get_preferences", "track_order", "place_order"})'),
    ],
    "2": [  # confirm_cart / place_order are offered only on a plain yes with an order card waiting
        ("order: always offered", "agent/offer.py", "if not order_yes(history, user_message):", "if False:"),
        ("order: never offered", "agent/offer.py", "if not order_yes(history, user_message):", "if True:"),
        ("order: the card kind is ignored", "agent/offer.py", 'card.get("kind") == "order" and consent(', 'True and consent('),
        ("order: a plan card also counts", "agent/offer.py", 'return isinstance(card, dict) and card.get("kind") == "order"',
         'return isinstance(card, dict) and card.get("kind") in ("order", "plan", "delivery")'),
        ("order: the rules are ignored", "agent/offer.py", 'and consent(user_message)["consent"] == "yes"', "and True"),
        ("order: anything not a no counts as a yes", "agent/offer.py", 'consent(user_message)["consent"] == "yes"', 'consent(user_message)["consent"] != "no"'),
        ("order: only confirm_cart is hidden", "agent/offer.py", "names -= ORDER_TOOLS", 'names -= {"confirm_cart"}'),
        ("order: only place_order is hidden", "agent/offer.py", "names -= ORDER_TOOLS", 'names -= {"place_order"}'),
        ("order: place_order is not an order tool", "agent/offer.py", 'ORDER_TOOLS = frozenset({"confirm_cart", "place_order"})', 'ORDER_TOOLS = frozenset({"confirm_cart"})'),
        ("order: the hidden-tool refusal is gone", "agent/tools.py", "if ctx.offered is not None and name not in ctx.offered:", "if False:"),
        ("order: the model is still sent the full list", "agent/loop.py", "tools = tool_schemas(ctx.offered)", "tools = tool_schemas()"),
        ("order: the gate's own yes check is removed (second layer)", "agent/tools.py",
         'if consent(ctx.user_message)["consent"] != "yes":\n        return {"status": "no_clear_yes"', 'if False:\n        return {"status": "no_clear_yes"'),
    ],
}


def run_tests() -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=ROOT,
                       capture_output=True, text=True, timeout=1800)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]


def main(items: list[str]) -> int:
    ok, last = run_tests()
    print(f"baseline: {'PASS' if ok else 'FAIL'}  {last}")
    if not ok:
        return 2
    total, missed = 0, []
    for item in items:
        for name, rel, old, new in ITEMS[item]:
            total += 1
            path = APP / rel
            original = path.read_bytes()
            text = original.decode("utf-8")
            crlf = "\r\n" in text
            probe = text.replace("\r\n", "\n")
            if any(probe.count(o) != 1 for o in (old if isinstance(old, tuple) else (old,))):
                print(f"SKIP   [{item}] {name}: the text to change does not appear exactly once")
                missed.append(f"[{item}] {name} (not applied)")
                continue
            mutated = probe
            for o, n in (zip(old, new) if isinstance(old, tuple) else [(old, new)]):      # a tuple = several edits in one mutant
                mutated = mutated.replace(o, n)
            path.write_bytes((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
            try:
                passed, last = run_tests()
            finally:
                path.write_bytes(original)
            assert path.read_bytes() == original
            print(f"{'MISSED' if passed else 'caught'} [{item}] {name}   [{last}]")
            if passed:
                missed.append(f"[{item}] {name}")
    print(f"\n{total - len(missed)} of {total} caught; missed or not applied: {missed or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or list(ITEMS)))
