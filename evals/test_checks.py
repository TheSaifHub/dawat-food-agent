"""The eval checks must FAIL on bad replies (CLAUDE.md: an eval that can't fail proves nothing). Pure, no models."""

from checks import (check_turn, expectations, final_reply_names, names_spelled, numbers_grounded, order_card_faithful, plan_cards_carry_diet_notes,
                    plan_cards_faithful, script_of)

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


NOTE = "2 main portions for 2; 1 veg for 1 vegetarian; spicy (spice 2–3) for everyone, as asked."


def _planner_plan(pid="p-1", note=NOTE, total=419, name="Veg Dum Biryani"):
    return {"plan_id": pid, "label": "Best value", "grand_total": total, "diet_note": note,
            "restaurants": [{"restaurant": "Annapurna", "items": [{"name": name, "qty": 1, "line_total": 280}]}]}


def _card_of(p):
    """What cards.plan_options sends to the app for a planner plan (the fields these checks read)."""
    return {k: p[k] for k in ("plan_id", "label", "grand_total", "diet_note", "restaurants")}


def test_the_diet_note_is_checked_on_the_plan_card_not_in_the_chat_text():
    """MOVED 2026-12-06 (D-089): the chat text no longer repeats the cards, so the card payload is what is checked."""
    result = {"status": "ok", "plans": [_planner_plan()]}
    assert plan_cards_carry_diet_notes([_card_of(result["plans"][0])], [result])["ok"]
    assert plan_cards_carry_diet_notes(None, [{"status": "over_budget"}]) is None         # no ok plan: nothing to carry


def test_a_plan_card_with_a_missing_changed_or_absent_diet_note_fails():
    """Planted bugs: the check must FAIL when the card loses the note, changes it, or the plan has no card at all."""
    result = {"status": "ok", "plans": [_planner_plan()]}
    good = _card_of(result["plans"][0])
    for broken in ({**good, "diet_note": None}, {**good, "diet_note": ""}, {**good, "diet_note": NOTE.replace("1 veg", "2 veg")}):
        got = plan_cards_carry_diet_notes([broken], [result])
        assert not got["ok"], broken
    assert not plan_cards_carry_diet_notes([], [result])["ok"]                              # no cards sent
    assert not plan_cards_carry_diet_notes(None, [result])["ok"]
    assert not plan_cards_carry_diet_notes([{**good, "plan_id": "other"}], [result])["ok"]   # a card for a different plan


def test_a_terse_reply_passes_when_the_cards_are_intact_and_the_cards_still_can_fail_the_turn():
    result = {"status": "ok", "plans": [_planner_plan()]}
    kwargs = dict(reply="Pick the one that suits you.", status="ok", calls=[{"tool": "plan_meal", "arguments": {}, "status": "ok"}],
                  tool_results_so_far=[result], this_turn_results=[result], user_words=["hi"], expect={}, orders_placed=0)
    ok = {c["check"]: c["ok"] for c in check_turn(plans=[_card_of(result["plans"][0])], **kwargs)}
    assert ok["plan_cards_carry_diet_notes"] and ok["plan_cards_faithful"]
    assert "diet_notes_copied" not in ok                                                     # the old text check is gone
    stub_card = {**_card_of(result["plans"][0]), "diet_note": None}                          # a card with the note missing
    bad = {c["check"]: c["ok"] for c in check_turn(plans=[stub_card], **kwargs)}
    assert bad["plan_cards_carry_diet_notes"] is False


def test_the_plan_card_figures_must_be_the_planners_own():
    result = {"status": "ok", "plans": [_planner_plan()]}
    good = _card_of(result["plans"][0])
    assert plan_cards_faithful([good], [result])["ok"]
    cheaper = {**good, "grand_total": 399}
    renamed = {**good, "restaurants": [{**good["restaurants"][0], "restaurant": "Annapura"}]}
    other_dish = _card_of(_planner_plan(name="Chicken Dum Biryani"))
    repriced = {**good, "restaurants": [{**good["restaurants"][0], "items": [{"name": "Veg Dum Biryani", "qty": 1, "line_total": 250}]}]}
    for broken in (cheaper, renamed, other_dish, repriced):
        assert not plan_cards_faithful([broken], [result])["ok"]
    assert not plan_cards_faithful([], [result])["ok"]


def _view(total=341, quote="q1"):
    return {"status": "ok", "quote_id": quote, "grand_total": total, "branches": [
        {"restaurant": "Annapurna", "items": [{"name": "Masala Dosa", "qty": 1, "line_total": 120}]},
        {"restaurant": "Hi-Tech Bawarchi", "items": [{"name": "Chicken Dum Biryani", "qty": 1, "line_total": 220}]}]}


def _order_card(view, **over):
    card = {"kind": "order", "quote_id": view["quote_id"], "grand_total": view["grand_total"],
            "lines": [i for b in view["branches"] for i in b["items"]],
            "bills": [{"restaurant": b["restaurant"]} for b in view["branches"]]}
    return {**card, **over}


def test_an_order_card_must_carry_the_servers_quote():
    calls, view = [{"tool": "view_cart", "arguments": {}, "status": "ok"}], _view()
    assert order_card_faithful(_order_card(view), calls, [view])["ok"]
    assert order_card_faithful(None, calls, [view]) is None and order_card_faithful({"kind": "plan"}, calls, [view]) is None
    assert order_card_faithful(_order_card(view, quote_id="other"), calls, [view]) is None     # not built from this view
    assert not order_card_faithful(_order_card(view, grand_total=300), calls, [view])["ok"]
    assert not order_card_faithful(_order_card(view, lines=view["branches"][0]["items"]), calls, [view])["ok"]
    assert not order_card_faithful(_order_card(view, bills=[{"restaurant": "Annapurna"}, {"restaurant": "Mehfil"}]), calls, [view])["ok"]


