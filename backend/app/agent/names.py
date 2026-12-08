"""Correct near-miss restaurant names in a reply before the user sees it (Saif, Session 16, D-041; failure F-3).

    correct_names(reply, tool_results) → (reply, [[as_written, exact_name], ...])

Flash-Lite sometimes writes "Annapura" for "Annapurna" although the tool said "Annapurna". The prompt already says to
keep names exactly; this is the code-side net. Only RESTAURANT names from this conversation's tool results are used,
and a stretch of the reply is replaced only if:
  · it has the same number of words as the name (counted the same way on both sides, see correct_names), starts with a
    capital letter or a digit, isn't glued to a digit or letter ("Annapura2"), and carries exactly the name's numbers;
  · it is close (rapidfuzz ratio ≥ 85) but not already exactly the name, ignoring case;
  · no other known restaurant name matches it as well or better (two similar names are left alone).
Everything else, including dish names and any text in other scripts, is left as written.

D-103 (pass 3, demo-500-spicy): a UNIQUE short form is expanded to the full name. "Sampradaya Ruchulu for ₹471" becomes
"Sampradaya Ruchulu Restaurant for ₹471" when the reply's words are the first words (at least two) of exactly one restaurant
name in the WHOLE database (`all_names`), that name is one this conversation's tool results returned, and no restaurant is
called by the short form itself. Ambiguous short forms ("Red Bucket", "Zam Zam", "Turning Point") are left as written; so is a
short form that is another restaurant's full name ("Paradise" when "Paradise Biryani" exists is not touched).
"""

import re

from rapidfuzz import fuzz

THRESHOLD = 85
MIN_LEN = 5
_WORD = re.compile(r"[A-Za-z][A-Za-z'’&.-]*")


