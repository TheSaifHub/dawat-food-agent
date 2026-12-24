"""The Kannada pack (v1.1 feature 3, D-123). No model is ever called. test_lang.py already runs its general checks on every pack, and
test_languages_unchanged.py proves the other languages are untouched; this file is what is special to Kannada."""

import json
from itertools import product

import pytest
from rapidfuzz.distance import DamerauLevenshtein

from app import config, lang
from app.agent import intent, ledger, llm, notes, offer, picks
from app.agent.loop import run_turn
from app.agent.prompts import NUMBER_WORDS, TOKEN_CAP, for_language, system_prompt
from app.agent.tools import tool_schemas
from app.tools import cart, dish_query, preferences
from app.tools.areas import resolve_area
from app.tools.consent import DIET_YES, REMOVE_YES, REPLACE_YES, consent, only_hesitation
from app.tools.dish_query import understand
from app.tools.dishes import search_dishes, user_quantity_budget
from app.tools.reference import get_reference
from tests.test_agent_loop import BUSY, PROMPT, Script, stating_total, users, veg_item  # noqa: F401 (fixtures)
from tests.test_chat_api import client, model, post, signed_in  # noqa: F401 (fixtures)
from tests.test_picks import dishes, history_with
from tests.test_picks_api import V1_0_REPLY_KEYS, reply_of

BOTH = [("kn",), ("ta", "kn"), ("kn", "ta")]                    # alone, and next to Tamil in either order


@pytest.fixture(params=BOTH, ids="+".join)
def kn(monkeypatch, request):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", request.param)
    return lang.load("kn")


@pytest.fixture
def only(monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("kn",))
    return lang.load("kn")


def read(ref, text):
    def exact(t):
        r = resolve_area(ref, t)
        return r["status"] == "ok" and r.get("matched_by") == "exact"
    score = lambda t: 2 if resolve_area(ref, t)["status"] in ("ok", "confirm_area", "outside_coverage") else 0      # noqa: E731
    return understand(text, ref.dish_index, score, exact, packs=True)


# ─── off by default ──────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("codes", [(), ("ta",)])
def test_nothing_is_kannada_until_kannada_is_switched_on(monkeypatch, codes):
    assert config.EXTRA_LANGUAGES == ()                          # the default
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", codes)
    for m in ("ಹೌದು", "houdu", "order maadi"):
        assert lang.detect(m) is None and consent(m)["consent"] == "unclear", m
    assert lang.to_core("ಕೋಳಿ ಬಿರಿಯಾನಿ") == "ಕೋಳಿ ಬಿರಿಯಾನಿ" and picks.parse("ಎರಡು")["kind"] == "none"


def test_the_route_lists_it_as_a_preview_only_when_on(monkeypatch):
    assert client.get("/languages").json()["languages"] == []
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("kn",))
    assert client.get("/languages").json()["languages"] == [{"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ", "preview": True}]


def test_the_invisible_joiner_is_dropped_only_in_kannada_words_and_only_when_kannada_is_on(monkeypatch):
    others = ["మాధాపూర్\u200cలో", "ஆர்டர்\u200cசெய்", "order\u200cnow", "ऑर्डर\u200dकरो"]
    for codes in ((), ("ta",), ("ta", "kn"), ("kn",)):
        monkeypatch.setattr(config, "EXTRA_LANGUAGES", codes)
        assert [lang.fold(w) for w in others] == others
        assert lang.fold("ಕಾರ್ಟ್\u200cನಲ್ಲಿ") == ("ಕಾರ್ಟ್ನಲ್ಲಿ" if "kn" in codes else "ಕಾರ್ಟ್\u200cನಲ್ಲಿ")


# ─── consent ─────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("message", ["ಹೌದು", "ಹೌದು!", "ಸರಿ", "ಓಕೆ", "ಖಂಡಿತ", "ಹೌದು, ಆರ್ಡರ್ ಮಾಡಿ", "ಆರ್ಡರ್ ಹಾಕಿ", "ಆರ್ಡರ್\u200c ಮಾಡಿ", "houdu", "Houduuu", "haudu", "sari",
                                     "sari, order maadi", "order maadi", "ordr maadi", "order haaki", "confirm maadi", "ಹೌದು ಧನ್ಯವಾದ", "houdu dhanyavadagalu", "Yes"])
