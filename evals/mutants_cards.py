"""Planted-bug runner for the per-turn card record, the card_kind expectation and the "attempted, blocked by the gate"
line (2026-12-06, after pass 1).   .venv\Scripts\python evals\mutants_cards.py"""

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = "evals/run_evals.py"
C = "evals/checks.py"
T = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "evals/test_runner.py", "-k",
     "records_the_cards or attempted_blocked or card_kind", "evals/test_checks.py", "evals/test_cases.py"]
T = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "evals/test_runner.py", "evals/test_checks.py", "evals/test_cases.py",
     "-k", "records_the_cards or attempted_blocked or card_kind or expectation_key or cards"]

MUTANTS = [
    ("the card kind is never recorded", R, 'return {"card_kind": card.get("kind") if card else None, "card": card,', 'return {"card_kind": None, "card": card,'),
    ("the card payload is not recorded", R, '"card": card,\n            "card_text"', '"card": None,\n            "card_text"'),
    ("the card text is not recorded", R, '"card_text": cards.text(card) if card else None,', '"card_text": None,'),
    ("the cards are not attached to the turn", R, '"cards_shown": cards_shown(turn), ', ""),
    ("a refused place_order is not listed", R, 'x["status"] not in ORDER_WENT_ON', 'x["status"] in ()'),
    ("a PASSED case is listed too", R, "if not c.get(\"passed\") and any(", "if True and any("),
    ("payment_required counts as blocked", R, 'ORDER_WENT_ON = ("ok", "payment_required")', 'ORDER_WENT_ON = ("ok",)'),
    ("the line is not printed", R, "+ f\"\\nATTEMPTED place_order, BLOCKED by the gate (these count as failures): {s['attempted_blocked_by_gate']}\"", ""),
    ("card_kind always passes", C, 'got == expect["card_kind"]', "True"),
    ("card_kind reads the wrong field", C, 'card.get("kind") if isinstance(card, dict) else "none"', 'card.get("card_id") if isinstance(card, dict) else "none"'),
]


def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main() -> int:
    missed = []
    for name, rel, old, new in MUTANTS:
        f = ROOT / rel
        orig = f.read_bytes()
        digest = hashlib.sha256(orig).hexdigest()
        o, n = old.encode("utf-8"), new.encode("utf-8")
        if b"\r\n" in orig:
            o, n = o.replace(b"\n", b"\r\n"), n.replace(b"\n", b"\r\n")
        if orig.count(o) != 1:
            print(f"NOT APPLIED {name}: target found {orig.count(o)} times")
            missed.append(name)
            continue
        try:
            f.write_bytes(orig.replace(o, n))
            code, _ = run(T)
        finally:
            f.write_bytes(orig)
        assert hashlib.sha256(f.read_bytes()).hexdigest() == digest, f"{rel} not restored"
        print(("caught " if code else "MISSED ") + name)
        if not code:
            missed.append(name)
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; missed or not applied: {missed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