def restaurant_names(value, out: set) -> set:
    """Every restaurant name inside a tool result: "restaurant": "Name" or "restaurant": {"name": "Name"}."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "restaurant" and isinstance(v, str):
                out.add(v)
            elif k == "restaurant" and isinstance(v, dict) and isinstance(v.get("name"), str):
                out.add(v["name"])
            else:
                restaurant_names(v, out)
    elif isinstance(value, list):
        for v in value:
            restaurant_names(v, out)
    return out


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("’", "'").replace("'", ""))


LEAD = "([{*_\"'“‘"          # punctuation that may sit in front of a name in a reply
TRAIL = ".,;:!?*_\"'”’"      # ... or behind it; a character the name itself starts or ends with is part of the name
CLOSERS = {")": "(", "]": "[", "}": "{"}
_TOKEN = re.compile(r"\S+")
_DIGITS = re.compile(r"\d+")


def _trim(reply: str, start: int, end: int, name: str) -> tuple[int, int]:
    """Cut sentence punctuation off the two ends of a window, unless the name itself starts / ends with it. A closing
    bracket is cut when the window holds more closers than openers ("(Pista House (Old)), as asked": the last ")" is the
    sentence's), whatever the name ends with."""
    while start < end and reply[start] in LEAD and not name.startswith(reply[start]):
        start += 1
    while end > start:
        c, w = reply[end - 1], reply[start:end]
        if c in CLOSERS and w.count(c) > w.count(CLOSERS[c]):
            end -= 1
        elif c in TRAIL and not name.endswith(c):
            end -= 1
        else:
            break
    return start, end


def unique_short_forms(names: set[str], all_names) -> dict[str, str]:
    """{normalised short form: the full name from `names`}, for every proper prefix (two words or more) that starts exactly one
    normalised name of the whole database and is not itself a restaurant's name. Pure."""
    words_of = lambda n: " ".join(_norm(n).split())             # words, so a double space in a real name makes no difference  # noqa: E731
    universe = {words_of(n) for n in all_names}
    starts: dict[str, set[str]] = {}
    for u in universe:
        words = u.split()
        for k in range(2, len(words)):
            starts.setdefault(" ".join(words[:k]), set()).add(u)
    out = {}
    for name in names:
        words = _norm(name).split()
        if len(words) != len(name.split()):                        # a lone "-" or "&" in the name: the windows would not line up
            continue
        for k in range(2, len(words)):
            short = " ".join(words[:k])
            if len(short) >= MIN_LEN and short not in universe and starts.get(short) == {words_of(name)}:
                out[short] = name
    return out


def correct_names(reply: str, tool_results: list, all_names=None) -> tuple[str, list[list[str]]]:
    """Windows are made of whitespace-separated tokens, counted the SAME way for the name and for the reply, so a name
    with a lone "-", "&" or "/" ("Drive N' Dine - Drive in Restaurant"), or a leading number ("4 Seasons"), gets a window
    of exactly its own length. (Until 2026-12-06 the name was counted with split() and the reply with a letters-only
    regex, so such a name's window ran one word too far and ate "(Izzat" from "(Izzat Nagar)".)"""
    names = sorted({n for n in restaurant_names(tool_results, set()) if len(_norm(n)) >= MIN_LEN}, key=len, reverse=True)
    if not names or not reply:
        return reply, []
    tokens = list(_TOKEN.finditer(reply))
    taken: set[int] = set()

    def windows(name: str):
        k = len(name.split())
        for i in range(len(tokens) - k + 1):
            start, end = _trim(reply, tokens[i].start(), tokens[i + k - 1].end(), name)
            written = reply[start:end]
            if not (written[:1].isupper() or written[:1].isdigit()):
                continue
            if (start and reply[start - 1].isalnum()) or (end < len(reply) and reply[end].isalnum()):
                continue                                           # glued to a digit or letter ("Annapura2"): leave it
            yield set(range(i, i + k)), start, end, written

    # Pass 1: an exact name, wherever it stands, is protected FIRST (longest names first). Otherwise an earlier window that
    # merely looks like another name ("Try Anand Tiffins" ~ "NR Anand Tiffins") would beat the exact one that follows.
    for name in names:
        for idx, _start, _end, written in windows(name):
            if not idx & taken and _norm(written) == _norm(name):
                taken |= idx
    # Pass 2: near misses, in the windows that are left. For each name the BEST-scoring windows win, not the first one above
    # the threshold ("Try Aishwarya Metro Restarent" must not beat "Aishwarya Metro Restarent A/C" one word on).
    replacements: list[tuple[int, int, str, str]] = []           # (start, end, written, exact)
    for name in names:
        b = _norm(name)
        found = []
        for idx, start, end, written in windows(name):
            if idx & taken or _DIGITS.findall(written) != _DIGITS.findall(name):
                continue                                           # numbers are never touched ("12 Dhaba" is not "13 Dhaba")
            a = _norm(written)
            score = fuzz.ratio(a, b)
            if score < THRESHOLD or any(fuzz.ratio(a, _norm(other)) >= score for other in names if other != name):
                continue                                           # another known name fits as well: leave it
            found.append((-score, start, idx, end, written))
        for _score, start, idx, end, written in sorted(found):
            if not idx & taken:
                replacements.append((start, end, written, name))
                taken |= idx
    if all_names:                                                 # Pass 3 (D-103): a unique short form gets its full name
        shorts = unique_short_forms(set(names), all_names)
        for short, full in sorted(shorts.items(), key=lambda kv: -len(kv[0])):
            k = len(short.split())
            for i in range(len(tokens) - k + 1):
                idx = set(range(i, i + k))
                start, end = _trim(reply, tokens[i].start(), tokens[i + k - 1].end(), full)
                written = reply[start:end]
                if idx & taken or not (written[:1].isupper() or written[:1].isdigit()) or " ".join(_norm(written).split()) != short:
                    continue
                if (start and reply[start - 1].isalnum()) or (end < len(reply) and reply[end].isalnum()):
                    continue
                nxt = tokens[i + k] if i + k < len(tokens) else None
                if end == tokens[i + k - 1].end() and nxt is not None and nxt.group()[:1].isupper():
                    continue                                       # "Sampradaya Ruchulu Family Dhaba": the name goes on, leave it
                replacements.append((start, end, written, full))
                taken |= idx
    if not replacements:
        return reply, []
    out, last, fixes = [], 0, []
    for start, end, written, exact in sorted(replacements):
        out.append(reply[last:start] + exact)
        last = end
        fixes.append([written, exact])
    out.append(reply[last:])
    return "".join(out), fixes
