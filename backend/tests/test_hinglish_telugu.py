"""Phase 9 step 3: Hinglish and Telugu understanding (diet and spice negation, doubtful readings that ask, number and
people words, areas without a marker word, Telugu-script and misspelled chain names).

Every "regression" row below FAILED in the Step 0 probe before its fix. The safety tests state the rule that matters
most: a sentence that leans vegetarian is never turned into a non-veg filter, and a doubtful diet / spice / number
reading sets no filter and makes the tool ask."""

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from app.tools.areas import resolve_area
from app.tools.dish_query import understand
from app.tools.dishes import search_dishes
from app.tools.reference import get_reference
from app.tools.restaurants import search_restaurants


@pytest.fixture(scope="module")
def ref(db_conn):
    return get_reference(db_conn)


@pytest.fixture(scope="module")
def run(ref):
    def area_score(text):
        return 2 if resolve_area(ref, text)["status"] in ("ok", "confirm_area", "outside_coverage") else 0

    def area_exact(text):
        r = resolve_area(ref, text)
        return r["status"] == "ok" and r.get("matched_by") == "exact"

    return lambda q: understand(q, ref.dish_index, area_score, area_exact)


def names(m, ref):
    return [ref.dish_index.names[d] for d, _ in sorted(m.tiers.items(), key=lambda kv: kv[1])]


# ── 1. diet negation ──
@pytest.mark.parametrize("q", [
    "non veg vaddu biryani", "non veg vaddu", "no non veg biryani", "non veg nahi chahiye biryani",
    "non veg ledu biryani", "non veg lekunda biryani", "నాన్ వెజ్ వద్దు బిర్యానీ", "without non veg biryani",
    "non veg vaddu bhai, paneer biryani pampu Madhapur lo", "veg only kavali", "veg only biryani kavali",
    "pure veg biryani", "shakahari biryani", "శాకాహారం బిర్యానీ",
])
def test_vegetarian_leaning_sentences_are_veg(run, q):
    m = run(q)
    assert m.understood.is_veg is True, (q, m.understood)


@pytest.mark.parametrize("q", ["non veg biryani", "nonveg kavali", "maansahari biryani", "mamsahari biryani"])
def test_plain_non_veg_is_still_non_veg(run, q):
    assert run(q).understood.is_veg is False


@pytest.mark.parametrize("q", [
    "veg ledu biryani", "veg vaddu biryani", "no veg biryani", "veg biryani vaddu", "non veg biryani vaddu",
    "veg ledu non veg kavali biryani", "non veg ledu veg biryani",
])
def test_doubtful_diet_wording_sets_no_filter_and_asks(run, q):
    m = run(q)
    assert m.status == "clarify" and m.understood.ask["reason"] == "diet", (q, m.status, m.understood)
    assert m.understood.is_veg is not False                    # never a guessed non-veg filter


@pytest.mark.parametrize("q", ["egg nahi biryani", "egg lekunda biryani", "bina anda biryani", "egg vaddu",
                               "eggless biryani", "ఎగ్ వద్దు బిర్యానీ", "no egg biryani"])
def test_egg_wording_asks_instead_of_becoming_veg(run, q):
    m = run(q)
    assert m.status == "clarify" and m.understood.ask["reason"] == "egg"
    assert m.understood.ask["question"] == "Do you mean no egg dishes, or fully vegetarian?"
    assert m.understood.is_veg is None and m.tiers == {}


def test_other_ingredient_rejections_ask_and_do_not_search_for_the_ingredient(run):
    m = run("chicken vaddu biryani")
    assert m.status == "clarify" and m.understood.ask["reason"] == "exclusion" and m.tiers == {}
    assert m.understood.ask["word"] == "chicken" and "chicken" not in m.understood.ask["question"]      # data, never in the message (D-121)


# ── 2. spice ──
def test_a_negator_belongs_to_one_phrase(run):
    m = run("spicy and not spicy biryani")           # the "not" inside "not spicy" must not also flip "spicy"
    assert m.understood.min_spice is None and m.understood.max_spice is None
    assert any("conflicting spice" in n for n in m.understood.notes)


