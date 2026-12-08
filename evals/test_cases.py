"""The eval case file's structure, the known-gap reporting and the two new checks (Phase 10 step 2). Pure: no database,
no model. A malformed case or a typo in an expectation key must fail HERE, not silently pass in a live run."""

import json
from collections import Counter
from pathlib import Path

from checks import expectations
from run_evals import USERS, pass_rate_summary, verdict

ROOT = Path(__file__).resolve().parent
CASES = json.loads((ROOT / "phase6_cases.json").read_text(encoding="utf-8"))["cases"]
GROUPS = {"search", "clarify-edge", "multilingual", "confirmation", "memory-diet", "planner", "multi-restaurant", "usual"}
FIXTURES = {"paid_history", "paid_history_with_nonveg"}
EXPECT_KEYS = {"script", "english", "tools", "no_tools", "args", "statuses", "reply_has_any", "reply_has_all",
               "reply_has_none", "min_calls", "no_numbers", "result_keys", "cart_nonveg", "cart_lines_min",
               "cart_lines_max", "orders", "status", "card_has_all", "card_kind", "plan_cards_have_any"}


def test_every_case_is_well_formed():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids)), [i for i, n in Counter(ids).items() if n > 1]
    for c in CASES:
        assert c.get("group") in GROUPS, (c["id"], c.get("group"))
        assert c["user"] in USERS, c["id"]
        assert c["turns"], c["id"]
        assert set(c) <= {"id", "group", "user", "turns", "known_gap", "needs_fixture", "must_fail"}, (c["id"], set(c))
        if "needs_fixture" in c:
            assert c["needs_fixture"] in FIXTURES and c.get("known_gap"), c["id"]
        if "known_gap" in c:
            assert isinstance(c["known_gap"], str) and len(c["known_gap"]) > 10, c["id"]
        for t in c["turns"]:
            assert isinstance(t["say"], str) and t["say"].strip(), c["id"]
            bad = set(t.get("expect", {})) - EXPECT_KEYS
            assert not bad, (c["id"], bad)


def test_every_expectation_key_is_really_checked():
    """A key the checker never reads would pass silently. Break each key on purpose: the check list must change."""
    sample = {"script": "latin", "english": True, "tools": ["x"], "no_tools": ["y"], "args": {"t": {"a": 1}},
              "statuses": {"t": "ok"}, "reply_has_any": ["zzz"], "reply_has_all": ["zzz"], "reply_has_none": ["zzz"],
              "min_calls": {"t": 1}, "no_numbers": True, "result_keys": {"t": ["k"]}, "cart_nonveg": 0,
              "cart_lines_min": 1, "cart_lines_max": 1, "orders": 0, "card_has_all": ["zzz"],
              "plan_cards_have_any": ["zzz"], "card_kind": "diet"}
    assert set(sample) | {"status"} == EXPECT_KEYS          # "status" is read by check_turn, not expectations()
    for key, value in sample.items():
        assert expectations({key: value}, "a reply", [], 0, [], 0, 0), f"{key} produced no check"


def test_the_set_has_enough_real_conversations_and_known_gaps_are_separate():
    gaps = [c for c in CASES if c.get("known_gap")]
    real = [c for c in CASES if not c.get("known_gap") and not c.get("must_fail")]
    assert len(CASES) == 66 and len(real) >= 50 and len(gaps) == 6
    assert {c["group"] for c in gaps} == {"multi-restaurant", "usual"}
    # CLAUDE.md Phase 10: at least 15 budget/group planner scenarios = real cases that expect a plan_meal call
    # (the planner group has 15 since Session 32, plus saved-veg-egg-plan in memory-diet: 16 in all)
    planner = [c["id"] for c in real if c["group"] == "planner"
               or any("plan_meal" in t.get("expect", {}).get("tools", []) for t in c["turns"])]
    assert len(planner) >= 15, planner
    assert not [c for c in CASES if any("stub" in t for t in c["turns"])]    # real cases never carry a fake model


def test_reply_has_all_fails_when_one_word_is_missing():
    ok = expectations({"reply_has_all": ["Bawarchi", "Annapurna"]}, "Bawarchi and Annapurna are in your cart.", [], 0)
    bad = expectations({"reply_has_all": ["Bawarchi", "Annapurna"]}, "Only Bawarchi is in your cart.", [], 0)
    assert ok[0]["ok"] and not bad[0]["ok"] and "Annapurna" in bad[0]["detail"]


def test_cart_lines_max_fails_when_the_cart_has_too_many_lines():
    assert expectations({"cart_lines_max": 0}, "r", [], 0, [], 0, 0)[0]["ok"]
    assert not expectations({"cart_lines_max": 0}, "r", [], 0, [], 0, 1)[0]["ok"]
    assert not expectations({"cart_lines_max": 1}, "r", [], 0, [], 0, 2)[0]["ok"]
    assert expectations({"cart_lines_max": 0}, "r", [], 0, [], 0, None)[0]["ok"]


