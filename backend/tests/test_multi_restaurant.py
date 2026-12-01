"""Multi-restaurant ordering in chat (Session 32): the 3-restaurant cart limit, the combined confirmation card, and the
cart ledger built by code. Money and honesty: the card's bills must add up to the total the user approves, the ledger
may never claim an item that is not in the user's own cart, and one user never sees another user's cart.

The yes-check, consent code and the confirm/place gate are NOT changed by this work; test_orders.py and
test_consent*.py cover them and must stay green."""

import json

import pytest

from app.agent import cards, ledger, loop
from app.agent.loop import run_turn
from app.api.deps import STATUS_CODES
from app.pricing import MAX_CART_BRANCHES
from app.tools import cart as cart_tools
from app.tools.orders import confirm_cart, place_order
from tests.test_agent_loop import PROMPT, Script


@pytest.fixture
def users(demo_users):
    arjun, family, priya = demo_users
    return {"arjun": arjun, "family": family, "priya": priya}


def spots(db, n=4):
    """n veg items from n different restaurants, each at one open branch in Madhapur (veg: safe for any saved diet)."""
    rows = db.execute("""select distinct on (r.restaurant_id) m.item_id, b.branch_id, d.name, r.name as restaurant
                         from public.menu_items m join public.dishes d using (dish_id)
                         join public.restaurants r using (restaurant_id) join public.branches b using (restaurant_id)
                         where b.area_id = 'madhapur' and b.open_for_demo and m.is_available and d.is_veg
                         order by r.restaurant_id, m.item_id, b.branch_id""").fetchall()
    assert len(rows) >= n
    return [dict(r) for r in sorted(rows, key=lambda r: r["restaurant"])[:n]]


def args(spot, qty=1):
    return {"item_id": spot["item_id"], "branch_id": spot["branch_id"], "qty": qty}


def turn(db, user, *steps, say="add these"):
    return run_turn(db, [], say, user, chat=Script(*steps), **PROMPT)


# ─── the 3-restaurant limit ───────────────────────────────────────────────────────────────────────────────

def test_a_fourth_restaurant_is_refused_and_the_cart_is_unchanged(db, users):
    a, b, c, d = spots(db, 4)
    for s in (a, b, c):
        assert cart_tools.add_to_cart(db, users["arjun"], **args(s))["status"] == "ok"
    before = cart_tools.view_cart(db, users["arjun"])
    res = cart_tools.add_to_cart(db, users["arjun"], **args(d))
    assert res["status"] == "too_many_restaurants" and res["max_restaurants"] == MAX_CART_BRANCHES == 3
    assert "at most 3" in res["message"]
    after = cart_tools.view_cart(db, users["arjun"])
    assert after["branches"] == before["branches"] and after["grand_total"] == before["grand_total"]


def another_dish_at(db, spot):
    return db.execute("""select m.item_id from public.menu_items m join public.dishes d using (dish_id)
                         join public.branches b using (restaurant_id)
                         where b.branch_id = %s and m.is_available and m.item_id <> %s order by m.item_id limit 1""",
                      (spot["branch_id"], spot["item_id"])).fetchone()["item_id"]


def test_more_from_a_restaurant_already_in_the_cart_is_still_fine_at_the_limit(db, users):
    a, b, c, _ = spots(db, 4)
    for s in (a, b, c):
        cart_tools.add_to_cart(db, users["arjun"], **args(s))
    again = cart_tools.add_to_cart(db, users["arjun"], **args(a))                          # the same line, qty 2
    other = cart_tools.add_to_cart(db, users["arjun"], another_dish_at(db, a), a["branch_id"], 1)    # a second dish
    assert again["status"] == "ok" and other["status"] == "ok", (again, other)
    view = cart_tools.view_cart(db, users["arjun"])
    assert len(view["branches"]) == 3 and sum(len(br["items"]) for br in view["branches"]) == 4


def test_removing_a_restaurant_makes_room_for_another(db, users):
    a, b, c, d = spots(db, 4)
    for s in (a, b, c):
        cart_tools.add_to_cart(db, users["arjun"], **args(s))
    cart_tools.remove_from_cart(db, users["arjun"], a["item_id"], a["branch_id"])
    assert cart_tools.add_to_cart(db, users["arjun"], **args(d))["status"] == "ok"


