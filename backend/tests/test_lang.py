"""Extra chat languages (v1.1 feature 3, D-119): the shared part and the Tamil pack. No model is ever called.

The two promises tested hardest: English, Hinglish and Telugu behave exactly the same with the switch on, and only a clear Tamil
yes places an order."""

import json
import uuid
from pathlib import Path

import litellm
import pytest
from rapidfuzz.distance import DamerauLevenshtein

from app import config, lang
from app.agent import cards, intent, ledger, llm, loop, notes, offer, picks
from app.agent.loop import run_turn
from app.agent.prompts import NUMBER_WORDS, for_language, system_prompt
from app.agent.tools import tool_schemas
from app.text import tokens
from app.tools import consent as consent_module
from app.tools import cart, dish_query, preferences
from app.tools.areas import resolve_area
from app.tools.consent import DIET_YES, REMOVE_YES, REPLACE_YES, consent, only_hesitation
from app.tools.dish_query import understand
from app.tools.dishes import search_dishes, user_quantity_budget
from app.tools.reference import get_reference
from tests.test_agent_loop import BUSY, PROMPT, Script, stating_total, users, veg_item  # noqa: F401 (fixtures)
from tests.test_chat_api import client, events, model, post, signed_in  # noqa: F401 (fixtures)
from tests.test_picks import dishes, history_with
from tests.test_picks_api import V1_0_REPLY_KEYS, reply_of

CODES = lang.available()
EVALS = Path(__file__).resolve().parents[2] / "evals"


@pytest.fixture
def ta(monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))
    return lang.load("ta")


def readers(ref):
    def score(t):
        return 2 if resolve_area(ref, t)["status"] in ("ok", "confirm_area", "outside_coverage") else 0

    def exact(t):
        r = resolve_area(ref, t)
        return r["status"] == "ok" and r.get("matched_by") == "exact"
    return score, exact


def read(ref, text):
    return understand(text, ref.dish_index, *readers(ref), packs=True)


def core_messages() -> list[str]:
    """Everything a user says in the English, Hinglish and Telugu eval cases, and every phrase of the consent tables."""
    said = []
    for f in EVALS.glob("*_cases.json"):
        if f.name not in ("tamil_cases.json", "kannada_cases.json"):
            said += [t["say"] for c in json.loads(f.read_text(encoding="utf-8"))["cases"] for t in c["turns"]
                     if "language" not in t.get("expect", {})]            # a case in an extra language, in another file
    for name in ("YES", "NO", "FILLER", "THANKS", "ACK", "REPLACE_YES", "DIET_YES", "REMOVE_YES"):
        said += [" ".join(p) for p in getattr(consent_module, name)]
    return said


# ─── off by default, and no change for the other languages ───────────────────────────────────────────────

def test_the_switch_is_off_by_default_and_then_nothing_runs():
    assert config.EXTRA_LANGUAGES == () and lang.active() == []
    assert lang.detect("ஆமா") is None and lang.to_core("கோழி பிரியாணி") == "கோழி பிரியாணி"
    assert consent("ஆமா")["consent"] == consent("aama, order pannunga")["consent"] == "unclear"
    assert picks.parse("ரெண்டு")["kind"] == "none" and not offer.wants_preferences([], "idha nyabagam vechuko")


def test_a_code_without_a_word_file_is_ignored(monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("xx", "ta"))
    assert [p.code for p in lang.active()] == ["ta"]


def test_english_hinglish_and_telugu_are_the_same_with_the_switch_on(db, monkeypatch):
    ref = get_reference(db)
    messages = core_messages()
    assert len(messages) > 500

    def everything(m):
        return (consent(m), consent(m, REPLACE_YES), consent(m, DIET_YES), consent(m, REMOVE_YES), only_hesitation(consent(m)),
                picks.parse(m), offer.wants_preferences([], m), read(ref, m), user_quantity_budget(db, m), intent._prompt_for(m))
    before = [everything(m) for m in messages]
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", tuple(CODES))
    for m, was in zip(messages, before):
        assert lang.detect(m) is None, m
        assert everything(m) == was, m


