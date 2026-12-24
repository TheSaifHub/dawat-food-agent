"""Numbered picks in chat (v1.1, feature 1, D-114): the user answers a list with "2", "second one" or "2 wala".

    build(results)            → the numbered list of this turn, built by CODE from the tool results (or None)
    pending(history)          → the list shown under the previous reply: the only list a number can pick from
    resolve(history, message) → None (not a pick) | Pick (item chosen) | Refusal (a code-built "pick 1-N" style reply)
    for_model_note(choices)   → the note the model reads about the list its reply was shown with

The rule this module exists for: the MODEL NEVER MAPS A NUMBER TO AN ID. The list is made here from the tool results
(restaurant branches from search_restaurants, dishes from search_dishes and get_menu), the app draws the numbers from
that list, and the user's number is looked up in that same list here. The model is handed the chosen item's own ids and
nothing else, exactly as the tools returned them. A number that points outside the list, or at a list that is no longer
the previous reply's, is answered by code and never reaches the model.

Which messages count as a pick is deliberately narrow. The whole message must be a number expression plus harmless filler
words ("the", "please", "option", "wala"). "2 biryani" (a quantity), "3 people", "not the second one", "2 and 3", any
question mark, anything longer than MAX_CHARS: not a pick (or, for two different numbers, a refusal that asks for one).
A missed phrase costs the user one more sentence (the model asks which one), never a wrong choice.

A pick only SELECTS. It never confirms, orders or pays: those stay behind their cards and the user's yes (D-046).
"""

import hashlib
import json
import re
import unicodedata

from app import lang
from app.agent import cards

CHOICES_KEY = "dawat_choices"        # on the assistant reply message: the numbered list shown under it
PICK_KEY = "dawat_pick"              # on the user message: the item code resolved the message to
MAX_CHOICES = 5                      # the prompt's "at most 5 options per reply"
MAX_CHARS = 40
KINDS = ("branches", "dishes")
CHOICE_TOOLS = ("search_restaurants", "search_dishes", "get_menu")
CART_AND_ORDER_TOOLS = frozenset({"add_to_cart", "remove_from_cart", "set_delivery", "add_plan_to_cart", "build_usual",
                                  "confirm_cart", "place_order", "view_cart", "plan_meal"})

NO_LIST_REPLY = "I haven't shown a list yet. What would you like? Tell me a dish or a restaurant and I'll show some options."
STALE_REPLY = "That list isn't open any more. Tell me what you'd like, or ask me to search again, and I'll show a fresh one."

# {n} is filled in after the sentence is put in the user's language (loop.py, lang.say)
PICK_RANGE = "Please pick a number from 1 to {n}."
ONE_AT_A_TIME = "Please pick one option at a time: a number from 1 to {n}."
ONLY_ONE = "There is only 1 option in that list. Reply 1 to pick it."


def enabled() -> bool:
    """The feature switch (app.config.NUMBERED_PICKS, off by default). Read at call time so tests can turn it on."""
    from app import config
    return bool(config.NUMBERED_PICKS)


def out_of_range_reply(n_items: int) -> str:
    return ONLY_ONE if n_items == 1 else PICK_RANGE.format(n=n_items)


def one_at_a_time_reply(n_items: int) -> str:
    return ONE_AT_A_TIME.format(n=n_items) if n_items > 1 else ONLY_ONE


# ─── the list ───────────────────────────────────────────────────────────────────────────────────────────────

