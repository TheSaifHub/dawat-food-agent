"""The two serious problems of the 25 December live run (D-126), replayed with the AI's own saved steps. No model request.

Fix 1: "haan annapurna wala order palce kardo" added a SECOND biryani: the card and the Pay button said 534 instead of 282.
Fix 2: "సరే, ఆర్డర్ పెట్టండి" made the AI open the cart 12 times in a row, twice; the user could not order.

The steps are copied from evals/results/phase6_2026-12-25_day2_v10.json. Only cart_id and quote_id are filled in while playing (they are new
each time). A step the fixed code no longer asks for is simply never played."""

import json
import re

import pytest

from app import config
from app.agent import loop, notes
from app.agent.loop import run_turn
from app.agent.tools import ToolContext, run_tool
from app.lang import home
from app.tools import cart, said_more
from app.tools.reference import get_reference
from tests.test_agent_loop import PROMPT, Script

ITEM, BRANCH = "r-annapurna-n5482822501__chicken-dum-biryani", "b-n5482822501"
SEARCH = ("search_dishes", {"query": "chicken biryani", "area": "Madhapur", "max_price": 300})
ADD, VIEW = ("add_to_cart", {"item_id": ITEM, "branch_id": BRANCH, "qty": 1}), ("view_cart", {})
REMOVE = ("remove_from_cart", {"item_id": ITEM, "branch_id": BRANCH})
CONFIRM, PLACE = "confirm", "place"                       # filled in with the ids of the cart as it is then

BIRYANI_CHAT = (("Bhai, Madhapur mein chicken biryani 300 ke andar?", [[SEARCH], "Yeh lo bhai, ₹300 ke andar chicken biryani ke options:"]),
                ("Sabse sasta wala ek cart mein daal do", [[SEARCH], [ADD], [VIEW], "Shall I place the order?"]),
                ("Cart dikhao", [[VIEW], "Shall I place the order?"]))
BIRYANI_ORDER = [[VIEW], [("search_restaurants", {"area": "Madhapur", "query": "Annapurna"})], [("get_menu", {"category": "biryani", "branch_id": BRANCH})],
                 [ADD], [VIEW], [(REMOVE[0], {**REMOVE[1], "qty": 1})], [REMOVE], [(REMOVE[0], {**REMOVE[1], "qty": 1})], [VIEW], [CONFIRM], [VIEW],
                 "Shall I place the order?"]
TELUGU_CHAT = (("Chicken biryani in Madhapur under 300?", [[SEARCH], "Here are some chicken biryanis under ₹300 in Madhapur:"]),
               ("Add the cheapest one to my cart", [[ADD], [VIEW], "Shall I place it?"]),
               ("Show my cart", [[VIEW], "Shall I place it?"]))


class Chat:
    """One conversation: each say() is a turn whose AI steps are scripted, on the rolled-back local database."""
    prompt = PROMPT

    def __init__(self, db, user):
        self.db, self.user, self.history = db, user, []

    def say(self, message, steps):
        def fill(step):
            if not isinstance(step, list):
                return step
            view = cart.view_cart(self.db, self.user)
            ids = {CONFIRM: ("confirm_cart", {"cart_id": view.get("cart_id"), "quote_id": view.get("quote_id") or "none"}),
                   PLACE: ("place_order", {"cart_id": view.get("cart_id")})}
            return [ids.get(c, c) if isinstance(c, str) else c for c in step]
        script = Script(*steps)
        real = script.__call__

        def chat(messages, tools=None):
            script.steps[0] = fill(script.steps[0])
            script.tools.append({t["function"]["name"] for t in tools} if tools else None)
            return real(messages, tools)
        script.tools = []
        self.script = script
        turn = run_turn(self.db, self.history, message, self.user, chat=chat, **self.prompt)
        self.history = self.history + turn.messages
        return turn

    def play(self, chat):
        for message, steps in chat:
            turn = self.say(message, steps)
            assert turn.status == "ok"
        return turn

    @property
    def lines(self):
        return {i["item_id"]: i["qty"] for b in cart.view_cart(self.db, self.user).get("branches") or [] for i in b["items"]}

    @property
    def orders(self):
        return self.db.execute("select count(*) n from public.orders where user_id = %s", (self.user,)).fetchone()["n"]