@pytest.mark.parametrize("code", CODES)
def test_no_marker_or_consent_word_means_something_in_another_language(db, code):
    pack, ref = lang.load(code), get_reference(db)
    idx = ref.dish_index
    taken = set(consent_module._KNOWN) | set(picks._WORD_NUMBERS) | picks._FILLERS | idx.dish_vocab
    taken |= {w for t in idx.terms for w in t.split()}
    for name in ("FILLERS", "SOFT", "NEGATORS", "EXCLUDERS", "SPICE_DOUBT", "INTENSIFIERS", "PEOPLE_WORDS", "EXTRA_NUMBERS",
                 "AREA_BEFORE", "AREA_AFTER"):
        taken |= set(getattr(dish_query, name))
    taken |= {w for a in ref.areas.values() for w in tokens(a["name"])} | {w for r in ref.restaurants.values() for w in tokens(r["name"])}
    taken = {lang.fold(w) for w in taken}
    assert not pack.markers & taken
    assert not any(pack.markers & (lang.load(c).markers | lang.load(c).consent_words) for c in CODES if c != code)
    shared = {w for w in pack.consent_words & taken if w not in {"order", "confirm", "place", "replace", "remove", "friend", "bok"}}
    assert shared <= {"nimisham", "sari", "tumba"}                           # part of "oru nimisham" (one minute), a wait in Telugu too


# ─── every pack is complete ──────────────────────────────────────────────────────────────────────────────

SENTENCES = [picks.PICK_RANGE, picks.ONLY_ONE, picks.ONE_AT_A_TIME, picks.NO_LIST_REPLY, picks.STALE_REPLY, llm.BUSY_MESSAGE,
             loop.BUSY_WITH_CART, loop.STEP_CAP_MESSAGE, loop.CANCELLED_MESSAGE, loop.CANCELLED_WITH_CART, *ledger.LIMIT_REASONS,
             notes.ASK_ORDER, notes.ASK_CARD, notes.ASK_PICK, notes.ASK_PAY, notes.NOTHING_LEFT, ledger.STUCK + "{why})", ledger.GENERIC, "couldn't be confirmed in your cart", "an item",
             "Cart check (from your cart, not from the chat):", "✓ Added: {item}", "✗ Not added: {item} — {reason}",
             "Your cart now has items from {n} restaurant.", "Your cart now has items from {n} restaurants.",
             *(r for k, r in ledger.REASONS.items() if k not in ("too_far", "qty_limit", "too_many_restaurants"))]


@pytest.mark.parametrize("code", CODES)
def test_every_sentence_code_writes_is_translated_with_its_numbers(code):
    pack = lang.load(code)
    import re
    for text in SENTENCES:
        for style in ("script", "latin"):
            said = pack.data["say"][text][style]
            holes = set(re.findall(r"{(\w+)}", text)) - {"why"}
            assert set(re.findall(r"{(\w+)}", said)) == holes, (text, style)
            assert pack.has_script(said) == (style == "script"), (text, style)
            assert set(re.findall(r"\d+", said)) == set(re.findall(r"\d+", text)), (text, style)


@pytest.mark.parametrize("code", CODES)
def test_a_single_yes_word_close_to_a_no_word_is_not_a_yes_before_a_speaker_approves_it(code):
    """D-124, for every language: one word that starts like a "don't" word, or is two letters from one, makes Dawat ask again."""
    pack = lang.load(code)
    close = {y[0] for y in pack.consent["yes"] if len(y) == 1 for n in pack.consent["no"] - pack.consent["hesitation"]
             if n[0][:3] == y[0][:3] or DamerauLevenshtein.distance(y[0], " ".join(n)) <= 2}
    assert not close


@pytest.mark.parametrize("code", CODES)
def test_every_held_back_word_asks_again(monkeypatch, code):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", (code,))
    for w in lang.load(code).data["consent"].get("ask_again", []):
        assert consent(w)["consent"] == "unclear", w


@pytest.mark.parametrize("code", CODES)
def test_a_pack_never_says_yes_and_no_with_the_same_word(code):
    c = lang.load(code).consent
    said_yes = c["yes"] | c["replace"] | c["diet"] | c["remove"]
    assert not said_yes & c["no"]
    singles = {p[0] for p in c["no"] if len(p) == 1}
    assert not {w for p in said_yes for w in p} & singles          # no "no" hidden inside a longer yes
    assert not (c["filler"] | c["thanks"] | c["ack"]) & (said_yes | c["no"])