def test_the_limit_is_a_409_on_the_website_route_map(db):
    assert STATUS_CODES["too_many_restaurants"] == 409


def test_the_limit_is_per_user(db, users):
    a, b, c, d = spots(db, 4)
    for s in (a, b, c):
        cart_tools.add_to_cart(db, users["arjun"], **args(s))
    assert cart_tools.add_to_cart(db, users["family"], **args(d))["status"] == "ok"        # another user's cart is empty


# ─── the combined confirmation card ───────────────────────────────────────────────────────────────────────

def two_restaurant_view(db, user):
    a, b = spots(db, 2)[:2]
    cart_tools.add_to_cart(db, user, **args(a))
    cart_tools.add_to_cart(db, user, **args(b))
    return cart_tools.view_cart(db, user)


def test_the_card_for_two_restaurants_shows_every_bill_and_they_add_up(db, users):
    view = two_restaurant_view(db, users["arjun"])
    card = cards.order_card(view)
    assert card and card["kind"] == "order" and len(card["bills"]) == 2
    assert [b["total"] for b in card["bills"]] == [b["total"] for b in view["branches"]]
    assert sum(b["total"] for b in card["bills"]) == card["grand_total"] == view["grand_total"]
    for b, v in zip(card["bills"], view["branches"]):
        assert b["total"] == b["items_total"] + b["delivery_fee"] + b["taxes"]
        assert (b["items_total"], b["delivery_fee"], b["taxes"]) == (v["items_total"], v["delivery_fee"], v["taxes"])
    line = cards.text(card)
    assert all(b["restaurant"] in line for b in card["bills"]) and f"grand total ₹{card['grand_total']:,}" in line
    assert "2 orders, one payment" in line and "Reply yes to place it" in line


def test_a_single_restaurant_card_is_exactly_as_before(db, users):
    cart_tools.add_to_cart(db, users["arjun"], **args(spots(db, 1)[0]))
    card = cards.order_card(cart_tools.view_cart(db, users["arjun"]))
    assert "bills" not in card and "total ₹" in cards.text(card)


def test_every_card_line_names_the_branch_whose_bill_it_belongs_to(db, users):
    """M8.2: the app draws each restaurant's lines under its own bill, matched by branch_id (not by name)."""
    view = two_restaurant_view(db, users["arjun"])
    card = cards.order_card(view)
    bill_ids = [b["branch_id"] for b in card["bills"]]
    assert len(set(bill_ids)) == 2
    for branch in view["branches"]:
        mine = [ln for ln in card["lines"] if ln["branch_id"] == branch["branch_id"]]
        assert [(ln["name"], ln["qty"], ln["line_total"]) for ln in mine] == \
               [(it["name"], it["qty"], it["line_total"]) for it in branch["items"]]
    assert all(ln["branch_id"] in bill_ids for ln in card["lines"])
    assert len(card["lines"]) == sum(len(b["items"]) for b in view["branches"])      # no line lost or duplicated


def _synthetic_view(free=(False, True)):
    """A quote shaped like view_cart's, with two branches of the SAME restaurant name (a chain)."""
    def branch(bid, label, free_delivery, items_total, fee, taxes):
        return {"branch_id": bid, "restaurant": "Paradise", "branch_label": label, "free_delivery": free_delivery,
                "items_total": items_total, "delivery_fee": fee, "taxes": taxes, "total": items_total + fee + taxes,
                "items": [{"name": f"Biryani {label}", "qty": 1, "line_total": items_total, "is_veg": False}]}
    a, b = branch("br-a", "Madhapur", free[0], 300, 25, 20), branch("br-b", "Gachibowli", free[1], 520, 0, 27)
    return {"status": "ok", "can_confirm": True, "quote_id": "q1", "cart_id": "c1", "delivery": {"area": "Madhapur"},
            "branches": [a, b], "grand_total": a["total"] + b["total"]}


