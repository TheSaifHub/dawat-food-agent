"""Real dish ratings (v1.1 feature 2B, D-117). Identity code and a public number: full rigour. Local database only.

Pinned here: who may rate and when; once per dish per order; one edit within 24 hours; the database refuses the same things on
its own; two requests at once (real connections); the score is per DISH across restaurants, never stored, without demo accounts;
deleting an account takes its stars away; off (or before migration 0020) every answer is exactly the v1.0 one; nothing seeds a
rating; Dawat AI never sees one. Planted-bug run: mutants_ratings.py."""

import threading
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from app import config
from app.db import CONNECT_KWARGS
from app.tools import ratings
from app.tools.account import delete_account, leftovers
from app.tools.cart import add_to_cart, set_delivery
from app.tools.menu import get_menu
from app.tools.orders import place_order, track_order
from app.tools.ratings import add_to_menu, add_to_order, rate_dish
from app.tools.users import ensure_user
from tests.test_api_routes import as_user, call  # noqa: F401 (as_user: fixture by name)
from tests.test_orders import confirm, item, users  # noqa: F401 (fixtures by name)

ROOT = Path(__file__).resolve().parents[2]
DISH = "Chicken Dum Biryani"


@pytest.fixture(autouse=True)
def switched_on(monkeypatch):
    monkeypatch.setattr(config, "DISH_RATINGS", True)
    monkeypatch.setattr(ratings, "_table_seen", False)


def order_now(conn, user, *items, paid=True):
    """A real cart → confirm → place, for `items` of one restaurant. Returns the order id."""
    for i in items:
        assert add_to_cart(conn, user, *i)["status"] == "ok"
    shown = confirm(conn, user)
    pay = {"order_id": f"order_{uuid.uuid4().hex[:10]}", "payment_id": f"pay_{uuid.uuid4().hex[:10]}"} if paid else None
    return place_order(conn, user, shown["cart_id"], payment=pay)["orders"][0]["order_id"]


def age(conn, order_id, seconds):
    conn.execute("update public.orders set created_at = now() - make_interval(secs => %s) where order_id = %s", (seconds, order_id))
    conn.execute("""update public.order_status_events e set created_at = o.created_at from public.orders o
                    where e.order_id = o.order_id and o.order_id = %s and e.status = 'placed'""", (order_id,))     # its "placed" moment too


def deliver(conn, user, *items):
    oid = order_now(conn, user, *items)
    age(conn, oid, 400)                                   # delivered at 360 s
    return oid


def rate(conn, user, oid, item_id, stars, edit=False):
    return rate_dish(conn, user, oid, item_id, stars, edit=edit)


def rows(conn, oid):
    return conn.execute("select * from public.dish_ratings where order_id = %s order by dish_id", (oid,)).fetchall()


def rating_age(conn, oid, interval):
    """Move a rating into the past. The guard forbids it, so it is off for this one statement (rolled back with the test)."""
    conn.execute("alter table public.dish_ratings disable trigger dish_ratings_guard")
    conn.execute("update public.dish_ratings set created_at = clock_timestamp() - %s::interval where order_id = %s", (interval, oid))
    conn.execute("alter table public.dish_ratings enable trigger dish_ratings_guard")


@pytest.fixture
def biryani(db):
    return item(db, "Hi-Tech Bawarchi", DISH, "madhapur")


@pytest.fixture
def other_dish(db, biryani):
    """Another dish of the same branch."""
    r = db.execute("""select item_id from public.menu_items where restaurant_id = split_part(%s, '__', 1) and item_id <> %s
                      and is_available order by price, item_id limit 1""", (biryani[0], biryani[0])).fetchone()
    return r["item_id"], biryani[1]


@pytest.fixture
def people(db, users):  # noqa: F811
    db.execute("update public.users set is_demo = false")
    return users


@pytest.fixture
def me(people):
    return people["priya"]


@pytest.fixture
def order(db, me, biryani):
    return deliver(db, me, biryani)


# ═══ rating once ═════════════════════════════════════════════════════════════════════════════════════════════
def test_the_owner_rates_a_dish_of_a_delivered_order(db, me, order, biryani):
    res = rate(db, me, order, biryani[0], 4)
    assert res["status"] == "ok" and res["repeat"] is False and res["item_id"] == biryani[0]
    assert res["rating"]["stars"] == 4 and res["rating"]["can_edit"] is True
    (r,) = rows(db, order)
    assert (r["user_id"], r["stars"], r["edits"], r["edited_at"]) == (me, 4, 0, None)
    assert r["dish_id"] == biryani[0].rsplit("__", 1)[1]