# ─── consent: only a clear yes ───────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("message", ["ஆமா", "ஆமாம்!", "ஆம்", "சரி", "ஆமா, ஆர்டர் பண்ணுங்க", "ஆர்டர் போடுங்க", "aama", "Aamaaa", "aamam", "seri",
                                     "seri pa", "order pannunga", "order podunga", "ordr pannunga", "confirm pannunga", "ஆமா நன்றி", "Yes"])
def test_a_clear_tamil_yes(ta, message):
    assert consent(message)["consent"] == "yes"


@pytest.mark.parametrize("message", ["வேண்டாம்", "வேணாம்", "இல்லை", "சரி வேண்டாம்", "ஆர்டர் பண்ணாதீங்க", "இருங்க", "அப்புறம்", "ஒரு நிமிஷம், சரி", "venda",
                                     "vendaam", "venam", "illa", "illai", "seri venda", "aama, illa", "order pannadhinga", "order podadheenga",
                                     "order panna vendam", "seri, apram", "iru", "porunga", "niruthunga", "no", "cancel pannunga"])
def test_a_tamil_no_or_wait_is_never_a_yes(ta, message):
    assert consent(message)["consent"] == "no"


@pytest.mark.parametrize("message", ["amma", "aam", "podu", "podunga", "venum", "podhum", "order pannalama", "aama?", "ஆமாவா?", "seri...", "seri nandri",
                                     "சரி நன்றி", "ஓகே சூப்பர்", "சரி ஆனா ஒரு கோக் சேருங்க", "seri, oru coke serunga", "aama 👎", "konjam", "nandri", "pa",
                                     "yaaru", "பிரியாணி", "aama madhapur la", "order panna mudiyuma", "seri seri biryani"])
def test_anything_unclear_in_tamil_asks_again(ta, message):
    assert consent(message)["consent"] == "unclear"


DO_IT = ["பண்ணு", "பண்ணுங்க", "பண்ணிடு", "பண்ணிடுங்க", "pannu", "pannunga", "pannidu", "pannidunga"]


def test_the_eight_held_back_words_are_listed(ta):
    assert ta.data["consent"]["ask_again"] == DO_IT


@pytest.mark.parametrize("word", DO_IT)
def test_do_it_alone_in_tamil_is_never_a_yes(ta, word):
    """D-125: "don't do it" (pannadhinga) starts the same way, so Dawat asks again until a Tamil speaker approves the word."""
    said = [word, word.upper(), word + "!", f"{word} {word}", f"{word} pa", f"please {word}", f"{word} ப்ளீஸ்", f"{word} nandri"]
    for message in said:
        for table in (frozenset(), REPLACE_YES, DIET_YES, REMOVE_YES):
            assert consent(message, table)["consent"] == "unclear", (message, table)
    assert consent(f"venda, {word}")["consent"] == "no"


@pytest.mark.parametrize("message", [f"{first} {w}" for first, ws in (("ஆர்டர்", DO_IT[:4]), ("கன்ஃபார்ம்", DO_IT[:4]), ("order", DO_IT[4:]), ("confirm", DO_IT[4:]))
                                     for w in ws] + ["place pannu", "place pannunga"])
def test_the_whole_phrase_is_still_a_yes(ta, message):
    assert consent(message)["consent"] == "yes"


def test_the_extra_yes_words_count_only_for_their_own_question(ta):
    for message, table in (("maathunga", REPLACE_YES), ("மாத்துங்க", REPLACE_YES), ("vera oruthar ku", DIET_YES), ("நண்பருக்கு", DIET_YES),
                           ("eduthudunga", REMOVE_YES), ("எடுத்துடுங்க", REMOVE_YES)):
        assert consent(message, table)["consent"] == "yes"
        assert consent(message)["consent"] == "unclear"                # never an order
        assert all(consent(message, t)["consent"] == "unclear" for t in (REPLACE_YES, DIET_YES, REMOVE_YES) if t is not table)


def test_waiting_is_not_refusing(ta):
    assert only_hesitation(consent("irunga")) and only_hesitation(consent("ஒரு நிமிஷம்"))
    assert not only_hesitation(consent("vendam")) and not only_hesitation(consent("iru, vendam"))


# ─── the order itself, end to end on the local database ──────────────────────────────────────────────────

