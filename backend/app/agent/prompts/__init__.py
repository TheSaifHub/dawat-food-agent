"""Dawat AI's system prompts (Phase 6d, D-035). One file per version; a version is never edited once used in a
run whose traces matter (evals, the demo). Change the prompt by adding system_v2.md and bumping CURRENT.

    system_prompt(version=CURRENT) → (text, version)   # the version goes into every agent_traces row
"""

from functools import cache
from pathlib import Path

CURRENT = "v8"
PICKS_VERSION = "v9"             # v8 plus the numbered-lists rules; used instead of CURRENT only while NUMBERED_PICKS=1 (D-114)
_DIR = Path(__file__).parent


def system_prompt(version: str | None = None) -> tuple[str, str]:
    """version=None: CURRENT, or PICKS_VERSION while the numbered-picks switch is on (app.config.NUMBERED_PICKS)."""
    if version is None:
        from app import config
        version = PICKS_VERSION if config.NUMBERED_PICKS else CURRENT
    return _load(version)


@cache
def _load(version: str) -> tuple[str, str]:
    path = _DIR / f"system_{version}.md"
    if not path.is_file():
        raise ValueError(f"no system prompt version {version!r}")
    return path.read_text(encoding="utf-8").strip(), version
