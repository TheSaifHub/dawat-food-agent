"""Planted bugs for the two Day 2 fixes, the quantity check of the evals and the v9 release (D-126). LOCAL only; the project is never
edited (mutants_ratings.py says how it works).

    .venv\\Scripts\\python backend\\tests\\mutants_day2.py [workers] [part of a name ...]"""

import sys

import mutants_ratings as base

base.TESTS = ["backend/tests/test_day2_serious.py", "backend/tests/test_release_v9.py", "evals/test_quantity_check.py"]
SAID, T, LOOP, HOME, PR, V9, CHECKS = ("backend/app/tools/said_more.py", "backend/app/agent/tools.py", "backend/app/agent/loop.py", "backend/app/lang/home.py",
                                       "backend/app/agent/prompts/__init__.py", "backend/app/agent/prompts/system_v9.md", "evals/checks.py")
base.MUTANTS = [
    # fix 1: the add nobody asked for
    ("the rule is never asked", T, "    if (refused := _not_asked(ctx, a)) is not None:\n        return refused\n", ""),
    ("order words may raise a dish", SAID, "    if ORDER & set(words):\n        return \"in_cart\"\n", ""),
    ("a plain yes may raise a dish", SAID, "    if (meaning[\"consent\"] != \"unclear\" or agrees) and not said:\n        return \"in_cart\"\n", ""),
    ("yes, I want it may raise a dish", SAID, "!= \"unclear\" or agrees)", "!= \"unclear\")"),
    ("one more is refused", SAID, "    if wants_more(words):\n        return \"in_cart\" if another else None", "    if wants_more(words):\n        return \"in_cart\""),
    ("more of another dish raises this one", SAID, "        return \"in_cart\" if another else None      # \"yes", "        return None      # \"yes"),
    ("a numbered pick is refused", SAID, "    if picked:\n        return None\n", ""),
    ("the same add twice in one turn", SAID, "    if added_now:\n", "    if False:\n"),
    ("a yes adds a dish that is not in the cart", SAID, "return \"only_ordering\" if card_waiting", "return None if card_waiting"),
    ("order one biryani refused with an empty cart", SAID, "if card_waiting and not wants_more(words)", "if not wants_more(words)"),
    ("mein is chow mein again", SAID, "w not in NOT_FOOD | put_in", "w not in GENERIC | put_in"),
    ("don't add is a request", SAID, "if hit and not (NOT & {*before, *after})", "if hit and not (set() & {*before, *after})"),
    # what the user is told
    ("no line when a quantity changes", LOOP, "if changed := _quantity_lines(", "if False and _quantity_lines("),
    ("a line the model wrote itself is kept", HOME, 'def without_code_lines(text: str | None) -> str:\n', 'def without_code_lines(text: str | None) -> str:\n    return text\n'),
    # fix 2: the loop
    ("the repeated cart check goes on", LOOP, "stuck = call[\"name\"] == \"view_cart\" and cart_looks > 0", "stuck = False and cart_looks > 0"),
    ("a real yes gets no second try", LOOP, "if not told_to_confirm and not payment", "if False and not payment"),
    # the release
    ("v10 goes live", PR, 'PICKS_VERSION = "v9" ', 'PICKS_VERSION = "v10" '),
    ("v9 changed by one word", V9, "Dawat AI", "Dawat"),
    # the check of the evals
    ("eval: order words not seen", CHECKS, "(PLACING.search(say) or (", "(False or ("),
    ("eval: wrong numbers not seen", CHECKS, "elif up not in (", "elif False and up not in ("),
    ("eval: every message asks for more", CHECKS, "not ASKS_MORE.search(say) and", "False and"),
    ("eval: the unsaid change is fine", CHECKS, "return _c(\"quantity_change_said\", not missing,", "return _c(\"quantity_change_said\", True,"),
    ("eval: not wired into the turn check", CHECKS, "    if cart_before is not None and cart_after is not None:\n", "    if False:\n"),
]

if __name__ == "__main__":
    sys.exit(base.main())