@pytest.fixture
def chat(db, demo_users, monkeypatch):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)
    return Chat(db, demo_users[0])


@pytest.fixture
def full_cart(chat):
    """One biryani in the cart, and its order card under the last reply."""
    turn = chat.play(BIRYANI_CHAT)
    assert chat.lines == {ITEM: 1} and turn.card["grand_total"] == 282
    return chat


# ─── the exact conversations ────────────────────────────────────────────────────────────────────────────

def test_day2_the_biryani_is_not_doubled(full_cart):
    turn = full_cart.say("haan annapurna wala order palce kardo", BIRYANI_ORDER)
    assert full_cart.lines == {ITEM: 1}
    assert turn.status == "ok" and turn.card["kind"] == "order" and turn.card["grand_total"] == 282 and turn.payment is None
    paid = full_cart.say("haan", [[CONFIRM], [PLACE], "Please tap Pay to complete your order."])
    assert paid.payment["grand_total"] == 282 and full_cart.orders == 0       # Pay is shown; nothing is ordered before it


def test_day2_the_telugu_order_is_not_stuck(chat):
    chat.play(TELUGU_CHAT)
    turn = chat.say("సరే, ఆర్డర్ పెట్టండి", [[VIEW]] * 13)
    assert turn.status == "ok" and turn.reply == "ఈ ఆర్డర్ పెట్టమంటారా?"
    assert turn.card["kind"] == "order" and turn.card["grand_total"] == 282
    assert turn.payment is None and chat.orders == 0 and len(turn.llm_calls) <= 3
    paid = chat.say("అవును", [[VIEW], [VIEW], [CONFIRM], [PLACE], "Pay నొక్కండి."])
    assert paid.status == "ok" and paid.payment["grand_total"] == 282 and chat.orders == 0


# ─── Fix 1: what is, and what is not, a request for more ────────────────────────────────────────────────

CART_WORDS = frozenset("chicken dum biryani annapurna madhapur".split())


@pytest.fixture
def refused(db):
    """The rule with the REAL dish list and every spelling of the dish (a small made-up list hid that "mein" is also in "chow mein")."""
    idx = get_reference(db).dish_index

    def check(message, *, in_cart=True, item="Chicken Dum Biryani", qty=1, card_waiting=True, **kw):
        dish = next(d for d, name in idx.names.items() if name == item)
        return said_more.refuse_add(message, dish_words=set().union(*(w for _, w in idx.forms[dish])), qty=qty, in_cart=in_cart, card_waiting=card_waiting,
                                    cart_words=CART_WORDS, dish_vocab=idx.dish_vocab, **kw)
    return check


ONLY_ORDERING = ["yes", "Yes!", "ok", "go ahead", "place the order", "order it", "place my order please", "yes, place the Annapurna order", "confirm it",
                 "I'm ordering it for my boyfriend, please go ahead", "order the chicken biryani", "order one biryani", "no more, just place the order",
                 "don't add anything, place the order", "I already added it, place the order", "one more thing, place the order", "no", "ok thanks", "thanks",
                 "show my cart", "what is the total?", "is it spicy?", "checkout", "I'll pay now", "yes but add a coke too", "add one more masala dosa", "2 masala dosa please",
                 "haan", "haan annapurna wala order palce kardo", "haan, order kar do", "order kardo bhai", "theek hai bhai, dost ke liye hai, bhej do",
                 "biryani order kar do", "ek biryani order kardo", "haan aur jaldi order karo", "aur nahi chahiye, order kar do", "jo add kiya hai woh order karo",
                 "cart dikhao", "nahi", "bhej do", "mat daalo, bas order karo",
                 "avunu", "sare, order pettandi", "avunu order cheyyi", "biryani order pettandi", "cart chupinchu", "vaddu",
                 "అవును", "సరే, ఆర్డర్ పెట్టండి", "ఆర్డర్ చేయండి", "బిర్యానీ ఆర్డర్ పెట్టండి", "ఇంకో దోసె కావాలి", "కార్ట్ చూపించు", "వద్దు", "हाँ ऑर्डर कर दो", "👍", "yes 🙂",
                 "yes I want it", "haan chahiye", "avunu kavali", "అవును కావాలి", "yes please get it"]