def _id(items: list[dict], kind: str) -> str:
    body = json.dumps([kind, items], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def _branch_items(result: dict) -> list[dict]:
    out = []
    for c in result.get("choices") or []:
        if not isinstance(c, dict) or not c.get("branch_id") or not c.get("restaurant_name"):
            continue
        out.append({"restaurant": c["restaurant_name"], "restaurant_id": c.get("restaurant_id"),
                    "branch_id": c["branch_id"], "branch_label": c.get("label"), "area": c.get("area")})
    return out


def _dish_items(result: dict) -> list[dict]:
    out = []
    rows = result.get("results") if "results" in result else result.get("items")
    for r in rows or []:
        if not isinstance(r, dict) or not r.get("item_id") or not r.get("name"):
            continue
        rest = r.get("restaurant") if isinstance(r.get("restaurant"), dict) else {}
        branch = r.get("branch") if isinstance(r.get("branch"), dict) else {}
        if not branch.get("branch_id"):               # a get_menu row carries the branch and restaurant on the result itself
            branch = result.get("branch") if isinstance(result.get("branch"), dict) else {}
            rest = result.get("restaurant") if isinstance(result.get("restaurant"), dict) else {}
        if not branch.get("branch_id"):
            continue
        out.append({"item_id": r["item_id"], "name": r["name"], "price": r.get("price"), "is_veg": r.get("is_veg"),
                    "restaurant": rest.get("name"), "branch_id": branch["branch_id"], "branch_label": branch.get("label")})
    return out


def build(results: list[tuple[str, dict]]) -> dict | None:
    """The numbered list for the end of a turn, from (tool name, result) pairs in the order they ran.

    Only when the turn is a pure "here are your options" turn: exactly ONE choosable result (two different searches in one
    turn would make the numbers ambiguous), and nothing that changes the cart, asks for a yes or plans a meal. Up to
    MAX_CHOICES items, in the tool's own order; `total` says how many the tool returned, so the app can say "5 of 12"."""
    if any(name in CART_AND_ORDER_TOOLS for name, _ in results):
        return None
    found = []
    for name, result in results:
        if name not in CHOICE_TOOLS or not isinstance(result, dict) or result.get("status") != "ok":
            continue
        if name == "search_restaurants":
            items = _branch_items(result) if result.get("needs_choice") else []
            kind = "branches"
        else:
            items = _dish_items(result)
            kind = "dishes"
        if len(items) >= 2:                               # one option is not a choice
            found.append((kind, items))
    if len(found) != 1:
        return None
    kind, items = found[0]
    shown = [{"n": i, **item} for i, item in enumerate(items[:MAX_CHOICES], start=1)]
    return {"kind": kind, "items": shown, "total": len(items), "list_id": _id(shown, kind)}


def valid(choices) -> bool:
    """A list read back from the saved history: anything malformed is ignored, never trusted or crashed on."""
    if not isinstance(choices, dict) or choices.get("kind") not in KINDS:
        return False
    items = choices.get("items")
    if not isinstance(items, list) or not 2 <= len(items) <= MAX_CHOICES:
        return False
    need = ("restaurant", "branch_id") if choices["kind"] == "branches" else ("item_id", "name", "branch_id")
    return all(isinstance(it, dict) and it.get("n") == i and all(it.get(k) for k in need)
               and (choices["kind"] == "dishes" or "item_id" not in it)
               for i, it in enumerate(items, start=1))


def pending(history: list[dict]) -> dict | None:
    """The list shown under the previous reply, and only that one."""
    if not history:
        return None
    last = history[-1]
    choices = last.get(CHOICES_KEY) if last.get("role") == "assistant" else None
    return choices if valid(choices) else None


def older_list_exists(history: list[dict]) -> bool:
    return any(m.get("role") == "assistant" and valid(m.get(CHOICES_KEY)) for m in history[:-1] if isinstance(m, dict))


def line(item: dict, kind: str) -> str:
    """One list entry as plain text (the model's note, the terminal): built from the stored fields only."""
    if kind == "branches":
        where = item.get("branch_label") or item.get("area")
        return f"{item['restaurant']} · {where}" if where else item["restaurant"]
    who = " · ".join(x for x in (item.get("restaurant"), item.get("branch_label")) if x)
    price = f" ₹{item['price']}" if isinstance(item.get("price"), int) else ""
    return f"{item['name']}{price}" + (f" ({who})" if who else "")


def text(choices: dict) -> str:
    return " ".join(f"{it['n']}. {line(it, choices['kind'])}" for it in choices["items"])


def for_model_note(choices: dict) -> str:
    return (f"[The app showed this numbered list under your reply: {cards._inside(text(choices))}. The user may answer with a number; the app "
            "resolves it, never you.]")


def pick_note(pick: dict) -> str:
    """What the model reads on the user's message when code resolved it. The ids are the tools' own, copied from the list."""
    it, kind = pick["item"], pick["kind"]
    if kind == "branches":
        ids = {"restaurant": it["restaurant"], "branch_id": it["branch_id"], "branch_label": it.get("branch_label")}
        what = "the branch to show the menu of (get_menu with this branch_id)"
    else:
        ids = {"name": it["name"], "item_id": it["item_id"], "branch_id": it["branch_id"], "price": it.get("price"),
               "restaurant": it.get("restaurant")}
        what = "the dish to add to the cart (add_to_cart with this item_id and branch_id, quantity 1)"
    ids = {k: v for k, v in ids.items() if v is not None}
    return (f"[The app resolved this message: the user picked option {pick['n']} of the list it showed. That is {what}: "
            f"{cards._inside(json.dumps(ids, ensure_ascii=False))}. Use these ids exactly; do not search for it again.]")


# ─── reading the user's message ─────────────────────────────────────────────────────────────────────────────

_WORD_NUMBERS = {
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9,
    "tenth": 10,
    # Hinglish (Latin)
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "saat": 7, "aath": 8, "nau": 9,
    "pehla": 1, "pehli": 1, "pahla": 1, "pahli": 1, "dusra": 2, "doosra": 2, "dusri": 2, "doosri": 2, "teesra": 3,
    "tisra": 3, "teesri": 3, "chautha": 4, "chouthaa": 4, "chauthi": 4, "paanchva": 5, "panchva": 5, "paanchvi": 5,
    # Telugu (Latin)
    "okati": 1, "rendu": 2, "moodu": 3, "naalugu": 4, "aidu": 5, "modati": 1, "rendava": 2, "moodava": 3, "naalugava": 4,
    "aidava": 5,
    # Hindi (Devanagari)
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "पहला": 1, "पहली": 1, "दूसरा": 2, "दूसरी": 2, "तीसरा": 3,
    "तीसरी": 3, "चौथा": 4, "चौथी": 4, "पांचवां": 5, "पाँचवां": 5,
    # Telugu (script)
    "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "మొదటి": 1, "రెండవ": 2, "మూడవ": 3, "నాలుగవ": 4, "ఐదవ": 5,
}
_ORDINAL_WORDS = {"first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "pehla",
                  "pehli", "pahla", "pahli", "dusra", "doosra", "dusri", "doosri", "teesra", "tisra", "teesri", "chautha",
                  "chouthaa", "chauthi", "paanchva", "panchva", "paanchvi", "modati", "rendava", "moodava", "naalugava",
                  "aidava", "पहला", "पहली", "दूसरा", "दूसरी", "तीसरा", "तीसरी", "चौथा", "चौथी", "पांचवां", "पाँचवां", "మొదటి",
                  "రెండవ", "మూడవ", "నాలుగవ", "ఐదవ"}
# Words with no other meaning in a one-word-answer to a list. "one" is a filler only next to another number ("second one");
# "do" is never a filler (it is the number 2 in Hindi), so "2 kar do" counts two numbers (both 2: fine).
_FILLERS = {"the", "a", "this", "that", "ones", "number", "num", "nr", "option", "opt", "item", "choice", "pick", "choose",
            "select", "take", "get", "want", "go", "with", "for", "me", "i", "ill", "im", "will", "lets", "let", "please",
            "pls", "plz", "ok", "okay", "sure", "wala", "wali", "waala", "waali", "wale", "vala", "vali", "nambar", "chahiye",
            "chaiye", "kar", "karo", "dena", "dedo", "lo", "lena", "kavali", "kaavali", "naku", "naaku", "ivvu", "cheyyi",
            "chesko", "ikkade", "wo", "woh", "is", "ka", "ki", "ke", "one"}
_LAST = {"last"}
_ORDINAL_SUFFIX = re.compile(r"\b(\d{1,2})(st|nd|rd|th)\b")
_SPLIT_DIGITS = re.compile(r"(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)")     # "2wala" -> "2 wala"
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"))               # zero-width marks typed inside Telugu words
MAX_PICK_NUMBER = 99                                                              # "500" is a budget, never a pick


def _words(message: str) -> list[str]:
    text = unicodedata.normalize("NFC", message or "").translate(_INVISIBLE).lower().replace("\u2019", "").replace("'", "")
    text = re.sub(r"\bno\.\s*(\d)", r"number \1", text)               # "no. 2" is "number 2"; a bare "no 2" is not
    text = re.sub(r"#\s*(\d)", r"number \1", text)
    text = _ORDINAL_SUFFIX.sub(r"number \1", text)                    # "2nd" -> "number 2"
    text = _SPLIT_DIGITS.sub(" ", text)
    # Punctuation and symbols become spaces. Not `\W`: Python's \w drops the vowel signs (category Mn/Mc) of Telugu and Hindi.
    text = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in text)
    return [w for w in text.split() if w]