def to_the_card(db, user):
    item, branch = veg_item(db).values()
    cart.add_to_cart(db, user, item, branch, 1)
    cart.set_delivery(db, user, area="Madhapur")
    t2 = run_turn(db, [], "cart kaattunga", user, chat=Script([("view_cart", {})], stating_total("Order pannalama?")), **PROMPT)
    assert t2.card["kind"] == "order"
    return t2.messages, t2.card


@pytest.mark.parametrize("message, orders", [("ஆமா, ஆர்டர் பண்ணுங்க", True), ("aama, order pannunga", True), ("Yes", True), ("வேண்டாம்", False),
                                             ("seri venda", False), ("order pannalama", False), ("seri nandri", False),
                                             *((w, False) for w in DO_IT)])
def test_only_a_clear_tamil_yes_reaches_payment(db, users, ta, monkeypatch, message, orders):
    history, card = to_the_card(db, users["priya"])
    monkeypatch.setattr(intent, "classify", lambda *_: intent._unused("model unavailable"))
    chat = Script([("confirm_cart", {"cart_id": card["cart_id"], "quote_id": card["quote_id"]}), ("place_order", {"cart_id": card["cart_id"]})], "...")
    turn = run_turn(db, history, message, users["priya"], chat=chat, **PROMPT)
    assert bool(turn.payment) is orders
    assert ("place_order" in offer.offered(history, message)) is orders


def test_the_classifier_reads_tamil_and_its_prompt_changes_for_nobody_else(ta):
    assert intent.LANGUAGES in intent._prompt()
    for message in ("ஆமா", "aama"):
        assert intent._prompt_for(message) == intent._prompt().replace(intent.LANGUAGES, intent.LANGUAGES + ", or Tamil (Latin letters or Tamil script)")
    assert intent._prompt_for("haan") == intent._prompt_for("Yes") == intent._prompt()
    assert not intent.verify('{"intent": "yes", "evidence": "seri venda"}', "seri venda")["used"]        # a yes quoting a Tamil no


# ─── the language of a turn ──────────────────────────────────────────────────────────────────────────────

def said(*messages):
    return [m for text in messages for m in ({"role": "user", "content": text}, {"role": "assistant", "content": "ok"})]


@pytest.mark.parametrize("message, style", [("மாதாப்பூர்ல பிரியாணி", "script"), ("enakku biryani venum", "latin"), ("biryani வேணும்", "script"),
                                            ("rendu dosa podunga", "latin")])
def test_a_tamil_message_is_seen_in_both_ways_of_writing(ta, message, style):
    assert (lang.detect(message).code, lang.detect(message).style) == ("ta", style)


def test_a_neutral_message_keeps_the_language_and_a_real_sentence_switches(ta):
    tamil = said("enakku biryani venum")
    for m in ("Yes", "No", "2", "madhapur", "ok", "chicken biryani"):
        assert lang.spoken(tamil, m, {"madhapur", "chicken", "biryani"}).style == "latin", m
    assert lang.spoken([*tamil, *said("Yes", "2")], "ok").style == "latin"
    assert lang.spoken(tamil, "show me the menu please") is None                 # English now
    assert lang.spoken([*tamil, *said("show me pizza instead")], "Yes") is None      # and it stays English
    assert lang.spoken(tamil, "bhai biryani milega") is None
    assert lang.spoken(tamil, "అవును") is None
    assert lang.spoken(tamil, "பிரியாணி").style == "script"                         # the script can change mid-chat
    assert lang.spoken([], "Yes") is None


@pytest.mark.parametrize("version", ["v8", "v9", "v10"])
def test_the_prompt_is_swapped_not_grown(ta, version):
    text, _ = system_prompt(version)
    tools = json.dumps(tool_schemas(), ensure_ascii=False)
    size = litellm.token_counter(model="gpt-4o", text=text + tools)
    for style in ("script", "latin"):
        swapped, label = for_language(text, version, lang.Spoken(ta, style))
        assert label == f"{version}+ta1" and "Tamil" in swapped and "{" not in swapped.split("# Rule 2")[0]
        assert swapped.split("# Rule 2")[1].replace(ta.data["prompt"]["number_words"], NUMBER_WORDS) == text.split("# Rule 2")[1]   # the other rules, word for word
        assert "okati" not in swapped and "Rule 1: reply in Tamil" in swapped
        total = litellm.token_counter(model="gpt-4o", text=swapped + tools)
        assert total <= size                                       # never bigger than the same prompt without the language
        assert total <= 4450 or version == "v9"                    # the cap (test_prompt_cap.py); v9 is no longer served


