"""The reply name corrector (D-041) against EVERY real restaurant name (2026-12-06, after the "Nagar)" corruption).

The bug: for "Drive N' Dine - Drive in Restaurant" the corrector counted 7 words in the name but only 6 in the reply, so its
window ran one word too far and turned "(Izzat Nagar)" into "Nagar)". The old tests used a handful of names. Here:

  A. all 1,060 distinct names are known at once; a reply with the EXACT name, in three shapes, comes out unchanged
     (nothing is corrected, nothing is cut, no bracket changes);
  B. for each name the corrector handles, a common misspelling (one inner letter dropped) is corrected to exactly the
     right name, in the same three shapes, and the sentence around it is untouched;
  C. the names the corrector does not touch are listed by reason and counted (nothing is skipped silently).

Names come from data/processed/restaurants.csv (the file the database is loaded from). Pure functions, no database.
Planted-bug run: mutants_names.py."""

import csv
import re
from collections import Counter
from pathlib import Path

import pytest
from rapidfuzz import fuzz

from app.agent.names import MIN_LEN, THRESHOLD, _norm, correct_names

CSV = Path(__file__).resolve().parents[2] / "data" / "processed" / "restaurants.csv"
NAMES = sorted({r["name"] for r in csv.DictReader(CSV.open(encoding="utf-8"))})
KNOWN_ALL = [{"restaurant": n} for n in NAMES]

SHAPES = {
    "plain": "Try {} for ₹240.",
    "bullet": "- {} (Izzat Nagar) - ₹280",                   # the shape that was corrupted
    "wrapped": "Best pick: ({}), as asked.",
}


def misspell(name: str) -> str | None:
    """Drop one inner letter of the longest plain-letter word (never a digit, never the first letter of the name)."""
    words = [m for m in re.finditer(r"[A-Za-z]{4,}", name)]
    if not words:
        return None
    m = max(words, key=lambda w: (len(w.group()), -w.start()))
    i = m.start() + len(m.group()) // 2
    if i == 0:
        return None
    out = name[:i] + name[i + 1:]
    return out if _norm(out) != _norm(name) and fuzz.ratio(_norm(out), _norm(name)) >= THRESHOLD else None


def reason_not_corrected(name: str) -> str | None:
    """Why the corrector deliberately does not handle this name (None: it must be corrected)."""
    if len(_norm(name)) < MIN_LEN:
        return "too short (under 5 letters and digits)"
    if not (name[:1].isupper() and name[:1].isascii() or name[:1].isdigit()):
        return "does not start with a Latin capital or a digit (other script, lower case, or a dot)"
    if misspell(name) is None:
        return "no plain-letter word of 4+ letters to misspell"
    return None


def test_there_are_1060_real_names_and_some_have_the_shapes_that_broke_the_window():
    assert len(NAMES) == 1060
    assert any(" - " in n for n in NAMES) and any(n[:1].isdigit() for n in NAMES) and any(" & " in n for n in NAMES)
    assert "Drive N' Dine - Drive in Restaurant" in NAMES


def test_A_an_exact_name_in_a_reply_is_never_changed_with_every_name_known():
    bad = []
    for n in NAMES:
        for shape, tpl in SHAPES.items():
            reply = tpl.format(n)
            out, fixes = correct_names(reply, KNOWN_ALL)
            if out != reply or fixes:
                bad.append((n, shape, out, fixes))
    assert not bad, f"{len(bad)} exact names were changed: {bad}"


def test_B_a_common_misspelling_is_corrected_to_exactly_the_right_name():
    bad, tried = [], 0
    for n in NAMES:
        if reason_not_corrected(n):
            continue
        mis = misspell(n)
        for shape, tpl in SHAPES.items():
            tried += 1
            out, fixes = correct_names(tpl.format(mis), [{"restaurant": n}])
            if out != tpl.format(n) or fixes != [[mis, n]]:
                bad.append((n, mis, shape, out, fixes))
    assert tried >= 3 * 900, tried
    assert not bad, f"{len(bad)} of {tried} not corrected exactly: {bad}"


def test_C_the_names_left_alone_are_counted_by_reason():
    reasons = Counter(r for r in (reason_not_corrected(n) for n in NAMES) if r)
    handled = sum(1 for n in NAMES if not reason_not_corrected(n))
    assert handled + sum(reasons.values()) == len(NAMES)
    assert handled >= 900, (handled, reasons)               # the corrector handles the large majority; the rest is listed:
    print("\nnames not misspelled in test B:", dict(reasons), "handled:", handled)


@pytest.mark.parametrize("reply, name", [
    ("- Drive N' Dine - Drive in Restaurant (Izzat Nagar) - ₹280", "Drive N' Dine - Drive in Restaurant"),
    ("Try 4 Seasons (Kondapur), it is good.", "4 Seasons"),
    ("Try 13 Dhaba (Madhapur).", "13 Dhaba"),
    ("Blue Sky Restaurant & Bar (Madhapur) is open.", "Blue Sky Restaurant & Bar"),
    ("Aishwarya Metro Restaurent A/C (Kondapur)", "Aishwarya Metro Restaurent A/C"),
])
def test_the_names_that_broke_the_window_are_left_exactly_as_written(reply, name):
    assert name in NAMES
    assert correct_names(reply, [{"restaurant": name}]) == (reply, [])


def test_numbers_in_a_name_are_never_altered():
    assert correct_names("Try 12 Dhaba (Madhapur).", [{"restaurant": "13 Dhaba"}]) == ("Try 12 Dhaba (Madhapur).", [])
    assert correct_names("Try 13 Dhabaa (Madhapur).", [{"restaurant": "13 Dhaba"}])[0] == "Try 13 Dhaba (Madhapur)."


def test_a_name_glued_to_a_digit_is_left_alone():
    """(The old 'glued to a letter or digit' guard is now unreachable: windows are whitespace tokens trimmed only of
    punctuation, so a neighbour is never a letter. The digit rule is what protects these, planted-bug runner: equivalent.)"""
    for reply in ("Try Annapura2 for lunch.", "Try 2Annapurna for lunch."):
        assert correct_names(reply, [{"restaurant": "Annapurna"}]) == (reply, [])
