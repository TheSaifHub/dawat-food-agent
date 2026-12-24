"""Extra chat languages as DATA (v1.1 feature 3, D-119). One JSON file per language; the code here knows none of them.

    active()                     → the language packs switched on (app.config.EXTRA_LANGUAGES, empty by default)
    detect(message)              → Spoken(pack, "script" | "latin") when the message is in one of them, else None
    spoken(history, message, …)  → the same, but a neutral message ("Yes", "2", "Madhapur") keeps the language before it
    to_core(text, …)             → the message in the words the English/Hinglish/Telugu dish parser already knows
    say(spoken, text, **values)  → a sentence code writes itself, in the user's language (the English text is the key)

Adding a language = adding <code>.json with the same keys as ta.json (test_lang.py checks every file) and its app texts.

What keeps English, Hinglish and Telugu exactly as they were:
  · nothing here runs with the switch off (active() is empty);
  · with it on, a message is another language only if it holds that script, or a MARKER: a word in English letters that is
    nobody else's (test_lang.py compares every marker with the words of the other languages, dishes, areas and restaurants).
The packs hold words, never rules: consent stays in app/tools/consent.py, prices and limits in the parser and the database.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.text import tokens

_DIR = Path(__file__).parent
_VOWELS = re.compile(r"([aeiou])\1+")
_TRIPLES = re.compile(r"([a-z])\1{2,}")
_JOINER = re.compile("[\u200c\u200d]")
_SPLIT_DIGITS = re.compile(r"(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)")
CONSENT_TABLES = ("yes", "weak_yes", "no", "hesitation", "filler", "thanks", "ack", "replace", "diet", "remove")


def fold(word: str) -> str:
    """One spelling for the ways people type a word in English letters: long vowels short ("aamaa" = "ama"), and a letter
    typed three times or more twice. A double consonant stays: "amma" (mother) must never become "aama" (yes).
    Kannada keyboards put an invisible joiner inside words ("ಕಾರ್ಟ್‌ನಲ್ಲಿ"): it is dropped in a pack that says so, and only there (D-123)."""
    if _JOINER.search(word) and any(p.joiners and p.has_script(word) for p in active()):
        word = _JOINER.sub("", word)
    return _VOWELS.sub(r"\1", _TRIPLES.sub(r"\1\1", word))


def _phrase(text: str) -> tuple[str, ...]:
    return tuple(fold(w) for w in tokens(text))


class Pack:
    def __init__(self, data: dict):
        self.data = data
        self.code, self.name, self.native = data["code"], data["name"], data["native"]
        self.first, self.last = data["script"]
        self.final_mark = data["final_mark"]          # the "no vowel" sign (Tamil ்), dropped before a vowel ending
        self.joiners = data.get("joiners", False)
        self.markers = {fold(w) for w in data["markers"]}
        self.consent = {k: {_phrase(p) for p in data["consent"].get(k, [])} for k in CONSENT_TABLES}
        self.consent["yes"] |= self.consent["weak_yes"]
        self.consent["no"] |= self.consent["hesitation"]
        self.consent_words = {w for t in self.consent.values() for p in t for w in p}
        self.longest = max(len(p) for t in self.consent.values() for p in t)
        s = data["search"]
        self.words = {_phrase(k): v for k, v in s["words"].items()}
        self.areas = {_phrase(k): v for k, v in s["areas"].items()}
        self.endings = sorted(s["endings"], key=len, reverse=True)
        self.place_endings = sorted(s["place_endings"], key=len, reverse=True)
        self.numbers = {**data["picks"]["numbers"], **data["picks"]["ordinals"]}

    def has_script(self, text: str) -> bool:
        return any(self.first <= c <= self.last for c in text)


@dataclass(frozen=True)
class Spoken:
    pack: Pack
    style: str                      # "script" | "latin"

    @property
    def code(self) -> str:
        return self.pack.code


def available() -> list[str]:
    return sorted(p.stem for p in _DIR.glob("*.json"))


@cache
def load(code: str) -> Pack:
    return Pack(json.loads((_DIR / f"{code}.json").read_text(encoding="utf-8")))


def active() -> list[Pack]:
    """The packs switched on. Read at call time so tests can turn them on; a code with no file is ignored (the server starts)."""
    from app import config
    return [load(c) for c in config.EXTRA_LANGUAGES if c in available()] if config.EXTRA_LANGUAGES else []


def detect(message: str | None) -> Spoken | None:
    if not isinstance(message, str):
        return None
    packs = active()
    for p in packs:
        if p.has_script(message):
            return Spoken(p, "script")
    if packs:
        words = {fold(w) for w in tokens(message)}
        for p in packs:
            if words & p.markers:
                return Spoken(p, "latin")
    return None


# Words that say nothing about the language a person writes in: the card buttons, picks, ok.
NEUTRAL = {"yes", "no", "ok", "okay", "k", "hi", "hello", "please", "pls", "thanks", "order", "confirm", "cancel", "wait", "menu",
           "cart", "go", "with", "best", "match", "value", "variety", "in", "near", "from", "the", "second", "first", "third",
           "one", "last", "option", "number", "rs", "veg", "non", "sari", "rendu", "sir", "bro"}


def spoken(history: list[dict], message: str | None, known_words=frozenset()) -> Spoken | None:
    """The language to answer in. `known_words`: words of dish and area names, which are the same in every language."""
    now = detect(message)
    if now or not active():
        return now
    said = [m.get("content") for m in history if m.get("role") == "user"]
    for text in [message, *reversed(said)]:
        if found := detect(text):
            return found
        if not isinstance(text, str) or not all(w.isdigit() or w in NEUTRAL or w in known_words for w in tokens(text)):
            return None                        # a real sentence in another language: the user has switched
    return None


def say(who: Spoken | None, text: str, **values) -> str:
    """A sentence written by code. No language, or no translation for this sentence: the English text itself."""
    if who is not None:
        text = who.pack.data["say"].get(text, {}).get(who.style, text)
    return text.format(**values) if values else text


def words(section: str, key: str) -> set[str]:
    """The packs' extra words for a list kept elsewhere (offer.py, preferences.py)."""
    return {w for p in active() for w in p.data[section].get(key, [])}


