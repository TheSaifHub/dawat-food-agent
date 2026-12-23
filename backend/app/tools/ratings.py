"""Real dish ratings (v1.1 feature 2B, D-117). Stars only, from people who received the dish; nothing is ever seeded.

Per DISH across all of Dawat, never per restaurant or branch (Saif): restaurant names are real, so a score beside one would
look like a real review. The average is computed from the rows on every read and never stored, so it cannot drift and a
deleted account's stars leave it at once. Demo accounts can't rate, and are left out of the average as well.
ONE rating per person (Saif, 2026-12-23): of all the orders on which someone rated a dish, only their latest order counts, so
nobody can lift or sink a score by ordering again. Every rating stays stored, and `count` is a number of PEOPLE.

Rules (checked here, and again by the trigger of migration 0020): only the owner of a delivered, paid, non-sample order; 1 to
5; once per dish per order; one edit within 24 hours, then locked. The order row is locked first, so two requests at once are
answered one after the other. First rating and edit are two different calls on purpose: two first ratings that race can never
turn into "a rating and its one edit".

Off unless DISH_RATINGS=1, and silent while migration 0020 is not applied: the menu and the order then look exactly as before.
Only the website/app routes use this. Dawat AI and the MCP server never see a rating.
"""

import uuid

from psycopg import Connection

from app import config
from app.tools import tracking
from app.tools.orders import NOT_FOUND, _uuid

EDIT_HOURS = 24
_table_seen = False


def table_exists(conn: Connection) -> bool:
    return conn.execute("select to_regclass('public.dish_ratings') is not null as ok").fetchone()["ok"]


def available(conn: Connection) -> bool:
    """The switch is on AND migration 0020 is there (looked up until it is found once, then remembered)."""
    global _table_seen
    if not config.DISH_RATINGS:
        return False
    if not _table_seen:
        _table_seen = table_exists(conn)
    return _table_seen


def _view(row: dict) -> dict:
    return {"stars": row["stars"], "can_edit": row["can_edit"], "edit_until": row["edit_until"].isoformat()}


# clock_timestamp(), not now(): a request that waited for a lock is judged by the time it really runs.
_ROW = f"""stars, edits = 0 and clock_timestamp() < created_at + interval '{EDIT_HOURS} hours' as can_edit,
           created_at + interval '{EDIT_HOURS} hours' as edit_until"""


def rate_dish(conn: Connection, user_id: uuid.UUID, order_id: str, item_id: str, stars: int, *, edit: bool) -> dict:
    """Give one dish of the user's own delivered order its stars (`edit` False), or change them once (`edit` True)."""
    if isinstance(stars, bool) or not isinstance(stars, int) or not 1 <= stars <= 5:
        return {"status": "invalid_input", "message": "Stars must be a whole number from 1 to 5."}
    if not available(conn):
        return {"status": "ratings_unavailable", "message": "Ratings aren't available right now. Nothing was saved."}
    oid = _uuid(order_id)
    if oid is None:
        return NOT_FOUND
    tracking.advance(conn, user_id, oid)                 # the order's status is a clock that is written when read
    o = conn.execute("""select o.status, o.payment_status, o.is_sample, (u.is_demo or u.demo_persona is not null) as demo
                        from public.orders o join public.users u using (user_id)
                        where o.order_id = %s and o.user_id = %s for update of o""", (oid, user_id)).fetchone()
    if o is None:
        return NOT_FOUND
    if o["demo"]:
        return {"status": "demo_account", "message": "Demo accounts can't rate dishes."}
    if o["status"] != "delivered" or o["payment_status"] != "paid" or o["is_sample"]:
        return {"status": "not_delivered", "message": "You can rate a dish after its order is delivered."}
    dish = conn.execute("""select m.dish_id from public.order_items i join public.menu_items m using (item_id)
                           where i.order_id = %s and i.item_id = %s""", (oid, item_id)).fetchone()
    if dish is None:
        return {"status": "unknown_item", "message": "That dish isn't on this order."}

    def current():
        return conn.execute(f"select {_ROW} from public.dish_ratings where order_id = %s and dish_id = %s",
                            (oid, dish["dish_id"])).fetchone()

    def answer(status, row, **extra):
        return {"status": status, "item_id": item_id, "rating": _view(row), **extra}

    row = current()
    if edit and row is None:
        return {"status": "not_rated", "message": "You haven't rated this dish yet."}
    if row is not None and row["stars"] == stars:        # a double tap or a retry: nothing changes, no edit is used up
        return answer("ok", row, repeat=True)
    if not edit and row is not None:
        return answer("already_rated", row, message="You have already rated this dish on this order.")
    if edit and not row["can_edit"]:
        return answer("rating_locked", row, message="This rating is locked. It can be changed once, within 24 hours.")
    if edit:
        conn.execute("update public.dish_ratings set stars = %s where order_id = %s and dish_id = %s", (stars, oid, dish["dish_id"]))
    else:
        conn.execute("insert into public.dish_ratings (user_id, order_id, dish_id, stars) values (%s, %s, %s, %s)",
                     (user_id, oid, dish["dish_id"], stars))
    return answer("ok", current(), repeat=False)


def add_to_order(conn: Connection, user_id: uuid.UUID, order: dict) -> dict:
    """The order page's answer (track_order), plus `can_rate: true` and each item's `my_rating` (or null). Unchanged unless
    this user can rate this order."""
    if (order.get("status") != "ok" or order["order_status"] != "delivered" or order["payment_status"] != "paid"
            or order["is_sample"] or not available(conn)):
        return order
    if conn.execute("select 1 from public.users where user_id = %s and (is_demo or demo_persona is not null)", (user_id,)).fetchone():
        return order
    mine = {r["item_id"]: _view(r) for r in conn.execute(f"""
        select i.item_id, r.* from public.order_items i join public.menu_items m using (item_id)
        join (select order_id, dish_id, {_ROW} from public.dish_ratings where order_id = %s and user_id = %s) r
          on r.order_id = i.order_id and r.dish_id = m.dish_id""", (order["order_id"], user_id)).fetchall()}
    return {**order, "can_rate": True, "items": [{**i, "my_rating": mine.get(i["item_id"])} for i in order["items"]]}


def add_to_menu(conn: Connection, menu: dict) -> dict:
    """A menu answer (get_menu), plus `ratings_on: true` and each dish's `rating`: {average, count}, count = people who rated
    it. No ratings yet is {average: null, count: 0}, never a made-up number."""
    if menu.get("status") != "ok" or not available(conn):
        return menu
    dish = {i["item_id"]: i["item_id"].rsplit("__", 1)[1] for i in menu["items"]}      # item_id = restaurant_id__dish_id (0001)
    scores = {r["dish_id"]: {"average": float(r["average"]), "count": r["count"]} for r in conn.execute("""
        select latest.dish_id, round(avg(latest.stars), 1) as average, count(*) as count
        from (select distinct on (r.dish_id, r.user_id) r.dish_id, r.stars
              from public.dish_ratings r join public.users u on u.user_id = r.user_id join public.orders o on o.order_id = r.order_id
              where r.dish_id = any(%s) and not u.is_demo and u.demo_persona is null
              order by r.dish_id, r.user_id, o.created_at desc, o.order_no desc) latest
        group by latest.dish_id""", (list(dish.values()),)).fetchall()}
    return {**menu, "ratings_on": True,
            "items": [{**i, "rating": scores.get(dish[i["item_id"]], {"average": None, "count": 0})} for i in menu["items"]]}
