"""Is the Hindi word "do" the number two, or "give" / a verb ending? (D-122)

    said_two(message, dish_words) → "two <dish>" / "two" / None

"do biryani" is two; "bhej do", "de do", "kar do" and "biryani do" are not. Only two shapes are read as two, because in them "do"
cannot be the verb: the sentence has its own verb right after, or later.
  A. do + VERB do / VERB dena …     "sabse sasta wala DO daal do", "DO bhej do"     (the first "do")
  B. do + a dish word               "DO biryani", "bhai DO biryani chahiye", "DO chicken 65 add karo"
     at the start or after a small word (mujhe, bhai, cart mein …), with a verb later, or the message starts with it.
Everything else is None and changes nothing: another number or a second dish in the message, a comma or dash after "do", a question of
which verb it is ("mujhe do biryani", "jaldi do biryani", "biryani do add karo", "haan do bhej do"), and English ("do you have", "can you do biryani").
"""

import re

STEMS = {"daal", "dal", "daldo", "de", "bhej", "bhejwa", "kar", "rakh", "add", "la", "laa", "laga", "lagaa", "pack", "mangwa", "manga", "order", "bana", "likh", "bata",
         "dikha", "hata", "nikal", "chhod", "chod", "rehne", "jaane", "send", "place", "confirm", "cancel", "remove", "ban", "badal"}
PUT = {"daal", "dal", "de", "bhej", "bhejwa", "rakh", "add", "la", "laa", "laga", "lagaa", "pack", "mangwa", "manga"}      # verbs that take a quantity
ENDS = {"do", "dena", "dijiye", "dijie", "dijiyega", "dona", "karo", "kardo", "kar", "karna", "karde", "de"}
VERBS = {"chahiye", "chaahiye", "chahie", "chaiye", "mangta", "mangao", "mangwao", "lena", "lunga", "loonga", "lungi", "daalo", "dalo", "daaldo", "daldo", "bhejo",
         "bhejdo", "karo", "kardo", "dena", "dijiye", "dijie", "add", "order", "rakho", "lagao", "lao", "khana", "khani"}
BEFORE = {"mujhe", "mujhko", "hume", "humein", "humko", "bhai", "bhaiya", "bhaiyya", "yaar", "boss", "sirf", "bas", "mein", "wala", "wale", "wali", "ye", "yeh", "iska", "iske"}
NUMBERS = {"ek", "teen", "tin", "char", "chaar", "paanch", "panch", "chhe", "saat", "aath", "nau", "das", "one", "two", "three", "four", "five", "six", "seven", "eight",
           "nine", "ten", "dono", "double", "half", "aadha", "dedh", "dhai", "rendu", "moodu"}
JOINERS = {"aur", "and", "or", "ya", "plus", "with", "saath", "bhi", "lekin", "par", "but", "phir", "nahi", "nahin", "mat", "na", "not"}
UNITS = {"plate", "plates", "piece", "pieces", "pc", "packet", "packets", "parcel"}


def said_two(message: str | None, dish_words) -> tuple[str, str | None] | None:
    """("item", dish word) for shape B, ("last", None) for shape A, or None. `dish_words`: every word used in a dish name."""
    if not isinstance(message, str) or not message.isascii() or len(message) > 300:
        return None
    parts = re.findall(r"[a-z0-9]+|[^\sa-z0-9]", message.lower())
    words = [p for p in parts if p.isalnum()]
    if any(w.isdigit() and int(w) <= 20 for w in words) or NUMBERS & set(words) or JOINERS & set(words) or any(p in ",;/&+" for p in parts):
        return None                                      # another number, a second dish, a "no" or a second clause: not ours to read
    found = []
    for i, w in enumerate(parts):
        if w != "do" or i + 1 >= len(parts):
            continue
        before, after, rest = parts[i - 1] if i else None, parts[i + 1], parts[i + 2:]
        if after in PUT and rest and rest[0] in ENDS:                                                     # A
            if before is None or before in BEFORE:
                found.append(("last", None))
            continue
        noun = rest[0] if after in UNITS and rest else after                                              # B
        if noun in dish_words and noun not in STEMS and (before is None or before in BEFORE):
            later = rest[1:] if after in UNITS else rest
            has_verb = any(x in VERBS or (x in STEMS and later[k + 1:k + 2] and later[k + 1] in ENDS) for k, x in enumerate(later))
            if has_verb or (before is None and "do" not in later):
                found.append(("item", noun))
    return found[0] if len(found) == 1 else None