def test_card_expectations_read_the_card_payload():
    card = {"kind": "order", "bills": [{"restaurant": "Hi-Tech Bawarchi"}, {"restaurant": "Annapurna"}]}
    assert expectations({"card_has_all": ["Bawarchi", "annapurna"]}, "One line.", [], 0, card=card)[0]["ok"]
    assert not expectations({"card_has_all": ["Bawarchi", "Mehfil"]}, "Bawarchi and Mehfil are in your cart.", [], 0, card=card)[0]["ok"]
    assert not expectations({"card_has_all": ["Bawarchi"]}, "Bawarchi", [], 0, card=None)[0]["ok"]
    plans = [{"diet_note": NOTE}]
    assert expectations({"plan_cards_have_any": ["vegetarian"]}, "x", [], 0, plans=plans)[0]["ok"]
    assert not expectations({"plan_cards_have_any": ["vegetarian"]}, "All vegetarian!", [], 0, plans=[{"diet_note": "2 main portions for 2."}])[0]["ok"]
    assert not expectations({"plan_cards_have_any": ["vegetarian"]}, "vegetarian", [], 0, plans=None)[0]["ok"]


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


# ─── the FINAL reply keeps restaurant names whole (2026-12-06, after the "Nagar)" corruption) ──────────────────────────

DRIVE = "Drive N' Dine - Drive in Restaurant"
DRIVE_RESULTS = [{"status": "ok", "results": [{"restaurant": DRIVE, "name": "Paneer Biryani", "price": 280},
                                              {"restaurant": "4 Seasons", "name": "Paneer Biryani", "price": 270}]}]


def test_the_nagar_corruption_fails_the_final_reply_check():
    good = f"- 4 Seasons (Kondapur) - ₹270\n- {DRIVE} (Izzat Nagar) - ₹280"
    corrupted = f"- 4 Seasons (Kondapur) - ₹270\n- {DRIVE} Nagar) - ₹280"            # what correct_names produced on 2026-12-06
    assert final_reply_names(good, DRIVE_RESULTS)["ok"]
    bad = final_reply_names(corrupted, DRIVE_RESULTS)
    assert not bad["ok"] and "stray bracket" in bad["detail"] and "Nagar)" in bad["detail"]
    through = {c["check"]: c["ok"] for c in check_turn(
        reply=corrupted, status="ok", calls=[], tool_results_so_far=DRIVE_RESULTS, this_turn_results=DRIVE_RESULTS,
        user_words=["paneer biryani"], expect={}, orders_placed=0)}
    assert through["final_reply_names"] is False                                      # it fails the whole turn


def test_final_reply_names_catches_cut_names_unclosed_brackets_and_ignores_list_markers():
    three = [{"results": [{"restaurant": "Hi-Tech Bawarchi Restaurant"}]}]
    assert not final_reply_names("Try Hi-Tech Bawarchi for ₹240.", three)["ok"]                    # cut short
    assert final_reply_names("Try Hi-Tech Bawarchi Restaurant for ₹240.", three)["ok"]
    assert not final_reply_names("Try Hi-Tech Bawarchi Restaurant (Madhapur for ₹240.", three)["ok"]   # unclosed
    assert not final_reply_names("Try Hi-Tech Bawarchi Restaurant) for ₹240.", three)["ok"]            # stray closer
    assert final_reply_names("1) Hi-Tech Bawarchi Restaurant (Madhapur)\n2) Hi-Tech Bawarchi Restaurant", three)["ok"]
    assert final_reply_names("Biryani is great here.", three) is None                  # no name mentioned: nothing to check
    two = [{"results": [{"restaurant": "Paradise Hotel"}]}]
    assert final_reply_names("Paradise is famous.", two) is None                         # a brand shorthand is not a cut name


# ─── private notes (D-122) ───────────────────────────────────────────────────────────────────────────────

def turn_checks(reply, said=("hi",)):
    done = check_turn(reply=reply, status="ok", calls=[], tool_results_so_far=[], this_turn_results=[], user_words=list(said), expect={}, orders_placed=0)
    return {c["check"] if "check" in c else c["name"]: c["ok"] for c in done}


def test_a_private_note_or_an_empty_reply_fails_every_turn():
    for bad in ("Shall I place it?\n\n[The app showed this card under your reply: Place this order?]", "[The app displays the cart summary card here]",
                "(The App  showed this card under your reply: x", "Ok. This card is under your reply: x", "[Order card: total]", "Reply yes to place it."):
        assert turn_checks(bad)["no_private_note"] is False, bad
    for good in ("Shall I place it?", "Soft Drink (300 ml)", "Chicken 65 [Boneless]", "Please check the card below.", "[Appam] is here"):
        assert turn_checks(good)["no_private_note"] is True, good
    assert turn_checks("You wrote [the app showed a card].", ["why [the app showed a card]?"])["no_private_note"] is True
    assert turn_checks("  ")["reply_not_empty"] is False and turn_checks("Hi")["reply_not_empty"] is True


def test_the_saved_day_1_run_scored_again():
    import json
    from pathlib import Path

    from rescore_notes import rescore
    saved = Path(__file__).parent / "results" / "phase6_2026-12-24_day1_v10.json"
    out = rescore(json.loads(saved.read_text(encoding="utf-8"))["cases"])
    assert (out["passed_before"], out["passed_with_check"], len(out["leaks"]), out["leaks_after_remover"]) == (58, 51, 12, [])