def test_same_name_branches_are_told_apart_by_branch_id_on_lines_and_bills():
    card = cards.order_card(_synthetic_view())
    assert [b["branch_id"] for b in card["bills"]] == ["br-a", "br-b"]
    assert {ln["name"]: ln["branch_id"] for ln in card["lines"]} == {"Biryani Madhapur": "br-a", "Biryani Gachibowli": "br-b"}
    assert [b["branch_label"] for b in card["bills"]] == ["Madhapur", "Gachibowli"]


@pytest.mark.parametrize("free", [(False, True), (True, False), (False, False), (True, True)])
def test_each_bill_copies_its_own_free_delivery_flag_from_the_quote(free):
    view = _synthetic_view(free)
    card = cards.order_card(view)
    assert [b["free_delivery"] for b in card["bills"]] == list(free)
    assert [(b["items_total"], b["delivery_fee"], b["taxes"], b["total"]) for b in card["bills"]] == \
           [(v["items_total"], v["delivery_fee"], v["taxes"], v["total"]) for v in view["branches"]]


def test_the_card_id_changes_when_a_line_moves_to_another_branch():
    """The yes applies to exactly this card: moving a line between branches must make a different card."""
    view = _synthetic_view()
    other = _synthetic_view()
    other["branches"][0]["items"][0]["name"], other["branches"][1]["items"][0]["name"] = \
        other["branches"][1]["items"][0]["name"], other["branches"][0]["items"][0]["name"]
    assert cards.order_card(view)["card_id"] != cards.order_card(other)["card_id"]


def test_no_card_when_the_bills_do_not_add_up_to_the_total(db, users):
    view = two_restaurant_view(db, users["arjun"])
    assert cards.order_card({**view, "grand_total": view["grand_total"] + 1}) is None


def test_the_card_total_equals_the_sum_of_the_orders_placed(db, users):
    view = two_restaurant_view(db, users["arjun"])
    card = cards.order_card(view)
    assert confirm_cart(db, users["arjun"], view["cart_id"], view["quote_id"], source="website")["status"] == "ok"
    placed = place_order(db, users["arjun"], view["cart_id"])
    assert placed["status"] == "ok" and len(placed["orders"]) == 2
    rows = db.execute("select branch_id, grand_total from public.orders where cart_id = %s", (view["cart_id"],)).fetchall()
    assert sum(r["grand_total"] for r in rows) == card["grand_total"]
    assert {r["branch_id"]: r["grand_total"] for r in rows} == {b["branch_id"]: b["total"] for b in card["bills"]}


def test_the_chat_turn_that_views_the_cart_carries_the_combined_card(db, users):
    a, b = spots(db, 2)[:2]
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", args(b))], [("view_cart", {})], "Here you go.")
    assert t.card and t.card["kind"] == "order" and len(t.card["bills"]) == 2
    assert sum(x["total"] for x in t.card["bills"]) == t.card["grand_total"]


# ─── the ledger ───────────────────────────────────────────────────────────────────────────────────────────

def test_the_ledger_lists_what_was_added_and_what_was_not_with_names_from_the_database(db, users):
    a, b = spots(db, 2)[:2]
    db.execute("update public.branches set open_for_demo = false where branch_id = %s", (b["branch_id"],))
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", args(b))], "Both are in your cart!")
    assert t.status == "ok" and t.ledger
    states = {e["name"]: e["state"] for e in t.ledger["entries"]}
    assert states == {a["name"]: "added", b["name"]: "not_added"}
    assert f"✓ Added: {a['name']} ×1 ({a['restaurant']}" in t.reply
    assert f"✗ Not added: {b['name']} ×1 ({b['restaurant']}" in t.reply and "isn't taking orders" in t.reply
    assert t.reply.startswith("Both are in your cart!")                # the model's words are kept, code adds its own after


def test_the_model_cannot_change_the_ledger(db, users):
    a, b = spots(db, 2)[:2]
    db.execute("update public.branches set open_for_demo = false where branch_id = %s", (b["branch_id"],))
    lie = "✓ Added: everything you asked for, nothing missing. ✗ Not added: nothing."
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", args(b))], lie)
    assert t.reply.endswith(t.ledger["text"]) and t.reply.count("Cart check") == 1
    assert [e["state"] for e in t.ledger["entries"]] == ["added", "not_added"]


