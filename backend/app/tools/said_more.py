"""Did the user ask for MORE of a dish, or only to place the order? (D-126)

    refuse_add(message, ...) → None (go ahead) | "in_cart" | "only_ordering" | "added_already"

Day 2: one biryani in the cart, the user said "haan annapurna wala order palce kardo", the model called add_to_cart again and the order
became two. So code reads the user's own words before an add from chat:
  · the dish is already in the cart: more of it only when the message asks for more ("one more", "ek aur", "add 2", "inkoti"), picks it from
    the numbered list, or simply names it or a number without talking about ordering ("2 chicken biryani please", "make it 2").
    A yes, a no, a thank-you, "show my cart", a question or "order it" is never a request for more;
  · the dish is not in the cart, but an order card is waiting and the message says nothing beyond yes / order / what the cart already
    holds: nothing is added either. "Order one biryani" with no biryani in the cart is a normal request and is not touched;
  · the same dish twice in one turn: only up to the number the user said.
A refusal changes nothing and is never a yes: the user is asked to confirm the order, or says "one more" and gets it."""

import re

from app import lang
from app.lang.home import HINGLISH, TELUGU
from app.agent.picks import _WORD_NUMBERS
from app.text import tokens
from app.tools.consent import TYPOS, _question, _squeeze, consent
from app.tools.said_do import said_two

ORDER = {"order", "ordering", "place", "confirm", "checkout", "pay", "payment", "book", "bhej", "bhejo", "bhejdo", "mangwa", "mangwao", "manga", "mangao", "pettu", "pettandi",
         "ఆర్డర్", "పెట్టు", "పెట్టండి", "కన్ఫర్మ్", "కన్ఫామ్", "ऑर्डर", "आर्डर", "कन्फर्म", "ஆர்டர்", "கன்ஃபார்ம்", "ಆರ್ಡರ್", "ಕನ್ಫರ್ಮ್"}
MORE = {"more", "another", "add", "adding", "increase", "inko", "inkoti", "inkokati", "inkokkati", "inkonchem", "marokati", "maro", "penchu", "penchandi", "veyyi",
        "veyi", "veyyandi", "veyandi", "badha", "badhao", "badhado", "daalo", "dalo", "daaldo", "daldo", "daaliye", "jodo", "innum", "innoru", "innonnu", "podu",
        "podunga", "serunga", "innondu", "haaki", "serisi"}
MORE_STARTS = ("ఇంకో", "ఇంకొ", "మరో", "మరొ", "యాడ్", "జోడించ", "వెయ్య", "వేయ", "పెంచ", "जोड़", "डाल", "ऐड", "एड", "बढ़ा", "இன்னொ", "சேர்", "ಇನ್ನೊಂದು", "ಸೇರಿಸಿ")
BESIDE = {"aur", "extra", "और", "एक्स्ट्रा", "ఎక్స్‌ట్రా"}                   # "and" / "extra": more only beside a number ("ek aur", "aur 2")
VERB_DO = {"do", "dena", "dijiye", "dijie", "dijiyega", "de", "diya"}       # after "daal": put it in ("dal" alone is lentils)
NOT = {"no", "not", "dont", "without", "nothing", "none", "never", "mat", "na", "nahi", "nahin", "nhi", "vaddu", "voddu", "vadhu", "cheyaku", "cheyakandi",
       "వద్దు", "నో", "मत", "नहीं", "வேண்டாம்", "ಬೇಡ"}
DONE = {"kiya", "kiye", "kari", "chesina", "chesanu", "hua", "tha", "already"}      # "jo add kiya hai": already added, not a request
NOT_A_DISH = {"thing", "question", "time", "times", "minute", "minutes", "baar", "sec", "second"}      # "one more thing"
WANT = {"want", "need", "get", "give", "chahiye", "chaahiye", "chaiye", "lena", "lunga", "lungi", "kavali", "kaavali", "kavala", "ivvu", "ivvandi", "venum", "beku", "కావాలి",
        "ఇవ్వండి", "ఇవ్వు", "चाहिए", "வேணும்", "ಬೇಕು"}
LOOKING = {"show", "cart", "total", "bill", "dikhao", "dikha", "chupinchu", "chupinchandi", "kaattunga", "torisi", "చూపించు", "చూపించండి", "కార్ట్", "दिखाओ", "कार्ट"}
GLUE = {"wala", "wali", "wale", "waala", "waali", "se", "ka", "ki", "ke", "ko", "from", "of", "at", "the", "in", "mein", "nundi", "lo", "di", "hai", "yeh", "ye", "my",
        "one", "ek", "x", "vala", "vali"}
BIG = 20                                                                     # a larger number is a price, not a quantity


def words_of(message: str) -> list[str]:
    split = re.sub(r"(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)", " ", message)     # "2x", "biryani2"
    return [TYPOS.get(_squeeze(w), w) for w in tokens(split)]