def test_a_clear_kannada_yes(kn, message):
    assert consent(message)["consent"] == "yes"


@pytest.mark.parametrize("message", ["ಬೇಡ", "ಇಲ್ಲ", "ಸರಿ ಬೇಡ", "ಆರ್ಡರ್ ಮಾಡಬೇಡಿ", "ಆರ್ಡರ್ ಮಾಡ್ಬೇಡಿ", "ಮಾಡ ಬೇಡಿ", "ಇರಿ", "ಆಮೇಲೆ", "ಒಂದು ನಿಮಿಷ, ಸರಿ", "ರದ್ದು ಮಾಡಿ", "beda", "bedaa", "illa",
                                     "sari beda", "houdu, beda", "order maadbedi", "order maadabeda", "order haakbedi", "order kodbedi", "sari, aamele", "swalpa iri", "iri",
                                     "nillisi", "order beda maadi", "order maada beda", "cancel maadi", "no"])
def test_a_kannada_no_or_wait_is_never_a_yes(kn, message):
    assert consent(message)["consent"] == "no"


@pytest.mark.parametrize("message", [
    "ಮಾಡಿ", "ಮಾಡು", "ಮಾಡಿ!", "ಸರಿ ಮಾಡಿ", "maadu",               # "do it" alone, the start of "don't do it": held back until a speaker approves (D-124)
    "beku", "saaku", "maadi", "ok maadi", "order maadla?", "order maadabahuda", "ಆರ್ಡರ್ ಮಾಡಲಾ?", "ಹೌದಾ?", "ಹೌದು...", "sari dhanyavadagalu", "ಸರಿ ಧನ್ಯವಾದಗಳು", "ಆಯ್ತು", "sari aaytu",
    "ಸರಿ ಆದರೆ ಒಂದು ಕೋಕ್ ಸೇರಿಸಿ", "houdu, ondu coke haaki", "ಹೌದು 👎", "swalpa", "dhanyavadagalu", "ಬಿರಿಯಾನಿ", "houdu madhapur alli", "ಆಗಲಿ",
    "maadbidi", "order maadbidi", "ಮಾಡಿಬಿಡಿ", "ಮಾಡ್ಬಿಡಿ",       # "go ahead", but one letter from maadbedi, "don't"
    "aagali",                                                  # "let it be so" in Kannada, "must wait" in Telugu
    "order kodi",                                              # "place the order" in Kannada, "order chicken" in Telugu
])
def test_anything_unclear_in_kannada_asks_again(kn, message):
    assert consent(message)["consent"] == "unclear"


def test_one_slip_of_the_finger_never_turns_a_no_into_a_yes(only):
    yes = {w for p in only.consent["yes"] | only.consent["replace"] | only.consent["remove"] | only.consent["diet"] for w in p}
    no = {p[0] for p in only.consent["no"] if len(p) == 1 and len(p[0]) > 3}
    assert not [(a, b) for a, b in product(yes, no) if a not in no and DamerauLevenshtein.distance(a, b) < 2]
    for a in ("maadbedi", "maadabedi", "haakbedi", "ಮಾಡ್ಬೇಡಿ", "ಮಾಡಬೇಡಿ"):       # every word one letter away from a "don't"
        for i in range(len(a)):
            for c in {*"aeiou", "ಿ", "ಬ", ""}:
                assert consent(f"order {a[:i]}{c}{a[i + 1:]}")["consent"] != "yes"


def test_the_extra_yes_words_count_only_for_their_own_question(kn):
    for message, table in (("badalisi", REPLACE_YES), ("ಬದಲಾಯಿಸಿ", REPLACE_YES), ("snehitarige", DIET_YES), ("ಸ್ನೇಹಿತರಿಗೆ", DIET_YES), ("tegedubidi", REMOVE_YES),
                           ("ತೆಗೆದುಬಿಡಿ", REMOVE_YES)):
        assert consent(message, table)["consent"] == "yes"
        assert consent(message)["consent"] == "unclear"
        assert all(consent(message, t)["consent"] == "unclear" for t in (REPLACE_YES, DIET_YES, REMOVE_YES) if t is not table)


