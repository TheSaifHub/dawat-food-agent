"""Fixes after eval pass 2 (Session 41, 2026-12-07): the cart ledger names the dish that was attempted (never "unknown
restaurant", never twice), and a four-dish request fits the step budget so the 4th restaurant is refused by code.

No provider is called: the model is a scripted stand-in. Planted bugs: tests/mutants_after_pass2.py."""

import pytest

from app.agent import ledger, loop
from app.agent.loop import MAX_TOOL_CALLS
from app.pricing import MAX_CART_BRANCHES
from tests.test_agent_loop import PROMPT, Script
from tests.test_multi_restaurant import args, spots, turn


@pytest.fixture
def users(demo_users):
    arjun, family, priya = demo_users
    return {"arjun": arjun, "family": family, "priya": priya}


def other_dish(db, spot):
    """A real dish (id and name) that is NOT on this spot's restaurant menu."""
    return db.execute("""select d.dish_id, d.name from public.dishes d
                         where d.dish_id not in (select m.dish_id from public.menu_items m
                                                 join public.branches b using (restaurant_id) where b.branch_id = %s)
                         order by d.dish_id limit 1""", (spot["branch_id"],)).fetchone()


# ─── the ledger line names what was attempted ────────────────────────────────────────────────────────────

def test_a_model_built_item_id_is_refused_and_the_line_names_the_dish_and_the_restaurant(db, users):
    a, b = spots(db, 2)[:2]
    dish = other_dish(db, b)
    made_up = {"item_id": f"{b['item_id'].split('__')[0]}__{dish['dish_id']}", "branch_id": b["branch_id"], "qty": 1}
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", made_up)], "Done.")
    assert [e["state"] for e in t.ledger["entries"]] == ["added", "not_added"]
    assert f"✗ Not added: {dish['name']} ×1 ({b['restaurant']}" in t.reply and "unknown restaurant" not in t.reply
    assert "an item" not in t.reply


def test_the_dish_name_comes_from_the_database_not_from_the_model(db, users):
    a, b = spots(db, 2)[:2]
    dish = other_dish(db, b)
    made_up = {"item_id": f"x__{dish['dish_id']}", "branch_id": b["branch_id"], "qty": 1, "name": "Gold Biryani"}
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", made_up)], "Done.")
    assert "Gold Biryani" not in t.reply and dish["name"] in t.reply


def test_a_line_whose_branch_is_not_real_has_no_placeholder_restaurant(db):
    out = ledger.entries_from(db, [{"arguments": {"item_id": "nope", "branch_id": "b-nope", "qty": 2}, "status": "unknown_item"}])
    text = ledger.text(out, {"branches": []})
    assert "unknown restaurant" not in text and "an item ×2 —" in text and "(" not in text.split("\n")[1]


def test_a_dish_with_a_known_branch_but_an_unreal_id_still_shows_its_restaurant(db):
    b = spots(db, 1)[0]
    out = ledger.entries_from(db, [{"arguments": {"item_id": "x", "branch_id": b["branch_id"], "qty": 1}, "status": "unknown_item"}])[0]
    assert out["name"] is None and out["restaurant"] == b["restaurant"]
    assert "unknown restaurant" not in ledger.text([out], {"branches": []})


def test_the_same_refusal_is_listed_once_but_different_refusals_are_all_listed(db, users):
    a, b = spots(db, 2)[:2]
    d1 = other_dish(db, b)
    bad1 = {"item_id": f"x__{d1['dish_id']}", "branch_id": b["branch_id"], "qty": 1}
    bad2 = {"item_id": f"y__{d1['dish_id']}", "branch_id": b["branch_id"], "qty": 1}           # a second made-up id, same dish
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", bad1), ("add_to_cart", bad2)], "Done.")
    assert t.reply.count("✗ Not added") == 1
    t2 = turn(db, users["arjun"], [("add_to_cart", {**bad1, "qty": 2}), ("add_to_cart", bad1)], "Done.")
    assert t2.reply.count("✗ Not added") == 2                                                    # a different quantity is a different line


def test_two_real_adds_of_the_same_dish_are_never_merged(db):
    entries = [{"state": "added", "item_id": "i", "branch_id": "b", "qty": 1, "name": "N", "restaurant": "R",
                "branch_label": "L", "reason": None}] * 2
    assert len(ledger.dedupe(entries)) == 2


# ─── a four-restaurant request fits the step budget, and the 4th is refused by code ───────────────────────

def test_four_dishes_cost_four_searches_and_four_adds_which_fits_the_step_budget(db, users):
    assert MAX_CART_BRANCHES == 3 and MAX_TOOL_CALLS >= 8
    a, b, c, d = spots(db, 4)
    searches = [("search_dishes", {"query": s["name"], "area": "Madhapur"}) for s in (a, b, c, d)]
    t = turn(db, users["arjun"], searches, [("add_to_cart", args(x)) for x in (a, b, c, d)], "Added three.")
    assert t.status == "ok" and len(t.traces) == 8
    assert [x["tool_name"] for x in t.traces][4:] == ["add_to_cart"] * 4
    assert [e["state"] for e in t.ledger["entries"]] == ["added", "added", "added", "not_added"]
    assert "a cart holds at most 3 restaurants" in t.reply


def test_the_fourth_restaurant_refusal_is_the_answer_of_that_very_add(db, users):
    a, b, c, d = spots(db, 4)
    t = turn(db, users["arjun"], [("add_to_cart", args(x)) for x in (a, b, c, d)], "Added three.")
    last = [x for x in t.traces if x["tool_name"] == "add_to_cart"][-1]
    assert last["result_summary"]["status"] == "too_many_restaurants" and last["step"] == 4


def test_extra_lookups_before_the_adds_no_longer_use_up_the_action_budget(db, users):
    """Pass 2: 4 searches + 2 restaurant lookups + 2 menus used all 8 steps before any add. D-103 (pass 3): lookups have their
    own budget of 12, so the four adds still run and the 4th restaurant is refused by code."""
    a, b, c, d = spots(db, 4)
    lookups = [("search_dishes", {"query": s["name"], "area": "Madhapur"}) for s in (a, b, c, d)]
    lookups += [("search_restaurants", {"query": a["restaurant"], "area": "Madhapur"}),
                ("search_restaurants", {"query": b["restaurant"], "area": "Madhapur"}),
                ("get_menu", {"branch_id": a["branch_id"]}), ("get_menu", {"branch_id": b["branch_id"]})]
    t = turn(db, users["arjun"], lookups, [("add_to_cart", args(x)) for x in (a, b, c, d)], "Added three.")
    assert t.status == "ok" and "too many steps in one message" not in t.reply
    assert [e["state"] for e in t.ledger["entries"]] == ["added", "added", "added", "not_added"]


def test_two_different_dishes_refused_at_one_restaurant_are_two_lines(db, users):
    a, b = spots(db, 2)[:2]
    rows = db.execute("""select d.dish_id, d.name from public.dishes d
                         where d.dish_id not in (select m.dish_id from public.menu_items m join public.branches br using (restaurant_id)
                                                 where br.branch_id = %s) order by d.dish_id limit 2""", (b["branch_id"],)).fetchall()
    bad = [{"item_id": f"x__{r['dish_id']}", "branch_id": b["branch_id"], "qty": 1} for r in rows]
    t = turn(db, users["arjun"], [("add_to_cart", args(a))] + [("add_to_cart", x) for x in bad], "Done.")
    assert t.reply.count("✗ Not added") == 2 and all(r["name"] in t.reply for r in rows)