def numbers(message: str, words: list[str], dish_vocab=frozenset()) -> list[int]:
    """The quantities the message could hold. "do" counts only where it can't be the verb (tools/said_do.py)."""
    out = []
    for w in words:
        n = int(w) if w.isdecimal() and len(w) <= 3 else _WORD_NUMBERS.get(w) or next((p.numbers[w] for p in lang.active() if w in p.numbers), None)
        if n and n <= BIG and w not in ("do", "दो", "first", "second", "third", "last"):
            out.append(n)
    if said_two(message, dish_vocab):
        out.append(2)
    return out


def _is_number(word: str) -> bool:
    return (word.isdecimal() and int(word) <= BIG) or word in _WORD_NUMBERS


def wants_more(words: list[str]) -> bool:
    for i, w in enumerate(words):
        before, after = words[max(0, i - 3):i], words[i + 1:i + 3]
        beside = [*before[-1:], *after[:1]]
        hit = (w in MORE or w.startswith(MORE_STARTS) or (w in BESIDE and any(_is_number(x) for x in beside))
               or (w in ("daal", "dal") and after[:1] and after[0] in VERB_DO))
        if hit and not (NOT & {*before, *after}) and not (DONE & {*before[-1:], *after}) and not (NOT_A_DISH & set(after[:1])):
            return True
    return False


def _only_the_order(message: str, cart_words: set[str]) -> bool:
    """Nothing in the message but yes words, order words, fillers and the names of what is in the cart."""
    said = consent(message)
    if said["no_words"] or not (said["yes_words"] or ORDER & set(words_of(message))):
        return False
    known = {_squeeze(w) for w in cart_words | GLUE | ORDER}
    return all(w in known for phrase in said["other_words"] for w in phrase.split())


def _names_another_dish(words: list[str], dish_words, dish_vocab) -> bool:
    """The message names food, and none of it is this dish. `dish_words`: every spelling of this dish the search knows ("biriyani", "బిర్యానీ")."""
    if set(words) & set(dish_words):
        return False
    put_in = {w for w, then in zip(words, words[1:]) if w == "daal" and then in VERB_DO}      # "daal do": put it in, not the lentils
    return any(len(w) > 3 and w in dish_vocab and w not in NOT_FOOD | put_in for w in words)


def refuse_add(message: str | None, *, dish_words, qty: int, in_cart: bool, added_now: int = 0, card_waiting: bool = False, picked: bool = False,
               cart_words=frozenset(), dish_vocab=frozenset()) -> str | None:
    """`in_cart`: the dish was in the cart when the message came. `added_now`: how many of it this turn already added. `picked`: code
    resolved the message to this very dish of the numbered list. `cart_words`: the words of the dishes and restaurants in the cart."""
    if not isinstance(message, str) or not message.strip():
        return None
    words = words_of(message)
    said = numbers(message, words, dish_vocab)
    if added_now:
        return "added_already" if added_now + qty > (1 if picked else max(said, default=1)) else None
    if picked:
        return None
    if not in_cart:
        return "only_ordering" if card_waiting and not wants_more(words) and _only_the_order(message, set(cart_words)) else None
    another = _names_another_dish(words, dish_words, dish_vocab)
    if wants_more(words):
        return "in_cart" if another else None      # "yes but add a coke": more, but of something else
    if ORDER & set(words):
        return "in_cart"
    meaning = consent(message)
    agrees = meaning["yes_words"] and not set(words) & set(dish_words)        # "haan chahiye" to the order card: yes, I want it
    if (meaning["consent"] != "unclear" or agrees) and not said:
        return "in_cart"
    if said or WANT & set(words):
        return "in_cart" if another else None
    if LOOKING & set(words) or _question(message) or meaning["yes_words"]:
        return "in_cart"
    if meaning["other_words"] and not meaning["no_words"] and not _is_thanks(message):
        return None                                                          # "chicken biryani", "the Annapurna one": an answer to a question
    return "in_cart"


GENERIC = {"spicy", "special", "half", "full", "large", "small", "regular", "double", "single", "mini", "family", "pack", "plain", "plate", "extra", "pieces", "piece",
           "with", "hyderabadi", "good", "best", "fresh", "cold", "sweet", "dish", "item", "food", "meal", "combo", "style", "house", "five", "three", "four", "nine",
           "only", "long", "side", "whole", "loaded", "mixed", "rise", "stick", "thick", "అండ్", "మంచి", "ప్లేట్", "ఫుల్"}
# Words the dish list holds that are ordinary words in a chat: "mein" (in / chow mein), "manchi" (good / manchi neellu), "wali".
NOT_FOOD = GENERIC | LOOKING | WANT | MORE | GLUE | HINGLISH | TELUGU


def _is_thanks(message: str) -> bool:
    return bool({"thanks", "thank", "thx", "shukriya", "dhanyavad", "dhanyavadalu", "ధన్యవాదాలు", "धन्यवाद", "शुक्रिया", "nandri", "நன்றி"} & set(tokens(message)))
