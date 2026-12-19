"""Numbered picks in chat (v1.1 feature 1, D-114): "2", "second one", "2 wala" resolved by CODE against the previous reply's list.

The strict tests are the ones that matter: a number never maps to anything but the list under the previous reply, the model
never sees a number it must map itself, a pick never orders, and with the switch off nothing about v1.0 changes."""

import json

import pytest
from hypothesis import given, settings, strategies as st

from app import config
from app.agent import cards, picks
from app.agent.loop import run_turn
from tests.test_agent_loop import PROMPT, Script, assert_well_formed




def dishes(n=4, kind="dishes"):
    if kind == "branches":
        items = [{"n": i, "restaurant": f"Place {i}", "restaurant_id": f"r{i}", "branch_id": f"b-n{i}", "branch_label": f"Area {i}"}
                 for i in range(1, n + 1)]
    else:
        items = [{"n": i, "item_id": f"i-{i}", "name": f"Dish {i}", "price": 100 + i, "is_veg": True, "restaurant": f"Place {i}",
                  "branch_id": f"b-n{i}", "branch_label": f"Area {i}"} for i in range(1, n + 1)]
    return {"kind": kind, "items": items, "total": n, "list_id": "x"}


def history_with(choices=None):
    last = {"role": "assistant", "content": "Here you go."}
    if choices:
        last[picks.CHOICES_KEY] = choices
    return [{"role": "user", "content": "biryani"}, last]


# ─── reading the message ─────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("message, n", [
    ("2", 2), ("#2", 2), ("No. 2", 2), ("number 2", 2), ("option 2", 2), ("the 2nd one", 2), ("2nd", 2), ("second one", 2),
    ("The second one please", 2), ("2 wala", 2), ("2wala", 2), ("dusra wala", 2), ("doosra", 2), ("2 chahiye", 2), ("ek number", 1),
    ("pehla", 1), ("rendu", 2), ("రెండు", 2), ("రెండవ", 2), ("दूसरा", 2), ("दो", 2), ("teen", 3), ("pick 3", 3), ("I'll take 4", 4),
    ("1.", 1), ("  3  ", 3), ("first one", 1), ("last one", -1), ("last", -1), ("5th", 5), ("one", 1), ("2 kar do", 2),
])
def test_what_counts_as_a_pick(message, n):
    parsed = picks.parse(message)
    assert parsed["kind"] == "number" and parsed["n"] == n, parsed


@pytest.mark.parametrize("message", [
    "2 biryani", "3 people", "2 chicken biryanis", "not the second one", "2?", "which is the 2nd one?", "no 2", "no", "yes", "hi",
    "2 and 3", "1 or 2", "500", "100", "second one is too spicy", "2 pm", "make it 2", "add 2", "the second restaurant in Madhapur",
    "", None, "x" * 41, "2...", "2…", "మూడు ప్లేట్లు", "do biryani",
])
def test_what_does_not_count_as_a_pick(message):
    assert picks.parse(message)["kind"] == "none", picks.parse(message)


@pytest.mark.parametrize("message", ["2 3", "do teen", "first second", "ek do"])
def test_two_different_numbers_are_not_resolved(message):
    assert picks.parse(message)["kind"] == "several"


# ─── resolving against the list ──────────────────────────────────────────────────────────────────────────

def test_a_number_picks_that_item_of_the_previous_list():
    c = dishes(4)
    r = picks.resolve(history_with(c), "second one")
    assert r["type"] == "pick" and r["n"] == 2 and r["item"] == c["items"][1] and r["kind"] == "dishes"
    assert picks.resolve(history_with(c), "last one")["n"] == 4
    assert picks.resolve(history_with(c), "ek")["n"] == 1


@pytest.mark.parametrize("message", ["0", "5", "9", "7 wala", "10th"])
def test_out_of_range_is_answered_by_code_and_the_list_stays_open(message):
    c = dishes(4)
    r = picks.resolve(history_with(c), message)
    assert r["type"] == "refusal" and r["reason"] == "out_of_range" and r["reply"] == "Please pick a number from 1 to 4."
    assert r["choices"] == c


