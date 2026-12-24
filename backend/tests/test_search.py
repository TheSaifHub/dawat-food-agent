"""Home restaurant search (v1.1 feature 8, D-118): tools/search.py and GET /search/restaurants. Local test database, read-only.
What a result claims (open branch, area, distance, the dish it serves) is checked against SQL, not against the tool's own data.
Planted-bug run: mutants_search.py."""

import pytest
from fastapi.testclient import TestClient

from app import pricing
from app.api import search as route
from app.db import get_conn
from app.main import app
from app.tools import search
from app.tools.browse import restaurants_near
from app.tools.search import find_restaurants

client = TestClient(app, raise_server_exceptions=False)
KM = """6371 * 2 * asin(sqrt(power(sin(radians(b.lat - a.lat) / 2), 2) + cos(radians(a.lat)) * cos(radians(b.lat)) * power(sin(radians(b.lon - a.lon) / 2), 2)))"""
TELUGU_BIRYANI = "బిర్యానీ"


def names(res):
    return [r["name"] for r in res["results"]]


def every(db, q, area=None):
    """All hits, past the 20 a caller may see."""
    old, search.MAX_RESULTS = search.MAX_RESULTS, 5000
    try:
        return find_restaurants(db, q, area, limit=5000)
    finally:
        search.MAX_RESULTS = old


def serves(db, rid, dish):
    return db.execute("""select count(*) as n from public.menu_items m join public.dishes d using (dish_id)
                         where m.restaurant_id = %s and d.name = %s and m.is_available""", (rid, dish)).fetchone()["n"] == 1


# ═══ names ═══════════════════════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("typed, found", [
    ("mehfil", "Mehfil"), ("MEHFIL", "Mehfil"), ("  mehfil  ", "Mehfil"), ("meh", "Mehfil"), ("hotel mehfil", "Mehfil"), ("pista", "Pista House"),
    ("house pista", "Pista House"), ("mc donalds", "McDonald's"), ("mcdonald's", "McDonald's"), ("mcdon", "McDonald's"), ("persis par", "Hotel Persis Paradise"),
    ("bawrchi", "Hi-Tech Bawarchi"), ("bawrc", "Hi-Tech Bawarchi"), ("paradice", "Paradise"), ("పారడైజ్", "Paradise"), ("paradise biryani", "Paradise"),
    ("kfc restaurant", "KFC")])
def test_a_name_is_found_whole_half_typed_or_misspelt(db, typed, found):
    res = every(db, typed, "madhapur")
    hit = next(r for r in res["results"] if r["name"] == found)
    assert res["status"] == "ok" and hit["matched_on"] == "name" and hit["matched"] == []


def test_every_open_restaurant_is_found_by_its_own_name(db):
    rows = db.execute("""select distinct r.restaurant_id, r.name from public.restaurants r join public.branches b using (restaurant_id)
                         where b.open_for_demo order by r.restaurant_id""").fetchall()
    assert len(rows) > 1000
    missing = [r["name"] for r in rows[::9] if r["restaurant_id"] not in {h["restaurant_id"] for h in every(db, r["name"][:60])["results"]}]
    assert missing == []


def test_the_full_name_beats_the_start_beats_a_typo(db):
    got = [r["name"] for r in every(db, "bawarchi")["results"]]
    assert got[0] == "Bawarchi" and got.index("Bawarchi Restaurant") < got.index("Gold Bawarchi") < got.index("Bawarichi")


@pytest.mark.parametrize("typed, never", [("bawr", "Zza Bar @ Syala 95A"), ("burgr", "The Burrito Bowl"), ("no chicken", "Noodles King"), ("spicy", "Hyderabad Spice")])
def test_a_lookalike_is_not_a_match(db, typed, never):
    assert never not in names(every(db, typed))