@pytest.mark.parametrize("q", ["medium spicy biryani", "thoda karam chicken biryani", "konchem karam biryani",
                               "moderately spicy mutton biryani"])
def test_medium_spice_asks(run, q):
    m = run(q)
    assert m.status == "clarify" and m.understood.ask["reason"] == "spice"
    assert m.understood.min_spice is None and m.understood.max_spice is None


@pytest.mark.parametrize("q,lo,hi", [
    ("karam kam chicken biryani", None, 1), ("karam lekunda chicken biryani", None, 1),
    ("spicy nahi butter chicken", None, 1), ("bahut teekha chicken biryani", 3, None),
    ("spicy chicken biryani", 2, None), ("not too spicy biryani", None, 1),
    ("karam ekkuva chicken biryani", 3, None), ("karam vaddu chicken biryani", None, 1),
    ("కారం వద్దు చికెన్ బిర్యానీ", None, 1),
])
def test_clear_spice_wording_still_works(run, q, lo, hi):
    u = run(q).understood
    assert (u.min_spice, u.max_spice) == (lo, hi)


# ── 3. numbers, people, price ──
@pytest.mark.parametrize("q,qty", [("oka plate haleem 250 lopu Tolichowki lo", 1), ("ఒక బిర్యానీ", 1),
                                   ("ఒక చికెన్ బిర్యానీ మాదాపూర్ లో", 1), ("oka chicken biryani", 1)])
def test_oka_is_one(run, q, qty):
    assert run(q).understood.quantity == qty


@pytest.mark.parametrize("q,people", [("ఇద్దరికి బిర్యానీ", 2), ("mugguriki chicken biryani", 3),
                                      ("నలుగురికి చికెన్ బిర్యానీ", 4),
                                      ("2 people ke liye veg biryani 500 tak Madhapur", 2)])
def test_people_words(run, q, people):
    assert run(q).understood.people == people


@pytest.mark.parametrize("q,price", [("300 rupaye ke andar biryani", 300), ("rs 200 tak haleem", 200),
                                     ("under 300 rupaye chicken biryani", 300), ("300 rupayalu lopu biryani", 300),
                                     ("2 people ke liye veg biryani 500 tak Madhapur", 500)])
def test_price_words(run, q, price):
    u = run(q).understood
    assert u.max_price == price and "liye" not in u.unmatched_words and "rupaye" not in u.unmatched_words


def test_a_currency_word_needs_its_whole_spelling(run):
    assert run("300 rupayxyz biryani").understood.max_price is None
    assert run("biryani 300 rupaye").understood.max_price == 300


def test_markerless_area_guard_skips_dish_words_even_if_the_matcher_says_yes(ref):
    m = understand("hungry boss chicken biryani madhapur", ref.dish_index, lambda t: 0, lambda t: True)
    assert m.understood.area_text == "madhapur"                 # not "chicken", not "biryani"


def test_a_bare_big_number_is_not_guessed(run):
    m = run("biryani 300")
    assert m.status == "clarify" and m.understood.ask["reason"] == "number"
    assert m.understood.max_price is None and m.understood.quantity is None


def test_numbers_inside_dish_names_are_untouched(run):
    assert run("chicken 65").status == "exact"
    assert run("spicy chicken 65 under 250").status != "clarify"
    assert run("paneer 65 ivvu").status != "clarify"


# ── 4. area without a marker word ──
def test_area_without_marker(run):
    u = run("2 people ke liye veg biryani 500 tak Madhapur").understood
    assert u.area_text == "madhapur"
    assert run("chicken biryani Gachibowli").understood.area_text == "gachibowli"


def test_markerless_area_never_takes_a_dish_word_or_a_fuzzy_name(run):
    for q in ("chicken biryani shamirpet", "biryani chiken", "veg dum biryani"):
        assert run(q).understood.area_text is None, q


