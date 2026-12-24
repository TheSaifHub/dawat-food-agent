"""The app's private notes never reach the user, are never saved from a reply, and are cleaned from old chats when read (D-122).
Also the small Day 1 fixes: the area is named, no "tap Pay" without a Pay button, "do biryani" is two, unknown options cost no step."""

import json

import pytest

from app import config, lang
from app.agent import cards, notes
from app.agent.loop import MAX_FREE_RETRIES, MAX_LOOKUPS, run_turn
from app.agent.notes import clean_history, strip_notes
from app.agent.tools import ToolContext, only_unknown_options, run_tool
from app.tools import cart as cart_tools
from app.tools.areas import resolve_area
from app.tools.reference import get_reference
from app.tools.said_do import said_two
from tests.test_agent_loop import PROMPT, Script
from tests.test_chat_api import client, events, model, post, rows, signed_in, users  # noqa: F401 (fixtures)

ORDER = ("[The app showed this card under your reply: Place this order? Annapurna · Madhapur: Chicken Dum Biryani ×1 ₹240, Soft Drink (300 ml) ×1 ₹45 "
         "· deliver to Madhapur · total ₹329 (with delivery and GST). Reply yes to place it.]")
LIST = '[The app showed this numbered list under your reply: 1. Chicken Dum Biryani, ₹280 (Annapurna); 2. Veg Biryani, ₹200. The user may answer with a number; the app will resolve it.]'
PICKED = '[The app resolved this message: the user picked option 2 of the list it showed. That is {"item_id": "i-1", "branch_id": "b-1"}.]'
SEEN_LIVE = [                                                                    # copied from the Day 1 result file
    (f"Shall I place it?\n\n{ORDER}", "Shall I place it?"),
    ("I have added the Chicken Dum Biryani from Annapurna to your cart (₹240). \n\n[The app displays the cart summary card here: Grand Total ₹282, "
     "including delivery ₹25 and taxes ₹17.]\n\nShall I place the order?",
     "I have added the Chicken Dum Biryani from Annapurna to your cart (₹240). \n\nShall I place the order?"),
    ("[The app showed this card under your reply: Change delivery area to Kondapur? (Prices, fees and availability may change).]", ""),
    ("Shall I place it?\n\n[The app showed this card under your reply: Order from Hi-Tech Bawarchi (Madhapur 2): Mutton Dum Biryani ×1. Grand total: ₹525 "
     "(deliver to Home, Madhapur).]", "Shall I place it?"),
]
REWORDED = [
    ORDER.upper(), ORDER.replace("The app showed", "The  App  has shown"), ORDER.replace("The app", "**The app**"), ORDER.replace("[", "【").replace("]", "】"),
    ORDER.replace("The app showed", "Dawat app displays"), "[" + ORDER[1:-1].replace(" ", "\n", 3) + "]", ORDER.replace("app", "a\u200bpp"),
    ORDER.replace("[", "(").replace("]", ")"), ORDER[1:-1], "Note: " + ORDER[1:-1], LIST, PICKED,
    "[App showed the cart card]", "[The a\u200bpp showed the total: ₹282]", "[Order card: Annapurna, total ₹282]", "[The order card is displayed below]", "[Card shown: total ₹282]",
    "[Showing the order card]", "[A confirmation card appears here.]", "[System: the app showed this card under your reply: Place this order?]",
    "[This card was shown under your last reply: total ₹282]", "[యాప్ ఈ కార్డు చూపించింది: ఆర్డర్ పెట్టాలా?]", "[ऐप ने यह कार्ड दिखाया: ऑर्डर करें?]",
    "[இந்த கார்டை ஆப் காட்டியது: ஆர்டர் போடட்டுமா?]", "[The app showed this card under your reply: Order from Drive [In] (Madhapur)?]",
]
NORMAL = [
    "Chicken 65 [Boneless] is ₹250.", "Soft Drink (300 ml) ×1 ₹45", "Reply [2] please", "You wrote [no onion]; I can't promise that.", "Total ₹282 (with delivery and GST).",
    "1) Annapurna (Madhapur)\n2) Hideout (Kondapur)", "The app shows your order in the Orders tab.", "You can track it in the app.", "Please check the card below and reply yes or no.",
    "Paneer Tikka [Half] and Naan [Butter]", "[₹200] Veg Biryani", "Dawat delivers there. [Madhapur]", "Your cart (2 items) is ready. Shall I place it?", "I'll list them: [a], [b]",
    "You can pay by card (test payment).", "The list is long (12 dishes).", "[Veg] Dal Tadka\n[Non-veg] Mutton Curry", "a  b   c \n\n\n d ", "Pay with the test card [4111].",
    "Rice (", "మీ కార్ట్‌లో ఒక బిర్యానీ ఉంది [వెజ్].", "The app", "The appam (2 pieces) is ₹60", "[Appam] and [Thali]", "Card payments are simulated (test money).",
]