def sent_prompt(db, history, message):
    chat = Script("ok")
    turn = run_turn(db, history, message, None, chat=chat, system_prompt=system_prompt()[0], prompt_version="v8")
    return chat.seen[0][0]["content"], turn


def test_only_a_tamil_turn_gets_the_tamil_prompt(db, ta):
    plain = system_prompt()[0]
    for m in ("biryani in Madhapur", "bhai biryani milega", "biryani kaavali", "బిర్యానీ", "Yes"):
        text, turn = sent_prompt(db, [], m)
        assert text == plain and turn.language is None, m
    text, turn = sent_prompt(db, [], "மாதாப்பூர்ல பிரியாணி")
    assert "Tamil script" in text and turn.language.style == "script"
    text, turn = sent_prompt(db, said("enakku biryani venum"), "Madhapur")
    assert "Tamil written in English letters" in text and turn.language.style == "latin"


def test_the_prompt_version_of_a_tamil_turn_is_in_the_trace(db, ta):
    chat = Script([("search_dishes", {"query": "biryani", "area": "Madhapur"})], "ok")
    turn = run_turn(db, [], "madhapur la biryani venum", None, chat=chat, system_prompt=system_prompt()[0], prompt_version="v8")
    assert turn.traces[0]["prompt_version"] == "v8+ta1"


# ─── prices, quantities, diet, spice, areas ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("tamil, english", [
    ("மாதாப்பூர்ல 300 ரூபாய்க்குள் சிக்கன் பிரியாணி", "chicken biryani under 300 in Madhapur"),
    ("மாதாப்பூரில் சிக்கன் பிரியாணி ₹300க்குள்ள", "chicken biryani under 300 in Madhapur"),
    ("madhapur la chicken biryani 300 rubaikulla venum", "chicken biryani under 300 in Madhapur"),
    ("madhapurla kozhi biryani 300 kulla podunga", "chicken biryani under 300 in Madhapur"),
    ("ரெண்டு சிக்கன் பிரியாணி 500 ரூபாய்க்குள்ள வேணும்", "2 chicken biryani under 500"),
    ("chicken biryani rendu venum, 500 rubaikulla", "2 chicken biryani under 500"),
    ("மூணு பட்டர் நான் குடுங்க", "3 butter naan"),
    ("அசைவம் வேண்டாம், தோசை", "dosa no non veg"),
    ("saivam mattum venum, kaaram kammiya", "veg only, less spicy"),
    ("கச்சிபௌலியில் சைவம் மட்டும், காரம் வேண்டாம்", "veg only, not spicy in Gachibowli"),
    ("romba kaaram venum", "very spicy"),
    ("enakku mutton biryani venum", "mutton biryani"),
    ("தோசை ₹80", "dosa ₹80"),                          # only the ₹ says that a small number is a price
])
def test_a_tamil_request_is_read_exactly_as_the_english_one(db, ta, tamil, english):
    ref = get_reference(db)
    a, b = read(ref, tamil), read(ref, english)
    for field in ("quantity", "people", "max_price", "is_veg", "min_spice", "max_spice"):
        assert getattr(a.understood, field) == getattr(b.understood, field), field
    assert (a.understood.area_text or "").lower() == (b.understood.area_text or "").lower()
    assert set(a.tiers) == set(b.tiers) and not a.understood.unmatched_words


def test_a_group_and_an_unclear_diet_are_not_guessed(db, ta):
    ref = get_reference(db)
    assert read(ref, "தோசை ₹80").understood.max_price == read(ref, "dosa ₹80").understood.max_price == 80
    got = read(ref, "4 பேருக்கு 1000 ரூபாய்க்குள் சாப்பாடு வேணும்").understood
    assert (got.people, got.quantity, got.max_price) == (4, None, 1000)
    assert read(ref, "saivam illa").status == "clarify" and read(ref, "chicken illama biryani").status == "clarify"


