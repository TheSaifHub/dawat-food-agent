"""build_usual (Session 33): "order my usual" = the items of the user's most recent PAID checkout, put in their cart.

What it does and does not do (Saif, Session 33):
  · history: ONLY the signed-in user's own orders (every query carries user_id; no argument can name another user);
  · which checkout: the most recent one whose orders are ALL paid, not sample/demo orders and not cancelled. A newer
    checkout with a failed, pending or refunded order is skipped, never used; so is any checkout of sample orders;
  · each line goes through cart.add_to_cart (the normal add path: range, open branch, availability, quantity limit,
    the 3-restaurant limit), at TODAY'S price. Old prices are never reused;
  · a line that can't be added (gone, closed, too far, over the limit, or non-veg for a saved vegetarian) is listed
    with a fixed plain reason and the rest still go in;
  · it never orders anything and never confirms: it ends at the normal order card, and the yes comes after it;
  · a cart that already has items is replaced only after the user's yes to the replace card (checked by the agent
    wrapper and again here, as for plans). If nothing at all could be added, the old cart is left exactly as it was;
  · no paid history: it says so and builds nothing.
"""

import uuid

from psycopg import Connection, Rollback

from app.tools import cart as cart_tools
from app.tools.consent import REPLACE_YES, consent
from app.tools.preferences import VEG_DIETS


def latest_paid_checkout(conn: Connection, user_id: uuid.UUID) -> dict | None:
    """The user's most recent usable checkout and its lines, or None. Scoped to the user in both queries."""
    head = conn.execute("""
        select checkout_id, min(created_at) as placed_at from public.orders where user_id = %s
        group by checkout_id
        having bool_and(payment_status = 'paid') and not bool_or(is_sample) and not bool_or(status = 'cancelled')
        order by placed_at desc, checkout_id limit 1""", (user_id,)).fetchone()
    if head is None:
        return None
    rows = conn.execute("""
        select o.branch_id, oi.item_id, oi.dish_name, oi.qty, oi.is_veg, r.name as restaurant
        from public.orders o join public.order_items oi using (order_id)
             join public.branches b on b.branch_id = o.branch_id join public.restaurants r using (restaurant_id)
        where o.user_id = %s and o.checkout_id = %s order by r.name, o.branch_id, oi.dish_name""",
                        (user_id, head["checkout_id"])).fetchall()
    return {"checkout_id": str(head["checkout_id"]), "placed_at": head["placed_at"].isoformat(),
            "lines": [dict(r) for r in rows]}


def _has_items(view: dict) -> bool:
    return bool(view.get("branches") or view.get("unavailable"))


def build_usual(conn: Connection, user_id: uuid.UUID, replace: bool = False, *, user_message: str | None = None,
                diet=None, preview: bool = False) -> dict:
    """preview=True does everything in a savepoint that is then rolled back: the same code path, so the replace card
    shows the real new total, but nothing is saved."""
    if not isinstance(replace, bool):
        return {"status": "invalid_input", "message": "replace must be true or false"}
    found = latest_paid_checkout(conn, user_id)
    if found is None:
        return {"status": "no_history",
                "message": "The user has no paid past order to repeat, so nothing was added. Say so plainly and offer "
                           "to help them order something now."}
    current = cart_tools.view_cart(conn, user_id)
    occupied = _has_items(current)
    if occupied and not replace and not preview:
        return {"status": "cart_not_empty", "cart": current, "checkout_id": found["checkout_id"],
                "message": "The cart already has items. Ask whether to replace them with the usual; call again with "
                           "replace=true only after the user says yes."}
    if occupied and replace and not preview:
        said = consent(user_message, also_yes=REPLACE_YES)               # the same second layer as add_plan_to_cart
        if said["consent"] != "yes":
            return {"status": "no_clear_yes", "consent": said, "cart": current,
                    "message": ("The user said no or asked to wait. The cart was left as it is; ask what they'd like "
                                "to do." if said["consent"] == "no" else
                                "The user's latest message isn't a clear yes to replacing the cart. Nothing was "
                                "changed. Ask again.")}

    veg_only = diet in VEG_DIETS
    out: dict = {}
    with conn.transaction() as tx:                                       # a savepoint: all of it, or none of it
        if occupied:
            cart = cart_tools._active_cart(conn, user_id)
            cart_tools.reopen(conn, cart["cart_id"])
            conn.execute("delete from public.cart_items where cart_id = %s", (cart["cart_id"],))
        attempts = []
        for ln in found["lines"]:
            if veg_only and not ln["is_veg"]:
                status = "diet_blocked"
            else:
                status = cart_tools.add_to_cart(conn, user_id, ln["item_id"], ln["branch_id"], ln["qty"])["status"]
            attempts.append({"arguments": {"item_id": ln["item_id"], "branch_id": ln["branch_id"], "qty": ln["qty"]},
                             "status": status})
        added = sum(1 for a in attempts if a["status"] == "ok")
        if added == 0:                                                   # nothing could be repeated: change nothing
            out = {"status": "nothing_available", "checkout_id": found["checkout_id"], "_attempts": attempts,
                   "message": "None of the usual's items can be added right now, so the cart was left exactly as it "
                              "was. Say so plainly."}
            raise Rollback(tx)
        view = cart_tools.view_cart(conn, user_id)
        out = {"status": "ok", "checkout_id": found["checkout_id"], "placed_at": found["placed_at"], "cart": view,
               "_attempts": attempts,
               "message": "The usual is in the cart at today's prices (not the old ones). Some items may have been "
                          "skipped: the app lists them. Quote the cart's grand_total exactly, ask for a clear yes, and "
                          "only then confirm_cart with the cart's quote_id."}
        if preview:
            raise Rollback(tx)
    if out["status"] == "ok" and preview:
        out["status"] = "preview"
    return out