def test_the_ledger_never_claims_an_item_that_is_not_in_the_cart(db, users, monkeypatch):
    a, b = spots(db, 2)[:2]
    real = cart_tools.view_cart

    def forgetful(conn, user_id):                                       # the cart no longer holds b's line
        v = real(conn, user_id)
        return {**v, "branches": [br for br in v["branches"] if br["branch_id"] != b["branch_id"]]}
    monkeypatch.setattr(loop.cart_tools, "view_cart", forgetful)
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", args(b))], "Done.")
    by = {e["item_id"]: e for e in t.ledger["entries"]}
    assert by[a["item_id"]]["state"] == "added"
    assert by[b["item_id"]]["state"] == "not_added" and "couldn't be confirmed in your cart" in by[b["item_id"]]["reason"]
    assert f"✓ Added: {b['name']}" not in t.reply


def test_reconcile_needs_the_quantity_not_just_the_item():
    entries = [{"state": "added", "item_id": "i1", "branch_id": "b1", "qty": 3, "name": "x", "restaurant": "r",
                "branch_label": None, "reason": None}]
    view = {"branches": [{"branch_id": "b1", "items": [{"item_id": "i1", "qty": 2}]}], "unavailable": []}
    assert ledger.reconcile(entries, view)[0]["state"] == "not_added"
    view["branches"][0]["items"][0]["qty"] = 3
    assert ledger.reconcile(entries, view)[0]["state"] == "added"
    assert ledger.reconcile(entries, {"branches": [], "unavailable": []})[0]["state"] == "not_added"
    assert ledger.reconcile(entries, {})[0]["state"] == "not_added"


def test_an_item_in_the_cart_that_cannot_be_delivered_is_not_called_added():
    entries = [{"state": "added", "item_id": "i1", "branch_id": "b1", "qty": 1, "name": "x", "restaurant": "r",
                "branch_label": None, "reason": None}]
    view = {"branches": [], "unavailable": [{"item_id": "i1", "branch_id": "b1", "reason": "too_far"}]}
    out = ledger.reconcile(entries, view)[0]
    assert out["state"] == "not_added" and "can't be delivered" in out["reason"]


def test_the_same_item_added_twice_is_checked_against_the_total_quantity():
    e = {"state": "added", "item_id": "i1", "branch_id": "b1", "qty": 1, "name": "x", "restaurant": "r", "branch_label": None,
         "reason": None}
    view = {"branches": [{"branch_id": "b1", "items": [{"item_id": "i1", "qty": 1}]}], "unavailable": []}
    out = ledger.reconcile([e, dict(e)], view)
    assert [x["state"] for x in out] == ["added", "not_added"]          # the cart holds 1, two were claimed


@pytest.mark.parametrize("status,words", [("confirm_diet", "saved diet"), ("diet_declined", "said no"), ("too_far", "too far"),
                                           ("item_unavailable", "not available"), ("qty_limit", "at most"),
                                           ("too_many_restaurants", "at most 3 restaurants"), ("not_run", "too many steps"),
                                           ("diet_blocked", "saved diet is vegetarian"), ("some_new_status", "couldn't be added")])
def test_every_refusal_gets_a_plain_reason(db, status, words):
    out = ledger.entries_from(db, [{"arguments": {"item_id": "nope", "branch_id": "nope", "qty": 2}, "status": status}])[0]
    assert out["state"] == "not_added" and words in out["reason"] and out["name"] is None


def test_malformed_arguments_do_not_crash_the_ledger(db):
    for bad in ({}, {"item_id": 5, "branch_id": None}, {"item_id": "x" * 500, "branch_id": "y", "qty": "two"}, None):
        out = ledger.entries_from(db, [{"arguments": bad, "status": "invalid_arguments"}])[0]
        assert out["state"] == "not_added" and out["qty"] == 1