def test_waiting_is_not_refusing(kn):
    assert only_hesitation(consent("iri")) and only_hesitation(consent("ಒಂದು ನಿಮಿಷ")) and not only_hesitation(consent("iri, beda"))


@pytest.mark.parametrize("message, orders", [("ಹೌದು, ಆರ್ಡರ್ ಮಾಡಿ", True), ("houdu, order maadi", True), ("Yes", True), ("ಬೇಡ", False), ("order maadbedi", False),
                                             ("order maadbidi", False), ("order maadla", False), ("sari dhanyavadagalu", False)])
def test_only_a_clear_kannada_yes_reaches_payment(db, users, only, monkeypatch, message, orders):
    user = users["priya"]
    item, branch = veg_item(db).values()
    cart.add_to_cart(db, user, item, branch, 1)
    cart.set_delivery(db, user, area="Madhapur")
    shown = run_turn(db, [], "cart torisi", user, chat=Script([("view_cart", {})], stating_total("Order maadla?")), **PROMPT)
    card = shown.card
    monkeypatch.setattr(intent, "classify", lambda *_: intent._unused("model unavailable"))
    chat = Script([("confirm_cart", {"cart_id": card["cart_id"], "quote_id": card["quote_id"]}), ("place_order", {"cart_id": card["cart_id"]})], "...")
    turn = run_turn(db, shown.messages, message, user, chat=chat, **PROMPT)
    assert bool(turn.payment) is orders and ("place_order" in offer.offered(shown.messages, message)) is orders


def test_the_classifier_prompt_names_kannada_only_for_a_kannada_message(kn):
    assert "or Kannada (Latin letters or Kannada script)" in intent._prompt_for("houdu") and "Kannada" not in intent._prompt_for("haan")


# ─── which language ──────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("message, style", [("ಮಾಧಾಪುರದಲ್ಲಿ ಬಿರಿಯಾನಿ", "script"), ("nanage biryani beku", "latin"), ("biryani ಬೇಕು", "script"), ("madhapur alli dosa ideya", "latin")])
def test_a_kannada_message_is_seen_in_both_ways_of_writing(kn, message, style):
    assert (lang.detect(message).code, lang.detect(message).style) == ("kn", style)


@pytest.mark.parametrize("message", [
    "maadi Madhapur, biryani kaavali", "rendu kodi biryani", "tindi kaavali", "modalu menu chupinchu", "biryani aagali", "swalpa karam",       # Telugu
    "jaasti teekha mat karo", "nange pair", "kammi mirchi", "saaku nahi", "thaali chahiye", "2 ne bola",                                    # Hinglish / Dakhni
    "show me the menu", "chicken dose", "sari", "anna, one biryani", "corn on the cob",                                                      # English, shared
    "biriyani", "madhapur", "chitranna", "puliyogare"])
def test_words_other_languages_share_never_make_a_message_kannada(kn, message):
    assert lang.detect(message) is None


def test_tamil_and_kannada_side_by_side(monkeypatch):
    for codes in (("ta", "kn"), ("kn", "ta")):
        monkeypatch.setattr(config, "EXTRA_LANGUAGES", codes)
        for m, code in (("enakku biryani venum", "ta"), ("nanage biryani beku", "kn"), ("எனக்கு", "ta"), ("ನನಗೆ", "kn"), ("vendam", "ta"), ("beda", "kn")):
            assert lang.detect(m).code == code, m
        said = [{"role": "user", "content": "nanage biryani beku"}, {"role": "assistant", "content": "ok"}]
        assert lang.spoken(said, "Yes").code == lang.spoken(said, "sari").code == "kn"
        assert lang.spoken(said, "show me pizza instead") is None and lang.spoken(said, "enakku venum").code == "ta"