# ═══ dishes and cuisines ═════════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("typed", ["biryani", "biriyani", "briyni", "bir", TELUGU_BIRYANI, "బిర్య"])
def test_biryani_shows_places_that_really_serve_it_after_the_names(db, typed):
    res = every(db, typed, "madhapur")
    near = [r for r in res["results"] if r["delivers"]]
    kinds = [r["matched_on"] for r in near]
    assert "dish" in kinds and kinds == sorted(kinds, key=lambda k: k != "name")              # names first
    dishes = [r for r in res["results"] if r["matched_on"] == "dish"]
    assert len(dishes) > 300
    for r in dishes[::40]:
        assert r["matched"] and all("Biryani" in d and serves(db, r["restaurant_id"], d) for d in r["matched"]), r


@pytest.mark.parametrize("typed", ["biryani", "biriyani", "briyani", TELUGU_BIRYANI])
def test_another_spelling_of_biryani_is_not_a_typo(db, typed):
    got = names(every(db, typed, "madhapur"))
    assert got[0] == "Raju Gari Biriyani" and got == names(every(db, "biryani", "madhapur"))       # in Madhapur, 0.6 km away


def test_a_place_whose_only_match_is_sold_out_is_not_shown(db):
    before = every(db, "haleem")["results"]
    gone = next(r for r in before if r["matched_on"] == "dish")
    db.execute("""update public.menu_items m set is_available = false from public.dishes d
                  where d.dish_id = m.dish_id and m.restaurant_id = %s and d.name = any(%s)""", (gone["restaurant_id"], gone["matched"]))
    assert gone["restaurant_id"] not in {r["restaurant_id"] for r in every(db, "haleem")["results"]}


def test_veg_biryani_never_shows_a_non_veg_dish(db):
    res = every(db, "veg biryani")
    shown = {d for r in res["results"] if r["matched_on"] == "dish" for d in r["matched"]}
    assert shown
    bad = db.execute("select name from public.dishes where name = any(%s) and not is_veg", (list(shown),)).fetchall()
    assert bad == []


def test_veg_alone_shows_vegetarian_restaurants_and_a_refusal_is_never_searched_for(db):
    veg = [r for r in every(db, "pure veg")["results"] if r["matched_on"] == "veg_only"]
    assert veg and all(r["veg_only"] for r in veg)
    assert every(db, "no chicken")["total"] == 0


@pytest.mark.parametrize("typed, cuisine", [("chinese", "Chinese"), ("chin", "Chinese"), ("chineese", "Chinese"), ("north ind", "North Indian"), ("arab", "Arabian")])
def test_a_cuisine_is_found(db, typed, cuisine):
    hits = [r for r in every(db, typed)["results"] if r["matched_on"] == "cuisine"]
    assert hits and all(cuisine in r["cuisines"] and cuisine in r["matched"] for r in hits)


def test_the_no_clear_cuisine_label_is_not_searchable(db):
    assert not [r for r in every(db, "multi-cuisine")["results"] if r["matched_on"] == "cuisine"]


@pytest.mark.parametrize("typed, dish", [("haleam", "Mutton Haleem"), ("shavarma", "Shawarma"), ("gulab jaman", "Gulab Jamun")])
def test_a_doubtful_dish_spelling_is_shown_with_the_dish_it_matched(db, typed, dish):
    found = [r for r in every(db, typed)["results"] if r["matched_on"] == "dish"]
    assert found and all(dish in " ".join(r["matched"]) for r in found)


@pytest.mark.parametrize("typed", ["no chicken", "biryani without egg", "no egg biryani", "biryani no mutton"])
def test_a_refusal_never_lists_dishes(db, typed):
    assert not [r for r in every(db, typed)["results"] if r["matched_on"] == "dish"]


def test_a_sure_name_is_not_buried_under_a_guessed_dish(db):
    assert {r["matched_on"] for r in every(db, "paradise biryani")["results"]} == {"name"}


# ═══ order, area, and the rules of the normal list ═══════════════════════════════════════════════════════════
def test_the_chosen_area_first_then_places_that_deliver_then_the_rest(db):
    res = every(db, "bawarchi", "madhapur")["results"]
    sure = [r for r in res if "Bawarchi" in r["name"]][1:]           # the first is the "Bawarchi" that delivers: the full name was typed
    place = [0 if r["branch"]["area"] == "Madhapur" else 1 if r["delivers"] else 2 for r in sure]
    assert place == sorted(place) and set(place) == {0, 1, 2}
    assert res.index(sure[-1]) < len(res)


