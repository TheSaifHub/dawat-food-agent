"""Session 47: the model can drop the quantity ("2 chicken biryani under 300" -> query "chicken biryani", max_price 300) and then
a per-dish budget would be applied. So CODE reads the quantity and the budget from the user's own latest message (the same parser),
for search_dishes, and guards add_to_cart with it. The message is never a tool argument; prices come from the database.
Real seeded data in a rolled-back transaction; no model calls."""

import pytest

from app.agent.tools import ToolContext, run_tool
from app.tools import dishes
from tests.test_dish_quantity_budget import AREA, matched_dish_ids, sql_prices

MSG = "2 chicken biryani under {} in Madhapur"


def search(db, user_message, **args):
    """What the model's call looks like when it dropped the 2: query without the quantity, the budget as max_price."""
    ctx = ToolContext(conn=db, user_id=None, user_message=user_message)
    return run_tool("search_dishes", {"query": "chicken biryani", "area": AREA, **args}, ctx)


def cheapest_price(db):
    ids, area_id = matched_dish_ids(db, f"chicken biryani in {AREA}")
    return min(sql_prices(db, ids, area_id).values())


@pytest.mark.db
def test_a_quantity_the_model_dropped_is_still_applied_from_the_users_own_message(db):
    low = cheapest_price(db)
    budget = low * 2 - 1                                      # two of even the cheapest do not fit
    res = search(db, MSG.format(budget), max_price=budget)
    assert res["status"] == "no_match_with_filters" and res["reason"] == "over_budget_for_quantity"
    o = res["over_budget_for_quantity"]
    assert o["quantity"] == 2 and o["budget"] == budget and o["price_each"] == low and o["total_for_quantity"] == low * 2
    assert res["results"] == []
    assert f"₹{low * 2}" in res["message"] and f"₹{low}" in res["message"]


@pytest.mark.db
def test_when_two_fit_the_results_carry_the_total(db):
    low = cheapest_price(db)
    res = search(db, MSG.format(low * 2), max_price=low * 2)
    assert res["status"] == "ok" and res["quantity_budget"] == {"quantity": 2, "max_total": low * 2}
    assert res["results"] and all(r["total_for_quantity"] == r["price"] * 2 <= low * 2 for r in res["results"])


@pytest.mark.db
def test_the_users_budget_wins_over_a_number_the_model_made_up(db):
    low = cheapest_price(db)
    budget = low * 2 - 1
    res = search(db, MSG.format(budget), max_price=5000)      # the model passed a huge limit; the user said otherwise
    assert res["reason"] == "over_budget_for_quantity" and res["over_budget_for_quantity"]["budget"] == budget
    res = search(db, MSG.format(budget))                      # the model dropped the budget too
    assert res["reason"] == "over_budget_for_quantity"


@pytest.mark.db
def test_old_behaviour_when_the_message_has_no_quantity_or_no_budget_or_another_dish(db):
    low = cheapest_price(db)
    for said in ("chicken biryani under 300 in Madhapur",          # no quantity
                 "1 chicken biryani under 300 in Madhapur",        # quantity 1
                 "2 chicken biryani in Madhapur",                  # no budget
                 "2 butter naan under 300 in Madhapur",            # a different dish than the one searched
                 "hi"):
        with_msg = search(db, said, max_price=300)
        without = dishes.search_dishes(db, "chicken biryani", area=AREA, max_price=300)
        assert with_msg == without, said
        assert "quantity_budget" not in with_msg and "over_budget_for_quantity" not in with_msg
    assert low < 300


def test_the_users_message_is_not_a_tool_argument():
    ctx = ToolContext(conn=None, user_id=None, user_message="2 chicken biryani under 300 in Madhapur")
    for extra in ({"user_text": "x"}, {"user_message": "x"}):
        r = run_tool("search_dishes", {"query": "chicken biryani", "area": AREA, **extra}, ctx)
        assert r["status"] == "invalid_arguments", r


@pytest.mark.db
def test_the_mcp_style_call_without_a_user_message_is_unchanged(db):
    assert dishes.search_dishes(db, "chicken biryani under 300", area=AREA)["status"] == "ok"
    assert "quantity_budget" not in dishes.search_dishes(db, "chicken biryani under 300", area=AREA, user_text=None)


# ─── the cart guard ─────────────────────────────────────────────────────────────────────────────────────────

def first_item(db, budget_user_msg):
    r = search(db, "chicken biryani in Madhapur")                 # no budget in this message: plain results
    item = r["results"][0]
    return item["item_id"], item["branch"]["branch_id"], item["price"]


@pytest.mark.db
def test_add_to_cart_is_refused_when_the_total_is_over_the_users_budget(db, demo_users):
    item_id, branch_id, price = first_item(db, None)
    ctx = ToolContext(conn=db, user_id=demo_users[0], user_message=MSG.format(price * 2 - 1))
    res = run_tool("add_to_cart", {"item_id": item_id, "branch_id": branch_id, "qty": 2}, ctx)
    assert res["status"] == "over_budget_for_quantity"
    assert res["price_each"] == price and res["total_for_quantity"] == price * 2 and res["budget"] == price * 2 - 1
    assert f"₹{price * 2}" in res["message"] and "Do not add anything" in res["message"]
    cart = db.execute("select count(*) as n from public.cart_items ci join public.carts c using (cart_id) where c.user_id = %s",
                      (demo_users[0],)).fetchone()["n"]
    assert cart == 0


@pytest.mark.db
def test_add_to_cart_goes_through_when_it_fits_or_the_guard_does_not_apply(db, demo_users):
    item_id, branch_id, price = first_item(db, None)
    fits = ToolContext(conn=db, user_id=demo_users[0], user_message=MSG.format(price * 2))
    assert run_tool("add_to_cart", {"item_id": item_id, "branch_id": branch_id, "qty": 2}, fits)["status"] == "ok"
    for i, said in enumerate(("add the first one", "2 chicken biryani please", "1 chicken biryani under 10 in Madhapur",
                              "2 butter naan under 10 in Madhapur")):          # no budget / quantity 1 / another dish
        ctx = ToolContext(conn=db, user_id=demo_users[1], user_message=said)
        res = run_tool("add_to_cart", {"item_id": item_id, "branch_id": branch_id, "qty": 2}, ctx)
        assert res["status"] == "ok", (said, res)
    # the quantity the model adds is what is priced: one of it fits a budget that two do not
    one = ToolContext(conn=db, user_id=demo_users[0], user_message=MSG.format(price * 2 - 1))
    assert run_tool("add_to_cart", {"item_id": item_id, "branch_id": branch_id, "qty": 1}, one)["status"] == "ok"


def test_a_refused_over_budget_add_is_a_wait_for_the_user_and_the_ledger_has_a_reason():
    from app.agent import ledger, loop
    assert "over_budget_for_quantity" in loop.WAIT_FOR_USER          # repeating the same refused call in a turn is answered by code
    assert "over_budget_for_quantity" in ledger.REASONS