# ─── the request ─────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("kannada, english", [
    ("ಮಾಧಾಪುರ್‌ನಲ್ಲಿ 300 ರೂಪಾಯಿ ಒಳಗೆ ಚಿಕನ್ ಬಿರಿಯಾನಿ", "chicken biryani under 300 in Madhapur"),
    ("ಮಾಧಾಪುರದಲ್ಲಿ ಚಿಕನ್ ಬಿರಿಯಾನಿ ₹300 ಒಳಗೆ", "chicken biryani under 300 in Madhapur"),
    ("madhapur alli chicken biryani 300 rupayi olage beku", "chicken biryani under 300 in Madhapur"),
    ("madhapuralli koli biryani 300 olage haaki", "chicken biryani under 300 in Madhapur"),
    ("madhapuradalli chicken biryani 300 rupayiginta kadime", "chicken biryani under 300 in Madhapur"),
    ("ಎರಡು ಚಿಕನ್ ಬಿರಿಯಾನಿ 500 ರೂಪಾಯಿ ಒಳಗೆ ಬೇಕು", "2 chicken biryani under 500"),
    ("chicken biryani eradu beku, 500 rupayi olage", "2 chicken biryani under 500"),
    ("ಮೂರು ಬಟರ್ ನಾನ್ ಕೊಡಿ", "3 butter naan"), ("naalku idli beku", "4 idli"),
    ("ಮಾಂಸಾಹಾರ ಬೇಡ, ದೋಸೆ", "dosa no non veg"), ("sasyahari maatra beku, khaara kadime", "veg only, less spicy"),
    ("ಗಚ್ಚಿಬೌಲಿಯಲ್ಲಿ ಸಸ್ಯಾಹಾರ ಮಾತ್ರ, ಖಾರ ಬೇಡ", "veg only, not spicy in Gachibowli"), ("tumba khaara beku", "very spicy"),
    ("nanage mutton biryani beku", "mutton biryani"), ("ದೋಸೆ ₹80", "dosa ₹80"), ("mosaranna beku", "curd rice"), ("masale dose beku", "masala dosa"),
    ("ಇಬ್ಬರಿಗೆ ಬಿರಿಯಾನಿ", "biryani for 2 people"), ("moovarige biryani beku", "biryani for 3 people"),
    # "kodi": give in Kannada, chicken in Telugu
    ("biryani kodi, nanage beku", "biryani"), ("veg biryani kodi, namage beku", "veg biryani"), ("kodi biryani beku", "chicken biryani"), ("kodi 65 beku", "chicken 65"),
    # numbers inside dish names
    ("ಚಿಕನ್ 65 ₹150", "chicken 65 ₹150"), ("ಚಿಕನ್65 ₹150", "chicken 65 ₹150"), ("ಎರಡು ಚಿಕನ್ 65 300 ರೂಪಾಯಿ ಒಳಗೆ", "2 chicken 65 under 300"),
    ("eradu chicken 65 300 rupayi olage beku", "2 chicken 65 under 300"), ("chicken 65 beku", "chicken 65"), ("ಗೋಬಿ 65 ₹200", "gobi 65 ₹200"),
    ("chicken 65 65 rupayi olage beku", "chicken 65 under 65"),
])
def test_a_kannada_request_is_read_exactly_as_the_english_one(db, kn, kannada, english):
    ref = get_reference(db)
    a, b = read(ref, kannada), read(ref, english)
    for field in ("quantity", "people", "max_price", "is_veg", "min_spice", "max_spice", "ask"):
        assert getattr(a.understood, field) == getattr(b.understood, field), field
    assert (a.understood.area_text or "").lower() == (b.understood.area_text or "").lower()
    assert set(a.tiers) == set(b.tiers) and not a.understood.unmatched_words


def test_a_group_and_an_unclear_diet_are_not_guessed(db, kn):
    ref = get_reference(db)
    for text in ("4 ಜನಕ್ಕೆ 1000 ರೂಪಾಯಿ ಒಳಗೆ ಊಟ ಬೇಕು", "4 janakke 1000 rupayi olage oota beku"):
        got = read(ref, text).understood
        assert (got.people, got.quantity, got.max_price) == (4, None, 1000)
    for text in ("sasyahari illa beku", "chicken illade biryani", "ಮೊಟ್ಟೆ ಇಲ್ಲದೆ ಬಿರಿಯಾನಿ", "swalpa khaara beku"):
        assert read(ref, text).status == "clarify", text


