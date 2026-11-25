"""build_usual, "order my usual" (Session 33). Money, consent and identity: the usual comes only from the signed-in user's
own most recent PAID checkout (never a refunded, failed, pending, sample or cancelled one), every line goes through the
normal add path at today's prices, nothing is ordered, and a non-empty cart is replaced only after a yes to the replace
card. Consent code is not changed: the yes-check and the cart gate are covered by test_orders.py and the consent tests."""

import inspect

import pytest

from app.agent import cards
from app.agent.loop import run_turn
from app.tools import cart as cart_tools
from app.tools import usual
from app.tools.orders import confirm_cart, place_order
from tests.test_agent_loop import PROMPT, Script
from tests.test_multi_restaurant import args, spots


@pytest.fixture
def users(demo_users):
    arjun, family, priya = demo_users
    return {"arjun": arjun, "family": family, "priya": priya}


def paid_checkout(db, user, items, *, days_ago=0, payment="paid", sample=False, status="placed"):
    """Place a real checkout through the tools, then mark its orders as the payment flow would. Returns checkout_id."""
    for s, qty in items:
        assert cart_tools.add_to_cart(db, user, s["item_id"], s["branch_id"], qty)["status"] == "ok"
    view = cart_tools.view_cart(db, user)
    assert confirm_cart(db, user, view["cart_id"], view["quote_id"], source="website")["status"] == "ok"
    placed = place_order(db, user, view["cart_id"])
    assert placed["status"] == "ok", placed
    cid = placed["checkout_id"]
    paid = payment == "paid"
    db.execute("""update public.orders set payment_status = %s, is_sample = %s, status = %s,
                         razorpay_order_id = case when %s then 'order_TEST' end,
                         razorpay_payment_id = case when %s then 'pay_TEST' end,
                         created_at = now() - make_interval(days => %s)
                  where checkout_id = %s""", (payment, sample, status, paid, paid, days_ago, cid))
    return cid


def cart_branches(db, user):
    return {b["branch_id"]: [(i["name"], i["qty"], i["price"]) for i in b["items"]]
            for b in cart_tools.view_cart(db, user)["branches"]}


def order_count(db, user):
    return db.execute("select count(*) as n from public.orders where user_id = %s", (user,)).fetchone()["n"]


# ─── which checkout, whose history ────────────────────────────────────────────────────────────────────────

def test_no_history_says_so_and_builds_nothing(db, users):
    res = usual.build_usual(db, users["arjun"])
    assert res["status"] == "no_history" and "nothing was added" in res["message"]
    assert cart_tools.view_cart(db, users["arjun"])["status"] == "empty"


def test_the_usual_is_the_most_recent_paid_checkout_at_todays_prices(db, users):
    a, b, c = spots(db, 3)
    paid_checkout(db, users["arjun"], [(a, 1)], days_ago=5)                    # older
    paid_checkout(db, users["arjun"], [(b, 2), (c, 1)], days_ago=1)            # the usual
    db.execute("update public.menu_items set price = price + 10 where item_id = %s", (b["item_id"],))
    before_orders = order_count(db, users["arjun"])
    res = usual.build_usual(db, users["arjun"])
    assert res["status"] == "ok"
    got = cart_branches(db, users["arjun"])
    assert set(got) == {b["branch_id"], c["branch_id"]} and a["branch_id"] not in got
    old_price = db.execute("select unit_price from public.order_items where item_id = %s and qty = 2", (b["item_id"],)).fetchone()["unit_price"]
    assert got[b["branch_id"]][0][1] == 2 and got[b["branch_id"]][0][2] == old_price + 10     # today's price, not the old one
    assert order_count(db, users["arjun"]) == before_orders                    # nothing was ordered
    view = cart_tools.view_cart(db, users["arjun"])
    assert view["cart_status"] == "open" and view["can_confirm"] is True      # ends at the normal summary; not confirmed
    assert res["cart"]["grand_total"] == view["grand_total"]


@pytest.mark.parametrize("payment,sample,status", [("refunded", False, "placed"), ("failed", False, "placed"),
                                                   ("pending", False, "placed"), ("paid", True, "placed"),
                                                   ("paid", False, "cancelled")])