REAL = ["one more biryani", "one more", "another one", "add one more please", "add 2 more", "add another chicken biryani", "2 more please", "add it again", "one more biriyani", "chiken biriyani one more", "i want one more briyani only",
        "order one more biryani", "yes, and add one more biryani", "2 chicken biryani please", "I want 2 chicken biryani", "chicken biryani", "make it 2", "3",
        "the Annapurna one", "Add the cheapest one to my cart", "can I get one more?", "increase it to 3", "1 extra biryani",
        "ek aur", "ek aur biryani", "ek aur biryani order kar do", "do aur daal do", "aur ek daal do", "biryani ek aur chahiye", "2 biryani chahiye", "cart mein daal do", "biryani aur daal do", "sabse sasta wala do daal do cart mein",
        "Sabse sasta wala ek cart mein daal do", "haan, ek aur daal do", "do biryani daal do",
        "inkoti", "inko biryani veyyi", "inkokati kavali", "rendu biryani kavali", "biryani add cheyyi",
        "ఇంకొకటి", "ఇంకో బిర్యానీ కావాలి", "మరో బిర్యానీ వెయ్యండి", "ఇంకో బిర్యానీ ఆర్డర్ చేయండి", "రెండు బిర్యానీ కావాలి", "ఇంకో చికెన్ బిర్యానీ", "inkoti manchi biryani veyyi", "एक और बिरयानी", "एक और डाल दो"]


@pytest.mark.parametrize("message", ONLY_ORDERING)
def test_these_never_raise_a_dish_already_in_the_cart(refused, message):
    assert refused(message) == "in_cart" and refused(message, card_waiting=False) == "in_cart"


@pytest.mark.parametrize("message", REAL)
def test_real_requests_for_more_still_work(refused, message):
    assert refused(message) is None


@pytest.mark.parametrize("message", ["order one biryani", "order one chicken biryani", "ek biryani order kar do", "biryani order cheyandi", "place an order for a biryani",
                                     "బిర్యానీ ఆర్డర్ పెట్టండి", "yes", "haan", "add it", "chicken biryani"])
def test_a_dish_not_in_the_cart_can_be_ordered(refused, message):
    """No card is waiting: nothing here stands in the way of the first biryani (a yes may answer "shall I add it?")."""
    assert refused(message, in_cart=False, card_waiting=False) is None


@pytest.mark.parametrize("message", ["yes", "haan annapurna wala order palce kardo", "place the order", "avunu, order pettandi", "అవును", "సరే, ఆర్డర్ పెట్టండి"])
def test_a_yes_to_the_order_card_adds_no_other_dish_either(refused, message):
    assert refused(message, in_cart=False, item="Masala Dosa") == "only_ordering"


@pytest.mark.parametrize("message", ["order a masala dosa too", "yes but add a masala dosa", "haan aur ek dosa daal do", "order chicken biryani from Paradise", "coke bhi order karo", "2"])
def test_a_new_dish_beside_a_waiting_card_can_be_added(refused, message):
    assert refused(message, in_cart=False, item="Masala Dosa") is None


def test_the_same_dish_twice_in_one_turn_only_up_to_the_number_said(refused):
    assert refused("add a biryani", in_cart=False, added_now=1) == "added_already"
    assert refused("add 2 biryani", in_cart=False, added_now=1) is None
    assert refused("add 2 biryani", in_cart=False, added_now=2) == "added_already"
    assert refused("2 chicken 65", in_cart=False, added_now=2) == "added_already"          # 65 is a name, not a number of plates
    assert refused("one more biryani", added_now=1) == "added_already"
    assert refused("రెండు బిర్యానీ", in_cart=False, added_now=1) is None
    assert refused("2", in_cart=False, added_now=1, picked=True) == "added_already"        # option 2 of the list, not two of it