def test_the_search_and_the_budget_guard_are_the_same(db, kn):
    a = search_dishes(db, "ಚಿಕನ್ ಬಿರಿಯಾನಿ", "ಮಾಧಾಪುರ್", max_price=300)
    assert a["status"] == "ok" and a["results"] == search_dishes(db, "chicken biryani", "Madhapur", max_price=300)["results"]
    assert user_quantity_budget(db, "ಎರಡು ಚಿಕನ್ ಬಿರಿಯಾನಿ 300 ರೂಪಾಯಿ ಒಳಗೆ") == user_quantity_budget(db, "eradu chicken biryani beku 300 rupayi olage") == (2, 300, {"chicken", "biryani"})


def test_every_area_and_dish_word_in_the_pack_is_known(db, only):
    ref = get_reference(db)
    for words, name in only.areas.items():
        assert resolve_area(ref, " ".join(words)) | {"input": 0} == resolve_area(ref, name) | {"input": 0}
        assert resolve_area(ref, name)["status"] in ("ok", "outside_coverage"), name
    for text in ("ಮಾಧಾಪುರ್‌ನಲ್ಲಿ", "ಮಾಧಾಪುರದಲ್ಲಿ", "ಮಾಧಾಪುರಲ್ಲಿ", "ಗಚ್ಚಿಬೌಲಿಯಲ್ಲಿ"):
        assert resolve_area(ref, text)["area"]["name"] in ("Madhapur", "Gachibowli"), text
    idx = ref.dish_index
    known = idx.dish_vocab | {w for t in idx.terms for w in t.split()} | dish_query.NEGATORS | dish_query.INTENSIFIERS | dish_query.SPICE_DOUBT | \
        dish_query.FILLERS | dish_query.AREA_AFTER | {"people", "rupees", "or", "less"}
    assert not [(k, v) for k, v in only.words.items() if not all(w in known or w.isdigit() for w in v.split())]
    r = resolve_area(ref, "ಮಣಿಕೊಂಡದಲ್ಲಿ")
    assert r["status"] == "outside_coverage" and r["name"] == "Manikonda"


# ─── picks ───────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("message, n", [("ಎರಡು", 2), ("ಎರಡನೇ", 2), ("ಎರಡನೆಯದು ಬೇಕು", 2), ("eradaneyadu", 2), ("eradu haaki", 2), ("mooru", 3), ("mooraneyadu beku", 3), ("modalane", 1),
                                        ("ಮೊದಲನೆಯದು", 1), ("ondu", 1), ("2ನೇ", 2), ("2 ನೆಯದು", 2), ("ಕೊನೆಯದು", 4), ("koneyadu", 4)])
def test_a_kannada_pick(kn, message, n):
    got = picks.resolve(history_with(dishes(4)), message)
    assert got["type"] == "pick" and got["n"] == n and got["item"] == dishes(4)["items"][n - 1]


@pytest.mark.parametrize("message", ["eradu biryani", "ಎರಡು ಬಿರಿಯಾನಿ", "2 janakke", "eradu beda", "ಎರಡು ಬೇಡ", "beku", "rendu kodi", "modalu", "eradaneya bele eshtu"])
def test_what_is_not_a_kannada_pick(kn, message):
    assert picks.resolve(history_with(dishes(4)), message) is None


def test_a_refused_pick_is_answered_in_kannada_without_the_model(db, only, monkeypatch):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)
    history = [{"role": "user", "content": "nanage biryani beku"}, {"role": "assistant", "content": "ok", picks.CHOICES_KEY: dishes(3)}]
    assert run_turn(db, history, "9", None, chat=Script(), **PROMPT).reply == "1 rinda 3 varegu ondu number select maadi."
    assert run_turn(db, history, "ಒಂಬತ್ತು", None, chat=Script(), **PROMPT).reply == "1 ರಿಂದ 3 ರವರೆಗೆ ಒಂದು ಸಂಖ್ಯೆ ಆರಿಸಿ."


# ─── the prompt and what code says ───────────────────────────────────────────────────────────────────────