def _number(word: str) -> tuple[int, bool] | None:
    """(value, marked) of one token, or None. marked: an ordinal word or "last"."""
    if word in _LAST:
        return (-1, True)
    if word.isdigit():
        try:
            value = int(word)
        except ValueError:
            return None
        return (value, False) if value <= MAX_PICK_NUMBER else None
    if word in _WORD_NUMBERS:
        return (_WORD_NUMBERS[word], word in _ORDINAL_WORDS)
    for p in lang.active():
        if word in p.data["picks"]["last"]:
            return (-1, True)
        if word in p.numbers:
            return (p.numbers[word], word in p.data["picks"]["ordinals"])
    return None


def parse(message: str | None) -> dict:
    """What the message says about a number. Returns {"kind": "none"} (not a pick expression), {"kind": "number", "n": int,
    "marked": bool} (one number; marked = an ordinal, "number 2", "2 wala" or "#2", not a bare digit/word), or
    {"kind": "several"} (two different numbers). n == -1 is "last"."""
    if not message or len(message) > MAX_CHARS or "?" in message or "…" in message or ".." in message:
        return {"kind": "none"}
    words = _words(message)
    if not words or len(words) > 6:
        return {"kind": "none"}
    numbers, marked = [], False
    fillers, marks = lang.words("picks", "fillers"), lang.words("picks", "marks")
    for w in words:
        num = _number(w)
        if num is not None and not (w == "one" and len(words) > 1 and any(
                _number(x) is not None and x != "one" for x in words)):
            numbers.append(num[0])
            marked = marked or num[1]
        elif w in _FILLERS:
            marked = marked or w in ("number", "num", "nr", "option", "opt", "item", "choice", "wala", "wali", "waala",
                                     "waali", "wale", "vala", "vali", "pick", "choose", "select", "nambar")
        elif w in fillers or w in marks:                               # another language's (app/lang)
            marked = marked or w in marks
        else:
            return {"kind": "none"}                                    # a word that means something else: the model's job
    if not numbers:
        return {"kind": "none"}
    if len(set(numbers)) > 1:
        return {"kind": "several"}
    return {"kind": "number", "n": numbers[0], "marked": marked or len(words) > 1}