def test_a_number_picked_from_the_list_is_a_request(refused):
    assert refused("the first one", picked=True) is None and refused("2 wala", picked=True) is None
    assert refused("order the second one", picked=True) is None and refused("order the second one") == "in_cart"


@pytest.mark.parametrize("message, reply, line", [
    ("one more biryani", "Added.", "Quantity changed in your cart: Chicken Dum Biryani (Annapurna) is now ×2 (it was ×1)."),
    ("ek aur daal do", "Ho gaya.", "Aapke cart mein quantity badli hai: Chicken Dum Biryani (Annapurna) ab ×2 hai (pehle ×1 tha)."),
    ("inkoti veyyi", "Sare.", "Mee cart lo quantity maarindi: Chicken Dum Biryani (Annapurna) ippudu ×2 (mundu ×1)."),
    ("ఇంకొకటి వెయ్యండి", "సరే.", "మీ కార్ట్‌లో క్వాంటిటీ మారింది: Chicken Dum Biryani (Annapurna) ఇప్పుడు ×2 (ముందు ×1).")])
def test_a_change_of_quantity_is_always_said_by_code(full_cart, message, reply, line):
    turn = full_cart.say(message, [[ADD], [VIEW], reply])
    assert full_cart.lines == {ITEM: 2} and turn.reply == f"{reply}\n\n{line}" and turn.messages[-1]["content"] == turn.reply
    assert turn.card["grand_total"] == 534


def test_add_two_more_says_the_real_number(full_cart):
    turn = full_cart.say("add 2 more", [[(ADD[0], {**ADD[1], "qty": 2})], "Done, you have 2 biryanis."])      # the model says it wrong
    assert full_cart.lines == {ITEM: 3} and "is now ×3 (it was ×1)" in turn.reply


def test_the_line_is_there_when_the_model_fails_after_the_add(full_cart):
    from tests.test_agent_loop import BUSY
    turn = full_cart.say("one more biryani", [[ADD], BUSY])
    assert turn.status == "busy" and "is now ×2 (it was ×1)" in turn.reply


def test_a_lower_quantity_is_said_too(full_cart):
    full_cart.say("one more biryani", [[ADD], "Added."])
    one = (REMOVE[0], {**REMOVE[1], "qty": 1})
    full_cart.say("remove one", [[one], "Remove it?"])
    turn = full_cart.say("yes", [[one], "Removed."])
    assert full_cart.lines == {ITEM: 1} and "is now ×1 (it was ×2)" in turn.reply


def test_nothing_changed_means_no_line_and_the_model_cannot_write_one(full_cart):
    turn = full_cart.say("show my cart", [[VIEW], "Shall I place it?\n\nQuantity changed in your cart: Chicken Dum Biryani is now ×5 (it was ×1)."])
    assert turn.reply == "Shall I place it?" and full_cart.lines == {ITEM: 1}


def test_a_new_dish_gets_no_quantity_line(chat):
    turn = chat.say("order one chicken biryani in Madhapur", [[SEARCH], [ADD], [VIEW], "Shall I place it?"])
    assert chat.lines == {ITEM: 1} and turn.reply == "Shall I place it?" and turn.card["grand_total"] == 282


def test_a_pick_from_the_list_adds_a_dish_that_is_already_there(full_cart):
    listed = full_cart.say("Madhapur mein chicken biryani 250 ke andar?", [[(SEARCH[0], {**SEARCH[1], "max_price": 250})], "Yeh lo:"])
    n = next(i["n"] for i in listed.choices["items"] if i["item_id"] == ITEM)
    turn = full_cart.say(str(n), [[ADD], [ADD], "Added."])                  # the model adds it twice: once is what was picked
    assert full_cart.lines == {ITEM: 2} and "ab ×2 hai (pehle ×1 tha)" in turn.reply


