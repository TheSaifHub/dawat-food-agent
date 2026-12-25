"""The quantity checks of D-126 on hand-made carts, and on the live runs we have kept: does the new check catch Day 2 and nothing else?"""
import json
from pathlib import Path

import pytest

from checks import check_turn, quantity_as_asked, quantity_change_said, said_quantities

KEY = "r-a__chicken-dum-biryani @ b-n1"
RESULTS = Path(__file__).resolve().parent / "results"


def cart(n):
    return {KEY: {"name": "Chicken Dum Biryani", "qty": n}} if n else {}


def ok(say, was, now, earlier=(), picked=False, calls=()):
    return quantity_as_asked(cart(was), cart(now), [*earlier, say], list(calls), picked)["ok"]


@pytest.mark.parametrize("say", ["haan annapurna wala order palce kardo", "yes", "place the order", "I'm ordering it for my boyfriend, please go ahead", "bhej do", "Show my cart",
                                 "ok thanks", "avunu, order pettandi", "సరే, ఆర్డర్ పెట్టండి", "అవును", "haan ek biryani order kardo"])
def test_the_day2_failure_is_caught(say):
    assert not ok(say, 1, 2) and ok(say, 1, 1)


@pytest.mark.parametrize("say, was, now", [
    ("one more biryani", 1, 2), ("add 2 more", 1, 3), ("ek aur", 1, 2), ("ek aur order kardo", 1, 2), ("inkoti", 1, 2), ("ఇంకొకటి వెయ్యండి", 1, 2), ("2 chicken biryani", 0, 2),
    ("Add the cheapest one to my cart", 0, 1), ("order one biryani", 0, 1), ("Isme se sabse sasta wala do daal do cart mein", 0, 2), ("రెండు బిర్యానీ", 0, 2), ("chicken 65", 0, 1)])
def test_what_the_user_asked_for_passes(say, was, now):
    assert ok(say, was, now)


@pytest.mark.parametrize("say, was, now", [("one more biryani", 1, 3), ("add 2 more", 1, 2), ("2 chicken biryani", 0, 1), ("add a biryani", 0, 2), ("chicken 65", 0, 3), ("ek aur", 1, 5)])
def test_a_wrong_number_is_caught(say, was, now):
    assert not ok(say, was, now)


def test_picks_plans_earlier_numbers_and_fewer():
    assert ok("2", 0, 1, picked=True) and not ok("2", 0, 2, picked=True)
    assert ok("Annapurna", 0, 2, earlier=["2 chicken dum biryani please"]) and not ok("Annapurna", 0, 3, earlier=["2 chicken dum biryani please"])
    assert ok("yes", 0, 4, calls=[{"tool": "add_plan_to_cart", "status": "ok"}]) and not ok("yes", 0, 4, calls=[{"tool": "add_plan_to_cart", "status": "plan_changed"}])
    assert ok("yes", 3, 1) and ok("yes", 1, 0)
    assert said_quantities("chicken 65 under 300") == set()


def test_a_changed_quantity_must_be_in_the_reply():
    said = "Quantity changed in your cart: Chicken Dum Biryani (Annapurna) is now ×2 (it was ×1)."
    assert quantity_change_said(cart(1), cart(2), "Shall I place it?\n\n" + said)["ok"]
    assert not quantity_change_said(cart(1), cart(2), "Shall I place it?")["ok"] and not quantity_change_said(cart(1), cart(3), said)["ok"]
    assert quantity_change_said(cart(1), cart(1), "x") is None and quantity_change_said(cart(0), cart(1), "x") is None


def test_check_turn_uses_both():
    base = dict(reply="Shall I place the order?", status="ok", calls=[], tool_results_so_far=[], this_turn_results=[], user_words=["place the order"], expect={}, orders_placed=0)
    names = {c["check"]: c["ok"] for c in check_turn(**base, cart_before=cart(1), cart_after=cart(2))}
    assert names["quantity_as_asked"] is False and names["quantity_change_said"] is False
    assert "quantity_as_asked" not in {c["check"] for c in check_turn(**base)}


def rebuilt(case):
    """The carts of a kept run, rebuilt from its successful cart calls (the older files don't hold the cart). Stops at a remove or a plan."""
    now, words = {}, []
    for n, t in enumerate(case["turns"], 1):
        words.append(t["say"])
        before = dict(now)
        for c in (c for c in t["calls"] if c["status"] == "ok"):
            key = f"{c['arguments'].get('item_id')} @ {c['arguments'].get('branch_id')}"
            if c["tool"] == "add_to_cart":
                now = {**now, key: {"name": key, "qty": now.get(key, {"qty": 0})["qty"] + c["arguments"].get("qty", 1)}}
            elif c["tool"] in ("add_plan_to_cart", "build_usual", "remove_from_cart"):
                return
        yield n, before, now, list(words), t


@pytest.mark.parametrize("name, wrong", [("phase6_2026-12-25_day2_v10.json", {("typo-yes-with-restaurant-name", 4)}), ("phase6_2026-12-24_day1_v10.json", set())])
def test_on_the_kept_live_runs_it_finds_the_doubled_biryani_and_nothing_else(name, wrong):
    if not (RESULTS / name).exists():
        pytest.skip("this run's file is not on this machine")
    found = {}
    for case in json.loads((RESULTS / name).read_text(encoding="utf-8"))["cases"]:
        for n, before, now, words, t in rebuilt(case):
            res = quantity_as_asked(before, now, words, t["calls"], picked=case.get("set") == "picks")
            if not res["ok"]:
                found[(case["id"], n)] = res["detail"]
    assert set(found) == wrong, found