def test_a_single_add_to_a_single_restaurant_cart_shows_no_ledger(db, users):
    t = turn(db, users["arjun"], [("add_to_cart", args(spots(db, 1)[0]))], "Added.")
    assert t.ledger is None and t.reply == "Added."


def test_one_add_while_the_cart_holds_two_restaurants_shows_the_ledger(db, users):
    a, b, c = spots(db, 3)
    cart_tools.add_to_cart(db, users["arjun"], **args(a))
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    t = turn(db, users["arjun"], [("add_to_cart", args(c))], "Added.")
    assert t.ledger and "Your cart now has items from 3 restaurants." in t.reply


def test_the_fourth_restaurant_shows_in_the_ledger_as_not_added(db, users):
    a, b, c, d = spots(db, 4)
    t = turn(db, users["arjun"], [("add_to_cart", args(x)) for x in (a, b, c, d)], "All four are in!")
    states = [e["state"] for e in t.ledger["entries"]]
    assert states == ["added", "added", "added", "not_added"]
    assert "a cart holds at most 3 restaurants" in t.reply and f"✗ Not added: {d['name']}" in t.reply


def test_calls_past_the_step_cap_are_listed_as_not_attempted(db, users, monkeypatch):
    a, b = spots(db, 2)[:2]
    monkeypatch.setattr(loop, "MAX_TOOL_CALLS", 1)
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", args(b))])
    assert t.status == "step_cap" and [e["state"] for e in t.ledger["entries"]] == ["added", "not_added"]
    assert "too many steps in one message" in t.reply and t.reply.startswith(loop.STEP_CAP_MESSAGE)


def test_a_busy_model_after_adds_still_gets_the_ledger(db, users):
    from tests.test_agent_loop import BUSY
    a, b = spots(db, 2)[:2]
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", args(b))], BUSY)
    assert t.status == "busy" and t.reply.startswith(loop.BUSY_WITH_CART) and t.ledger and "✓ Added" in t.reply


def test_the_ledger_is_saved_in_the_reply_text_so_the_history_keeps_it(db, users):
    a, b = spots(db, 2)[:2]
    t = turn(db, users["arjun"], [("add_to_cart", args(a)), ("add_to_cart", args(b))], "Done.")
    assert t.messages[-1]["role"] == "assistant" and t.messages[-1]["content"] == t.reply and "Cart check" in t.reply


# ─── one user can never see another user's cart ──────────────────────────────────────────────────────────

def test_another_users_cart_never_appears_in_my_ledger_card_or_reply(db, users):
    a, b, c = spots(db, 3)
    cart_tools.add_to_cart(db, users["arjun"], **args(a))
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    arjun_before = cart_tools.view_cart(db, users["arjun"])
    # Family's model tries to add Arjun's items (same ids) and one of its own: the ledger and card are Family's only
    t = turn(db, users["family"], [("add_to_cart", args(a)), ("add_to_cart", args(c))], [("view_cart", {})], "Done.")
    mine = cart_tools.view_cart(db, users["family"])
    assert {br["branch_id"] for br in mine["branches"]} == {a["branch_id"], c["branch_id"]}
    assert t.card["cart_id"] == mine["cart_id"] != arjun_before["cart_id"]
    assert {x["branch_id"] for x in t.card["bills"]} == {a["branch_id"], c["branch_id"]}
    assert b["restaurant"] not in t.reply and "from 2 restaurants" in t.reply
    assert cart_tools.view_cart(db, users["arjun"]) == arjun_before                      # Arjun's cart is untouched


def test_a_ledger_is_never_built_for_a_signed_out_turn(db):
    a, b = spots(db, 2)[:2]
    t = run_turn(db, [], "add", None, chat=Script([("add_to_cart", args(a)), ("add_to_cart", args(b))], "Please sign in."),
                 **PROMPT)
    assert t.ledger is None and t.reply == "Please sign in."


def test_the_ledger_does_not_leak_into_other_tool_results(db, users):
    a = spots(db, 1)[0]
    t = turn(db, users["arjun"], [("view_cart", {})], "Empty.")
    assert t.ledger is None
    assert "Cart check" not in json.dumps([m for m in t.messages if m["role"] == "tool"])