def test_the_search_is_the_same_search(db, ta):
    a = search_dishes(db, "சிக்கன் பிரியாணி", "மாதாப்பூர்", max_price=300)
    b = search_dishes(db, "chicken biryani", "Madhapur", max_price=300)
    assert a["status"] == "ok" and a["results"] == b["results"]


def test_a_budget_with_a_quantity_holds_in_tamil(db, ta):
    assert user_quantity_budget(db, "ரெண்டு சிக்கன் பிரியாணி 300 ரூபாய்க்குள்ள") == (2, 300, {"chicken", "biryani"})
    got = search_dishes(db, "chicken biryani", "Madhapur", user_text="ரெண்டு சிக்கன் பிரியாணி 500 ரூபாய்க்குள்ள வேணும்")
    want = search_dishes(db, "chicken biryani", "Madhapur", user_text="2 chicken biryani under 500")
    assert got["status"] == want["status"] and got.get("results") == want.get("results")
    assert got["filters"]["max_price"] == 500 and all(r["price"] * 2 <= 500 for r in got.get("results", []))
    tamil_query = search_dishes(db, "சிக்கன் பிரியாணி", "Madhapur", user_text="ரெண்டு சிக்கன் பிரியாணி 500 ரூபாய்க்குள்ள வேணும்")
    assert tamil_query["filters"]["max_price"] == 500                  # the model may also search with the user's own words


def test_every_area_in_a_pack_is_a_real_answer(db, ta):
    ref = get_reference(db)
    for words, name in ta.areas.items():
        assert resolve_area(ref, " ".join(words)) | {"input": 0} == resolve_area(ref, name) | {"input": 0}
        assert resolve_area(ref, name)["status"] in ("ok", "outside_coverage"), name


def test_an_area_with_a_tamil_place_ending_is_the_same_area(db, ta):
    ref = get_reference(db)
    for text in ("மாதாப்பூரில்", "மாதாப்பூர்ல", "கச்சிபௌலியில்"):
        got = resolve_area(ref, text)
        assert got["status"] == "ok" and got["area"]["name"] in ("Madhapur", "Gachibowli"), text


def test_every_dish_word_in_a_pack_is_a_word_the_parser_knows(db, ta):
    idx = get_reference(db).dish_index
    known = idx.dish_vocab | {w for t in idx.terms for w in t.split()} | dish_query.NEGATORS | dish_query.INTENSIFIERS | \
        dish_query.SPICE_DOUBT | dish_query.FILLERS | dish_query.AREA_AFTER | {"people", "rupees", "or", "less"}
    for words, core in ta.words.items():
        assert all(w in known or w.isdigit() for w in core.split()), (words, core)


# ─── picks ───────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("message, n", [("2", 2), ("ரெண்டு", 2), ("ரெண்டாவது", 2), ("இரண்டாவது வேணும்", 2), ("rendavadhu", 2), ("rendu podunga", 2), ("moonu", 3),
                                        ("moonavadhu venum", 3), ("mudhal", 1), ("முதல்", 1), ("onnu", 1), ("2 vadhu", 2), ("2-வது", 2), ("கடைசி", 4), ("kadaisi", 4)])
def test_a_tamil_pick(ta, message, n):
    got = picks.resolve(history_with(dishes(4)), message)
    assert got["type"] == "pick" and got["n"] == n and got["item"] == dishes(4)["items"][n - 1]


@pytest.mark.parametrize("message", ["rendu biryani", "ரெண்டு பிரியாணி", "2 perukku", "rendu venda", "ரெண்டு வேண்டாம்", "rendavadhu enna vilai", "venum"])
def test_what_is_not_a_tamil_pick(ta, message):
    assert picks.resolve(history_with(dishes(4)), message) is None


def test_a_refused_pick_is_answered_in_the_users_language_without_the_model(db, ta, monkeypatch):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)
    history = [{"role": "user", "content": "enakku biryani venum"}, {"role": "assistant", "content": "ok", picks.CHOICES_KEY: dishes(3)}]
    turn = run_turn(db, history, "9", None, chat=Script(), **PROMPT)
    assert turn.reply == "1 mudhal 3 varai oru number select pannunga." and turn.choices == dishes(3)
    turn = run_turn(db, history, "ஒன்பது", None, chat=Script(), **PROMPT)
    assert turn.reply == "1 முதல் 3 வரை ஒரு எண்ணை தேர்ந்தெடுங்க."
    turn = run_turn(db, [], "rendavadhu", None, chat=Script(), **PROMPT)
    assert turn.reply == ta.data["say"][picks.NO_LIST_REPLY]["latin"]