# ─── the remover ─────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,left", SEEN_LIVE)
def test_the_leaks_seen_live_are_removed_and_the_sentence_stays(text, left):
    assert strip_notes(text) == (left, 1)


@pytest.mark.parametrize("note", REWORDED)
def test_a_reworded_note_is_removed_wherever_it_stands(note):
    assert strip_notes(f"Shall I place it?\n\n{note}") == ("Shall I place it?", 1)
    assert strip_notes(f"{note}\n\nShall I place it?")[0] == "Shall I place it?"
    assert strip_notes(f"Added.\n\n{note}\n\n{LIST}\n\nShall I place it?")[0] == "Added.\n\nShall I place it?"
    assert strip_notes(note)[0] == ""


@pytest.mark.parametrize("text", NORMAL)
def test_normal_text_and_brackets_come_back_unchanged(text):
    assert strip_notes(text) == (text, 0)


def test_every_dish_and_restaurant_name_survives_in_square_brackets_too(db):
    names = [r["name"] for r in rows(db, "select name from public.dishes union select name from public.restaurants")]
    assert len(names) > 500
    for n in names:
        for text in (n, f"I found {n} for ₹200 [{n}].", f"({n}) is open"):
            assert strip_notes(text) == (text, 0)


def test_what_the_user_typed_in_brackets_is_theirs():
    said = "why did you write [The app showed this card] to me?"
    quoted = "You asked about [The app showed this card]."
    assert strip_notes(quoted, said) == (quoted, 0)
    assert strip_notes(quoted, "hi")[1] == 1


@pytest.mark.parametrize("note", [ORDER, LIST, PICKED, SEEN_LIVE[1][0].split("\n\n")[1]])
@pytest.mark.parametrize("lead", ["", "Shall I place it?\n\n", "Added. "])
def test_a_note_cut_off_at_any_letter_never_shows(note, lead):
    """Also what a reply sent in pieces would show: every prefix of the text, cleaned."""
    for cut in range(1, len(note) + 1):
        left = strip_notes(lead + note[:cut])[0]
        assert left in (lead.strip(), lead.strip() + "") and "[" not in left, (cut, left)


def test_a_cut_off_note_does_not_take_the_next_paragraph():
    assert strip_notes("Added.\n\n" + ORDER[:80] + "\n\nShall I place it?")[0] == "Added.\n\nShall I place it?"


def biryani_args(db, qty, like="%Biryani%"):
    r = db.execute("""select m.item_id, b.branch_id from public.menu_items m join public.dishes d using (dish_id) join public.branches b using (restaurant_id)
                      where d.name like %s and d.is_veg and b.open_for_demo and m.is_available order by 1, 2 limit 1""", (like,)).fetchone()
    return {"item_id": r["item_id"], "branch_id": r["branch_id"], "qty": qty}


def order_card_history(db, user):
    """A real first turn that leaves an order card waiting."""
    assert cart_tools.add_to_cart(db, user, **biryani_args(db, 1))["status"] == "ok"
    turn = run_turn(db, [], "show my cart", user, chat=Script([("view_cart", {})], "Shall I place it?"), **PROMPT)
    assert turn.card and turn.card["kind"] == "order"
    return turn.messages


# ─── the reply, the saved chat and the stream ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,left", SEEN_LIVE)
def test_no_event_and_no_saved_message_holds_a_note(signed_in, db, monkeypatch, text, left):
    model(monkeypatch, [("search_dishes", {"query": f"biryani {ORDER}"[:190], "area": "Madhapur"})], text)
    got = events(post(signed_in["priya"], {"message": "biryani in Madhapur"}))
    assert [e for e, _ in got] == ["start", "step", "reply", "done"]                 # the reply is one event; no text goes out before it
    for name, data in got:
        assert "under your reply" not in json.dumps(data) and "The app display" not in json.dumps(data), name
    reply = got[2][1]
    assert reply["text"] == (left or notes.NOTHING_LEFT)
    saved = rows(db, "select content, payload from public.messages where conversation_id = %s and role = 'assistant'", got[0][1]["conversation_id"])
    assert saved and not [m for m in saved if "The app" in (m["content"] or "") or "The app" in str(m["payload"].get("content"))]