@pytest.mark.parametrize("stars", [1, 2, 3, 4, 5])
def test_every_star_from_1_to_5_is_accepted(db, me, order, biryani, stars):
    assert rate(db, me, order, biryani[0], stars)["rating"]["stars"] == stars


@pytest.mark.parametrize("stars", [0, 6, -1, 4.5, 4.0, "4", None, True])
def test_anything_else_is_refused(db, me, order, biryani, stars):
    assert rate(db, me, order, biryani[0], stars)["status"] == "invalid_input" and not rows(db, order)


def test_a_second_first_rating_is_refused_and_a_repeat_is_harmless(db, me, order, biryani):
    rate(db, me, order, biryani[0], 4)
    again = rate(db, me, order, biryani[0], 4)
    assert again["status"] == "ok" and again["repeat"] is True and again["rating"]["can_edit"] is True
    other = rate(db, me, order, biryani[0], 1)
    assert other["status"] == "already_rated" and other["rating"]["stars"] == 4
    assert [(r["stars"], r["edits"]) for r in rows(db, order)] == [(4, 0)]


def test_two_dishes_of_one_order_and_the_same_dish_on_a_new_order_are_separate(db, me, biryani, other_dish):
    first = deliver(db, me, biryani, other_dish)
    assert rate(db, me, first, biryani[0], 5)["status"] == "ok" and rate(db, me, first, other_dish[0], 2)["status"] == "ok"
    second = deliver(db, me, biryani)
    assert rate(db, me, second, biryani[0], 3)["status"] == "ok"
    assert len(rows(db, first)) == 2 and len(rows(db, second)) == 1


# ═══ who, and when ═══════════════════════════════════════════════════════════════════════════════════════════
def test_another_users_order_looks_missing(db, people, order, biryani):
    assert rate(db, people["arjun"], order, biryani[0], 1)["status"] == "not_found" and not rows(db, order)
    rate(db, people["priya"], order, biryani[0], 5)
    assert rate(db, people["arjun"], order, biryani[0], 1, edit=True)["status"] == "not_found"
    assert rows(db, order)[0]["stars"] == 5


@pytest.mark.parametrize("seconds", [0, 100, 200, 250, 340])
def test_not_before_it_is_delivered(db, me, biryani, seconds):
    oid = order_now(db, me, biryani)
    age(db, oid, seconds)
    assert rate(db, me, oid, biryani[0], 5)["status"] == "not_delivered" and not rows(db, oid)


def test_the_first_request_after_delivery_works_without_opening_the_order_first(db, me, biryani):
    oid = deliver(db, me, biryani)
    assert db.execute("select status from public.orders where order_id = %s", (oid,)).fetchone()["status"] == "placed"
    assert rate(db, me, oid, biryani[0], 5)["status"] == "ok"


# ("delivered" but unpaid or refunded can't exist: orders_progress_needs_payment, 0013)
@pytest.mark.parametrize("change", ["is_sample = true, status = 'delivered'", "payment_status = 'pending', created_at = now() - interval '1 hour'",
                                    "payment_status = 'refunded', status = 'cancelled'"])
def test_sample_unpaid_cancelled_and_refunded_orders_cannot_be_rated(db, me, biryani, change):
    oid = order_now(db, me, biryani)
    db.execute(f"update public.orders set {change} where order_id = %s", (oid,))
    assert rate(db, me, oid, biryani[0], 5)["status"] == "not_delivered" and not rows(db, oid)


@pytest.mark.parametrize("change", ["is_demo = true", "demo_persona = 'priya'"])
def test_demo_accounts_cannot_rate_and_are_not_offered_it(db, me, order, biryani, change):
    db.execute(f"update public.users set {change} where user_id = %s", (me,))
    assert rate(db, me, order, biryani[0], 5)["status"] == "demo_account" and not rows(db, order)
    seen = track_order(db, me, order)
    assert seen["order_status"] == "delivered" and add_to_order(db, me, seen) == seen


def test_only_a_dish_of_that_order(db, me, order, other_dish):
    for bad in (other_dish[0], "nope", ""):
        assert rate(db, me, order, bad, 5)["status"] == "unknown_item"
    assert not rows(db, order)


@pytest.mark.parametrize("oid", ["nope", "DW1001", str(uuid.uuid4()), None])
def test_an_unknown_order_is_not_found(db, me, biryani, oid):
    assert rate(db, me, oid, biryani[0], 5)["status"] == "not_found"


