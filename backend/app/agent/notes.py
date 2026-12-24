"""The app's private notes never reach the user (D-122).

cards.for_model and picks add notes like "[The app showed this card under your reply: …]" to the history, for the model only.
The model sometimes copies one into its own reply (12 of 121 replies in the Day 1 run of prompt v10).

    strip_notes(text, said="") → (text without them, how many were removed)

A piece is judged by what is INSIDE its brackets, never by the brackets, so "Paneer Tikka [Half]" and "(with delivery)" stay:
  · [square] brackets: the app / a card / a list being shown, resolved or attached, in any wording, or in Hindi, Telugu, Tamil, Kannada;
  · (round), {curly}, <angle> brackets and plain text: only the notes' own unmistakable wording, because normal sentences live there;
  · a note that was cut off, with no closing bracket: to the end of its paragraph;
  · words the user typed in brackets themselves (`said`) and the model quotes back are theirs: kept.
Text without a note comes back unchanged, to the character.
"""

import re
import unicodedata

SQUARE = {"[": "]", "【": "】", "［": "］", "〔": "〕", "⟦": "⟧"}
OTHER = {"(": ")", "（": "）", "{": "}", "<": ">"}
CLOSERS = set(SQUARE.values()) | set(OTHER.values())

_APP = r"(?:the |this |your |our )?(?:dawat )?(?:ai )?(?:app|application|system|ui|interface|screen|client|website)"
_SHOW = r"(?:show\w*|display\w*|present\w*|render\w*|attach\w*|resolv\w*|sent|sends|print\w*)"
_CARDISH = r"(?:cards?|lists?|buttons?|summary|summaries|popup|sheet)"
_LOOSE = [re.compile(p) for p in (
    rf"^{_APP}\b[^\n]{{0,40}}?\b{_SHOW}\b",                                                     # the app showed / displays / has resolved …
    rf"^(?:(?:a|an|the|this|your) )?(?:\w+ ){{0,3}}{_CARDISH}\b[^\n]{{0,60}}?\b(?:show\w*|display\w*|appear\w*|visible|here|below|above|under|attached)\b",
    rf"^(?:(?:a|an|the|this|your) )?(?:order|cart|confirmation|delivery|diet|plan|remove|preference|payment|numbered|dawat|app)(?: \w+){{0,2}} {_CARDISH} ?:",
    rf"^(?:card|{_CARDISH} shown) ?:",
    rf"^(?:show\w*|display\w*|render\w*|insert\w*|attach\w*)\b[^\n]{{0,60}}?\b(?:{_CARDISH}|plans|options)\b",
    r"\bunder (?:your|my|this|the) (?:last |previous )?(?:reply|message|response|answer)\b",
    r"\bresolved this message\b|\buse these ids\b|\"(?:item_id|branch_id|list_id|quote_id|cart_id)\"|\breply yes to (?:place|add|forget|change|remove|save|replace) ",
)]
_APP_WORD = re.compile(r"(?<!\w)(?:app|dawat)(?!\w)|యాప్|ऐप|एप|ஆப்|செயலி|ಆ್ಯಪ್|ಆಪ್")
_CARD_WORD = re.compile(r"(?<!\w)(?:card|list|message)(?!\w)|కార్డ|జాబితా|లిస్ట్|సందేశ|कार्ड|सूची|लिस्ट|संदेश|கார்ட|பட்டியல்|லிஸ்ட்|செய்தி|ಕಾರ್ಡ|ಪಟ್ಟಿ|ಲಿಸ್ಟ್|ಸಂದೇಶ")
_OWN = r"(?:the )?(?:dawat )?(?:ai )?app (?:has |had |just |also )?(?:showed|shown|shows|displayed|displays|resolved|resolves|presented) (?:this|the user this|you this) (?:\w+ ){0,3}?(?:card|list|message|summary|cards)"
_STRICT = [re.compile(p) for p in (rf"^{_OWN}\b(?: under (?:your|my) \w+| below| here)? ?(?:[:.]|$)", r"\bunder your (?:last |previous )?reply\b ?(?:[:.]|$)",
                                  r"\"(?:item_id|branch_id|list_id|quote_id|cart_id)\"")]
# How a note can begin, for one cut off after a few letters ("[The ap").
_STARTS = ("the app showed this card under your reply", "the app showed this numbered list under your reply", "the app resolved this message",
           "the app displays the", "app showed this", "this card under your reply", "order card", "card shown")
_PLAIN = re.compile(rf"(?:^|(?<=\n)|(?<=[.!?…।:*] )|(?<=[*_]))[ \t>*_\-]*(?:note: )?{_OWN}\b(?: under (?:your|my) \w+| below| here)?[ *_]*:", re.I)
_PLAIN_UNDER = re.compile(r"(?:^|(?<=\n)|(?<=[.!?…।] ))[^\n.!?…।\[(]*\bunder your (?:last |previous )?reply[ *_]*:", re.I)
_CARD_END = re.compile(r"reply yes\b[^.\n]*\.", re.I)
_BLANK = re.compile(r"\n[ \t]*\n")
_HIDDEN = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad]")


def _norm(s: str) -> str:
    s = " ".join(_HIDDEN.sub("", unicodedata.normalize("NFKC", s)).casefold().split())
    return re.sub(r"^(?:[\s*_#>`~:\\\-–—•]|(?:note|system|ui) ?:)+", "", s)


