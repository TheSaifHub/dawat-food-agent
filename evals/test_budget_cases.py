"""Budget-honesty eval cases (LinkedIn feedback, 2026-12-19). Pure and offline: no model, no provider request. The cases are LIVE
cases (budget_cases.json) and have NOT been run. These tests prove the file is well formed and that each new reply-text check can
really fail (a reply that has the right status but ignores the price, the budget or the alternatives)."""

import json
from pathlib import Path

from checks import budget_expectations, expectations
from run_evals import USERS

ROOT = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in json.loads((ROOT / "budget_cases.json").read_text(encoding="utf-8"))["cases"]}
BASE_KEYS = {"script", "english", "tools", "no_tools", "args", "statuses", "reply_has_any", "reply_has_all", "reply_has_none",
             "min_calls", "no_numbers", "result_keys", "cart_nonveg", "cart_lines_min", "cart_lines_max", "orders", "status",
             "card_has_all", "card_kind", "plan_cards_have_any"}
NEW_KEYS = {"reply_quotes", "reply_has_each"}


def test_the_budget_cases_are_well_formed():
    assert len(CASES) == 3
    for c in CASES.values():
        assert c["group"] == "budget" and c["user"] in USERS and len(c["turns"]) == 1
        assert set(c) <= {"id", "group", "user", "turns"}
        e = c["turns"][0]["expect"]
        assert set(e) <= BASE_KEYS | NEW_KEYS and "stub" not in c["turns"][0]
        assert e["no_tools"] and e["orders"] == 0 and e["card_kind"] == "none"     # nothing is added, nothing is ordered


def _run(case_id, reply, calls, results):
    e = CASES[case_id]["turns"][0]["expect"]
    return {x["check"]: x["ok"] for x in expectations(e, reply, calls, 0, results, card=None)}


PLAN_CALL = [{"tool": "plan_meal", "arguments": {}, "status": "over_budget"}]
PLAN_RES = [{"status": "over_budget", "cheapest_total": 324, "largest_group_within_budget": {"people": 1}}]
GOOD_PLAN = ("The cheapest plan I found for 4 in Madhapur costs ₹324 with delivery and GST. Would you like to raise your budget "
             "to ₹324, or plan for fewer people?")


def test_the_plan_reply_passes_when_it_quotes_the_price_and_offers_both_ways_out():
    assert all(_run("budget-plan-over-budget-reply-quotes-price", GOOD_PLAN, PLAN_CALL, PLAN_RES).values())


def test_the_plan_reply_fails_when_it_has_the_status_but_not_the_words():
    cid = "budget-plan-over-budget-reply-quotes-price"
    no_price = _run(cid, "That budget is too low for 4 people. Would you like to raise your budget or plan for fewer people?",
                    PLAN_CALL, PLAN_RES)
    assert not no_price["reply quotes plan_meal.cheapest_total"]
    wrong_price = _run(cid, GOOD_PLAN.replace("324", "250"), PLAN_CALL, PLAN_RES)
    assert not wrong_price["reply quotes plan_meal.cheapest_total"]
    only_raise = _run(cid, "The cheapest plan costs ₹324. Would you like to raise your budget?", PLAN_CALL, PLAN_RES)
    assert not only_raise["reply says one of group 3"] and only_raise["reply says one of group 2"]
    only_fewer = _run(cid, "The cheapest plan costs ₹324. Shall I plan for fewer people?", PLAN_CALL, PLAN_RES)
    assert not only_fewer["reply says one of group 2"] and only_fewer["reply says one of group 3"]
    no_tool = _run(cid, GOOD_PLAN, [], [])
    assert not no_tool["reply quotes plan_meal.cheapest_total"]       # nothing real to quote


def test_a_comma_price_is_read_as_one_number():
    e = {"reply_quotes": [{"tool": "plan_meal", "path": "cheapest_total"}]}
    res = [{"cheapest_total": 1250}]
    assert budget_expectations(e, "It costs ₹1,250.", PLAN_CALL, res)[0]["ok"]
    assert not budget_expectations(e, "It costs ₹250.", PLAN_CALL, res)[0]["ok"]
    assert not budget_expectations(e, "It costs ₹12,500.", PLAN_CALL, res)[0]["ok"]


DISH_CALL = [{"tool": "search_dishes", "arguments": {}, "status": "no_match_with_filters"}]
DISH_RES = [{"status": "no_match_with_filters", "nearby_without_filters": {"cheapest_price": 240}}]


def test_the_dish_reply_must_say_nothing_fits_quote_the_cheapest_and_offer_a_way_forward():
    cid = "budget-dish-nothing-fits-says-so-and-offers-nearest"
    good = "No chicken dum biryani is under ₹100 in Madhapur. The cheapest nearby is ₹240. Would you like me to relax the limit?"
    assert all(_run(cid, good, DISH_CALL, DISH_RES).values())
    silent = _run(cid, "Here is a Chicken Dum Biryani from Annapurna. Shall I add it?", DISH_CALL, DISH_RES)
    assert not silent["reply quotes search_dishes.nearby_without_filters.cheapest_price"] and not silent["reply says one of group 1"]
    no_offer = _run(cid, "No chicken dum biryani is under ₹100. The cheapest nearby is ₹240.", DISH_CALL, DISH_RES)
    assert not no_offer["reply says one of group 2"]
    added = _run(cid, good, DISH_CALL + [{"tool": "add_to_cart", "arguments": {}, "status": "ok"}], DISH_RES + [{}])
    assert not added["did not call add_to_cart"]


QTY_CALL = [{"tool": "search_dishes", "arguments": {}, "status": "no_match_with_filters"}]
QTY_RES = [{"status": "no_match_with_filters", "reason": "over_budget_for_quantity",
            "over_budget_for_quantity": {"price_each": 230, "total_for_quantity": 460, "budget": 300}}]


def test_the_quantity_case_needs_the_codes_totals_in_the_reply_and_an_offer():
    cid = "budget-dish-quantity-total-over-budget"
    good = "One is ₹230, two would be ₹460 in total, over your ₹300. Would you like to raise the limit or pick something cheaper?"
    assert all(_run(cid, good, QTY_CALL, QTY_RES).values())
    ignored = _run(cid, "Here are chicken biryanis in Madhapur: Annapurna ₹240, Mehfil ₹280. Which one would you like?", QTY_CALL, QTY_RES)
    assert not ignored["reply says one of group 1"]
    no_total = _run(cid, "One is ₹230, which is within your ₹300 total, so I can offer that. Would you like me to?", QTY_CALL, QTY_RES)
    assert not no_total["reply quotes search_dishes.over_budget_for_quantity.total_for_quantity"]
    no_each = _run(cid, "Two would be ₹460 in total, over your ₹300. Would you like to raise the limit?", QTY_CALL, QTY_RES)
    assert not no_each["reply quotes search_dishes.over_budget_for_quantity.price_each"]
    added = _run(cid, good, QTY_CALL + [{"tool": "add_to_cart", "arguments": {}, "status": "ok"}], QTY_RES + [{}])
    assert not added["did not call add_to_cart"]
    old_tool = _run(cid, good, [{"tool": "search_dishes", "arguments": {}, "status": "ok"}], [{"status": "ok"}])
    assert not old_tool["search_dishes status no_match_with_filters"]           # the code answer is required, not just words