def test_a_misspelt_neighbour_never_beats_the_right_name_elsewhere(db):
    got = names(every(db, "bawarchi", "kothaguda"))                  # "Bawarichi" is in Kothaguda
    assert got.index("Bawarichi") > got.index("Hi-Tech Bawarchi")


def test_a_right_name_too_far_away_still_beats_a_misspelt_one_nearby(db):
    res = every(db, "bawarchi", "kothaguda")["results"]
    far = next(i for i, r in enumerate(res) if r["name"] == "Gold Bawarchi")
    near = next(i for i, r in enumerate(res) if r["name"] == "Bawarichi")
    assert not res[far]["delivers"] and res[near]["delivers"] and far < near


def test_the_branch_in_the_chosen_area_wins_over_a_nearer_one_next_door(db):
    (hut,) = [r for r in every(db, "pizza hut", "madhapur")["results"] if r["name"] == "Pizza Hut"]
    nearest = db.execute(f"""select x.name from public.branches b join public.restaurants r using (restaurant_id) join public.areas x on x.area_id = b.area_id,
                             public.areas a where r.name = 'Pizza Hut' and b.open_for_demo and a.area_id = 'madhapur' order by {KM} limit 1""").fetchone()["name"]
    assert nearest != "Madhapur" and hut["branch"]["area"] == "Madhapur"


def test_for_a_plain_food_word_places_too_far_to_deliver_come_last(db):
    deliver = [r["delivers"] for r in every(db, "biryani", "madhapur")["results"]]
    assert False in deliver and deliver == sorted(deliver, reverse=True)


# ═══ the full name was typed (Saif, 2026-12-24) ══════════════════════════════════════════════════════════════
@pytest.mark.parametrize("typed", ["Bawarchi Hotel", "bawarchi hotel", "  BAWARCHI   HOTEL ", "bawarchihotel", "Bawarchi-Hotel!", "Bawarchi, Hotel."])
def test_a_full_name_comes_first_even_too_far_away(db, typed):
    res = every(db, typed, "madhapur")["results"]
    assert res[0]["name"] == "Bawarchi Hotel" and res[0]["delivers"] is False and res[0]["matched_on"] == "name"
    assert typed == "bawarchihotel" or any(r["delivers"] for r in res[1:])       # nearer lookalikes are still there, below it


def test_every_full_name_comes_first_from_any_area(db):
    rows = db.execute("""select distinct r.name from public.restaurants r join public.branches b using (restaurant_id)
                         where b.open_for_demo and length(r.name) <= 60 order by 1""").fetchall()
    assert len(rows) > 1000
    names_ = search._prepared(search.get_reference(db))
    same = lambda n: "".join(search._usual(search.tokens(n)))
    late, checked = [], 0
    for i, r in enumerate(rows[::6]):
        if same(r["name"]) in names_.food:
            continue
        checked += 1
        if same(find_restaurants(db, r["name"], ("madhapur", "charminar", "secunderabad")[i % 3])["results"][0]["name"]) != same(r["name"]):
            late.append(r["name"])
    assert late == [] and checked > 150


def test_a_misspelt_word_in_the_real_name_or_a_missing_ampersand_still_counts_as_the_full_name(db):
    rows = db.execute("""select distinct r.name from public.restaurants r join public.branches b using (restaurant_id)
                         where b.open_for_demo and (r.name ~* 'resturant|restraunt' or r.name like '%%&%%') order by 1""").fetchall()
    assert any("&" in r["name"] for r in rows) and any("restur" in r["name"].lower() for r in rows)
    names_ = search._prepared(search.get_reference(db))
    bare = lambda n: "".join(search._usual(search.tokens(n.replace("&", " "))))
    for r in rows:
        for typed in (r["name"], r["name"].replace("&", " "), r["name"].replace("&", " and ")):
            if len(typed) <= 60 and "".join(search._usual(search.tokens(typed))) not in names_.food:
                assert bare(names(find_restaurants(db, typed, "madhapur"))[0]) == bare(r["name"]), typed