def _pairs(text: str) -> dict[int, int]:
    """Opening bracket position → its closing one. An opening with no partner is not in the result."""
    out, stacks = {}, {}
    for i, ch in enumerate(text):
        if ch in SQUARE or ch in OTHER:
            stacks.setdefault(SQUARE.get(ch) or OTHER[ch], []).append(i)
        elif ch in CLOSERS and stacks.get(ch):
            out[stacks[ch].pop()] = i
    return out


def _is_note(inside: str, square: bool) -> bool:
    n = _norm(inside)
    if not square:
        return any(p.search(n) for p in _STRICT)
    return any(p.search(n) for p in _LOOSE) or bool(_APP_WORD.search(n[:60]) and _CARD_WORD.search(n[:160]))


def _paragraph_end(text: str, i: int) -> int:
    m = _BLANK.search(text, i)
    return m.start() if m else len(text)


def _spans(text: str, said: str) -> list[tuple[int, int]]:
    spans, pairs, i = [], _pairs(text), 0
    theirs = lambda inside: bool(_norm(inside)) and _norm(inside) in said           # noqa: E731
    while i < len(text):
        ch = text[i]
        if ch in SQUARE or ch in OTHER:
            square, end = ch in SQUARE, pairs.get(i)
            if end is not None:
                inside, stop = text[i + 1:end], end + 1
            else:                                                       # cut off, or the closing bracket was forgotten
                stop = _paragraph_end(text, i)
                last = text.rfind(SQUARE.get(ch) or OTHER[ch], i, stop)
                stop = last + 1 if last > i else stop
                inside = text[i + 1:last if last > i else stop]
            note = _is_note(inside, square)
            if not note and end is None and stop == len(text) and square:       # "[", "[The", "[The app sho" at the very end
                note = any(s.startswith(_norm(inside)) for s in _STARTS)
            if note and not theirs(inside):
                spans.append((i, stop))
                i = stop
                continue
        i += 1
    covered = lambda p: any(a <= p < b for a, b in spans)                           # noqa: E731
    for pattern in (_PLAIN, _PLAIN_UNDER):                              # the same words with no brackets at all
        for m in pattern.finditer(text):
            stop = _paragraph_end(text, m.end())
            card = _CARD_END.search(text, m.end(), stop)
            stop = card.end() if card else stop
            if not covered(m.start()) and not theirs(text[m.start():stop]):
                while stop < len(text) and text[stop] in "])*_":
                    stop += 1
                spans.append((m.start(), stop))
    tail = re.search(r"(?:^|\n|[.!?…।] )([^\n.!?…।\[\]]{12,60})$", text)
    if tail and any(s.startswith(_norm(tail[1])) for s in _STARTS[:3]) and len(_norm(tail[1])) >= len("the app showed t"):
        spans.append((tail.start(1), len(text)))
    return sorted(spans)


def strip_notes(text: str | None, said: str = "") -> tuple[str, int]:
    """(the text without private notes, how many were removed). `said`: the user's own message."""
    if not isinstance(text, str) or not text:
        return text or "", 0
    spans = _spans(text, _norm(said or ""))
    if not spans:
        return text, 0
    out, at = [], 0
    for a, b in spans:
        if b <= at:
            continue
        a = max(a, at)
        while a > at and b < len(text) and text[a - 1] == text[b] and text[b] in "*_`~":        # **[note]**
            a, b = a - 1, b + 1
        while a > at and text[a - 1] == "\\":
            a -= 1
        out.append(text[at:a].rstrip(" \t") if b >= len(text) or text[b] == "\n" else text[at:a])
        at = b
    out.append(text[at:])
    joined = "".join(out)
    joined = re.sub(r"(?mi)^[ \t]*(?:[>*_•\-–—]+|note ?:?|\*\*note:?\*\*)[ \t]*$", "", joined)      # a bullet or "Note:" left with nothing
    joined = re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n\n", re.sub(r"(?<=\S)[ \t]{2,}(?=\S)", " ", joined)).strip()
    joined = joined if re.search(r"\w", joined) else ""
    return joined, len(spans)


def clean_history(history: list[dict]) -> list[dict]:
    """Saved chats as they are read: notes the model leaked before D-122 are taken out, so it can't copy itself. The database is not changed."""
    out, said = [], ""
    for m in history:
        if m.get("role") == "user" and isinstance(m.get("content"), str):
            said = m["content"]
        elif m.get("role") == "assistant" and isinstance(m.get("content"), str):
            text, removed = strip_notes(m["content"], said)
            if removed:
                m = {**m, "content": text or (None if m.get("tool_calls") else NOTHING_LEFT)}
        out.append(m)
    return out


# ─── a reply that was nothing but a note ─────────────────────────────────────────────────────────────────

ASK_ORDER = "Shall I place it?"
ASK_CARD = "Please check the card below and reply yes or no."
ASK_PICK = "Here are your options. Which one would you like?"
ASK_PAY = "Tap Pay to finish your order."
NOTHING_LEFT = "Sorry, that answer didn't come through. Could you say it again?"


def fallback(*, payment=None, card=None, plans=None, choices=None) -> str:
    """What to say instead, from what the app really shows under this reply."""
    if payment:
        return ASK_PAY
    if card:
        return ASK_ORDER if card.get("kind") == "order" else ASK_CARD
    return ASK_PICK if plans or choices else NOTHING_LEFT
