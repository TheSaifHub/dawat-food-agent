"""Numbers inside dish names (D-120): the 65 of Chicken 65 is never a budget, a quantity, a group size or a pick, in any language
Dawat reads, in the chat and in the search on Home. The names come from the dish data, so the tests walk the data too."""

import re

import pytest

from app import config
from app.agent import picks
from app.agent.loop import run_turn
from app.agent.tools import ToolContext, run_tool
from app.tools import dishes
from app.tools.areas import resolve_area
from app.tools.dish_query import QTY_MAX, only_in_a_name, understand, with_rupees
from app.tools.reference import get_reference
from app.tools.search import find_restaurants
from tests.test_agent_loop import PROMPT, Script


@pytest.fixture(scope="module")
def ref(db_conn):
    return get_reference(db_conn)


@pytest.fixture
def read(ref, monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))

    def area_exact(t):
        r = resolve_area(ref, t)
        return r["status"] == "ok" and r.get("matched_by") == "exact"
    score = lambda t: 2 if resolve_area(ref, t)["status"] in ("ok", "confirm_area", "outside_coverage") else 0        # noqa: E731
    return lambda q: understand(q, ref.dish_index, score, area_exact, packs=True)


def dish(m):
    return next((d for d, t in m.tiers.items() if t == 0), None)


C65, B65, P65, G65 = "chicken-65", "chicken-65-biryani", "paneer-65", "gobi-manchurian"


@pytest.mark.parametrize("q, want, price, qty", [
    # English
    ("chicken 65 under 150", C65, 150, None), ("2 chicken 65 under 300", C65, 300, 2), ("chicken 65 ₹150", C65, 150, None),
    ("chicken 65 ₹ 150", C65, 150, None), ("chicken 65 150₹", C65, 150, None), ("chicken 65 150 ₹", C65, 150, None),
    ("chicken 65 rs 150", C65, 150, None), ("chicken 65 Rs.150", C65, 150, None), ("chicken 65 inr 150", C65, 150, None),
    ("₹150 chicken 65", C65, 150, None), ("under ₹150 chicken 65", C65, 150, None), ("budget 150 chicken 65", C65, 150, None),
    ("chicken 65", C65, None, None), ("2 chicken 65", C65, None, 2), ("two chicken 65", C65, None, 2), ("chicken65 ₹150", C65, 150, None),
    ("chicken65 rs 150", C65, 150, None), ("2 chicken65 rs 300 lopu", C65, 300, 2),
    ("chicken-65 ₹150", C65, 150, None), ("chiken 65 rs 150", C65, 150, None), ("chikken 65 rs 150", C65, 150, None),
    ("chicken 65 under 65", C65, 65, None), ("chicken 65 65 rupees", C65, 65, None), ("chicken 65 rupees", C65, None, None),
    ("I want chicken 65 below 200 in Madhapur", C65, 200, None), ("chicken 65 Madhapur ₹150", C65, 150, None),
    ("chicken sixty five ₹150", C65, 150, None), ("3 chicken 65 biryani ₹900", B65, 900, 3), ("chicken 65 biryani rs 300", B65, 300, None),
    ("gobi 65 ₹200", G65, 200, None), ("2 gobi 65 under 400", G65, 400, 2), ("paneer 65 ₹200", P65, 200, None),
    ("2 paneer 65 rs 500", P65, 500, 2),
    ("murgh 65 rs 300", C65, 300, None), ("chocolate truffle cake 500 g please", "chocolate-truffle-cake", None, None),
    # Hinglish
    ("chicken 65 150 ke andar", C65, 150, None), ("do chicken 65 300 ke andar", C65, 300, 2), ("bhai chicken 65 chahiye ₹150 tak", C65, 150, None),
    ("ek paneer 65 dena 200 rupaye mein", P65, 200, 1),
    # Telugu
    ("chicken 65 150 lopu", C65, 150, None), ("rendu kodi 65 300 lopu", C65, 300, 2), ("chicken 65 rs 150 lopu", C65, 150, None),
    ("చికెన్ 65 ₹150", C65, 150, None), ("చికెన్ 65 150 లోపు", C65, 150, None), ("రెండు చికెన్ 65 300 లోపు", C65, 300, 2),
    ("పనీర్ 65 ₹200", P65, 200, None),
    # Tamil
    ("chicken 65 150 rubaikulla", C65, 150, None), ("rendu chicken 65 300 rubaikulla venum", C65, 300, 2), ("சிக்கன் 65 ₹150", C65, 150, None),
    ("சிக்கன் 65 150 ரூபாய்க்குள்ள", C65, 150, None), ("ரெண்டு சிக்கன் 65 300 ரூபாய்க்குள்ள", C65, 300, 2),
])
def test_the_number_in_the_name_stays_in_the_name(read, q, want, price, qty):
    m = read(q)
    u = m.understood
    assert (dish(m), u.max_price, u.quantity, u.people, u.ask) == (want, price, qty, None, None)