NO_MODEL_REASONS = ("stale", "no_list")      # refusals about a list that is not open: no model request, no daily message used


# ─── resolving it against the previous reply's list ─────────────────────────────────────────────────────────

def refusal_in(who, refusal: dict) -> str:
    """The refusal in the user's language (app/lang); the English sentence itself when there is none."""
    sentence = {"stale": STALE_REPLY, "no_list": NO_LIST_REPLY, "several": ONE_AT_A_TIME, "out_of_range": PICK_RANGE}[refusal["reason"]]
    total = len(refusal["choices"]["items"]) if refusal["choices"] else 0
    return lang.say(who, ONLY_ONE if total == 1 else sentence, n=total)


def resolve(history: list[dict], message: str | None, name_numbers: frozenset | set = frozenset()) -> dict | None:
    """None: not a pick, the model handles the message as before.
    {"type": "pick", "n", "kind", "item", "list_id"}: the user chose that item of the list under the previous reply.
    {"type": "refusal", "reply", "reason", "choices"}: answered by code, no model request; `choices` is the list to keep
    showing (None when the list is not open any more).
    `name_numbers`: numbers that dish names hold (DishIndex.name_numbers, all above any list length): never a pick."""
    parsed = parse(message)
    if parsed["kind"] == "none":
        return None
    if parsed["kind"] == "number" and parsed["n"] in name_numbers:
        return None                       # "65 wala", "the 65 one": Chicken 65, not option 65 (no list is that long)
    choices = pending(history)
    if choices is None:
        # Nothing is open. A bare "2" may answer any other question ("how many people?"), so it goes to the model; a clearly
        # marked pick ("second one", "2nd", "number 2", "2 wala") of an older list gets the stale answer.
        if parsed["kind"] == "number" and parsed["marked"]:
            if older_list_exists(history):
                return {"type": "refusal", "reason": "stale", "reply": STALE_REPLY, "choices": None}
            # Session 47: "last one" / "second one" with no list ever shown has nothing to point at. Answered by code, and the
            # chat route does not spend a daily message on it (see NO_MODEL_REASONS).
            return {"type": "refusal", "reason": "no_list", "reply": NO_LIST_REPLY, "choices": None}
        return None
    total = len(choices["items"])
    if parsed["kind"] == "several":
        return {"type": "refusal", "reason": "several", "reply": one_at_a_time_reply(total), "choices": choices}
    n = total if parsed["n"] == -1 else parsed["n"]
    if not 1 <= n <= total:
        return {"type": "refusal", "reason": "out_of_range", "reply": out_of_range_reply(total), "choices": choices}
    return {"type": "pick", "n": n, "kind": choices["kind"], "item": choices["items"][n - 1],
            "list_id": choices.get("list_id")}
