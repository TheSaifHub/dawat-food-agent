"""Planted-bug runner for numbered picks (v1.1 feature 1, D-114): each mutant breaks ONE thing in the picks code, the loop, the chat
route, the store or prompt v10, and expects test_picks.py / test_picks_api.py to fail. Every file is put back byte for byte.

    .venv\\Scripts\\python backend\\tests\\mutants_picks.py"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
PICKS, LOOP, CHAT, STORE = (APP / "agent" / "picks.py", APP / "agent" / "loop.py", APP / "api" / "chat.py", APP / "agent" / "store.py")
CARDS, PROMPTS, V10 = APP / "agent" / "cards.py", APP / "agent" / "prompts" / "__init__.py", APP / "agent" / "prompts" / "system_v10.md"
TESTS = ["backend/tests/test_picks.py", "backend/tests/test_picks_api.py", "backend/tests/test_release_v9.py"]      # the last holds v10's fingerprint

MUTANTS = [
    # the resolver
    ("range check removed (a number outside the list indexes anyway)", PICKS, "    if not 1 <= n <= total:", "    if False:"),
    ("pick returns the neighbour (off by one)", PICKS, 'choices["items"][n - 1]', 'choices["items"][n % total]'),
    ("any older list can be picked from (not only the previous reply's)", PICKS,
     "    last = history[-1]\n    choices = last.get(CHOICES_KEY) if last.get(\"role\") == \"assistant\" else None\n    return choices if valid(choices) else None",
     "    for last in reversed(history):\n        choices = last.get(CHOICES_KEY) if last.get(\"role\") == \"assistant\" else None\n        if valid(choices):\n            return choices\n    return None"),
    ("the stale answer is removed", PICKS, "if older_list_exists(history):", "if False:"),
    ("a bare number with no open list is answered by code (hijacks 'how many people?')", PICKS,
     'if parsed["kind"] == "number" and parsed["marked"]:', 'if parsed["kind"] == "number":'),
    ("two numbers are not refused", PICKS, "    if len(set(numbers)) > 1:\n        return {\"kind\": \"several\"}", "    if False:\n        return {\"kind\": \"several\"}"),
    ("a budget-sized number counts as a pick", PICKS, "MAX_PICK_NUMBER = 99 ", "MAX_PICK_NUMBER = 99999 "),
    ("an unknown word is ignored ('2 biryani' becomes a pick)", PICKS, '            return {"kind": "none"}                                    # a word that means something else: the model\'s job',
     "            continue"),
    ("a question mark is allowed ('2?')", PICKS, '"?" in message or ', ""),
    ("the out-of-range answer does not keep the list open", PICKS, '"reason": "out_of_range", "reply": out_of_range_reply(total), "choices": choices}',
     '"reason": "out_of_range", "reply": out_of_range_reply(total), "choices": None}'),
    ("a malformed stored list is trusted", PICKS, "    if not isinstance(items, list) or not 2 <= len(items) <= MAX_CHOICES:\n        return False",
     "    if not isinstance(items, list):\n        return False"),
    ("list entries are not checked for their ids", PICKS, "all(it.get(k) for k in need)", "True"),
    # building the list
    ("a list is built even when the cart changed", PICKS, "    if any(name in CART_AND_ORDER_TOOLS for name, _ in results):\n        return None\n", ""),
    ("two searches in one turn make a list anyway", PICKS, "    if len(found) != 1:", "    if len(found) < 1:"),
    ("a single option becomes a 'choice'", PICKS, "        if len(items) >= 2:                               # one option is not a choice", "        if len(items) >= 1:"),
    ("the list is not capped at five", PICKS, "items[:MAX_CHOICES]", "items"),
    ("branches are listed even without needs_choice", PICKS, "if result.get(\"needs_choice\") else []", "if True else []"),
    # the model's view
    ("the model is not told the picked ids", PICKS, '''    return (f"[The app resolved this message: the user picked option {pick['n']} of the list it showed. That is {what}: "
            f"{cards._inside(json.dumps(ids, ensure_ascii=False))}. Use these ids exactly; do not search for it again.]")''',
     '''    return "[The app resolved this message.]"'''),
    ("the saved list keys are sent to the provider", CARDS, "        if picks.CHOICES_KEY in m:\n            choices = m[picks.CHOICES_KEY]\n            m = {k: v for k, v in m.items() if k != picks.CHOICES_KEY}",
     "        if picks.CHOICES_KEY in m:\n            choices = m[picks.CHOICES_KEY]"),
    ("the model is not told which list its reply was shown with", CARDS, 'm["content"] = (m.get("content") or "") + "\\n\\n" + picks.for_model_note(choices)', "pass"),
    # the loop, route and store
    ("the switch is ignored: resolving is always on", LOOP, "picks.resolve(history, user_message, get_reference(conn).dish_index.name_numbers) if picks.enabled() else None", "picks.resolve(history, user_message)"),
    ("the switch is ignored: lists are always built", LOOP, "if picks.enabled() and turn.card is None and turn.plans is None:", "if turn.card is None and turn.plans is None:"),
    ("a list is attached next to a confirmation card", LOOP, "if picks.enabled() and turn.card is None and turn.plans is None:", "if picks.enabled():"),
    ("the model is called on a refused number", LOOP, "    if resolved and resolved[\"type\"] == \"refusal\":", "    if False:"),
    ("the picked item is not recorded on the user message", LOOP, "        new[0][picks.PICK_KEY] = {k: resolved[k] for k in (\"n\", \"kind\", \"item\", \"list_id\")}", "        pass"),
    ("the pick note is not shown to the model on this turn", LOOP, "*cards.for_model(new)],", "*new],"),
    ("a v1.0 client gets an always-present choices key", CHAT, "            if turn.choices:             # v1.1", "            if True:                     # v1.1"),
    ("a list nobody saw stays pickable", STORE, "(CARD_KEY, CHOICES_KEY, message_id))", "(CARD_KEY, CARD_KEY, message_id))"),
    ("the unseen-list check is dropped in the route", CHAT, "if cancel.is_set() and (turn.card or turn.choices):", "if cancel.is_set() and turn.card:"),
    ("prompt v10 is always used", PROMPTS, "version = PICKS_VERSION if config.NUMBERED_PICKS else CURRENT", "version = PICKS_VERSION"),
    # prompt v10
    ("v10: the model may write its own numbered list", V10, "Never write your own numbered or bulleted list of those options, ", ""),
    ("v10: the model may pick a different option", V10, "never pick a different option, ", ""),
    ("v10: the model may guess what a number means", V10, ", never guess a number's meaning yourself", ""),
    ("v10: quantity 1 removed", V10, ", quantity 1", ""),
    ("v10: the unresolved-number rule removed", V10, "- A bare number or \"second one\" with no such note is not resolved: ask what they mean.", "-"),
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