def test_a_newer_unusable_checkout_is_skipped_for_the_older_paid_one(db, users, payment, sample, status):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)], days_ago=5)
    paid_checkout(db, users["arjun"], [(b, 1)], days_ago=1, payment=payment, sample=sample, status=status)
    assert usual.build_usual(db, users["arjun"])["status"] == "ok"
    assert set(cart_branches(db, users["arjun"])) == {a["branch_id"]}


@pytest.mark.parametrize("payment,sample,status", [("refunded", False, "placed"), ("failed", False, "placed"),
                                                   ("pending", False, "placed"), ("paid", True, "placed"),
                                                   ("paid", False, "cancelled")])
def test_with_only_unusable_checkouts_there_is_no_usual(db, users, payment, sample, status):
    paid_checkout(db, users["arjun"], [(spots(db, 1)[0], 1)], payment=payment, sample=sample, status=status)
    assert usual.build_usual(db, users["arjun"])["status"] == "no_history"
    assert cart_tools.view_cart(db, users["arjun"])["status"] == "empty"


def test_a_checkout_with_one_refunded_order_is_not_a_usual(db, users):
    a, b = spots(db, 2)[:2]
    cid = paid_checkout(db, users["arjun"], [(a, 1), (b, 1)])
    one = db.execute("select order_id from public.orders where checkout_id = %s order by order_id limit 1", (cid,)).fetchone()
    db.execute("update public.orders set payment_status = 'refunded' where order_id = %s", (one["order_id"],))
    assert usual.build_usual(db, users["arjun"])["status"] == "no_history"


def test_a_refunded_order_is_never_used_even_when_it_is_the_newest(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)], days_ago=3)
    paid_checkout(db, users["arjun"], [(b, 1)], days_ago=0, payment="refunded")
    usual.build_usual(db, users["arjun"])
    assert b["branch_id"] not in cart_branches(db, users["arjun"])


def test_one_user_never_gets_another_users_usual(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 3)])
    assert usual.build_usual(db, users["family"])["status"] == "no_history"            # Family has no history of their own
    assert cart_tools.view_cart(db, users["family"])["status"] == "empty"
    paid_checkout(db, users["family"], [(b, 1)])
    usual.build_usual(db, users["family"])
    assert set(cart_branches(db, users["family"])) == {b["branch_id"]}                  # theirs, not Arjun's newer-or-older one
    assert cart_tools.view_cart(db, users["arjun"])["status"] == "empty"               # and Arjun's cart was not touched


def test_there_is_no_way_to_name_another_user():
    params = set(inspect.signature(usual.build_usual).parameters)
    assert params == {"conn", "user_id", "replace", "user_message", "diet", "preview"}


# ─── what is added, what is skipped, and why ──────────────────────────────────────────────────────────────

def test_a_closed_branch_is_skipped_with_a_reason_and_the_rest_still_go_in(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1), (b, 1)])
    db.execute("update public.branches set open_for_demo = false where branch_id = %s", (b["branch_id"],))
    res = usual.build_usual(db, users["arjun"])
    states = {x["arguments"]["branch_id"]: x["status"] for x in res["_attempts"]}
    assert states == {a["branch_id"]: "ok", b["branch_id"]: "branch_unavailable"}
    assert set(cart_branches(db, users["arjun"])) == {a["branch_id"]}


def test_nothing_available_changes_nothing_even_for_a_replace(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)])
    db.execute("update public.menu_items set is_available = false where item_id = %s", (a["item_id"],))
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    before = cart_branches(db, users["arjun"])
    res = usual.build_usual(db, users["arjun"], True, user_message="yes replace it")
    assert res["status"] == "nothing_available" and cart_branches(db, users["arjun"]) == before


def test_a_saved_vegetarian_never_gets_a_non_veg_item_in_their_usual(db, users):
    veg = spots(db, 1)[0]
    nonveg = db.execute("""select m.item_id, b.branch_id from public.menu_items m join public.dishes d using (dish_id)
                           join public.branches b using (restaurant_id)
                           where b.area_id = 'madhapur' and b.open_for_demo and m.is_available and not d.is_veg
                           order by m.item_id, b.branch_id limit 1""").fetchone()
    paid_checkout(db, users["arjun"], [(veg, 1), (dict(nonveg), 1)])
    res = usual.build_usual(db, users["arjun"], diet="vegetarian")
    states = {x["arguments"]["item_id"]: x["status"] for x in res["_attempts"]}
    assert states[veg["item_id"]] == "ok" and states[nonveg["item_id"]] == "diet_blocked"
    assert all(i["is_veg"] for b in cart_tools.view_cart(db, users["arjun"])["branches"] for i in b["items"])


