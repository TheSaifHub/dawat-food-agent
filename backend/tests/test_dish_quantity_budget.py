"""A budget with a quantity above 1 is the TOTAL for that quantity ("2 chicken biryani under 300", search_dishes).
Code computes price × quantity from the database; the quantity is read from the request text by the parser, never taken from a
model argument; with no quantity or a quantity of 1 nothing changes (the v1.0 apps see the same shapes). Real seeded data in a
rolled-back transaction. Prices come from an independent SQL query, not from the tool."""

import pytest

from app.agent.tools import ToolContext, run_tool
from app.tools.dishes import search_dishes

AREA = "Madhapur"
HAVERSINE = """6371 * 2 * asin(sqrt(power(sin(radians(b.lat - a.lat) / 2), 2)
               + cos(radians(a.lat)) * cos(radians(b.lat)) * power(sin(radians(b.lon - a.lon) / 2), 2)))"""


def matched_dish_ids(db, query):
    r = search_dishes(db, query)                          # the same words with no budget: which dishes the words mean
    assert r["status"] == "ok", r
    return [d["dish_id"] for d in r["dishes_matched"]], r["area"]["area_id"]


def sql_prices(db, dish_ids, area_id, veg=None):
    """Every available price of these dishes at an open branch in the area or within 3 km, from SQL."""
    rows = db.execute(f"""
        select distinct m.item_id, m.price, d.is_veg
        from public.menu_items m join public.dishes d using (dish_id), public.branches b, public.areas a
        where m.dish_id = any(%s) and m.is_available and b.restaurant_id = m.restaurant_id and b.open_for_demo
          and a.area_id = %s and (b.area_id = a.area_id or {HAVERSINE} <= 3)""", (dish_ids, area_id)).fetchall()
    return {r["item_id"]: r["price"] for r in rows if veg is None or r["is_veg"] == veg}


@pytest.mark.db
def test_budget_with_a_quantity_is_the_total_and_only_fitting_items_come_back(db):
    ids, area_id = matched_dish_ids(db, f"chicken biryani in {AREA}")
    prices = sql_prices(db, ids, area_id)
    res = search_dishes(db, f"2 chicken biryani under 500 in {AREA}")
    assert res["status"] == "ok" and res["quantity_budget"] == {"quantity": 2, "max_total": 500}
    assert res["results"]
    for r in res["results"]:
        assert r["price"] == prices[r["item_id"]]                         # the database's price
        assert r["total_for_quantity"] == prices[r["item_id"]] * 2 <= 500
    assert "limit is for all 2 together" in res["message"]
    # the same set as asking for one at a time at half the budget
    one = search_dishes(db, f"chicken biryani under 250 in {AREA}")
    assert [r["item_id"] for r in res["results"]] == [r["item_id"] for r in one["results"]]
    # an item at exactly the budget is kept (500 = 2 x 250); one rupee over is not
    exact = [i for i, p in prices.items() if p * 2 == 500]
    if exact:
        assert any(r["item_id"] in exact for r in search_dishes(db, f"2 chicken biryani under 500 in {AREA}", limit=20)["results"])
    cheapest = min(prices.values())
    edge = search_dishes(db, f"2 chicken biryani under {cheapest * 2 - 1} in {AREA}")
    assert edge["status"] == "no_match_with_filters" and edge["reason"] == "over_budget_for_quantity"
    edge_ok = search_dishes(db, f"2 chicken biryani under {cheapest * 2} in {AREA}")
    assert edge_ok["status"] == "ok" and all(r["total_for_quantity"] <= cheapest * 2 for r in edge_ok["results"])