# ─── the sentences code writes ───────────────────────────────────────────────────────────────────────────

def test_a_busy_model_and_the_cart_check_answer_in_tamil(db, users, ta):
    item, branch = veg_item(db).values()
    turn = run_turn(db, [], "சாம்பார் வேணும்", users["priya"], chat=Script(BUSY), **PROMPT)
    assert turn.status == "busy" and turn.reply == ta.data["say"][llm.BUSY_MESSAGE]["script"]
    adds = [("add_to_cart", {"item_id": item, "branch_id": branch, "qty": q}) for q in (1, 99)]
    turn = run_turn(db, [], "sambar venum", users["priya"], chat=Script(adds, "Seri."), **PROMPT)
    assert "Serthaachu" in turn.ledger["text"] and "Serkkala" in turn.ledger["text"] and "Added" not in turn.ledger["text"]
    assert f"adhigabatcham {ledger.MAX_QTY} dhaan" in turn.ledger["text"]
    turn = run_turn(db, [], "add one more", users["priya"], chat=Script(adds, "Ok."), **PROMPT)
    assert "✓ Added" in turn.ledger["text"] and "✗ Not added" in turn.ledger["text"]


def test_the_payment_line_keeps_the_real_total(ta):
    for style in ("script", "latin"):
        assert "₹512" in loop._payment_pending_reply({"grand_total": 512}, lang.Spoken(ta, style))
    assert loop._payment_pending_reply({"grand_total": 512}).startswith("Your order is not placed yet: total ₹512.")


# ─── preferences ─────────────────────────────────────────────────────────────────────────────────────────

def test_a_tamil_request_to_remember_or_forget_is_offered_first(db, users, ta):
    u = users["arjun"]
    for words in ("நான் சைவம், ஞாபகம் வச்சுக்கோங்க", "naan saivam, nyabagam vechukonga"):
        assert offer.wants_preferences([], words)
        got = preferences.save_preference(db, u, "diet", "vegetarian", "chat_request", words, words)
        assert got["status"] == "confirm_preference"
        assert preferences.save_preference(db, u, "diet", "non_vegetarian", "chat_request", words, words)["status"] == "not_requested"
    words = "naan asaivam, nyabagam vechukonga"
    assert preferences.save_preference(db, u, "diet", "vegetarian", "chat_request", words, words)["status"] == "not_requested"
    assert not offer.wants_preferences([], "saivam biryani venum")
    words = "kaaram illama dhaan venum, eppavum nyabagam vechukonga"
    assert preferences.save_preference(db, u, "max_spice", 0, "chat_request", words, words)["status"] == "confirm_preference"
    assert preferences.save_preference(db, u, "max_spice", 3, "chat_request", words, words)["status"] == "not_requested"
    preferences.save_preference(db, u, "diet", "vegetarian", "settings")
    words = "naan saivam nu sonnadha marandhudunga"
    assert preferences.delete_preference(db, u, "diet", "chat_request", words, words)["status"] == "confirm_preference"
    assert preferences.delete_preference(db, u, "diet", "chat_request", "naan saivam", "naan saivam")["status"] == "not_requested"


# ─── what the app sees ───────────────────────────────────────────────────────────────────────────────────

def test_the_languages_route_follows_the_switch(monkeypatch):
    assert client.get("/languages").json() == {"status": "ok", "languages": []}
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))
    assert client.get("/languages").json()["languages"] == [{"code": "ta", "name": "Tamil", "native": "தமிழ்", "preview": True}]


def test_the_reply_is_labelled_only_on_a_tamil_turn(signed_in, monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))
    model(monkeypatch, "Hello!")
    assert set(reply_of(post(signed_in["priya"], {"message": "hi there friend"}))) == V1_0_REPLY_KEYS
    model(monkeypatch, "Vanakkam!")
    reply = reply_of(post(signed_in["priya"], {"message": "vanakkam, enna irukku"}))
    assert set(reply) == V1_0_REPLY_KEYS | {"language"} and reply["language"] == {"code": "ta", "name": "Tamil", "preview": True}