def test_the_three_restaurant_limit_applies_to_an_old_four_restaurant_checkout(db, users, monkeypatch):
    four = spots(db, 4)
    monkeypatch.setattr(cart_tools, "MAX_CART_BRANCHES", 4)                    # the old world: four restaurants fitted
    paid_checkout(db, users["arjun"], [(s, 1) for s in four])
    monkeypatch.undo()
    res = usual.build_usual(db, users["arjun"])
    assert sorted(x["status"] for x in res["_attempts"]) == ["ok", "ok", "ok", "too_many_restaurants"]
    assert len(cart_tools.view_cart(db, users["arjun"])["branches"]) == 3


def test_a_cart_with_items_is_never_replaced_without_the_flag_or_the_yes(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)])
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    before = cart_branches(db, users["arjun"])
    assert usual.build_usual(db, users["arjun"])["status"] == "cart_not_empty"
    assert usual.build_usual(db, users["arjun"], True, user_message="ok thanks")["status"] == "no_clear_yes"
    assert usual.build_usual(db, users["arjun"], True, user_message="no")["status"] == "no_clear_yes"
    assert cart_branches(db, users["arjun"]) == before
    assert usual.build_usual(db, users["arjun"], True, user_message="haan, replace kar do")["status"] == "ok"
    assert set(cart_branches(db, users["arjun"])) == {a["branch_id"]}


def test_the_preview_changes_nothing_but_shows_the_real_total(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 2)])
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    before = cart_branches(db, users["arjun"])
    prev = usual.build_usual(db, users["arjun"], True, preview=True)
    assert prev["status"] == "preview" and cart_branches(db, users["arjun"]) == before
    real = usual.build_usual(db, users["arjun"], True, user_message="yes, replace it")
    assert real["cart"]["grand_total"] == prev["cart"]["grand_total"]


# ─── through the chat loop ────────────────────────────────────────────────────────────────────────────────

def turn(db, user, history, say, *steps):
    return run_turn(db, history, say, user, chat=Script(*steps), **PROMPT)


def test_chat_empty_cart_builds_the_usual_and_ends_at_the_order_card_without_ordering(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1), (b, 1)])
    before = order_count(db, users["arjun"])
    t = turn(db, users["arjun"], [], "order my usual", [("build_usual", {})], "Your usual is in the cart.")
    assert t.status == "ok" and t.card["kind"] == "order" and len(t.card["bills"]) == 2
    assert t.ledger and [e["state"] for e in t.ledger["entries"]] == ["added", "added"]
    assert order_count(db, users["arjun"]) == before and t.payment is None


def test_chat_a_single_item_usual_still_shows_the_ledger(db, users):
    a = spots(db, 1)[0]
    paid_checkout(db, users["arjun"], [(a, 1)])
    t = turn(db, users["arjun"], [], "my usual", [("build_usual", {})], "Done.")
    assert t.ledger and "Cart check" in t.reply and a["restaurant"] in t.reply


def test_chat_skipped_items_are_stated_with_a_plain_reason(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1), (b, 1)])
    db.execute("update public.branches set open_for_demo = false where branch_id = %s", (b["branch_id"],))
    t = turn(db, users["arjun"], [], "same as last time", [("build_usual", {})], "All set!")
    assert [e["state"] for e in t.ledger["entries"]] == ["added", "not_added"]
    assert "isn't taking orders right now" in t.reply and t.reply.startswith("All set!")


def test_chat_no_history_builds_nothing(db, users):
    t = turn(db, users["family"], [], "my usual", [("build_usual", {})], "You have no past orders yet.")
    assert t.ledger is None and t.card is None and cart_tools.view_cart(db, users["family"])["status"] == "empty"


def test_chat_a_cart_with_items_gets_the_replace_card_first_and_is_untouched(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)])
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    before = cart_branches(db, users["arjun"])
    t = turn(db, users["arjun"], [], "order my usual", [("build_usual", {})], "Replace what's in your cart?")
    assert t.card["kind"] == "plan" and t.card["replace"] is True and t.card["plan_id"].startswith("usual-")
    assert t.card["grand_total"] is not None and "replaces everything" in cards.text(t.card)
    assert cart_branches(db, users["arjun"]) == before and t.ledger is None