def test_tool_markerless_area_is_exact_only(db_conn):
    ok = search_dishes(db_conn, "chicken biryani Gachibowli")
    assert ok["status"] == "ok" and ok["area"]["name"] == "Gachibowli"
    fuzzy = search_dishes(db_conn, "chicken biryani Gachibouli")           # a typo of an area, no marker word
    assert fuzzy["status"] == "needs_area" and fuzzy["understood"]["area_text"] is None


# ── restaurants ──
@pytest.mark.parametrize("q,fragment", [("pista haus", "pista"), ("shah gouse", "ghouse"), ("Mehfil hous", "mehfil")])
def test_latin_restaurant_spellings(db_conn, q, fragment):
    r = search_restaurants(db_conn, q)
    assert r["status"] == "ok" and fragment in r["results"][0]["name"].lower(), r["status"]


@pytest.mark.parametrize("q,fragment", [("మెహఫిల్", "mehfil"), ("పిస్తా హౌస్", "pista"), ("పారడైజ్", "paradise"),
                                        ("డామినోస్", "domino"), ("షా గౌస్", "ghouse")])
def test_telugu_chain_names_only_offer_did_you_mean(db_conn, q, fragment):
    """The Telugu spellings are unreviewed: the tool offers the name and shows no branches or menu."""
    r = search_restaurants(db_conn, q)
    assert r["status"] == "confirm_name" and any(fragment in n.lower() for n in r["did_you_mean"])
    assert "results" not in r and "choices" not in r and "selected_branch_id" not in r
    assert "ask the user whether they meant" in r["message"].lower() and "until they say yes" in r["message"]


@pytest.mark.parametrize("q", ["mehfeel", "mehfeal"])
def test_a_near_miss_name_asks_and_does_not_search(db_conn, q):
    r = search_restaurants(db_conn, q)
    assert r["status"] == "confirm_name" and any("mehfil" in n.lower() for n in r["did_you_mean"])
    assert "results" not in r


def test_a_far_name_is_still_no_match(db_conn):
    assert search_restaurants(db_conn, "zzqxv grill")["status"] == "no_match"


def test_unknown_telugu_name_finds_nothing_rather_than_guessing(db_conn):
    assert search_restaurants(db_conn, "అజ్ఞాత రెస్టారెంట్")["status"] in ("no_match",)


# ── the tool ──
@pytest.mark.parametrize("q", ["egg nahi biryani", "veg ledu biryani", "medium spicy biryani", "biryani 300"])
def test_tool_asks_and_shows_no_dishes(db_conn, q):
    r = search_dishes(db_conn, q, area="Madhapur")
    assert r["status"] == "clarify" and "results" not in r and "dishes_matched" not in r
    assert r["message"].startswith("Ask the user:") and r["clarify"]["question"] in r["message"]


def test_tool_veg_negation_filters_to_vegetarian_items(db_conn):
    r = search_dishes(db_conn, "non veg vaddu biryani", area="Madhapur")
    assert r["status"] == "ok" and r["filters"]["is_veg"] is True
    assert r["results"] and all(i["is_veg"] for i in r["results"])


# ── the rule that matters most, over generated sentences ──
VEG_LEANING = ["non veg vaddu", "no non veg", "non veg nahi", "non veg ledu", "veg only", "pure veg", "shakahari",
               "non veg lekunda", "without non veg"]
FRAMES = ["{d} {x}", "{x} {d}", "bhai {x} {d} Madhapur lo", "{d} {x} 300 lopu", "{x}, {d} kavali", "rendu {d} {x}",
          "hungry ra {x} {d} under 400 in Gachibowli"]
DISHES = ["biryani", "chicken biryani", "paneer biryani", "haleem", "dosa", "butter naan", "mutton curry"]


