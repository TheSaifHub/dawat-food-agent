"""Dawat AI's system prompts (Phase 6d, D-035). One file per version; a version is never edited once used in a
run whose traces matter (evals, the demo). Change the prompt by adding system_v2.md and bumping CURRENT.

    system_prompt(version=CURRENT) → (text, version)   # the version goes into every agent_traces row
"""

from functools import cache
from pathlib import Path

CURRENT = "v8"
PICKS_VERSION = "v9"             # served while NUMBERED_PICKS=1, which Render has: v9 stays live until Saif ships v10 (D-126)
NEXT_PICKS_VERSION = "v10"       # v9 without the text that tool messages already say (D-120). The evals ask for it by name.
# To ship v10: set PICKS_VERSION = "v10" and deploy. v9 is over the cap below and was live before the cap test existed, so
# test_prompt_cap.py lets v9 through at the size it already has, and nothing else.
TOKEN_CAP = 4450                 # prompt + all tool schemas, counted as gpt-4o tokens; raised only by Saif (D-102)
NUMBER_WORDS = "ek/do/teen/char/paanch, okati/rendu/moodu = 1–5"
_DIR = Path(__file__).parent


def system_prompt(version: str | None = None) -> tuple[str, str]:
    """version=None: CURRENT, or PICKS_VERSION while the numbered-picks switch is on (app.config.NUMBERED_PICKS)."""
    if version is None:
        from app import config
        version = PICKS_VERSION if config.NUMBERED_PICKS else CURRENT
    return _load(version)


def for_language(text: str, version: str, who) -> tuple[str, str]:
    """The prompt for a turn in an extra language (app.lang.Spoken, D-119): Rule 1 (English, Hinglish, Telugu) is swapped for a short
    one about that language and the number words change; every other rule stays word for word. (The whole of v8 plus one more
    language does not fit the token cap; swapping makes the prompt a little shorter.) Any other turn never comes here."""
    start, end = text.find("# Rule 1"), text.find("# Rule 2")
    if start < 0 or end < 0:
        return text, version
    p = who.pack.data["prompt"]
    rule = (_DIR / "language_rule_v1.md").read_text(encoding="utf-8").strip().format(
        name=who.pack.name, how=p[who.style]["how"], never=p[who.style]["never"], example=p[who.style]["example"],
        area_example=p["area_example"])
    text = (text[:start] + rule + "\n\n" + text[end:]).replace(NUMBER_WORDS, p["number_words"], 1)
    return text, f"{version}+{who.code}1"


@cache
def _load(version: str) -> tuple[str, str]:
    path = _DIR / f"system_{version}.md"
    if not path.is_file():
        raise ValueError(f"no system prompt version {version!r}")
    return path.read_text(encoding="utf-8").strip(), version