def test_a_note_beside_a_tool_call_is_not_saved_and_the_signatures_stay(db, users):
    script = Script([("view_cart", {})], "Your cart is empty.")

    def chat(messages, tools=None):
        answer = script(messages, tools)
        if answer["message"]["tool_calls"]:
            answer["raw_message"]["content"] = f"One moment. {ORDER}"
        return answer

    t = run_turn(db, [], "show my cart", users["priya"], chat=chat, **PROMPT)
    raw = next(m for m in t.messages if m.get("tool_calls"))
    assert raw["content"] == "One moment." and raw["provider_specific_fields"] == {"thought_signatures": ["sig"]}


def test_a_reply_that_was_only_a_note_says_something_that_fits(db, users):
    history = order_card_history(db, users["arjun"])
    t = run_turn(db, history, "show my cart", users["arjun"], chat=Script([("view_cart", {})], ORDER), **PROMPT)
    assert t.card and t.card["kind"] == "order" and t.reply == notes.ASK_ORDER and t.notes_removed == 1
    assert t.messages[-1]["content"] == t.reply
    t = run_turn(db, [], "hello", users["priya"], chat=Script(ORDER), **PROMPT)
    assert t.card is None and t.reply == notes.NOTHING_LEFT


def test_the_fallback_for_every_thing_the_app_can_show():
    assert notes.fallback(payment={"cart_id": "x"}, card={"kind": "order"}) == notes.ASK_PAY
    assert notes.fallback(card={"kind": "order"}) == notes.ASK_ORDER
    assert notes.fallback(card={"kind": "delivery"}) == notes.ASK_CARD
    assert notes.fallback(choices={"kind": "dishes"}) == notes.fallback(plans=[{}]) == notes.ASK_PICK
    assert notes.fallback() == notes.NOTHING_LEFT


def test_an_only_note_reply_is_answered_in_tamil_too(db, users, monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))
    t = run_turn(db, [], "வணக்கம், எப்படி இருக்கீங்க", users["priya"], chat=Script(ORDER), **PROMPT)
    assert t.reply == lang.load("ta").data["say"][notes.NOTHING_LEFT]["script"]


def test_old_saved_chats_are_cleaned_when_read_and_the_rows_stay(signed_in, db, monkeypatch):
    model(monkeypatch, "Shall I place it?")
    cid = events(post(signed_in["priya"], {"message": "hi"}))[0][1]["conversation_id"]
    leaked = f"Shall I place it?\n\n{ORDER}"
    db.execute("update public.messages set content = %s, payload = jsonb_set(payload, '{content}', to_jsonb(%s::text)) where conversation_id = %s and role = 'assistant'",
               (leaked, leaked, cid))
    script = model(monkeypatch, "Hello again!")
    post(signed_in["priya"], {"message": "hello", "conversation_id": cid})
    assert [m["content"] for m in script.seen[0] if m["role"] == "assistant"] == ["Shall I place it?"]
    assert leaked in [m["content"] for m in rows(db, "select content from public.messages where conversation_id = %s", cid)]


def test_cleaning_a_chat_touches_only_what_the_assistant_said():
    user = {"role": "user", "content": f"what is {ORDER}"}
    tool = {"role": "tool", "content": ORDER}
    call = {"role": "assistant", "content": LIST, "tool_calls": [{"id": "1"}]}
    card = {"role": "assistant", "content": f"Shall I place it?\n\n{LIST}", cards.CARD_KEY: {"kind": "order"}}
    out = clean_history([user, tool, call, card, {"role": "assistant", "content": LIST}])
    assert out[0] is user and out[1] is tool
    assert out[2] == {**call, "content": None} and out[3] == {**card, "content": "Shall I place it?"}
    assert out[4]["content"] == notes.NOTHING_LEFT and card["content"].endswith("]")          # the message given in is not changed


def test_the_app_still_adds_its_own_real_note_for_the_model(db, users):
    history = clean_history(order_card_history(db, users["arjun"]))
    seen = " ".join(str(m.get("content")) for m in cards.for_model(history))
    assert seen.count("[The app showed this card under your reply: ") == 1