def test_the_prompt_is_swapped_and_under_the_cap_with_picks_on(only):
    import litellm
    tools = json.dumps(tool_schemas(), ensure_ascii=False)
    for version in ("v8", "v10"):
        text = system_prompt(version)[0]
        for style in ("script", "latin"):
            swapped, label = for_language(text, version, lang.Spoken(only, style))
            assert label == f"{version}+kn1" and "Rule 1: reply in Kannada" in swapped and "Tamil" not in swapped
            assert swapped.split("# Rule 2")[1].replace(only.data["prompt"]["number_words"], NUMBER_WORDS) == text.split("# Rule 2")[1]
            assert litellm.token_counter(model="gpt-4o", text=swapped + tools) <= min(TOKEN_CAP, litellm.token_counter(model="gpt-4o", text=text + tools))


def test_a_busy_model_the_cart_check_and_a_reply_that_was_only_a_note_answer_in_kannada(db, users, only):
    item, branch = veg_item(db).values()
    turn = run_turn(db, [], "ಸಾಂಬಾರ್ ಬೇಕು", users["priya"], chat=Script(BUSY), **PROMPT)
    assert turn.status == "busy" and turn.reply == only.data["say"][llm.BUSY_MESSAGE]["script"]
    adds = [("add_to_cart", {"item_id": item, "branch_id": branch, "qty": q}) for q in (1, 99)]
    turn = run_turn(db, [], "sambar beku", users["priya"], chat=Script(adds, "Sari."), **PROMPT)
    assert "Serisalaagide" in turn.ledger["text"] and f"hecchandre {ledger.MAX_QTY} maatra" in turn.ledger["text"] and "Added" not in turn.ledger["text"]
    for note in ("[The app showed this card under your reply: x]", "[ಈ ಕಾರ್ಡ್ ಅನ್ನು ಆ್ಯಪ್ ತೋರಿಸಿದೆ: ಆರ್ಡರ್ ಮಾಡಲಾ?]", "[ಆಪ್ ಈ ಪಟ್ಟಿಯನ್ನು ತೋರಿಸಿದೆ]"):
        assert run_turn(db, [], "namaskara", None, chat=Script(note), **PROMPT).reply == only.data["say"][notes.NOTHING_LEFT]["latin"]
    plain = "ಚಿಕನ್ 65 [ಅರ್ಧ] ₹250."
    assert notes.strip_notes(plain) == (plain, 0)


def test_a_kannada_request_to_remember_or_forget_is_offered_first(db, users, kn):
    u = users["arjun"]
    save = lambda key, value, w: preferences.save_preference(db, u, key, value, "chat_request", w, w)["status"]          # noqa: E731
    for w in ("ನಾನು ಸಸ್ಯಾಹಾರಿ, ನೆನಪಿಟ್ಟುಕೊಳ್ಳಿ", "naanu sasyahari, nenapittukolli"):
        assert offer.wants_preferences([], w)
        assert save("diet", "vegetarian", w) == "confirm_preference" and save("diet", "non_vegetarian", w) == "not_requested"
    assert save("diet", "vegetarian", "naanu maamsahari, nenapittukolli") == "not_requested"
    assert not offer.wants_preferences([], "sasyahari biryani beku")
    w = "khaara illade beku, yaavagalu nenapittukolli"
    assert save("max_spice", 0, w) == "confirm_preference" and save("max_spice", 3, w) == "not_requested"
    preferences.save_preference(db, u, "diet", "vegetarian", "settings")
    w = "naanu sasyahari antha heliddu maretubidi"
    assert preferences.delete_preference(db, u, "diet", "chat_request", w, w)["status"] == "confirm_preference"
    assert preferences.delete_preference(db, u, "diet", "chat_request", "naanu sasyahari", "naanu sasyahari")["status"] == "not_requested"


def test_the_reply_is_labelled_a_preview_only_on_a_kannada_turn(signed_in, monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("kn",))
    model(monkeypatch, "Hello!")
    assert set(reply_of(post(signed_in["priya"], {"message": "hi there friend"}))) == V1_0_REPLY_KEYS
    model(monkeypatch, "Namaskara!")
    reply = reply_of(post(signed_in["priya"], {"message": "namaskara, yenu ide"}))
    assert set(reply) == V1_0_REPLY_KEYS | {"language"} and reply["language"] == {"code": "kn", "name": "Kannada", "preview": True}