# ═══ one edit within 24 hours ════════════════════════════════════════════════════════════════════════════════
def test_one_edit_then_locked(db, me, order, biryani):
    rate(db, me, order, biryani[0], 4)
    res = rate(db, me, order, biryani[0], 2, edit=True)
    assert res["status"] == "ok" and res["rating"]["stars"] == 2 and res["rating"]["can_edit"] is False
    (r,) = rows(db, order)
    assert (r["stars"], r["edits"]) == (2, 1) and r["edited_at"] is not None
    res = rate(db, me, order, biryani[0], 5, edit=True)
    assert res["status"] == "rating_locked" and res["rating"]["stars"] == 2 and rows(db, order)[0]["stars"] == 2


def test_saving_the_same_stars_again_does_not_use_up_the_edit(db, me, order, biryani):
    rate(db, me, order, biryani[0], 4)
    assert rate(db, me, order, biryani[0], 4, edit=True)["repeat"] is True
    assert rate(db, me, order, biryani[0], 3, edit=True)["status"] == "ok"


def test_an_edit_needs_a_rating(db, me, order, biryani):
    assert rate(db, me, order, biryani[0], 4, edit=True)["status"] == "not_rated" and not rows(db, order)


def test_the_window_is_24_hours_from_the_first_rating(db, me, order, biryani):
    rate(db, me, order, biryani[0], 4)
    rating_age(db, order, "23 hours 59 minutes")
    assert add_to_order(db, me, track_order(db, me, order))["items"][0]["my_rating"]["can_edit"] is True
    rating_age(db, order, "24 hours 1 second")
    assert add_to_order(db, me, track_order(db, me, order))["items"][0]["my_rating"]["can_edit"] is False
    assert rate(db, me, order, biryani[0], 1, edit=True)["status"] == "rating_locked" and rows(db, order)[0]["stars"] == 4
    rating_age(db, order, "23 hours 59 minutes")
    assert rate(db, me, order, biryani[0], 1, edit=True)["status"] == "ok"


# ═══ the database on its own ═════════════════════════════════════════════════════════════════════════════════
INSERT = "insert into public.dish_ratings (user_id, order_id, dish_id, stars) values (%s, %s, %s, %s)"


def refused(db, sql, params=(), error=errors.CheckViolation):
    with pytest.raises(error):
        with db.transaction():
            db.execute(sql, params)


@pytest.fixture
def done(db, me, order):
    """A delivered order whose delivery is already written."""
    assert track_order(db, me, order)["order_status"] == "delivered"
    return order


def test_the_database_refuses_a_wrong_insert(db, people, me, done, biryani, other_dish):
    dish, wrong = biryani[0].rsplit("__", 1)[1], other_dish[0].rsplit("__", 1)[1]
    refused(db, INSERT, (people["arjun"], done, dish, 5))                                # not their order
    refused(db, INSERT, (me, done, wrong, 5))                                            # not on the order
    for stars in (0, 6):
        refused(db, INSERT, (me, done, dish, stars))
    for change, back in (("status = 'on_the_way'", "status = 'delivered'"), ("status = 'cancelled', payment_status = 'refunded'", "status = 'delivered', payment_status = 'paid'"),
                         ("is_sample = true", "is_sample = false")):
        db.execute(f"update public.orders set {change} where order_id = %s", (done,))
        refused(db, INSERT, (me, done, dish, 5))
        db.execute(f"update public.orders set {back} where order_id = %s", (done,))
    for change, back in (("is_demo = true", "is_demo = false"), ("demo_persona = 'priya'", "demo_persona = null")):
        db.execute(f"update public.users set {change} where user_id = %s", (me,))
        refused(db, INSERT, (me, done, dish, 5))
        db.execute(f"update public.users set {back} where user_id = %s", (me,))
    db.execute(INSERT, (me, done, dish, 5))                                              # the control: the right one goes in
    refused(db, INSERT, (me, done, dish, 5), errors.UniqueViolation)


def test_the_database_sets_the_clock_and_the_edit_count_itself(db, me, done, biryani):
    db.execute("""insert into public.dish_ratings (user_id, order_id, dish_id, stars, edits, edited_at, created_at)
                  values (%s, %s, %s, 5, 1, now(), now() + interval '9 days')""", (me, done, biryani[0].rsplit("__", 1)[1]))
    (r,) = rows(db, done)
    assert r["edits"] == 0 and r["edited_at"] is None
    assert db.execute("select %s <= now() as ok", (r["created_at"],)).fetchone()["ok"]