# ─── the area is named ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("typed,name", [("manikonda", "Manikonda"), ("MANI KONDA", "Manikonda"), ("Bowenpalli", "Bowenpally")])
def test_an_area_we_do_not_cover_is_named_in_our_own_spelling(db, typed, name):
    r = resolve_area(get_reference(db), typed)
    assert r["status"] == "outside_coverage" and r["name"] == name and f"does not deliver to {name} yet" in r["message"]
    assert typed not in r["message"]


# ─── no Pay button ───────────────────────────────────────────────────────────────────────────────────────

def says_no_pay(r):
    return "No Pay button is showing" in r["message"] and "clear yes" in r["message"]


def test_every_refusal_for_an_unclear_yes_says_there_is_no_pay_button(db, users, monkeypatch):
    history = order_card_history(db, users["arjun"])
    card = cards.pending(history)
    ids = {"cart_id": card["cart_id"], "quote_id": card["quote_id"]}
    said = "theek hai bhai, dost ke liye hai, bhej do"
    hidden = ToolContext(conn=db, user_id=users["arjun"], user_message=said, card=card, offered=frozenset({"view_cart"}))
    for name, a in (("confirm_cart", ids), ("place_order", {"cart_id": ids["cart_id"]})):
        r = run_tool(name, a, hidden)
        assert r["status"] == "not_offered" and says_no_pay(r), name
    assert "Pay" not in run_tool("save_preference", {}, hidden)["message"]                  # only the order tools talk about paying
    every = ToolContext(conn=db, user_id=users["arjun"], user_message=said, card=card)
    r = run_tool("place_order", {"cart_id": ids["cart_id"]}, every)
    assert r["status"] == "no_clear_yes" and says_no_pay(r)
    from app.agent import intent
    monkeypatch.setattr(intent, "classify", lambda *a, **k: {"used": False, "evidence": "bhej do"})
    monkeypatch.setattr(intent, "decide", lambda *a, **k: "ask_confirm")
    r = run_tool("confirm_cart", ids, every)
    assert r["status"] == "confirm_intent" and says_no_pay(r)
    r = run_tool("confirm_cart", ids, ToolContext(conn=db, user_id=users["arjun"], user_message="yes", card=None))
    assert r["status"] == "not_shown" and says_no_pay(r)
    monkeypatch.setattr(intent, "decide", lambda *a, **k: "rules")
    r = run_tool("confirm_cart", ids, every)
    assert r["status"] == "no_clear_yes" and "No Pay button is showing" in r["message"]


# ─── "do" is two, or "give" ──────────────────────────────────────────────────────────────────────────────

TWO = """Isme se sabse sasta wala do daal do cart mein|do biryani|do biryani chahiye|mujhe do biryani chahiye|bhai do chicken biryani bhej do|do veg biryani add karo
do plate biryani dena|sabse sasta wala do add kar do|do daal do|bhai do bhej do|do chicken 65 add karo|do masala dosa order kar do|Do Biryani please""".replace("\n", "|").split("|")
GIVE = """bhej do|de do|kar do|biryani do|biryani bhej do|biryani de do|order kar do|haan kar do|haan do|mujhe biryani do|mujhe do biryani|jaldi do biryani|bhej do biryani|de do biryani
kar do biryani order|biryani do add karo|haan do bhej do|sabse sasta wala daal do|sabse sasta wala do|cart mein daal do|do you have biryani|can you do biryani|please do biryani
how do i order biryani|do not add biryani|do one biryani|ek biryani daal do|do biryani aur ek naan daal do|do biryani aur naan chahiye|do biryani, naan bhej do|2 biryani bhej do
menu do biryani bhej do|nahi do biryani mat bhej do|mujhe do biryani teen naan chahiye|dal do biryani chahiye|dikha do biryani|hata do biryani|dono daal do|we do biryani chahiye|do|theek hai bhai, dost ke liye hai, bhej do""".replace("\n", "|").split("|")


@pytest.mark.parametrize("said", TWO)
def test_do_is_two(db, said):
    assert said_two(said, get_reference(db).dish_index.dish_vocab)


@pytest.mark.parametrize("said", GIVE)
def test_do_is_give_or_unsure_and_changes_nothing(db, said):
    assert said_two(said, get_reference(db).dish_index.dish_vocab) is None