def test_two_numbers_ask_for_one():
    r = picks.resolve(history_with(dishes(4)), "2 3")
    assert r["type"] == "refusal" and r["reason"] == "several" and "one option at a time" in r["reply"]


def test_a_stale_list_is_not_picked_from():
    c = dishes(3)
    old = history_with(c) + [{"role": "user", "content": "what is spicy?"}, {"role": "assistant", "content": "Mostly the biryani."}]
    assert picks.pending(old) is None                                     # only the previous reply's list counts
    r = picks.resolve(old, "second one")
    assert r["type"] == "refusal" and r["reason"] == "stale" and r["choices"] is None and r["reply"] == picks.STALE_REPLY
    assert picks.resolve(old, "2 wala")["reason"] == "stale"


def test_a_bare_number_with_no_open_list_goes_to_the_model():
    """"2" can answer "how many people?"; only a clearly marked pick of an older list gets the stale answer."""
    c = dishes(3)
    old = history_with(c) + [{"role": "user", "content": "x"}, {"role": "assistant", "content": "How many people?"}]
    assert picks.resolve(old, "2") is None and picks.resolve(old, "two") is None
    assert picks.resolve([], "2") is None
    # Session 47: a MARKED pick with no list ever shown is answered by code (no model request, no daily message)
    for phrase in ("second one", "last one", "the first one", "2 wala", "dusra wala"):
        r = picks.resolve([{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello"}], phrase)
        assert r and r["type"] == "refusal" and r["reason"] == "no_list" and r["reply"] == picks.NO_LIST_REPLY, phrase
        assert r["reason"] in picks.NO_MODEL_REASONS and r["choices"] is None


def test_a_malformed_stored_list_is_ignored_not_trusted():
    bad = [{"kind": "dishes", "items": []}, {"kind": "dishes", "items": [{"n": 1}, {"n": 2}]}, {"kind": "x", "items": []},
           {"kind": "dishes", "items": [{"n": 2, "item_id": "a", "branch_id": "b"}, {"n": 1, "item_id": "c", "branch_id": "d"}]},
           "text", None, {"kind": "branches", "items": [dishes(2)["items"][0], dishes(2)["items"][1]]}]
    for b in bad:
        assert picks.pending(history_with(b)) is None, b
        assert picks.resolve(history_with(b), "2") is None


@given(n_items=st.integers(2, 5), number=st.integers(0, 120))
@settings(max_examples=200, deadline=None)
def test_property_a_pick_is_always_an_item_of_the_list(n_items, number):
    c = dishes(n_items)
    r = picks.resolve(history_with(c), str(number))
    if r is None:
        assert number > picks.MAX_PICK_NUMBER                              # "500" is a budget, not a number expression
    elif r["type"] == "pick":
        assert 1 <= number <= n_items and r["item"] is c["items"][number - 1]
    else:
        assert r["reason"] == "out_of_range" and not 1 <= number <= n_items and r["choices"] is c


# ─── building the list from tool results ─────────────────────────────────────────────────────────────────

def dish_result(n=7):
    return {"status": "ok", "results": [{"item_id": f"i-{i}", "name": f"Dish {i}", "price": 200 + i, "is_veg": i % 2 == 0,
                                        "restaurant": {"restaurant_id": f"r{i}", "name": f"Place {i}"},
                                        "branch": {"branch_id": f"b-n{i}", "label": f"Area {i}"}} for i in range(1, n + 1)]}


def test_dishes_become_a_numbered_list_of_at_most_five():
    c = picks.build([("search_dishes", dish_result(7))])
    assert c["kind"] == "dishes" and c["total"] == 7 and [i["n"] for i in c["items"]] == [1, 2, 3, 4, 5]
    assert c["items"][1] == {"n": 2, "item_id": "i-2", "name": "Dish 2", "price": 202, "is_veg": True, "restaurant": "Place 2",
                             "branch_id": "b-n2", "branch_label": "Area 2"}
    assert picks.valid(c) and c["list_id"]


def test_branches_come_from_a_needs_choice_search():
    res = {"status": "ok", "needs_choice": True, "choices": [{"restaurant_id": "r1", "restaurant_name": "Mehfil", "branch_id": "b-n1",
                                                              "label": "Mehfil Madhapur", "area": "Madhapur"},
                                                             {"restaurant_id": "r1", "restaurant_name": "Mehfil", "branch_id": "b-n2",
                                                              "label": "Mehfil Kukatpally", "area": "Kukatpally"}]}
    c = picks.build([("search_restaurants", res)])
    assert c["kind"] == "branches" and [i["branch_id"] for i in c["items"]] == ["b-n1", "b-n2"] and picks.valid(c)
    assert picks.build([("search_restaurants", {**res, "needs_choice": False})]) is None


def test_a_menu_becomes_a_list_with_the_restaurant_from_the_result():
    menu = {"status": "ok", "restaurant": {"name": "Mehfil"}, "branch": {"branch_id": "b-n9", "label": "Madhapur"},
            "items": [{"item_id": "m1", "name": "Veg Biryani", "price": 200, "is_veg": True},
                      {"item_id": "m2", "name": "Paneer Biryani", "price": 240, "is_veg": True}]}
    c = picks.build([("get_menu", menu)])
    assert c["items"][1]["restaurant"] == "Mehfil" and c["items"][1]["branch_id"] == "b-n9" and picks.valid(c)


@pytest.mark.parametrize("results", [
    [("search_dishes", {"status": "needs_area"})], [("search_dishes", dish_result(1))],                       # one option is no choice
    [("search_dishes", dish_result(3)), ("search_dishes", dish_result(3))],                                   # two lists: ambiguous
    [("search_dishes", dish_result(3)), ("add_to_cart", {"status": "ok"})],                                  # the cart changed
    [("search_dishes", dish_result(3)), ("view_cart", {"status": "ok"})], [("plan_meal", {"status": "ok"})],
    [("search_dishes", dish_result(3)), ("place_order", {"status": "payment_required"})], [], [("track_order", {"status": "ok"})],
])
def test_no_list_when_the_turn_is_not_a_plain_options_reply(results):
    assert picks.build(results) is None


def test_the_model_note_lists_the_options_and_says_who_maps_the_number():
    note = picks.for_model_note(dishes(2))
    assert "1. Dish 1 ₹101 (Place 1 · Area 1)" in note and "2. Dish 2" in note and "the app resolves it, never you" in note


def test_for_model_turns_the_saved_keys_into_notes_and_removes_them():
    c = dishes(2)
    pick = {"n": 2, "kind": "dishes", "item": c["items"][1], "list_id": "x"}
    out = cards.for_model([{"role": "assistant", "content": "Options.", picks.CHOICES_KEY: c},
                           {"role": "user", "content": "2", picks.PICK_KEY: pick}])
    assert all(picks.CHOICES_KEY not in m and picks.PICK_KEY not in m for m in out)          # providers refuse unknown fields
    assert "[The app showed this numbered list" in out[0]["content"]
    assert '"item_id": "i-2"' in out[1]["content"] and "option 2" in out[1]["content"] and out[1]["content"].startswith("2\n\n")
    assert cards.for_model([{"role": "user", "content": "hi"}]) == [{"role": "user", "content": "hi"}]   # v1.0 messages unchanged


# ─── through the loop, on the real database and tools ───────────────────────────────────────────────────

@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)


def first_turn(db):
    chat = Script([("search_dishes", {"query": "chicken biryani", "area": "Madhapur"})], "Here are some options.")
    turn = run_turn(db, [], "chicken biryani in Madhapur", None, chat=chat, **PROMPT)
    return turn


def test_the_switch_is_off_by_default_and_then_nothing_changes(db):
    assert config.NUMBERED_PICKS is False
    turn = first_turn(db)
    assert turn.choices is None and picks.CHOICES_KEY not in turn.messages[-1]
    # a "2" is just a message to the model, as in v1.0
    chat = Script("Which one do you mean?")
    t2 = run_turn(db, [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y", picks.CHOICES_KEY: dishes(3)}],
                  "2", None, chat=chat, **PROMPT)
    assert t2.reply == "Which one do you mean?" and picks.PICK_KEY not in t2.messages[0]


def test_a_search_turn_ends_with_a_numbered_list_saved_on_the_reply(db, on):
    turn = first_turn(db)
    assert turn.choices and picks.valid(turn.choices) and turn.messages[-1][picks.CHOICES_KEY] == turn.choices
    assert turn.card is None and turn.plans is None and turn.choices["kind"] == "dishes"
    assert_well_formed(turn.messages)


def test_a_pick_reaches_the_model_as_the_lists_own_ids_and_never_orders(db, on):
    t1 = first_turn(db)
    item = t1.choices["items"][1]
    seen_tools = []

    def chat(messages, tools=None):
        seen_tools.append(sorted(t["function"]["name"] for t in tools or []))
        return script(messages, tools)
    script = Script("Added.")
    t2 = run_turn(db, t1.messages, "second one", None, chat=chat, **PROMPT)
    sent_user = script.seen[0][-1]["content"]
    assert sent_user.startswith("second one") and item["item_id"] in sent_user and item["branch_id"] in sent_user
    assert t1.choices["items"][0]["item_id"] not in sent_user and t1.choices["items"][2]["item_id"] not in sent_user
    assert t2.messages[0]["content"] == "second one" and t2.messages[0][picks.PICK_KEY]["item"] == item
    assert "confirm_cart" not in seen_tools[0] and "place_order" not in seen_tools[0]        # a pick only selects (D-046)
    assert t2.choices is None


def test_out_of_range_costs_no_model_request_and_keeps_the_list(db, on):
    t1 = first_turn(db)
    t2 = run_turn(db, t1.messages, "9", None, chat=Script(), **PROMPT)                   # an empty script raises if the model is called
    assert t2.status == "ok" and t2.llm_calls == [] and t2.traces == []
    assert t2.reply == f"Please pick a number from 1 to {len(t1.choices['items'])}."
    assert t2.choices == t1.choices and t2.messages[-1][picks.CHOICES_KEY] == t1.choices
    t3 = run_turn(db, [*t1.messages, *t2.messages], "2", None, chat=Script("Added."), **PROMPT)      # and a retry works
    assert t3.messages[0][picks.PICK_KEY]["n"] == 2


def test_a_stale_pick_gets_the_clear_answer_without_the_model(db, on):
    t1 = first_turn(db)
    t2 = run_turn(db, t1.messages, "is it spicy?", None, chat=Script("Medium spicy."), **PROMPT)
    assert t2.choices is None
    t3 = run_turn(db, [*t1.messages, *t2.messages], "the second one", None, chat=Script(), **PROMPT)
    assert t3.reply == picks.STALE_REPLY and t3.llm_calls == [] and t3.choices is None and picks.CHOICES_KEY not in t3.messages[-1]


def test_a_cancelled_turn_shows_no_list(db, on):
    chat = Script([("search_dishes", {"query": "chicken biryani", "area": "Madhapur"})], "Here are some options.")
    stops = iter([False, False, True, True, True])
    turn = run_turn(db, [], "biryani in Madhapur", None, chat=chat, should_stop=lambda: next(stops, True), **PROMPT)
    assert turn.status == "cancelled" and turn.choices is None and picks.CHOICES_KEY not in turn.messages[-1]


def test_a_restaurant_with_branches_gives_a_branch_list(db, on):
    chat = Script([("search_restaurants", {"query": "Mehfil"})], "Which branch?")
    turn = run_turn(db, [], "Mehfil", None, chat=chat, **PROMPT)
    if turn.choices is None:
        pytest.skip("Mehfil has a single match in this database")
    assert turn.choices["kind"] == "branches" and len(turn.choices["items"]) >= 2
    t2 = run_turn(db, turn.messages, "2 wala", None, chat=Script("Menu."), **PROMPT)
    assert t2.messages[0][picks.PICK_KEY]["item"]["branch_id"] == turn.choices["items"][1]["branch_id"]