@pytest.mark.db
def test_when_nothing_fits_the_answer_names_the_cheapest_real_price_and_its_total(db):
    ids, area_id = matched_dish_ids(db, f"chicken biryani in {AREA}")
    prices = sql_prices(db, ids, area_id)
    cheapest = min(prices.values())
    res = search_dishes(db, f"2 chicken biryani under {cheapest} in {AREA}")      # one fits, two never do
    assert res["status"] == "no_match_with_filters" and res["reason"] == "over_budget_for_quantity" and res["results"] == []
    o = res["over_budget_for_quantity"]
    assert o["quantity"] == 2 and o["budget"] == cheapest and o["price_each"] == cheapest
    assert o["total_for_quantity"] == cheapest * 2 and o["short_by"] == cheapest and o["one_fits"] is True
    assert prices[o["cheapest"]["item_id"]] == cheapest and o["cheapest"]["price"] == cheapest
    for n in (o["price_each"], o["total_for_quantity"], o["budget"]):
        assert f"₹{n}" in res["message"]
    assert "Add nothing" in res["message"] and "raise" in res["message"]
    low = search_dishes(db, f"2 chicken biryani under {cheapest - 1} in {AREA}")
    assert low["over_budget_for_quantity"]["one_fits"] is False                     # not even one fits
    # the old keys are still there, in the old shape
    assert {"query", "understood", "filters", "area", "nearby_without_filters", "message", "results"} <= set(res)
    assert res["nearby_without_filters"]["cheapest_price"] == cheapest


@pytest.mark.db
def test_the_cheapest_respects_every_other_filter(db):
    ids, area_id = matched_dish_ids(db, f"biryani in {AREA}")
    veg = sql_prices(db, ids, area_id, veg=True)
    assert veg
    cheapest_veg = min(veg.values())
    res = search_dishes(db, f"2 biryani under {cheapest_veg} in {AREA}", is_veg=True)
    assert res["reason"] == "over_budget_for_quantity"
    o = res["over_budget_for_quantity"]
    assert o["cheapest"]["is_veg"] is True and o["price_each"] == cheapest_veg
    assert o["total_for_quantity"] == cheapest_veg * 2


@pytest.mark.db
def test_with_no_quantity_or_a_quantity_of_one_nothing_changes(db):
    base = search_dishes(db, f"chicken biryani under 300 in {AREA}")
    one = search_dishes(db, f"1 chicken biryani under 300 in {AREA}")
    assert base["status"] == "ok" and one["status"] == "ok"
    for res in (base, one):
        assert "quantity_budget" not in res and all("total_for_quantity" not in r for r in res["results"])
        assert all(r["price"] <= 300 for r in res["results"])                        # a per-item limit, as before
    assert [r["item_id"] for r in base["results"]] == [r["item_id"] for r in one["results"]]
    # a quantity with no budget: no totals, no new keys
    qty_only = search_dishes(db, f"2 chicken biryani in {AREA}")
    assert qty_only["status"] == "ok" and "quantity_budget" not in qty_only
    assert all("total_for_quantity" not in r for r in qty_only["results"])
    # a per-item limit that nothing meets is the old answer, with no new fields
    old = search_dishes(db, f"chicken dum biryani under 10 in {AREA}")
    assert old["status"] == "no_match_with_filters" and "reason" not in old and "over_budget_for_quantity" not in old
    old1 = search_dishes(db, f"1 chicken dum biryani under 10 in {AREA}")
    assert old1["status"] == "no_match_with_filters" and "reason" not in old1


@pytest.mark.db
def test_a_budget_passed_as_an_argument_with_a_quantity_in_the_words_is_also_the_total(db):
    ids, area_id = matched_dish_ids(db, f"chicken biryani in {AREA}")
    cheapest = min(sql_prices(db, ids, area_id).values())
    res = search_dishes(db, f"2 chicken biryani in {AREA}", max_price=cheapest)
    assert res["reason"] == "over_budget_for_quantity" and res["over_budget_for_quantity"]["budget"] == cheapest


@pytest.mark.db
def test_a_quantity_or_total_from_the_model_is_refused_not_trusted(db):
    ctx = ToolContext(conn=db, user_id=None, user_message="2 chicken biryani under 300 in Madhapur")
    for extra in ({"quantity": 1}, {"qty": 1}, {"total": 9999}, {"total_for_quantity": 1}, {"price": 1}):
        r = run_tool("search_dishes", {"query": f"chicken biryani under 300 in {AREA}", **extra}, ctx)
        assert r["status"] == "invalid_arguments", (extra, r)
    # and the words decide: the tool's quantity is the one in the query, whatever else is in the arguments
    r = run_tool("search_dishes", {"query": f"2 chicken biryani under 300 in {AREA}"}, ctx)
    assert r["status"] == "no_match_with_filters" and r["over_budget_for_quantity"]["quantity"] == 2