def test_the_database_allows_one_edit_of_the_stars_only(db, people, me, done, biryani, other_dish):
    rate(db, me, done, biryani[0], 4)
    up = "update public.dish_ratings set {} where order_id = %s"
    for change in ("created_at = now() + interval '1 day'", f"user_id = '{people['arjun']}'",
                   f"dish_id = '{other_dish[0].rsplit('__', 1)[1]}'", "rating_id = gen_random_uuid()"):
        refused(db, up.format(change), (done,))
    rating_age(db, done, "24 hours 1 second")
    refused(db, up.format("stars = 1"), (done,))
    rating_age(db, done, "1 hour")
    db.execute(up.format("stars = 1, edits = 0"), (done,))                               # the count can't be held at 0
    assert rows(db, done)[0]["edits"] == 1
    refused(db, up.format("stars = 2"), (done,))
    refused(db, up.format("stars = 2, edits = 0, edited_at = null"), (done,))


def test_a_rating_cannot_be_removed_to_rate_again(db, people, me, done, biryani):
    rate(db, me, done, biryani[0], 4)
    refused(db, "delete from public.dish_ratings where order_id = %s", (done,))
    with db.transaction():
        db.execute("select set_config('dawat.deleting_account', %s, true)", (str(people["arjun"]),))
        refused(db, "delete from public.dish_ratings where order_id = %s", (done,))      # someone else's allowance
    assert len(rows(db, done)) == 1


def test_the_table_is_closed_to_the_browser_roles(db):
    r = db.execute("select relrowsecurity as on from pg_class where oid = 'public.dish_ratings'::regclass").fetchone()
    grants = db.execute("""select count(*) as n from information_schema.role_table_grants
                           where table_name = 'dish_ratings' and grantee in ('anon', 'authenticated')""").fetchone()
    assert r["on"] is True and grants["n"] == 0


# ═══ the score ═══════════════════════════════════════════════════════════════════════════════════════════════
def score(db, branch_id, item_id):
    menu = add_to_menu(db, get_menu(db, branch_id))
    assert menu["ratings_on"] is True
    return next(i["rating"] for i in menu["items"] if i["item_id"] == item_id)


def test_no_ratings_is_null_and_zero_never_a_number(db, biryani):
    menu = add_to_menu(db, get_menu(db, biryani[1]))
    assert menu["items"] and all(i["rating"] == {"average": None, "count": 0} for i in menu["items"])


def test_the_score_is_the_dishs_across_restaurants_and_no_other_dish_changes(db, people, biryani):
    elsewhere = db.execute("""select m.item_id, b.branch_id from public.menu_items m join public.dishes d using (dish_id)
        join public.branches b using (restaurant_id) where d.name = %s and b.open_for_demo and b.area_id = 'madhapur' and m.is_available
        and m.item_id <> %s order by b.branch_id limit 1""", (DISH, biryani[0])).fetchone()
    there = (elsewhere["item_id"], elsewhere["branch_id"])
    assert there[0].split("__")[0] != biryani[0].split("__")[0]
    for who, where, stars in (("priya", biryani, 5), ("arjun", there, 4), ("family", there, 4)):
        assert rate(db, people[who], deliver(db, people[who], where), where[0], stars)["status"] == "ok"
    assert score(db, biryani[1], biryani[0]) == score(db, there[1], there[0]) == {"average": 4.3, "count": 3}      # 13 / 3
    assert sum(i["rating"]["count"] for i in add_to_menu(db, get_menu(db, biryani[1]))["items"]) == 3
    assert "rating" not in str(get_menu(db, biryani[1])["restaurant"])


def rated_orders(db, user, dish, *stars):
    """One delivered order per star given, oldest first, a day apart, each rated."""
    out = []
    for i, n in enumerate(stars):
        out.append(oid := deliver(db, user, dish))
        assert rate(db, user, oid, dish[0], n)["status"] == "ok"
        age(db, oid, 86400 * (len(stars) - i))
    return out


def test_one_person_counts_once_with_the_stars_of_their_latest_order(db, me, biryani):
    """Saif's phone check (2026-12-23): 5 stars, then 3 on a later order, must show 3.0 (1), not 4.0 (2)."""
    old, new = rated_orders(db, me, biryani, 5, 3)
    assert score(db, biryani[1], biryani[0]) == {"average": 3.0, "count": 1}
    assert [r["stars"] for o in (old, new) for r in rows(db, o)] == [5, 3]                # both stay stored
    page = add_to_order(db, me, track_order(db, me, old))
    assert page["can_rate"] and page["items"][0]["my_rating"]["stars"] == 5               # and the old order still shows its own


