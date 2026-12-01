"""Planted-bug runner for multi-restaurant ordering (Session 32): the 3-restaurant limit, the combined card and the ledger.

    .venv\\Scripts\\python backend\\tests\\mutants_multi_restaurant.py

Each mutant changes ONE thing in the app code (never a test), runs the related tests and expects a failure; the file
is always put back (try/finally) and checked byte for byte. Tests roll back their own rows. No provider is called."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
TESTS = ["backend/tests/test_multi_restaurant.py",
         "backend/tests/test_chat_api.py::test_the_reply_event_carries_the_cart_ledger_built_by_code",
         "backend/tests/test_chat_api.py::test_busy_is_a_normal_reply_and_still_saved"]

ADD_ATTEMPT = 'add_attempts.append({"arguments": _arguments_for_trace(call["arguments"]), "status": result.get("status")})'
MUTANTS = [
    # (name, file, old, new)
    ("limit: a 4th restaurant is allowed", "tools/cart.py", "len(in_cart) >= MAX_CART_BRANCHES:", "len(in_cart) >= MAX_CART_BRANCHES + 1:"),
    ("limit: only 2 allowed", "tools/cart.py", "len(in_cart) >= MAX_CART_BRANCHES:", "len(in_cart) >= MAX_CART_BRANCHES - 1:"),
    ("limit: more dishes from a restaurant already there are refused", "tools/cart.py",
     "if branch_id not in in_cart and len(in_cart) >= MAX_CART_BRANCHES:", "if len(in_cart) >= MAX_CART_BRANCHES:"),
    ("limit: counts every user's carts", "tools/cart.py",
     "select distinct branch_id from public.cart_items where cart_id = %s", "select distinct branch_id from public.cart_items where cart_id <> %s"),
    ("limit: the website map lacks the status", "api/deps.py", '"too_many_restaurants": 409, ', ""),
    ("card: no bills for several restaurants", "agent/cards.py", "if len(bills) > 1:", "if len(bills) > 5:"),
    ("card: bills also on a single restaurant", "agent/cards.py", "if len(bills) > 1:", "if len(bills) > 0:"),
    ("card: bills do not have to add up", "agent/cards.py", 'if sum(b["total"] for b in bills) != view["grand_total"]:', "if False:"),
    ("card: a restaurant is left out of the bills", "agent/cards.py", '"total": b.get("total")} for b in branches or []]',
     '"total": b.get("total")} for b in (branches or [])[:1]]'),
    ("card: a bill shows food only as its total", "agent/cards.py", '"total": b.get("total")}', '"total": b.get("items_total")}'),
    ("card: a line carries the wrong branch id", "agent/cards.py", '"restaurant": b.get("restaurant"), "branch_id": b.get("branch_id"),',
     '"restaurant": b.get("restaurant"), "branch_id": b.get("restaurant_id"),'),
    ("card: lines carry no branch id", "agent/cards.py", '"restaurant": b.get("restaurant"), "branch_id": b.get("branch_id"),',
     '"restaurant": b.get("restaurant"),'),
    ("card: every bill says free delivery", "agent/cards.py", '"free_delivery": b.get("free_delivery"),', '"free_delivery": True,'),
    ("card: free delivery taken from the wrong bill", "agent/cards.py", '"free_delivery": b.get("free_delivery"),',
     '"free_delivery": (branches or [{}])[0].get("free_delivery"),'),
    ("card: the text drops the grand total", "agent/cards.py", "grand total {_money(card['grand_total'])}", "total {_money(card['grand_total'])}"),
    ("card: the text drops the restaurants' names", "agent/cards.py", "per = \" | \".join(f\"{_who(b) or b['restaurant']}: food", "per = \" | \".join(f\"{'?'}: food"),
    ("card: the bill text drops the branch", "agent/cards.py", "per = \" | \".join(f\"{_who(b) or b['restaurant']}: food", "per = \" | \".join(f\"{b['restaurant']}: food"),
    ("card: the text lists dishes without their restaurant", "agent/cards.py", "(f\"{who}: \" if who else \"\")", "\"\""),
    ("card: dishes of two branches are merged under one name", "agent/cards.py", "(_who(ln), ln.get(\"branch_id\"))", "(_who(ln), None)"),
    ("card: the branch name is dropped from the heading", "agent/cards.py", "return f\"{name} · {d['branch_label']}\" if d.get(\"branch_label\") else name", "return name"),
    ("card: lines carry no branch label", "agent/cards.py", '"branch_id": b.get("branch_id"),   # branch_id: the app groups lines per bill\n             "branch_label": b.get("branch_label")}', '"branch_id": b.get("branch_id")}   # x'),
    ("card: lines carry another restaurant's label", "agent/cards.py", '"branch_label": b.get("branch_label")}\n            for b in branches', '"branch_label": (branches or [{}])[0].get("branch_label")}\n            for b in branches'),
    ("ledger: claims added without checking the cart", "agent/ledger.py",
     "if key in billable and billable[key] >= running[key]:", "if True:"),
    ("ledger: ignores quantity when checking the cart", "agent/ledger.py",
     "billable[key] >= running[key]:", "billable[key] >= 1:"),
    ("ledger: an undeliverable line still counts as added", "agent/ledger.py", "elif key in stuck:", "elif False:"),
    ("ledger: shown for every single add", "agent/ledger.py", "return len(attempts) >= 2 or (len(attempts) >= 1 and len(branches) >= 2)", "return True"),
    ("ledger: not shown for one add into a 2-restaurant cart", "agent/ledger.py", "or (len(attempts) >= 1 and len(branches) >= 2)", "or False"),
    ("ledger: every attempt counts as added", "agent/ledger.py", 'state = "added" if a.get("status") == "ok" else "not_added"', 'state = "added"'),
    ("ledger: every refusal gets the generic reason", "agent/ledger.py", "REASONS.get(a.get(\"status\"), GENERIC)", "GENERIC"),
    ("ledger: the 'not added' lines are dropped", "agent/ledger.py",
     "lines += [f\"✗ Not added: {_label(e)} — {e['reason']}\" for e in missed]", "lines += []"),
    ("ledger: names taken from the arguments, not the database", "agent/ledger.py", "**facts,", "**{**facts, 'name': args.get('name') or 'an item'},"),
    ("loop: the ledger is not added to the reply", "agent/loop.py",
     'turn.reply = turn.reply + "\\n\\n" + turn.ledger["text"] if turn.reply else turn.ledger["text"]', "turn.reply = turn.reply"),
    ("loop: failed adds are not recorded", "agent/loop.py", ADD_ATTEMPT,
     'add_attempts.append({"arguments": _arguments_for_trace(call["arguments"]), "status": "ok"})'),
    ("loop: calls past the step cap are not recorded", "agent/loop.py",
     'add_attempts.append({"arguments": _arguments_for_trace(call["arguments"]), "status": "not_run"})', "pass"),
    ("loop: the ledger is built from someone else's cart view", "agent/loop.py",
     "ledger.build(conn, add_attempts, cart_tools.view_cart(conn, user_id), force=usual_turn)",
     "ledger.build(conn, add_attempts, cart_tools.view_cart(conn, conn.execute(\"select user_id from public.users where user_id <> %s limit 1\", (user_id,)).fetchone()['user_id']), force=usual_turn)"),
    ("loop: a signed-out turn gets a ledger", "agent/loop.py", "if user_id and add_attempts and turn.status", "if add_attempts and turn.status"),
    ("chat: the reply event drops the ledger", "api/chat.py", ', "ledger": turn.ledger}))', "}))"),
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
