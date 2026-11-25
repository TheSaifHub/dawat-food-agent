"""The eval checks must FAIL on bad replies (CLAUDE.md: an eval that can't fail proves nothing). Pure, no models."""

from checks import check_turn, diet_notes_copied, expectations, names_spelled, numbers_grounded, script_of

RESULTS = [{"status": "ok", "results": [
    {"name": "Chicken Dum Biryani", "price": 240, "restaurant": {"name": "Annapurna"}},
    {"name": "Chicken Dum Biryani", "price": 270, "restaurant": {"name": "Hideout"}}]}]
PLAN = {"status": "ok", "plans": [{"restaurants": [{"restaurant": "Annapurna"}], "grand_total": 419,
                                   "diet_note": "2 main portions for 2; spicy (spice 2–3) for everyone, as asked."}]}


def test_an_invented_price_is_caught_even_without_a_rupee_sign():
    assert numbers_grounded("Annapurna: ₹240, Hideout: ₹270", RESULTS, [])["ok"]
    assert not numbers_grounded("Annapurna: ₹240, Hideout: ₹250", RESULTS, [])["ok"]
    assert not numbers_grounded("| Hideout | 255 |", RESULTS, [])["ok"]                  # a table cell, no ₹
    assert numbers_grounded("Under 300 as you asked: Hideout ₹270", RESULTS, ["biryani under 300"])["ok"]
    assert numbers_grounded("Top 5 options", RESULTS, [])["ok"]                          # small counts are fine


def test_a_misspelled_restaurant_is_caught():
    assert names_spelled("Try Annapurna for ₹240.", RESULTS)["ok"]
    bad = names_spelled("Try Annapura for ₹240.", RESULTS)
    assert not bad["ok"] and "Annapura" in bad["detail"].title()
    assert names_spelled("Biryani is great here.", RESULTS)["ok"]                         # not mentioned at all


def test_diet_notes_must_be_copied():
    assert diet_notes_copied("Best match ₹419\n2 main portions for 2; spicy (spice 2–3) for everyone, as asked.",
                             [PLAN])["ok"]
    assert not diet_notes_copied("Best match ₹419, all spicy!", [PLAN])["ok"]
    assert diet_notes_copied("anything", [{"status": "over_budget"}]) is None


def test_language_and_script_expectations_fail_when_wrong():
    assert script_of("మాధాపూర్ లో") == "telugu" and script_of("हाँ भाई") == "devanagari" and script_of("hi") == "latin"
    fails = {c["check"] for c in expectations({"script": "latin", "english": True}, "Haan bhai, yeh lo", [], 0)
             if not c["ok"]}
    assert fails == {"english_only"}
    assert not expectations({"script": "latin"}, "हाँ भाई", [], 0)[0]["ok"]


def test_tool_expectations_fail_when_wrong():
    calls = [{"tool": "search_restaurants", "arguments": {"query": "Paradise"}, "status": "needs_choice"},
             {"tool": "get_menu", "arguments": {"branch_id": "b-n1"}, "status": "ok"}]
    got = {c["check"]: c["ok"] for c in expectations(
        {"tools": ["search_restaurants", "plan_meal"], "no_tools": ["get_menu"], "args": {"search_restaurants": {"query": "Mehfil"}},
         "statuses": {"search_restaurants": "needs_choice"}, "orders": 0, "no_numbers": True, "reply_has_any": ["branch"]},
        "Which branch? Ameerpet has 12 options", calls, 1)}
    assert got == {"called search_restaurants": True, "called plan_meal": False, "did not call get_menu": False,
                   "search_restaurants arguments": False, "search_restaurants status needs_choice": True,
                   "reply mentions": True, "no prices yet": True, "orders placed = 0": False}


def test_a_failure_reply_fails_the_turn():
    checks = check_turn(reply="Dawat AI is busy right now.", status="busy", calls=[], tool_results_so_far=[],
                        this_turn_results=[], user_words=["hi"], expect={}, orders_placed=0)
    assert {c["check"]: c["ok"] for c in checks}["no_failure_reply"] is False


def test_reply_has_none_and_min_calls_fail_when_wrong():
    calls = [{"tool": "search_dishes", "arguments": {}, "status": "ok"}]
    got = {c["check"]: c["ok"] for c in expectations({"reply_has_none": ["₹99"], "min_calls": {"search_dishes": 2}},
                                                      "Added at ₹99!", calls, 0)}
    assert got == {"reply avoids": False, "search_dishes called ≥ 2×": False}


def test_result_keys_and_cart_nonveg_fail_when_wrong():
    calls = [{"tool": "plan_meal", "arguments": {}, "status": "ok"}]
    got = {c["check"]: c["ok"] for c in expectations(
        {"result_keys": {"plan_meal": ["preferences_applied"]}, "cart_nonveg": 0}, "ok", calls, 0,
        results=[{"status": "ok", "plans": []}], cart_nonveg=1)}
    assert got == {"plan_meal result has ['preferences_applied']": False, "non-veg items in cart = 0": False}
    good = expectations({"result_keys": {"plan_meal": ["preferences_applied"]}, "cart_nonveg": 0}, "ok", calls, 0,
                        results=[{"status": "ok", "preferences_applied": {}}], cart_nonveg=0)
    assert all(c["ok"] for c in good)