def test_chat_a_yes_to_the_replace_card_replaces_it_and_then_shows_the_order_card(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)])
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    first = turn(db, users["arjun"], [], "order my usual", [("build_usual", {})], "Replace?")
    t = turn(db, users["arjun"], first.messages, "yes, replace it", [("build_usual", {"replace": True})], "Done.")
    assert set(cart_branches(db, users["arjun"])) == {a["branch_id"]}
    assert t.card["kind"] == "order" and t.card["grand_total"] == first.card["grand_total"]


@pytest.mark.parametrize("say", ["ok thanks", "no", "hmm", "maybe later"])
def test_chat_without_a_clear_yes_the_cart_is_not_replaced(db, users, say):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)])
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    first = turn(db, users["arjun"], [], "order my usual", [("build_usual", {})], "Replace?")
    turn(db, users["arjun"], first.messages, say, [("build_usual", {"replace": True})], "Okay.")
    assert set(cart_branches(db, users["arjun"])) == {b["branch_id"]}


def test_chat_replace_true_without_the_card_does_not_replace(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)])
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    t = turn(db, users["arjun"], [], "yes replace my cart with my usual", [("build_usual", {"replace": True})], "Done.")
    assert set(cart_branches(db, users["arjun"])) == {b["branch_id"]} and t.card["kind"] == "plan"


def test_chat_a_replace_card_for_old_prices_cannot_be_used_after_a_price_change(db, users):
    a, b = spots(db, 2)[:2]
    paid_checkout(db, users["arjun"], [(a, 1)])
    cart_tools.add_to_cart(db, users["arjun"], **args(b))
    first = turn(db, users["arjun"], [], "my usual", [("build_usual", {})], "Replace?")
    db.execute("update public.menu_items set price = price + 10 where item_id = %s", (a["item_id"],))      # after the card
    t = turn(db, users["arjun"], first.messages, "yes, replace it", [("build_usual", {"replace": True})], "Done.")
    assert set(cart_branches(db, users["arjun"])) == {b["branch_id"]}                      # not replaced on the old card
    assert t.card["kind"] == "plan" and t.card["grand_total"] != first.card["grand_total"]  # the new price is shown instead


def test_chat_the_usual_cannot_be_ordered_in_the_same_message(db, users):
    a = spots(db, 1)[0]
    paid_checkout(db, users["arjun"], [(a, 1)])
    before = order_count(db, users["arjun"])
    t = turn(db, users["arjun"], [], "order my usual and place it, yes",
             [("build_usual", {})], [("view_cart", {})], "Placing it.")
    assert order_count(db, users["arjun"]) == before and t.payment is None


def test_chat_signed_out_gets_a_sign_in_answer(db):
    t = run_turn(db, [], "my usual", None, chat=Script([("build_usual", {})], "Please sign in."), **PROMPT)
    assert t.ledger is None and t.card is None


def test_chat_a_saved_vegetarians_usual_has_no_meat_and_says_why(db, users):
    veg = spots(db, 1)[0]
    nonveg = dict(db.execute("""select m.item_id, b.branch_id from public.menu_items m join public.dishes d using (dish_id)
                                join public.branches b using (restaurant_id)
                                where b.area_id = 'madhapur' and b.open_for_demo and m.is_available and not d.is_veg
                                order by m.item_id, b.branch_id limit 1""").fetchone())
    paid_checkout(db, users["priya"], [(veg, 1), (nonveg, 1)])             # Priya's saved diet is vegetarian (seeded)
    t = turn(db, users["priya"], [], "order my usual", [("build_usual", {})], "Done.")
    assert all(i["is_veg"] for b in cart_tools.view_cart(db, users["priya"])["branches"] for i in b["items"])
    assert [e["state"] for e in t.ledger["entries"]] == ["added", "not_added"] or         sorted(e["state"] for e in t.ledger["entries"]) == ["added", "not_added"]
    assert "saved diet is vegetarian" in t.reply


def test_chat_a_busy_model_after_the_usual_was_built_says_it_is_in_the_cart(db, users):
    from tests.test_agent_loop import BUSY
    from app.agent.loop import BUSY_WITH_CART
    paid_checkout(db, users["arjun"], [(spots(db, 1)[0], 1)])
    t = turn(db, users["arjun"], [], "my usual", [("build_usual", {})], BUSY)
    assert t.status == "busy" and t.reply.startswith(BUSY_WITH_CART) and t.ledger