def test_the_latest_order_counts_even_if_an_older_one_is_rated_after_it(db, me, biryani):
    old, new = deliver(db, me, biryani), deliver(db, me, biryani)
    age(db, old, 90000)
    rate(db, me, new, biryani[0], 3)
    assert rate(db, me, old, biryani[0], 5)["status"] == "ok"
    assert score(db, biryani[1], biryani[0]) == {"average": 3.0, "count": 1}


def test_a_latest_order_without_a_rating_changes_nothing(db, me, biryani):
    rated_orders(db, me, biryani, 4)
    deliver(db, me, biryani)
    assert score(db, biryani[1], biryani[0]) == {"average": 4.0, "count": 1}


def test_orders_of_the_same_moment_are_settled_by_the_order_number(db, me, biryani):
    first, second = deliver(db, me, biryani), deliver(db, me, biryani)                    # same clock inside one transaction
    rate(db, me, second, biryani[0], 2)
    rate(db, me, first, biryani[0], 5)
    assert score(db, biryani[1], biryani[0]) == {"average": 2.0, "count": 1}


def test_an_edit_counts_on_the_latest_order_and_not_on_an_older_one(db, me, biryani):
    old, new = rated_orders(db, me, biryani, 5, 3)
    assert rate(db, me, old, biryani[0], 1, edit=True)["status"] == "ok" and rows(db, old)[0]["stars"] == 1
    assert score(db, biryani[1], biryani[0]) == {"average": 3.0, "count": 1}
    assert rate(db, me, new, biryani[0], 4, edit=True)["status"] == "ok"
    assert score(db, biryani[1], biryani[0]) == {"average": 4.0, "count": 1}


def test_two_people_weigh_the_same_however_often_they_order(db, people, me, biryani):
    rated_orders(db, me, biryani, 1, 1, 1, 5)
    rated_orders(db, people["arjun"], biryani, 5, 2)
    assert score(db, biryani[1], biryani[0]) == {"average": 3.5, "count": 2}              # (5 + 2) / 2


def test_one_persons_dishes_are_scored_apart(db, me, biryani, other_dish):
    old = deliver(db, me, biryani, other_dish)
    rate(db, me, old, biryani[0], 5)
    rate(db, me, old, other_dish[0], 4)
    age(db, old, 90000)
    rate(db, me, deliver(db, me, biryani), biryani[0], 2)
    assert score(db, biryani[1], biryani[0]) == {"average": 2.0, "count": 1}
    assert score(db, biryani[1], other_dish[0]) == {"average": 4.0, "count": 1}           # the older order is the latest with THIS dish


def test_deleting_an_account_with_several_ratings_removes_that_one_person(db, people, me, biryani):
    mine = rated_orders(db, me, biryani, 5, 1)
    rated_orders(db, people["arjun"], biryani, 1, 4)
    assert score(db, biryani[1], biryani[0]) == {"average": 2.5, "count": 2}
    assert delete_account(db, me, "DELETE", Admin(db))["status"] == "deleted"
    assert not [r for o in mine for r in rows(db, o)]
    assert score(db, biryani[1], biryani[0]) == {"average": 4.0, "count": 1}
    assert delete_account(db, people["arjun"], "DELETE", Admin(db))["status"] == "deleted"
    assert score(db, biryani[1], biryani[0]) == {"average": None, "count": 0}


def test_the_average_has_one_decimal_rounded_half_up_and_follows_an_edit(db, people, biryani):
    uid = uuid.uuid4()                                                                    # a fourth person, for a .25
    db.execute("insert into auth.users (id) values (%s)", (uid,))
    ensure_user(db, uid, "Fourth Tester")
    set_delivery(db, uid, area="Madhapur")
    who = [*people.values(), uid]
    orders = [deliver(db, u, biryani) for u in who]
    for u, oid, stars in zip(who, orders, (5, 4, 4, 4)):
        assert rate(db, u, oid, biryani[0], stars)["status"] == "ok"
    assert score(db, biryani[1], biryani[0]) == {"average": 4.3, "count": 4}              # 4.25
    rate(db, who[0], orders[0], biryani[0], 1, edit=True)
    assert score(db, biryani[1], biryani[0]) == {"average": 3.3, "count": 4}              # 3.25


@pytest.mark.parametrize("change", ["is_demo = true", "demo_persona = 'arjun'"])
def test_an_account_that_becomes_a_demo_account_stops_counting(db, people, me, order, biryani, change):
    rate(db, me, order, biryani[0], 1)
    rate(db, people["arjun"], deliver(db, people["arjun"], biryani), biryani[0], 5)
    db.execute(f"update public.users set {change} where user_id = %s", (me,))
    assert score(db, biryani[1], biryani[0]) == {"average": 5.0, "count": 1}