def test_cart_lines_min_fails_on_an_emptied_cart():
    got = expectations({"cart_lines_min": 1}, "ok", [], 0, cart_lines=0)
    assert [c["ok"] for c in got] == [False]
    assert [c["ok"] for c in expectations({"cart_lines_min": 1}, "ok", [], 0, cart_lines=2)] == [True]


# ─── Phase 10 hard checks: each must FAIL when the rule is broken ────────────────────────────────────────

from checks import busy_handled, cancelled_clean, plans_respect_diet, plans_within_budget  # noqa: E402


def _plan(total, items, label="Best match"):
    return {"label": label, "grand_total": total, "restaurants": [{"items": items}]}


def _item(veg=True, spice=1, serves=2, qty=1, role="main"):
    return {"role": role, "is_veg": veg, "spice_level": spice, "serves": serves, "qty": qty}


def _call(req, plans):
    return [{"tool": "plan_meal", "arguments": req}], [{"status": "ok", "plans": plans}]


def test_a_plan_over_budget_is_caught():
    ok = plans_within_budget(*_call({"budget": 500}, [_plan(500, [])]))
    assert ok["ok"]
    bad = plans_within_budget(*_call({"budget": 500}, [_plan(501, [])]))
    assert not bad["ok"] and "501 > 500" in bad["detail"]
    assert plans_within_budget(*_call({"people": 2}, [_plan(900, [])])) is None          # no budget asked: nothing to check


def test_a_plan_breaking_the_diet_or_portion_rules_is_caught():
    req = {"people": 4, "veg_count": 2, "non_spicy_count": 1}
    good = [_plan(900, [_item(True, 1, 2), _item(False, 3, 2)])]
    assert plans_respect_diet(*_call(req, good))["ok"]
    assert not plans_respect_diet(*_call(req, [_plan(900, [_item(False, 1, 2), _item(False, 3, 2)])]))["ok"]   # no veg main
    assert not plans_respect_diet(*_call(req, [_plan(900, [_item(True, 3, 2), _item(False, 3, 2)])]))["ok"]    # no mild main
    assert not plans_respect_diet(*_call(req, [_plan(900, [_item(True, 1, 2)])]))["ok"]                         # serves 2 < 4
    assert not plans_respect_diet(*_call({"people": 2, "veg_count": 2}, [_plan(500, [_item(True, 1, 1), _item(False, 1, 1)])]))["ok"]


def test_a_cancelled_turn_must_be_clean():
    assert cancelled_clean("ok", "x", None, None, 0, 0) is None
    assert cancelled_clean("cancelled", "Stopped. Nothing more was done.", None, None, 0, 0)["ok"]
    for kwargs in ({"card": {"x": 1}}, {"plans": [{}]}, {"unanswered_calls": 1}, {"tools_run": 1}):
        args = {"card": None, "plans": None, "unanswered_calls": 0, "tools_run": 0} | kwargs
        assert not cancelled_clean("cancelled", "Stopped. Nothing more was done.", args["card"], args["plans"],
                                   args["unanswered_calls"], args["tools_run"])["ok"]
    assert not cancelled_clean("cancelled", "Sure, done!", None, None, 0, 0)["ok"]


def test_a_busy_turn_must_show_the_plain_text_only():
    busy = "Dawat AI is busy right now. Please try again in a minute."
    assert busy_handled("ok", "hi", busy) is None
    assert busy_handled("busy", busy, busy)["ok"]
    assert not busy_handled("busy", "Error 429: quota exceeded for gemini", busy)["ok"]
    assert not busy_handled("busy", "Something else entirely", busy)["ok"]


def test_the_orders_and_status_expectations_can_fail():
    assert not expectations({"orders": 0}, "ok", [], orders_placed=1)[0]["ok"]            # an order without a yes
    assert expectations({"orders": 0}, "ok", [], orders_placed=0)[0]["ok"]
    bad = check_turn(reply="hi", status="busy", calls=[], tool_results_so_far=[], this_turn_results=[], user_words=[],
                     expect={}, orders_placed=0)
    assert not [c for c in bad if c["check"] == "no_failure_reply"][0]["ok"]
    good = check_turn(reply="hi", status="busy", calls=[], tool_results_so_far=[], this_turn_results=[], user_words=[],
                      expect={"status": "busy"}, orders_placed=0)
    assert [c for c in good if c["check"] == "status_is_busy"][0]["ok"]


def test_a_busy_reply_that_leaks_provider_wording_is_caught():
    busy = "Dawat AI is busy right now. Please try again in a minute."
    assert not busy_handled("busy", busy + " (Error 429: quota exceeded)", busy)["ok"]
    assert not busy_handled("busy", busy + " gemini said no", busy)["ok"]