@pytest.mark.parametrize("message", ["yes", "haan annapurna wala order palce kardo", "avunu, order pettandi", "అవును", "సరే, ఆర్డర్ పెట్టండి", "place the order"])
def test_in_a_real_turn_ordering_never_adds(full_cart, message):
    turn = full_cart.say(message, [[ADD], [ADD], "Shall I place it?"])
    assert full_cart.lines == {ITEM: 1} and turn.payment is None and full_cart.orders == 0
    assert turn.card["grand_total"] == 282 and "Not added" not in turn.reply
    assert [t["result_summary"]["status"] for t in turn.traces] == ["add_not_asked", "already_asked"]


def test_after_a_refused_add_a_plain_yes_still_orders(full_cart):
    turn = full_cart.say("haan", [[ADD], [CONFIRM], [PLACE], "Pay par tap kijiye."])
    assert full_cart.lines == {ITEM: 1} and turn.payment["grand_total"] == 282 and turn.card is None


def test_the_refusal_message_holds_no_dish_name(full_cart):
    """D-121: a message is our own words only; the name is in its own field."""
    full_cart.say("place the order", [[ADD], "Shall I place it?"])
    result = next(json.loads(m["content"]) for m in full_cart.history if m["role"] == "tool" and "add_not_asked" in m["content"])
    assert result["item"] == "Chicken Dum Biryani" and result["in_cart"] == 1 and "Biryani" not in result["message"]


def test_the_website_and_mcp_adds_are_not_touched(db, demo_users):
    ctx = ToolContext(conn=db, user_id=demo_users[0], user_message="yes")
    assert [run_tool(*ADD, ctx)["status"] for _ in range(2)] == ["ok", "ok"]


# ─── Fix 2: the same cart check again and again ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("message, question", [
    ("theek hai, dost ke liye hai, bhej do", "Kya main yeh order place kar doon?"), ("సరే, ఆర్డర్ పెట్టండి మా ఇంటికి", "ఈ ఆర్డర్ పెట్టమంటారా?"),
    ("sare, order pettandi maa intiki", "Ee order pettamantara?"), ("please send it for my friend", "Shall I place it?")])
def test_the_loop_stops_with_the_order_card_in_the_users_language(full_cart, message, question):
    turn = full_cart.say(message, [[VIEW]] * 13)
    assert (turn.status, turn.reply, len(turn.traces)) == ("ok", question, 2)
    assert turn.card["kind"] == "order" and turn.card["grand_total"] == 282 and turn.messages[-1]["dawat_card"] == turn.card
    assert turn.payment is None and full_cart.orders == 0 and full_cart.lines == {ITEM: 1}


@pytest.mark.parametrize("message", ["yes", "haan", "avunu", "అవును"])
def test_a_plain_yes_is_never_acted_on_by_code_itself(full_cart, message):
    """The model gets one more try without view_cart. If it only looks again, the card is shown again: no confirm, no order, no Pay."""
    turn = full_cart.say(message, [[VIEW]] * 13)
    assert turn.status == "ok" and turn.card["grand_total"] == 282 and turn.payment is None and full_cart.orders == 0
    assert {t["tool_name"] for t in turn.traces} == {"view_cart"} and len(turn.traces) == 3
    status = full_cart.db.execute("select status from public.carts where cart_id = %s", (turn.card["cart_id"],)).fetchone()["status"]
    assert status == "open"
    assert "view_cart" in full_cart.script.tools[1] and "view_cart" not in full_cart.script.tools[2] and "confirm_cart" in full_cart.script.tools[2]
    again = full_cart.say(message, [[CONFIRM], [PLACE], "Pay"])
    assert again.payment["grand_total"] == 282