def test_a_filtered_or_refused_menu_works_too(db, biryani):
    assert all("rating" in i for i in add_to_menu(db, get_menu(db, biryani[1], is_veg=True))["items"])
    assert add_to_menu(db, get_menu(db, biryani[1], max_price=1))["items"] == []
    bad = get_menu(db, "b-n1")
    assert add_to_menu(db, bad) == bad and bad["status"] == "unknown_branch"


# ═══ the order page ══════════════════════════════════════════════════════════════════════════════════════════
def test_the_order_page_offers_rating_only_once_delivered_and_shows_only_my_stars(db, people, me, biryani, other_dish):
    oid = order_now(db, me, biryani, other_dish)
    seen = track_order(db, me, oid)
    assert add_to_order(db, me, seen) == seen and "can_rate" not in seen
    age(db, oid, 400)
    rate(db, me, oid, biryani[0], 4)
    page = add_to_order(db, me, track_order(db, me, oid))
    mine = {i["item_id"]: i["my_rating"] for i in page["items"]}
    assert page["can_rate"] is True and mine[biryani[0]]["stars"] == 4 and mine[other_dish[0]] is None
    his = deliver(db, people["arjun"], biryani)
    assert [i["my_rating"] for i in add_to_order(db, people["arjun"], track_order(db, people["arjun"], his))["items"]] == [None]


# ═══ deleting an account ═════════════════════════════════════════════════════════════════════════════════════
class Admin:
    def __init__(self, conn):
        self.conn = conn

    def delete_user(self, user_id):
        return "deleted" if self.conn.execute("delete from auth.users where id = %s", (user_id,)).rowcount else "not_found"


def test_deleting_an_account_takes_its_stars_out_of_the_average(db, people, me, order, biryani):
    rate(db, me, order, biryani[0], 1)
    rate(db, people["arjun"], deliver(db, people["arjun"], biryani), biryani[0], 5)
    assert score(db, biryani[1], biryani[0]) == {"average": 3.0, "count": 2}
    assert leftovers(db, me)["dish_ratings"] == 1
    assert delete_account(db, me, "DELETE", Admin(db))["status"] == "deleted"
    assert not rows(db, order) and score(db, biryani[1], biryani[0]) == {"average": 5.0, "count": 1}


def test_stars_go_even_when_the_switch_is_off(db, me, order, biryani, monkeypatch):
    rate(db, me, order, biryani[0], 1)
    monkeypatch.setattr(config, "DISH_RATINGS", False)
    assert delete_account(db, me, "DELETE", Admin(db))["status"] == "deleted" and not rows(db, order)


# ═══ off, or before migration 0020: exactly v1.0 ═════════════════════════════════════════════════════════════
def without_table(db):
    db.execute("alter table public.dish_ratings rename to dish_ratings_not_there")


def test_the_switch_is_off_by_default():
    text = (ROOT / "backend/app/config.py").read_text(encoding="utf-8")
    assert 'DISH_RATINGS = (blank_to_none(os.getenv("DISH_RATINGS")) or "0") == "1"' in text


@pytest.mark.parametrize("how", ["off", "no table"])
def test_menu_and_order_are_exactly_the_old_answers(db, me, order, biryani, as_user, monkeypatch, how):  # noqa: F811
    if how == "off":
        monkeypatch.setattr(config, "DISH_RATINGS", False)
    else:
        without_table(db)
    menu = call("GET", f"/branches/{biryani[1]}/menu")
    assert menu.status_code == 200 and menu.json() == get_menu(db, biryani[1])
    got = call("GET", f"/orders/{order}", as_user["priya"])
    old = track_order(db, me, order)
    assert got.status_code == 200 and got.json().keys() == old.keys() and got.json()["items"] == old["items"]
    body = {"item_id": biryani[0], "stars": 5}
    for method in ("POST", "PUT"):
        r = call(method, f"/orders/{order}/ratings", as_user["priya"], json=body)
        assert r.status_code == (404 if how == "off" else 503), r.text


def test_an_account_can_be_deleted_before_migration_0020(db, me, order):
    without_table(db)
    assert delete_account(db, me, "DELETE", Admin(db))["status"] == "deleted" and leftovers(db, me) == {}