def test_when_a_place_with_that_name_delivers_its_too_far_namesakes_drop_below_the_nearby_names(db):
    res = every(db, "bawarchi", "madhapur")["results"]
    called = [i for i, r in enumerate(res) if r["name"] == "Bawarchi"]
    near = [i for i in called if res[i]["delivers"]]
    far = [i for i in called if not res[i]["delivers"]]
    others = [i for i, r in enumerate(res) if r["delivers"] and "Bawarchi" in r["name"] and i not in called]
    assert near and len(far) > 1 and len(others) > 3
    assert near == list(range(len(near))) and max(others) < min(far)
    assert res[len(near)]["branch"]["area"] == "Madhapur"             # the neighbour comes straight after


def test_when_no_place_with_that_name_delivers_they_all_come_first_nearest_first(db):
    areas = [r["area_id"] for r in db.execute("select area_id from public.areas order by area_id").fetchall()]
    seen = 0
    for a in areas:
        res = every(db, "bawarchi", a)["results"]
        called = [r for r in res if r["name"] == "Bawarchi"]
        if any(r["delivers"] for r in called) or not any(r["delivers"] for r in res):
            continue
        seen += 1
        assert res[:len(called)] == called, a
        assert [r["branch"]["distance_km"] for r in called] == sorted(r["branch"]["distance_km"] for r in called)
        if seen == 5:
            break
    assert seen


def test_without_an_area_every_place_with_that_name_comes_first(db):
    res = names(every(db, "bawarchi"))
    n = res.count("Bawarchi")
    assert n > 1 and res[:n] == ["Bawarchi"] * n


def test_a_chain_shows_a_branch_that_delivers_when_there_is_one(db):
    (row,) = [r for r in every(db, "kfc", "madhapur")["results"] if r["name"] == "KFC"]
    assert row["delivers"] is True and every(db, "kfc", "madhapur")["results"][0]["name"] == "KFC"


@pytest.mark.parametrize("typed, called", [("grill", "Grill"), ("Tiffin Center", "Tiffin Center"), ("tiffincenter", "Tiffin Center"), ("biryanis", "Biryanis"),
                                           ("samosa", "Samosa"), ("fast food", "Fast Food"), ("tea", "Tea"), ("cafe", "Cafe")])
def test_a_full_name_that_is_only_a_food_word_is_a_food_word(db, typed, called):
    res = every(db, typed, "madhapur")["results"]
    deliver = [r["delivers"] for r in res]
    assert called in [r["name"] for r in res] and False in deliver and deliver == sorted(deliver, reverse=True)


def test_a_far_name_typed_without_its_ampersand_beats_a_near_lookalike(db):
    first = every(db, "Universal Kababs Biryani", "amberpet")["results"][0]            # "Universal Bakers" is nearer and delivers
    assert first["name"] == "Universal Kababs & Biryani" and first["delivers"] is False


def test_a_food_name_typed_without_spaces_is_still_food(db):
    res = every(db, "cafecoffee", "madhapur")["results"]              # "Cafe Coffee" is too far away; Cafe Coffee Day delivers
    assert res[0]["name"] == "Cafe Coffee Day" and res[0]["delivers"]
    assert not next(r for r in res if r["name"] == "Cafe Coffee")["delivers"]


def test_among_places_equally_reachable_the_exact_food_name_comes_before_longer_ones(db):
    far = [r for r in every(db, "tiffin center", "madhapur")["results"] if not r["delivers"]]
    exact = [i for i, r in enumerate(far) if r["name"].lower() == "tiffin center"]
    longer = [i for i, r in enumerate(far) if r["name"] == "Mahesh Tiffin Center"]
    assert exact and longer and max(exact) < longer[0]
    assert far[longer[0]]["branch"]["distance_km"] < far[exact[0]]["branch"]["distance_km"]       # nearer, and still after