@pytest.mark.parametrize("q, price, qty, people", [
    ("chicken under 65", 65, None, None), ("65 rupees chicken", 65, None, None), ("chicken ₹65", 65, None, None),
    ("₹65 biryani", 65, None, None), ("under 65 biryani", 65, None, None), ("rs 65 biryani", 65, None, None),   # "65 biryani" is an alias
    ("dosa ₹80", 80, None, None), ("dosa rs80 lopu", 80, None, None), ("2 dosa ₹50", 50, 2, None), ("₹9 dosa", None, 9, None), ("samosa 2 pcs ₹50", 50, None, None),
    ("2 samosa 2 pcs", None, 2, None), ("100₹ 2 dosa", 100, 2, None), ("100 rs 2 dosa", 100, 2, None),
    ("biryani for 4 people under 900", 900, None, 4), ("chicken biryani 2 persons", None, None, None),
])
def test_numbers_that_are_not_in_a_name_read_as_before(read, q, price, qty, people):
    u = read(q).understood
    assert (u.max_price, u.quantity, u.people) == (price, qty, people)


@pytest.mark.parametrize("q, qty", [("2 pc chicken karam", None), ("two piece chicken karam", None), ("two chicken 65 karam", 2),
                                    ("3 chocolate truffle cake 500 g karam", 3), ("chicken sixty five biryani karam", None)])
def test_a_quantity_next_to_a_name_with_other_words(read, q, qty):
    u = read(q).understood
    assert u.quantity == qty and u.ask is None and u.min_spice == 2


def test_a_second_bare_number_is_still_asked_about(read):
    u = read("chicken 65 150").understood
    assert u.ask["reason"] == "number" and " 150 " in u.ask["question"] and "65" not in u.ask["question"] and u.max_price is None


def test_every_numbered_name_in_the_data(ref, read, db):
    """Each dish name and alias that holds a number, alone and with a price in four shapes: the price is the price, and no number
    of the name becomes a budget, a quantity or people."""
    names = {d["name"] for d in ref.dish_index.dishes.values()}
    names |= {r["alias"] for r in db.execute("select alias from public.dish_aliases").fetchall()}
    numbered = sorted(n for n in names if re.search(r"\d", n))
    assert len(numbered) >= 20 and {"Chicken 65", "gobi 65"} <= set(numbered)
    for name in numbered:
        want = dish(read(name))
        assert want, name
        for q in (f"{name} ₹777", f"{name} rs 777", f"{name} under 777", f"₹777 {name}"):
            m = read(q)
            u = m.understood
            assert (dish(m), u.max_price, u.quantity, u.people) == (want, 777, None, None), q


def test_rupee_sign_keeps_its_side():
    assert with_rupees("a ₹150").split() == ["a", "inr", "150"] and with_rupees("150₹ a").split() == ["150", "rs", "a"]
    assert with_rupees("150 ₹").split() == ["150", "rs"] and with_rupees("65 ₹ 150").split() == ["65", "inr", "150"]


# ─── the search tool, the cart guard, what the model passes ──────────────────────────────────────────────

def test_the_search_filters_by_the_real_budget(db):
    r = dishes.search_dishes(db, "chicken 65 ₹330", "Madhapur")
    assert r["status"] == "ok" and r["filters"]["max_price"] == 330
    assert {x["name"] for x in r["results"]} <= {"Chicken 65", "Chicken 65 Biryani"} and all(65 < x["price"] <= 330 for x in r["results"])
    two = dishes.search_dishes(db, "2 chicken 65 ₹700", "Madhapur")
    assert two["quantity_budget"] == {"quantity": 2, "max_total": 700} and all(x["total_for_quantity"] <= 700 for x in two["results"])
    low = dishes.search_dishes(db, "chicken 65 ₹150", "Madhapur")
    assert low["status"] == "no_match_with_filters" and low["filters"]["max_price"] == 150         # honest: it costs ₹220 and up


def test_the_cart_guard_reads_quantity_and_budget(db):
    assert dishes.user_quantity_budget(db, "2 chicken 65 ₹300")[:2] == (2, 300)
    assert dishes.user_quantity_budget(db, "chicken 65 ₹300") is None and dishes.user_quantity_budget(db, "2 chicken 65") is None