def test_a_wrong_quantity_is_put_right_and_the_user_sees_no_failed_add(db, users):
    db.execute("delete from public.carts where user_id = %s and status <> 'ordered'", (users["arjun"],))
    one, two = biryani_args(db, 1), biryani_args(db, 2)
    t = run_turn(db, [], "sabse sasta wala do daal do cart mein", users["arjun"], chat=Script([("add_to_cart", one)], [("add_to_cart", two)], "Done."), **PROMPT)
    assert [x["result_summary"]["status"] for x in t.traces] == ["wrong_quantity", "ok"]
    assert t.ledger is None and t.reply == "Done."
    lines = db.execute("select i.qty from public.cart_items i join public.carts c using (cart_id) where c.user_id = %s and c.status = 'open'", (users["arjun"],)).fetchall()
    assert [x["qty"] for x in lines] == [2]
    t = run_turn(db, [], "sabse sasta wala do daal do cart mein", users["arjun"], chat=Script([("add_to_cart", one)], "Added!"), **PROMPT)
    assert t.ledger and "Not added" in t.ledger["text"]                                     # never put right: code says so, whatever the model claims


def test_the_quantity_check_is_only_for_the_dish_named(db, users):
    ctx = ToolContext(conn=db, user_id=users["arjun"], user_message="do biryani chahiye")
    assert run_tool("add_to_cart", biryani_args(db, 1), ctx)["status"] == "wrong_quantity"
    assert run_tool("add_to_cart", biryani_args(db, 2), ctx)["status"] != "wrong_quantity"
    assert run_tool("add_to_cart", biryani_args(db, 1, "%Naan%"), ctx)["status"] != "wrong_quantity"
    ctx = ToolContext(conn=db, user_id=users["arjun"], user_message="biryani bhej do")
    assert run_tool("add_to_cart", biryani_args(db, 1), ctx)["status"] != "wrong_quantity"


# ─── an option that doesn't exist ────────────────────────────────────────────────────────────────────────

def test_a_place_option_on_search_dishes_is_left_out_and_the_answer_says_so(db):
    ctx = ToolContext(conn=db, user_id=None, user_message="masala dosa")
    plain = run_tool("search_dishes", {"query": "masala dosa", "area": "Madhapur"}, ctx)
    r = run_tool("search_dishes", {"query": "masala dosa", "area": "Madhapur", "branch_id": "b-[x]"}, ctx)
    assert r["status"] == "ok" and "every restaurant" in r["search_note"] and "b-[x]" not in json.dumps(r)
    assert {k: v for k, v in r.items() if k != "search_note"} == plain and "search_note" not in plain


@pytest.mark.parametrize("tool,args", [
    ("search_dishes", {"query": "biryani", "area": "Madhapur", "veg_only": True}), ("search_dishes", {"query": "biryani", "area": "Madhapur", "budget": 100}),
    ("get_menu", {"branch_id": "b-1", "restaurant": "x"}), ("add_to_cart", {"item_id": "i", "branch_id": "b", "qty": 1, "price": 1}),
    ("add_to_cart", {"item_id": "i", "branch_id": "b", "qty": 1, "restaurant": "x"})])
def test_any_other_unknown_option_is_still_refused_never_dropped(db, users, tool, args):
    assert run_tool(tool, args, ToolContext(conn=db, user_id=users["arjun"], user_message="x"))["status"] == "invalid_arguments"
    assert only_unknown_options(tool, args) and only_unknown_options(tool, json.dumps(args))


def test_a_call_refused_for_an_unknown_option_costs_no_step_but_only_a_few_times(db, users):
    bad = ("search_dishes", {"query": "biryani", "area": "Madhapur", "veg_only": True})
    good = ("search_restaurants", {"query": "Annapurna"})
    t = run_turn(db, [], "x", users["priya"], chat=Script([bad] * MAX_FREE_RETRIES + [good] * MAX_LOOKUPS, "Done."), **PROMPT)
    assert t.status == "ok" and t.reply == "Done."
    t = run_turn(db, [], "x", users["priya"], chat=Script([bad] * (MAX_FREE_RETRIES + 1) + [good] * MAX_LOOKUPS, "Done."), **PROMPT)
    assert t.status == "step_cap"
    assert not only_unknown_options("search_dishes", {"query": "biryani", "max_price": "cheap", "x": 1}) and not only_unknown_options("search_dishes", {"query": "biryani"})