# ═══ over HTTP ═══════════════════════════════════════════════════════════════════════════════════════════════
def test_the_whole_flow_over_http(db, me, order, biryani, as_user):  # noqa: F811
    path, tok = f"/orders/{order}/ratings", as_user["priya"]
    assert call("GET", f"/orders/{order}", tok).json()["can_rate"] is True
    assert call("PUT", path, tok, json={"item_id": biryani[0], "stars": 4}).status_code == 404
    assert call("POST", path, tok, json={"item_id": biryani[0], "stars": 4}).status_code == 200
    assert call("POST", path, tok, json={"item_id": biryani[0], "stars": 2}).status_code == 409
    assert call("PUT", path, tok, json={"item_id": biryani[0], "stars": 2}).status_code == 200
    assert call("PUT", path, tok, json={"item_id": biryani[0], "stars": 3}).status_code == 409
    assert call("POST", path, as_user["arjun"], json={"item_id": biryani[0], "stars": 1}).status_code == 404
    menu = call("GET", f"/branches/{biryani[1]}/menu").json()                             # public: no sign-in
    assert next(i["rating"] for i in menu["items"] if i["item_id"] == biryani[0]) == {"average": 2.0, "count": 1}
    assert str(me) not in str(menu)                                                      # never who rated


@pytest.mark.parametrize("body", [{"stars": 4.0}, {"stars": "4"}, {"stars": 0}, {"stars": 6}, {"stars": True}, {},
                                  {"stars": 4, "user_id": "x"}, {"stars": 4, "text": "nice"}, {"stars": 4, "dish_id": "x"}])
def test_the_body_is_an_item_and_stars_only(db, me, order, biryani, as_user, body):  # noqa: F811
    for method in ("POST", "PUT"):
        assert call(method, f"/orders/{order}/ratings", as_user["priya"], json={"item_id": biryani[0], **body}).status_code == 422
    assert not rows(db, order)


# ═══ nothing invents, seeds or repeats a rating ═══════════════════════════════════════════════════════════════
def test_only_the_rating_tool_writes_one_and_only_the_app_routes_read_them():
    writers, users_ = set(), set()
    for folder in ("backend/app", "backend/db", "data_pipeline", "evals"):
        for f in (ROOT / folder).rglob("*.py"):
            t = f.read_text(encoding="utf-8")
            rel = f.relative_to(ROOT).as_posix()
            if any(w in t for w in ("insert into public.dish_ratings", "update public.dish_ratings", "delete from public.dish_ratings")):
                writers.add(rel)
            if "tools.ratings" in t or "import ratings" in t:
                users_.add(rel)
    assert writers == {"backend/app/tools/ratings.py"}
    assert users_ == {"backend/app/api/cart.py", "backend/app/api/catalog.py", "backend/app/api/ratings.py"}
    assert "insert into" not in (ROOT / "backend/db/migrations/0020_dish_ratings.sql").read_text(encoding="utf-8")


def test_dawat_ai_never_sees_a_rating(db, me, order, biryani):
    from app.agent.tools import ToolContext, run_tool
    rate(db, me, order, biryani[0], 1)
    ctx = ToolContext(conn=db, user_id=me, user_message="menu")
    assert '"rating"' not in str(run_tool("get_menu", {"branch_id": biryani[1]}, ctx)).replace("'", '"')
    tracked = str(run_tool("track_order", {"order_id": order}, ctx))
    assert "delivered" in tracked and "my_rating" not in tracked and "can_rate" not in tracked


# ═══ the order's clock is SAVED before the rating, though nobody opened the order (the trigger reads the saved status) ══
def test_the_trigger_judges_the_saved_status_not_the_clock(db, me, biryani):
    oid = deliver(db, me, biryani)                       # due as delivered, but no read has written that yet
    assert db.execute("select status from public.orders where order_id = %s", (oid,)).fetchone()["status"] == "placed"
    refused(db, INSERT, (me, oid, biryani[0].rsplit("__", 1)[1], 5))


def test_rating_an_order_never_opened_since_delivery_saves_delivered_first(racer, verifier, make_token):
    """The real route with real commits; the order is read from a separate connection before and after."""
    from tests.test_api_routes import app, get_conn, get_verifier
    oid, it = fresh_order(racer)

    def saved():
        with connect() as c:
            return (c.execute("select status from public.orders where order_id = %s", (oid,)).fetchone()["status"],
                    [e["status"] for e in c.execute("select status from public.order_status_events where order_id = %s order by created_at", (oid,))])

    def committing_conn():
        with connect() as c:
            yield c
    assert saved() == ("placed", ["placed"])
    app.dependency_overrides[get_verifier] = lambda: verifier
    app.dependency_overrides[get_conn] = committing_conn
    r = call("POST", f"/orders/{oid}/ratings", make_token(racer), json={"item_id": it, "stars": 5})      # the first request ever about this order
    assert r.status_code == 200, r.text
    assert saved() == ("delivered", ["placed", "confirmed", "preparing", "picked_up", "on_the_way", "delivered"])
    assert stored(oid) == [(5, 0)]