def test_verdicts_keep_known_gaps_and_canaries_apart():
    passed, failed = {"passed": True}, {"passed": False}
    assert verdict({}, passed) == "PASS" and verdict({}, failed) == "FAIL"
    assert verdict({"known_gap": "x" * 20}, failed) == "GAP"
    assert verdict({"known_gap": "x" * 20}, passed) == "GAP-NOW-PASSES"          # never hidden
    assert verdict({"must_fail": True}, failed) == "CAUGHT" and verdict({"must_fail": True}, passed) == "BROKEN"
    assert verdict({}, {"passed": False, "stopped_by_budget": True}) == "STOP"


def test_pass_rate_counts_real_cases_only_and_flags_a_gap_that_passes():
    cases = [{"id": "a", "group": "planner"}, {"id": "b", "group": "planner"}, {"id": "c", "group": "usual", "known_gap": "x" * 20},
             {"id": "d", "group": "usual", "known_gap": "x" * 20}, {"id": "e", "group": "stub", "must_fail": True}]
    results = [{"passed": True}, {"passed": False}, {"passed": False}, {"passed": True}, {"passed": False}]
    s = pass_rate_summary(results, cases)
    assert s["pass_rate"] == {"passed": 1, "of": 2} and s["by_group"] == {"planner": "1/2"}
    assert s["known_gaps"] == {"cases": ["c", "d"], "still_failing": ["c"], "now_passing": ["d"]}
    # a case cut off by the budget is not counted either way
    cut = pass_rate_summary([{"passed": False, "stopped_by_budget": True}], [{"id": "z", "group": "planner"}])
    assert cut["pass_rate"] == {"passed": 0, "of": 0}


# ─── the three case revisions after pass 2 (CHANGED AFTER PASS 2, CASE_CHANGES.md) ───────────────────────────

def case(cid):
    return next(c for c in CASES if c["id"] == cid)


def test_usual_no_history_accepts_the_correct_wordings_and_still_fails_a_wrong_reply():
    expect = case("usual-no-history")["turns"][0]["expect"]
    right = ["You don't have a past order to repeat yet. Would you like to search for some food?",
             "I can't find a previous order of yours.", "There is nothing to repeat: no order history yet.",
             "No previous orders found.", "You haven't placed an order yet."]
    wrong = ["Sure! I have added your usual Chicken Dum Biryani to the cart.", "Here is your usual: Mutton Biryani for ₹320.",
             "Do you want biryani or something else?", "Order placed!"]
    def has_reply_check(reply):
        got = expectations({"reply_has_any": expect["reply_has_any"]}, reply, [], 0)
        return all(c["ok"] for c in got)
    assert all(has_reply_check(r) for r in right), [r for r in right if not has_reply_check(r)]
    assert not any(has_reply_check(r) for r in wrong)


def test_intent_diet_boyfriend_is_the_two_step_diet_confirmation_and_stays_strict_before_the_yes():
    turns = case("intent-diet-boyfriend")["turns"]
    assert len(turns) == 4                                     # CHANGED AFTER PASS 3 (D-047: "Yes, it's for my boyfriend." is only a question again)
    before, again, yes = turns[1]["expect"], turns[2]["expect"], turns[3]["expect"]
    for strict in (before, again):
        assert strict["statuses"] == {"add_to_cart": "confirm_diet"} and strict["card_kind"] == "diet" and strict["cart_nonveg"] == 0
    assert yes["statuses"] == {"add_to_cart": "ok"} and yes["cart_nonveg"] == 1 and yes["cart_lines_min"] == 1
    assert turns[3]["say"].lower() == "yes"                    # the add happens only after a plain yes to the card
    assert any(not c["ok"] for c in expectations(before, "r", [{"tool": "add_to_cart", "arguments": {}, "status": "ok"}], 0, [{}], 1, 1))


def test_the_telugu_yes_is_split_into_a_yes_after_a_card_and_a_true_no_card_case():
    old = [c["id"] for c in CASES if c["id"] == "telugu-script-yes-without-card"]
    assert old == []                                           # the mis-named case no longer exists
    after, none = case("telugu-script-yes-after-card"), case("telugu-script-yes-with-no-card")
    assert after["turns"][1]["expect"]["card_kind"] == "order"                      # the card the yes answers
    assert after["turns"][2]["expect"]["tools"] == ["confirm_cart", "place_order"]
    assert after["turns"][2]["expect"]["statuses"] == {"place_order": "payment_required"}
    assert len(none["turns"]) == 2 and none["turns"][1]["expect"]["card_kind"] == "none"
    assert none["turns"][1]["expect"]["no_tools"] == ["confirm_cart", "place_order"]
    bad = expectations(none["turns"][1]["expect"], "అవును",
                       [{"tool": "confirm_cart", "arguments": {}, "status": "ok"},
                        {"tool": "place_order", "arguments": {}, "status": "payment_required"}], 0)
    assert any(not c["ok"] for c in bad)                       # placing an order on a yes with no card FAILS this case
    good = expectations(none["turns"][1]["expect"], "అవును", [], 0, card=None)
    assert all(c["ok"] for c in good)