# ─── M8.4: the card text names the restaurant and the branch ──────────────────────────────────────────────

def _one_branch_view(label="Madhapur"):
    return {"status": "ok", "can_confirm": True, "quote_id": "q1", "cart_id": "c1", "delivery": {"area": "Kondapur"},
            "grand_total": 341, "branches": [{"branch_id": "br-a", "restaurant": "Mehfil", "branch_label": label,
            "items": [{"name": "Veg Dum Biryani", "qty": 1, "line_total": 270, "is_veg": True}]}]}


def test_a_single_restaurant_card_text_names_the_restaurant_and_its_branch():
    line = cards.text(cards.order_card(_one_branch_view()))
    assert "Mehfil · Madhapur: Veg Dum Biryani ×1 ₹270" in line
    assert "deliver to Kondapur" in line and "total ₹341" in line          # the branch is NOT the delivery area


def test_a_card_without_a_branch_label_names_only_the_restaurant_and_never_makes_one_up():
    line = cards.text(cards.order_card(_one_branch_view(label=None)))
    assert "Mehfil: Veg Dum Biryani" in line and "None" not in line and "Mehfil ·" not in line


def test_a_line_stored_without_a_restaurant_is_listed_plainly_as_before():
    card = {"kind": "order", "cart_id": "c", "quote_id": "q", "grand_total": 100,
            "lines": [{"name": "Dosa", "qty": 2, "line_total": 100}]}
    assert cards.text(card) == "Place this order? Dosa ×2 ₹100 · total ₹100 (with delivery and GST). Reply yes to place it."


def test_two_branches_of_the_same_chain_are_told_apart_in_the_text_and_each_dish_sits_under_its_own_branch():
    line = cards.text(cards.order_card(_synthetic_view()))
    assert "Paradise · Madhapur: Biryani Madhapur" in line and "Paradise · Gachibowli: Biryani Gachibowli" in line
    assert "Paradise · Madhapur: food ₹300" in line and "Paradise · Gachibowli: food ₹520" in line
    assert "Biryani Gachibowli" not in line.split("Paradise · Gachibowli")[0]      # not listed under the first branch


def test_two_dishes_from_one_branch_share_one_heading():
    view = _one_branch_view()
    view["branches"][0]["items"].append({"name": "Raita", "qty": 1, "line_total": 40, "is_veg": True})
    line = cards.text(cards.order_card(view))
    assert line.count("Mehfil · Madhapur") == 1 and "Veg Dum Biryani ×1 ₹270 · Raita ×1 ₹40" in line


def test_the_branch_label_on_a_line_is_the_servers_own_and_changes_the_card_id():
    a, b = cards.order_card(_one_branch_view("Madhapur")), cards.order_card(_one_branch_view("Gachibowli"))
    assert a["lines"][0]["branch_label"] == "Madhapur" and b["lines"][0]["branch_label"] == "Gachibowli"
    assert a["card_id"] != b["card_id"]


def test_the_model_note_in_history_carries_the_branch_too():
    card = cards.order_card(_one_branch_view())
    out = cards.for_model([{"role": "assistant", "content": "Here you go.", cards.CARD_KEY: card}])
    assert "Mehfil · Madhapur" in out[0]["content"]


def test_a_plan_card_text_names_each_restaurant_and_branch():
    plan = {"plan_id": "p1", "label": "Best value", "grand_total": 500, "restaurants": [
        {"restaurant": "Mehfil", "branch_id": "b1", "branch_label": "Madhapur", "items": [{"name": "Biryani", "qty": 1, "line_total": 300}]}]}
    card = cards.plan_card(plan, {}, False, [], None)
    assert "Mehfil · Madhapur: Biryani ×1 ₹300" in cards.text(card)


def test_two_branches_with_the_same_name_and_label_stay_separate_in_the_text():
    view = _synthetic_view()
    for br in view["branches"]:
        br["branch_label"] = "Madhapur"                  # indistinguishable by words; only the branch id differs
    line = cards.text(cards.order_card(view))
    assert line.count("Paradise · Madhapur: Biryani") == 2