@pytest.mark.parametrize("message", ["ok thanks", "theek hai bhai, bhej do dost ko", "సరే థాంక్స్", "no", "yes but wait"])
def test_an_unclear_yes_gets_no_confirm_tool_and_no_second_try(full_cart, message):
    turn = full_cart.say(message, [[VIEW]] * 13)
    assert len(turn.traces) == 2 and turn.payment is None and full_cart.orders == 0
    assert all("confirm_cart" not in offered for offered in full_cart.script.tools)


def test_looking_again_after_a_real_change_is_not_a_loop(full_cart):
    turn = full_cart.say("add 2 more", [[VIEW], [ADD], [VIEW], [ADD], [VIEW], "Shall I place it?"])
    assert turn.status == "ok" and turn.reply.startswith("Shall I place it?") and len(turn.traces) == 5 and full_cart.lines == {ITEM: 3}


def test_one_more_look_after_other_lookups_is_allowed_and_the_third_stops(full_cart):
    turn = full_cart.say("what else is there?", [[VIEW], [SEARCH], [VIEW], "Here you go."])
    assert turn.reply == "Here you go." and len(turn.traces) == 3
    turn = full_cart.say("what else is there?", [[VIEW], [SEARCH], [VIEW], [SEARCH], [VIEW], [SEARCH]])
    assert turn.status == "ok" and turn.reply == "Shall I place it?" and len(turn.traces) == 5


def test_two_looks_and_a_real_step_in_one_answer(full_cart):
    turn = full_cart.say("add one more", [[VIEW, VIEW, ADD], "Added."])
    assert full_cart.lines == {ITEM: 2} and turn.reply.startswith("Added.")


def test_an_empty_cart_shows_no_card_and_the_model_answers(chat):
    turn = chat.say("place my order", [[VIEW], [VIEW], "Your cart is empty. What would you like?"])
    assert turn.status == "ok" and turn.card is None and turn.reply.startswith("Your cart is empty") and chat.script.tools[2] is None
    turn = chat.say("place my order", [[VIEW]] * 13)
    assert turn.status == "step_cap" and turn.card is None and len(turn.traces) <= 4


@pytest.mark.parametrize("message, words", [
    ("show me everything in Madhapur", "That took more steps"), ("sab kuch dikhao bhai", "Isme ek baar mein"), ("anni chupinchandi", "Okesari nenu"),
    ("అన్నీ చూపించండి", "ఒకేసారి నేను"), ("सब कुछ दिखाओ", "इसमें एक बार")])
def test_the_too_many_steps_message_is_in_the_users_language(chat, message, words):
    turn = chat.say(message, [[(SEARCH[0], {**SEARCH[1], "max_price": 100 + i})] for i in range(13)])
    assert turn.status == "step_cap" and turn.reply.startswith(words)


@pytest.mark.parametrize("history, message, expected", [
    ([], "Yes", "en"), (["బిర్యానీ కావాలి"], "Yes", "te"), (["Madhapur mein biryani dikhao"], "2", "hinglish"), (["naaku biryani kavali"], "Madhapur", "te-latin"),
    (["naaku biryani kavali"], "Show me the menu please", "en"), (["బిర్యానీ కావాలి", "show me dosa places"], "ok", "en"), ([], "Do you have masala dosa?", "en"),
    ([], "add 2 more to my cart", "en"), ([], "ek aur", "hinglish"), ([], None, "en")])
def test_which_language_code_answers_in(history, message, expected):
    said = [{"role": "user", "content": t} for t in history]
    assert home.style(said, message, {"madhapur", "masala", "dosa", "biryani"}) == expected


def test_every_home_sentence_has_every_language_and_the_same_blanks():
    for text, by in home.SAY.items():
        assert set(by) == {"hinglish", "te", "te-latin", "hi"}
        assert all(sorted(re.findall(r"{\w+}", t)) == sorted(re.findall(r"{\w+}", text)) for t in by.values())
    assert notes.ASK_ORDER in home.SAY and notes.ASK_CARD in home.SAY and notes.ASK_PAY in home.SAY and loop.STEP_CAP_MESSAGE in home.SAY