def about(key: str) -> set[str]:
    """Words that show a chat request is about this preference (preferences.py)."""
    return {w for p in active() for w in p.data["preferences"]["about"].get(key, [])}


def table(section: str, key: str) -> dict:
    return {k: v for p in active() for k, v in p.data[section].get(key, {}).items()}


# ─── a dish request, in the words the parser knows ──────────────────────────────────────────────────────────

def _strip(word: str, endings: list[str], known, final_mark: str = "") -> str | None:
    """The known word inside a word with a case ending: Tamil writes "in Madhapur" as one word."""
    for e in endings:
        if len(word) > len(e) + 1 and word.endswith(e):
            stem = word[:-len(e)]
            for candidate in (stem, stem + final_mark):                     # a final consonant loses its dot before a vowel ending
                if known(candidate):
                    return candidate
    return None


def area_name(text: str) -> str:
    """An area written in a pack's script ("மாதாப்பூர்", "மாதாப்பூரில்") → its English name; anything else unchanged."""
    for p in active():
        if p.has_script(text):
            key = _phrase(text)
            if key in p.areas:
                return p.areas[key]
            stem = _strip(key[-1], p.place_endings, lambda w: (*key[:-1], w) in p.areas, p.final_mark) if key else None
            return p.areas[(*key[:-1], stem)] if stem else text
    return text


def to_core(text: str, is_area=None) -> str:
    """A message in another language, with its words replaced by the parser's own ("சிக்கன் பிரியாணி 300 ரூபாய்க்குள்" →
    "chicken biryani 300 rupees or less"), so ONE parser reads every language and every rule stays in it. Any other text comes back
    unchanged. `is_area(word)`: an exact area name, for "madhapurla" ("in Madhapur" as one word)."""
    who = detect(text)
    if who is None:
        return text
    p = who.pack
    ws = tokens(_SPLIT_DIGITS.sub(" ", text))
    folded = [fold(w) for w in ws]
    longest = max(len(k) for k in [*p.words, *p.areas])
    out, i = [], 0
    while i < len(ws):
        for n in range(min(longest, len(ws) - i), 0, -1):
            chunk = tuple(folded[i:i + n])
            hit = p.words.get(chunk, p.areas.get(chunk))
            if hit is None and p.has_script(chunk[-1]):                # the ending sits on the last word of a name
                if got := _strip(chunk[-1], p.place_endings, lambda w: (*chunk[:-1], w) in p.areas, p.final_mark):
                    hit = f"{p.areas[(*chunk[:-1], got)]} lo"
                elif got := _strip(chunk[-1], p.endings, lambda w: (*chunk[:-1], w) in p.words, p.final_mark):
                    hit = p.words[(*chunk[:-1], got)]
            if hit is not None:
                out.append(hit)
                i += n
                break
        else:
            stem = _strip(ws[i], p.place_endings, lambda w: len(w) > 3 and w.isascii() and is_area(w)) if is_area else None
            out.append(f"{stem} lo" if stem else ws[i])
            i += 1
    return " ".join(w for w in out if w)
