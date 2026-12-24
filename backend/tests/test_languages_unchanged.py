"""Adding a language must not change what the others do (Kannada, D-123; asked by Saif so the approved Day 2 live run stays valid).

languages_baseline.json was written by the code as it was BEFORE Kannada: for every message in the English, Hinglish, Telugu and Tamil
eval cases, every phrase of the consent tables and every word of the Tamil file, a fingerprint of everything code reads from it (consent,
picks, budget, quantity, dish, area, language, preferences), plus the exact prompts and tool list the model gets. The tests compare today's
code with it three ways: extra languages off, Tamil on (the Day 2 setting), and Tamil on together with every other language.

If a later change to one of these languages is WANTED (a Tamil speaker's corrections, say), write the file again and say so in DECISIONS.md:

    cd backend; ..\\.venv\\Scripts\\python -m tests.test_languages_unchanged --write"""

import dataclasses
import hashlib
import json
import sys
from pathlib import Path

import pytest

from app import config, lang
from app.agent import intent, notes, offer, picks
from app.agent.prompts import for_language, system_prompt
from app.agent.tools import tool_schemas
from app.tools import consent as consent_module
from app.tools import preferences
from app.tools.areas import resolve_area
from app.tools.consent import DIET_YES, REMOVE_YES, REPLACE_YES, consent, only_hesitation
from app.tools.dish_query import understand
from app.tools.dishes import user_quantity_budget
from app.tools.reference import get_reference
from app.tools.said_do import said_two

BASELINE = Path(__file__).with_name("languages_baseline.json")
EVALS = Path(__file__).resolve().parents[2] / "evals"
PROMPTS = Path(intent.__file__).parent / "prompts"
CASE_FILES = ("phase6_cases.json", "picks_cases.json", "budget_cases.json", "dish_number_cases.json", "tamil_cases.json")     # Day 1 and Day 2
SETTINGS = {"off": (), "ta": ("ta",)}
OTHERS = tuple(c for c in lang.available() if c != "ta")


def messages() -> list[str]:
    said = [t["say"] for f in CASE_FILES for c in json.loads((EVALS / f).read_text(encoding="utf-8"))["cases"] for t in c["turns"]]
    for name in ("YES", "NO", "FILLER", "THANKS", "ACK", "REPLACE_YES", "DIET_YES", "REMOVE_YES"):
        said += [" ".join(p) for p in getattr(consent_module, name)]
    ta = lang.load("ta").data
    said += [p for table in ta["consent"].values() for p in table]
    said += [*ta["search"]["words"], *ta["search"]["areas"], *ta["picks"]["numbers"], *ta["picks"]["ordinals"], *ta["picks"]["fillers"], *ta["preferences"]["phrases"]]
    said += [*preferences.DIET_SAID, *preferences.SPICE_SAID, *preferences.FORGET_WORDS, *picks._WORD_NUMBERS, "rendu kodi", "kodi", "menu", "sari", "anna", "dose"]
    return sorted(set(said))


def plain(x):
    if dataclasses.is_dataclass(x):
        return {f.name: plain(getattr(x, f.name)) for f in dataclasses.fields(x) if f.name != "pack"}
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0]))}
    if isinstance(x, (set, frozenset)):
        return sorted((plain(v) for v in x), key=str)
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    return x if x is None or isinstance(x, (str, int, float, bool)) else str(x)


def mark(x) -> str:
    return hashlib.sha256(json.dumps(plain(x), ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def reading(conn, message: str) -> str:
    ref = get_reference(conn)

    def exact(t):
        r = resolve_area(ref, t)
        return r["status"] == "ok" and r.get("matched_by") == "exact"
    score = lambda t: 2 if resolve_area(ref, t)["status"] in ("ok", "confirm_area", "outside_coverage") else 0      # noqa: E731
    who, before = lang.detect(message), lang.spoken([{"role": "user", "content": "enakku biryani venum"}], message)
    words = message.split()
    return mark([
        [consent(message, t) if t else consent(message) for t in (None, REPLACE_YES, DIET_YES, REMOVE_YES)], only_hesitation(consent(message)),
        picks.parse(message), offer.wants_preferences([], message), understand(message, ref.dish_index, score, exact, packs=True), user_quantity_budget(conn, message),
        resolve_area(ref, message), intent._prompt_for(message), who and [who.code, who.style], before and [before.code, before.style],
        lang.to_core(message, exact), said_two(message, ref.dish_index.dish_vocab), notes.strip_notes(message), [preferences._about(k, message) for k in preferences.KEY_WORDS],
        preferences._phrases_in(words, {**preferences.DIET_SAID, **lang.table("preferences", "diet_said")}),
        preferences._phrases_in(words, {**preferences.SPICE_SAID, **lang.table("preferences", "spice_said")}),
        bool(set(words) & (preferences.FORGET_WORDS | lang.words("preferences", "forget")))])


def prompts() -> dict[str, str]:
    """The exact text of every prompt these languages get, and of the tool list."""
    out = {"tools": mark(tool_schemas())}
    for f in ("system_v8.md", "system_v9.md", "system_v10.md", "language_rule_v1.md", "intent_v1.md"):
        out[f] = mark((PROMPTS / f).read_text(encoding="utf-8"))
    for version in ("v8", "v10"):
        text = system_prompt(version)[0]
        out[version] = mark(text)
        for style in ("script", "latin"):
            out[f"{version} ta {style}"] = mark(for_language(text, version, lang.Spoken(lang.load("ta"), style)))
    out["ta.json"] = mark(lang.load("ta").data)
    return out


def now(conn, codes: tuple) -> dict[str, str]:
    was, config.EXTRA_LANGUAGES = config.EXTRA_LANGUAGES, codes
    try:
        return {m: reading(conn, m) for m in messages()}
    finally:
        config.EXTRA_LANGUAGES = was


@pytest.fixture(scope="module")
def saved():
    return json.loads(BASELINE.read_text(encoding="utf-8"))


def test_the_prompts_and_the_tool_list_are_word_for_word_the_same(saved):
    assert prompts() == saved["prompts"]


@pytest.mark.parametrize("setting", SETTINGS)
def test_every_message_is_read_as_before(db, saved, setting):
    got = now(db, SETTINGS[setting])
    assert len(got) > 1000 and got.keys() == saved[setting].keys()
    assert not [m for m in got if got[m] != saved[setting][m]]


def test_every_message_is_read_as_before_with_the_other_languages_on_too(db, saved):
    assert OTHERS
    got = now(db, ("ta", *OTHERS))
    assert not [m for m in got if got[m] != saved["ta"][m]]


if __name__ == "__main__" and "--write" in sys.argv:
    import psycopg
    from psycopg.rows import dict_row

    from app.localdb import require_test_dsn
    with psycopg.connect(require_test_dsn(), row_factory=dict_row) as c:
        BASELINE.write_text(json.dumps({"prompts": prompts(), **{k: now(c, v) for k, v in SETTINGS.items()}}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(messages()), "messages")
