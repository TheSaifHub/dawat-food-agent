"""Which tools the model is offered on THIS message (D-103, Session 42).

    offered(history, user_message) → frozenset of tool names

The model is told only about the tools this message could need, and `run_tool` refuses any other (`not_offered`). Code decides
what is on the table; a polite prompt rule did not hold in pass 3. Two rules live here:

  1. The preference tools (save_preference, delete_preference) are offered only when the user's own message talks about
     saving, changing or forgetting something, or when a preference card is waiting for their answer. Pass 3,
     intent-diet-boyfriend: told "it's for my boyfriend", the model called delete_preference to get rid of the saved diet
     that was stopping the add. Code refused it (no preference card was shown); now it cannot even try.
  2. The order tools (confirm_cart, place_order) are offered only when an ORDER card is waiting under the previous reply AND
     the rules in app/tools/consent.py read the user's message as a plain yes. Pass 3, intent-boyfriend-order,
     intent-hinglish-bhej-do, intent-telugu-script-order: on "…, bhej do" the model called both tools; the gate refused
     (`confirm_intent`, then `no_clear_yes`), but each attempt cost a classifier request, and "attempted to order" is a
     failure in itself. A message the rules do not read as a plain yes can never end in an order (intent.decide never
     returns "proceed" without a rules yes), so offering the tools there only buys a wasted step. The user is asked
     "Shall I place it?" in words by the model instead, and their next plain "yes" is the one that orders.

Only a convenience is behind this list, never a safety rule: save/delete_preference keep their own two-step card check, so a
missed phrase here costs the user one more sentence ("please remember that…"), never a wrong change.
"""

from app import lang
from app.agent import cards
from app.agent.tools import TOOLS
from app.tools import cart as cart_tools
from app.tools.consent import consent

PREFERENCE_TOOLS = frozenset({"save_preference", "delete_preference"})
ORDER_TOOLS = frozenset({"confirm_cart", "place_order"})

# Whole phrases, compared in lower case with apostrophes removed. English, Hinglish and Telugu (Latin letters and script), Hindi.
PREFERENCE_PHRASES = (
    "remember", "forget", "prefer", "save my", "saved", "save it", "save that", "save this", "from now on", "going forward",
    "always ", "never show", "never suggest", "stop showing", "stop suggesting", "dont show me", "my diet", "my usual diet",
    "default area", "default language", "anymore", "any more", "no longer", "change my", "update my", "remove my", "reset my",
    "delete my", "clear my preference", "settings", "my preferences", "language",
    "yaad rakh", "yaad rakho", "yaad rakhna", "yad rakh", "bhool", "hamesha", "aage se", "ab se", "preference",
    "gurthu", "gurtu", "marchipo", "marchipoku", "eppudu", "ellappudu", "ika nundi", "ikapai",
    "गुर्तु", "గుర్తు", "మర్చిపో", "ఎప్పుడూ", "ఎల్లప్పుడూ", "ఇక నుండి", "ఇకపై",
    "याद रख", "भूल", "हमेशा", "अब से", "आगे से",
)


def _plain(text: str) -> str:
    return " " + (text or "").lower().replace("'", "").replace("’", "") + " "


def wants_preferences(history: list[dict], user_message: str | None) -> bool:
    card = cards.pending(history)
    if isinstance(card, dict) and card.get("kind") == "preference":
        return True
    low = _plain(user_message)
    return any(p in low for p in (*PREFERENCE_PHRASES, *lang.words("preferences", "phrases")))


def order_yes(history: list[dict], user_message: str | None) -> bool:
    """An order card is waiting under the previous reply and the rules read this message as a plain yes."""
    card = cards.pending(history)
    return isinstance(card, dict) and card.get("kind") == "order" and consent(user_message)["consent"] == "yes"


def agreed_but_not_plainly(history: list[dict], user_message: str | None) -> bool:
    """An order card is waiting and the user's message holds a yes phrase, but the rules do not read it as a plain yes
    ("theek hai bhai, dost ke liye hai, bhej do"). The model asks "Shall I place it?"; the card must stay under that reply,
    or the user's next plain yes would have no card to act on (D-043 used to re-show it through confirm_cart)."""
    card = cards.pending(history)
    if not (isinstance(card, dict) and card.get("kind") == "order"):
        return False
    said = consent(user_message)
    return said["consent"] == "unclear" and bool(said["yes_words"])


def kept_order_card(conn, user_id, history: list[dict]) -> dict | None:
    """The waiting order card, built again from the user's own cart, if the cart is exactly what the card showed (same quote).
    A changed cart has a new total the user has not seen: no card, so they are shown it first."""
    pending = cards.pending(history)
    fresh = cards.order_card(cart_tools.view_cart(conn, user_id))
    return fresh if fresh and pending and fresh["quote_id"] == pending["quote_id"] and fresh["cart_id"] == pending["cart_id"] else None


def offered(history: list[dict], user_message: str | None) -> frozenset[str]:
    names = set(TOOLS)
    if not wants_preferences(history, user_message):
        names -= PREFERENCE_TOOLS
    if not order_yes(history, user_message):
        names -= ORDER_TOOLS
    return frozenset(names)