@pytest.mark.parametrize("message, args, left", [
    ("chicken 65 in Madhapur", {"query": "chicken 65", "area": "Madhapur", "max_price": 65}, None),
    ("Madhapur", {"query": "chicken 65", "area": "Madhapur", "max_price": 65}, None),                 # the dish came a turn earlier
    ("சிக்கன் 65 மாதாப்பூர்", {"query": "chicken 65", "area": "Madhapur", "max_price": 65}, None),
    ("chicken 65 under 65", {"query": "chicken 65", "area": "Madhapur", "max_price": 65}, 65),        # really said as money
    ("something under 65", {"query": "chicken 65", "area": "Madhapur", "max_price": 65}, 65),
    ("chicken 65 under 330", {"query": "chicken 65", "area": "Madhapur", "max_price": 330}, 330),
    ("cheap", {"query": "dosa", "area": "Madhapur", "max_price": 65}, 65),
])
def test_a_limit_the_model_took_from_the_name_is_dropped(db, monkeypatch, message, args, left):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))
    r = run_tool("search_dishes", dict(args), ToolContext(conn=db, user_id=None, user_message=message))
    assert r["filters"]["max_price"] == left


def test_a_plan_budget_taken_from_the_name_is_dropped(db):
    ctx = ToolContext(conn=db, user_id=None, user_message="chicken 65 for 2 people in Madhapur")
    r = run_tool("plan_meal", {"budget": 65, "people": 2, "area": "Madhapur"}, ctx)
    assert r["status"] == "needs_info" and r["missing"] == ["budget"]
    ctx = ToolContext(conn=db, user_id=None, user_message="₹65 for 2 people in Madhapur")
    assert run_tool("plan_meal", {"budget": 65, "people": 2, "area": "Madhapur"}, ctx)["status"] == "over_budget"


def test_only_in_a_name(ref):
    idx = ref.dish_index
    assert only_in_a_name("chicken 65", 65, idx) is True and only_in_a_name("chicken 65 ₹65", 65, idx) is False
    assert only_in_a_name("chicken65", 65, idx) is True and only_in_a_name("chicken 650", 65, idx) is None
    assert only_in_a_name("chicken", 65, idx) is None and only_in_a_name("dosa 65", 65, idx) is False


# ─── picks ───────────────────────────────────────────────────────────────────────────────────────────────

def test_the_numbers_picks_must_leave_alone_come_from_the_data(ref):
    numbers = ref.dish_index.name_numbers
    assert 65 in numbers and all(n > QTY_MAX > picks.MAX_CHOICES for n in numbers)


def listed(n=4):
    items = [{"n": i, "item_id": f"i-{i}", "name": "Chicken 65" if i == 3 else f"Dish {i}", "price": 100 + i, "is_veg": False,
              "restaurant": f"Place {i}", "branch_id": f"b-n{i}", "branch_label": "x"} for i in range(1, n + 1)]
    return [{"role": "user", "content": "chicken"}, {"role": "assistant", "content": "Here.", picks.CHOICES_KEY: {"kind": "dishes", "items": items, "total": n, "list_id": "x"}}]


@pytest.mark.parametrize("message", ["65", "65 wala", "the 65 one", "65 dena", "number 65"])
def test_65_is_the_dish_not_option_65(db, monkeypatch, message):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)
    for history in (listed(), [*listed(), {"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}], []):
        chat = Script("Chicken 65, right?")
        turn = run_turn(db, history, message, None, chat=chat, **PROMPT)
        assert turn.reply == "Chicken 65, right?" and picks.PICK_KEY not in turn.messages[0]


def test_real_picks_next_to_it_still_work(db, monkeypatch):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)
    numbers = get_reference(db).dish_index.name_numbers
    assert picks.resolve(listed(), "3", numbers)["item"]["name"] == "Chicken 65"
    assert picks.resolve(listed(), "9", numbers)["reason"] == "out_of_range"
    assert picks.resolve(listed(), "2 chicken 65", numbers) is None and picks.resolve(listed(), "chicken 65", numbers) is None


# ─── the search on Home ──────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("plain, priced", [
    ("chicken 65", ["chicken 65 ₹150", "chicken 65 rs 150", "chicken 65 under 150", "2 chicken 65 under 300", "chicken 65 150 lopu",
                    "chicken 65 150 ke andar", "చికెన్ 65 ₹150", "₹150 chicken 65"]),
    ("gobi 65", ["gobi 65 ₹200"]), ("chicken 65 biryani", ["chicken 65 biryani ₹300"]), ("gulab jamun", ["gulab jamun ₹80"]),
])
def test_home_search_finds_the_same_places_with_a_price_typed(db, plain, priced):
    want = find_restaurants(db, plain)
    assert want["total"] > 0
    for q in priced:
        got = find_restaurants(db, q)
        assert (got["total"], [r["restaurant_id"] for r in got["results"]]) == (want["total"], [r["restaurant_id"] for r in want["results"]]), q