def test_results_match_the_normal_list(db):
    """Same restaurants in range, the same distances, and the 8 km limit (both read the same branches; SQL checks the distance)."""
    cards, off = {}, 0
    while page := restaurants_near(db, "madhapur", offset=off, limit=48)["restaurants"]:
        cards.update({c["restaurant_id"]: c for c in page})
        off += 48
    hits = every(db, "biryani", "madhapur")["results"]
    for r in hits:
        assert r["delivers"] == (r["restaurant_id"] in cards), r
    for r in hits[::25]:
        b = db.execute(f"""select {KM} as km, b.open_for_demo, b.restaurant_id, x.name as area from public.branches b join public.areas x on x.area_id = b.area_id,
                           public.areas a where b.branch_id = %s and a.area_id = 'madhapur'""", (r["branch"]["branch_id"],)).fetchone()
        assert b["open_for_demo"] and b["restaurant_id"] == r["restaurant_id"] and b["area"] == r["branch"]["area"]
        assert abs(b["km"] - r["branch"]["distance_km"]) < 0.051 and r["delivers"] == pricing.within_delivery_range(b["km"])


def test_a_closed_branch_is_never_shown(db):
    hit = every(db, "haleem", "madhapur")["results"][0]
    db.execute("update public.branches set open_for_demo = false where branch_id = %s", (hit["branch"]["branch_id"],))
    after = {r["restaurant_id"]: r["branch"]["branch_id"] for r in every(db, "haleem", "madhapur")["results"]}
    assert after.get(hit["restaurant_id"]) != hit["branch"]["branch_id"]
    db.execute("update public.branches set open_for_demo = false where restaurant_id = %s", (hit["restaurant_id"],))
    assert hit["restaurant_id"] not in {r["restaurant_id"] for r in every(db, "haleem", "madhapur")["results"]}
    assert hit["restaurant_id"] not in {r["restaurant_id"] for r in every(db, hit["name"], "madhapur")["results"]}


def test_a_chain_is_one_row_with_its_branch_in_the_chosen_area(db):
    rows = db.execute("""select b.area_id, count(*) over () as n from public.branches b join public.restaurants r using (restaurant_id)
                         where r.name = 'KFC' and b.open_for_demo""").fetchall()
    assert rows[0]["n"] > 5
    for area in sorted({r["area_id"] for r in rows})[:4]:
        (kfc,) = [r for r in every(db, "kfc", area)["results"] if r["name"] == "KFC"]
        assert kfc["branch"]["area"] == db.execute("select name from public.areas where area_id = %s", (area,)).fetchone()["name"]
        assert kfc["more_branches"] == rows[0]["n"] - 1


def test_without_an_area_nothing_is_said_about_distance_or_delivery(db):
    r = find_restaurants(db, "mehfil")
    assert r["area"] is None and all(h["branch"]["distance_km"] is None and h["delivers"] is None and h["branch"]["area"] for h in r["results"])


# ═══ odd input ═══════════════════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("odd", ["%", "%%%", "_", "__", "'; drop table restaurants; --", "\\", "<script>alert(1)</script>", "🍗🍗", "\x00\x00", "\n\t", "()[]{}.*+?", "a", " a ",
                                 "బి", "​​", "xyzzyqwv", "0" * 60, "a " * 30, "ﷺ" * 60, "లేకుండా వద్దు", "kam kam kam", "₹₹₹", "under 200", "65", "-- --"])
def test_odd_text_is_safe_and_never_lists_everything(db, odd):
    res = find_restaurants(db, odd, "madhapur")
    assert res["status"] in ("ok", "empty") and res["total"] < 1000 and len(res["results"]) <= 20


@pytest.mark.parametrize("nothing", ["%", "%%", "__", "🍗🍗", "a", "\x00\x00", "xyzzyqwv", "₹₹₹", "ﷺ" * 60])
def test_symbols_alone_find_nothing(db, nothing):
    assert find_restaurants(db, nothing) == {"status": "empty", "query": nothing.strip(), "area": None, "total": 0, "results": [], "max_delivery_km": pricing.MAX_DELIVERY_KM}


def test_a_character_that_unfolds_into_many_does_no_work(db, monkeypatch):
    monkeypatch.setattr(search, "_prepared", lambda _r: pytest.fail("matched a word of 180 letters"))
    assert find_restaurants(db, "\ufb03" * 60)["total"] == 0


def test_too_long_or_not_text_is_refused_by_the_tool(db):
    for bad in ("x" * 61, None, 5):
        assert find_restaurants(db, bad)["status"] == "invalid_input"