# ═══ two requests at once: real connections, really committed, removed afterwards ═════════════════════════════
def connect(**kw):
    return psycopg.connect(config.DATABASE_URL, options="-c lock_timeout=8000 -c statement_timeout=30000", **CONNECT_KWARGS, **kw)


@pytest.fixture
def racer():
    uid = uuid.uuid4()
    with connect() as c:
        c.execute("insert into auth.users (id) values (%s)", (uid,))
        ensure_user(c, uid, "Rating Race")
        set_delivery(c, uid, area="Madhapur")
    try:
        yield uid
    finally:
        with connect() as c:
            row = c.execute("select display_name, is_demo from public.users where user_id = %s", (uid,)).fetchone()
            if row is not None:                                          # only ever the user this fixture made
                assert row["display_name"] == "Rating Race" and not row["is_demo"]
                c.execute("select set_config('dawat.deleting_account', %s, true)", (str(uid),))
                for t in ("orders", "carts", "users"):
                    c.execute(f"delete from public.{t} where user_id = %s", (uid,))
            c.execute("delete from auth.users where id = %s", (uid,))
        with connect() as c:
            assert c.execute("select count(*) as n from public.dish_ratings").fetchone()["n"] == 0, "a rating was left behind"


def race(*calls):
    barrier, out = threading.Barrier(len(calls)), [None] * len(calls)

    def work(i, fn):
        try:
            with connect() as c:
                barrier.wait(timeout=10)
                out[i] = fn(c)
        except BaseException as e:
            out[i] = e
    threads = [threading.Thread(target=work, args=(i, f)) for i, f in enumerate(calls)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]
    assert not [r for r in out if r is None or isinstance(r, BaseException)], out
    return out


def fresh_order(uid):
    with connect() as c:
        set_delivery(c, uid, area="Madhapur")            # a new cart starts without one
        i = item(c, "Hi-Tech Bawarchi", DISH, "madhapur")
        return deliver(c, uid, i), i[0]


def stored(oid):
    with connect() as c:
        return [(r["stars"], r["edits"]) for r in rows(c, oid)]


def test_two_first_ratings_at_once_keep_one_and_never_use_up_the_edit(racer):
    for _ in range(4):
        oid, it = fresh_order(racer)
        res = race(*[lambda c, s=s: rate_dish(c, racer, oid, it, s, edit=False) for s in (1, 5, 3, 2)])
        assert sorted(r["status"] for r in res) == ["already_rated"] * 3 + ["ok"]
        kept = next(r["rating"]["stars"] for r in res if r["status"] == "ok")
        assert stored(oid) == [(kept, 0)]


def test_a_double_tap_is_one_rating(racer):
    for _ in range(4):
        oid, it = fresh_order(racer)
        res = race(*[lambda c: rate_dish(c, racer, oid, it, 4, edit=False)] * 2)
        assert [r["status"] for r in res] == ["ok", "ok"] and sorted(r["repeat"] for r in res) == [False, True]
        assert stored(oid) == [(4, 0)]


def test_two_edits_at_once_only_one_counts(racer):
    for _ in range(4):
        oid, it = fresh_order(racer)
        with connect() as c:
            rate_dish(c, racer, oid, it, 3, edit=False)
        res = race(*[lambda c, s=s: rate_dish(c, racer, oid, it, s, edit=True) for s in (1, 5)])
        assert sorted(r["status"] for r in res) == ["ok", "rating_locked"]
        assert stored(oid) == [(next(r["rating"]["stars"] for r in res if r["status"] == "ok"), 1)]


@pytest.mark.parametrize("edit", [False, True])
def test_rating_while_the_account_is_being_deleted_leaves_nothing_and_never_deadlocks(edit):
    for _ in range(4):
        uid = uuid.uuid4()
        with connect() as c:
            c.execute("insert into auth.users (id) values (%s)", (uid,))
            ensure_user(c, uid, "Rating Race")
            set_delivery(c, uid, area="Madhapur")
        oid, it = fresh_order(uid)
        if edit:
            with connect() as c:
                rate_dish(c, uid, oid, it, 3, edit=False)
        res = race(lambda c: rate_dish(c, uid, oid, it, 5, edit=edit), lambda c: delete_account(c, uid, "DELETE", Admin(c), c.commit))
        assert res[0]["status"] in ("ok", "not_found") and res[1]["status"] == "deleted"
        with connect() as c:
            assert leftovers(c, uid) == {} and c.execute("select count(*) as n from public.dish_ratings").fetchone()["n"] == 0