@settings(max_examples=250, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(x=st.sampled_from(VEG_LEANING), frame=st.sampled_from(FRAMES), d=st.sampled_from(DISHES))
def test_property_a_veg_leaning_sentence_is_never_a_non_veg_filter(run, x, frame, d):
    m = run(frame.format(x=x, d=d))
    assert m.understood.is_veg is not False, frame.format(x=x, d=d)


# ── held-out fixes (round 2) ──
@pytest.mark.parametrize("q", ["mujhe veg chahiye par spicy nahi, Madhapur me", "veg biryani spicy nahi Madhapur lo",
                               "spicy nahi Gachibowli me biryani", "karam lekunda Madhapur lo chicken biryani"])
def test_a_spice_negator_is_not_swallowed_by_the_area(run, q):
    u = run(q).understood
    assert u.min_spice is None and u.max_spice == 1, (q, u)
    assert u.area_text in ("madhapur", "gachibowli"), u.area_text


@pytest.mark.parametrize("q,lo,hi", [("mirchi kam chicken biryani", None, 1), ("kam mirchi chicken biryani", None, 1),
                                     ("mirchi ekkuva chicken biryani", 3, None), ("mirchi takkuva biryani", None, 1)])
def test_mirchi_with_a_level_word_is_spice(run, q, lo, hi):
    u = run(q).understood
    assert (u.min_spice, u.max_spice) == (lo, hi)


def test_mirchi_alone_stays_a_dish_word(run, ref):
    m = run("mirchi bajji")
    assert m.status != "clarify" and m.understood.min_spice is None and m.understood.max_spice is None
    assert any("mirchi" in n.lower() for n in names(m, ref))


@pytest.mark.parametrize("q,qty,people", [("two chicken biryani", 2, None), ("four people chicken biryani", None, 4),
                                          ("మటన్ హలీమ్ ఒకటి", 1, None), ("mutton haleem okati", 1, None)])
def test_english_number_words_and_a_closing_okati(run, q, qty, people):
    u = run(q).understood
    assert (u.quantity, u.people) == (qty, people)


def test_a_closing_do_is_not_the_number_two(run):
    assert run("chicken biryani bhej do").understood.quantity is None


@pytest.mark.parametrize("q,price", [("500 budget lo biryani", 500), ("biryani 400 budget me", 400),
                                     ("300 budget chicken biryani", 300)])
def test_budget_after_the_number(run, q, price):
    u = run(q).understood
    assert u.max_price == price and run(q).status != "clarify"


def test_a_suffix_word_needs_its_whole_spelling(run):
    assert run("300 budgetxyz biryani").understood.max_price is None


NOT_SPICY = ["not spicy", "spicy nahi", "karam lekunda", "karam vaddu", "no spicy", "not too spicy", "spicy vaddu",
             "కారం వద్దు", "mirchi kam", "karam kam"]


@settings(max_examples=250, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(x=st.sampled_from(NOT_SPICY), frame=st.sampled_from(FRAMES + ["{x} {d} Madhapur me", "{d} {x}, Gachibowli lo",
                                                                     "mujhe veg chahiye par {x}, Madhapur me"]),
       d=st.sampled_from(DISHES))
def test_property_a_not_spicy_sentence_never_makes_a_spicy_filter(run, x, frame, d):
    u = run(frame.format(x=x, d=d)).understood
    assert u.min_spice is None, frame.format(x=x, d=d)


# ── "kodi guddu" (hen's egg) ──
@pytest.mark.parametrize("q", ["kodi guddu curry", "kodi guddu kura", "kodiguddu curry", "కోడి గుడ్డు కూర",
                               "kodi guddu curry Madhapur lo"])
def test_kodi_guddu_curry_is_egg_curry(run, ref, q):
    m = run(q)
    assert m.status == "exact" and names(m, ref)[0] == "Egg Curry", (q, m.status, names(m, ref))


def test_egg_dishes_keep_their_non_veg_treatment(db_conn, ref):
    """Egg counts as non-veg (catalogue note). The new spelling changes how the dish is found, not how it is filtered."""
    assert ref.dish_index.dishes["egg-curry"]["is_veg"] is False
    r = search_dishes(db_conn, "kodi guddu curry", area="Madhapur")
    assert r["status"] == "ok" and r["results"] and all(i["is_veg"] is False for i in r["results"])
    assert any("egg" in i["name"].lower() for i in r["results"])
    veg = search_dishes(db_conn, "kodi guddu curry", area="Madhapur", is_veg=True)
    assert not any("egg curry" in i["name"].lower() for i in veg.get("results", []))