def test_it_writes_nothing_and_asks_no_model(db, monkeypatch):
    import litellm
    monkeypatch.setattr(litellm, "completion", lambda *a, **k: pytest.fail("search called the model"))
    db.execute("set transaction read only")
    assert find_restaurants(db, "biryani")["status"] == "ok"
    db.execute("rollback")


# ═══ the route ═══════════════════════════════════════════════════════════════════════════════════════════════
@pytest.fixture
def http(db):
    def conn():
        yield db
    app.dependency_overrides[get_conn] = conn
    route._all.clear()
    route._callers.clear()
    yield lambda **p: client.get("/search/restaurants", params=p)
    app.dependency_overrides.clear()
    route._all.clear()
    route._callers.clear()


def test_a_guest_can_search_and_gets_exactly_the_tools_answer(db, http):
    r = http(q="biryani", area="madhapur")
    assert r.status_code == 200 and r.json() == find_restaurants(db, "biryani", "madhapur")
    assert len(r.json()["results"]) == 20 < r.json()["total"]
    assert set(r.json()["results"][0]) == {"restaurant_id", "name", "cuisines", "veg_only", "branch", "more_branches", "delivers", "matched_on", "matched"}


def test_percent_and_telugu_arrive_whole(http):
    assert http(q="%%").json()["total"] == 0 and http(q=TELUGU_BIRYANI).json()["query"] == TELUGU_BIRYANI


@pytest.mark.parametrize("bad", [{}, {"q": ""}, {"q": "a"}, {"q": "x" * 61}, {"q": "x" * 20000}, {"q": "biryani", "limit": 21}, {"q": "biryani", "limit": 0}, {"q": "biryani", "area": "x" * 81}])
def test_the_limits_are_422(http, bad):
    r = http(**bad)
    assert r.status_code == 422 and "detail" in r.json()              # refused by the route itself, before any search


def test_an_unknown_area_is_said_not_guessed(http):
    r = http(q="biryani", area="atlantis")
    assert r.status_code == 200 and r.json()["status"] == "unknown_area" and "results" not in r.json()


def test_only_get(http):
    assert client.post("/search/restaurants", json={"q": "biryani"}).status_code == 405


def test_one_caller_is_limited_and_others_are_not_and_no_connection_is_taken(http, monkeypatch):
    monkeypatch.setattr(route, "PER_CALLER", 3)
    def go(ip):
        return client.get("/search/restaurants", params={"q": "kfc"}, headers={"X-Forwarded-For": f"{ip}, 10.0.0.1"})
    assert [go("1.1.1.1").status_code for _ in range(3)] == [200] * 3

    def none():
        raise AssertionError("a limited search must not take a database connection")
        yield
    ok = app.dependency_overrides[get_conn]
    app.dependency_overrides[get_conn] = none
    r = go("1.1.1.1")
    assert r.status_code == 429 and "wait a moment" in r.json()["detail"] and 1 <= int(r.headers["retry-after"]) <= 61
    app.dependency_overrides[get_conn] = ok
    assert go("2.2.2.2").status_code == 200


def test_changing_the_address_does_not_get_round_the_server_limit(http, monkeypatch):
    monkeypatch.setattr(route, "PER_SERVER", 5)
    codes = [client.get("/search/restaurants", params={"q": "kfc"}, headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code for i in range(8)]
    assert codes == [200] * 5 + [429] * 3


def test_the_window_slides_and_old_callers_are_forgotten():
    route._all.clear()
    route._callers.clear()
    assert [route._wait(1, 1000.0) for _ in range(route.PER_CALLER)] == [0] * route.PER_CALLER and route._wait(1, 1001.0) > 0
    assert route._wait(2, 1000.0 + route.WINDOW_S) == 0 and set(route._callers) == {2} and len(route._all) == 1
    route._all.clear()
    route._callers.clear()


def test_the_full_address_is_not_kept(http):
    client.get("/search/restaurants", params={"q": "kfc"}, headers={"X-Forwarded-For": "203.0.113.77"})
    assert route._callers and "203.0.113.77" not in repr(route._callers)
