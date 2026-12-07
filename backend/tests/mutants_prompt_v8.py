"""Planted-bug runner for prompt v8 (Session 41): each mutant removes or weakens ONE rule in system_v8.md and expects
test_prompt_v8.py / test_prompts.py to fail. system_v8.md is always put back byte for byte.

    .venv\Scripts\python backend\tests\mutants_prompt_v8.py"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "backend" / "app" / "agent" / "prompts" / "system_v8.md"
TESTS = ["backend/tests/test_prompt_v8.py", "backend/tests/test_prompts.py"]
MUTANTS = [
    ("1: the Telugu number words are dropped", "okati/rendu/moodu", "okati"),
    ("1: the Hindi number words are dropped", "ek/do/teen/char/paanch", "ek/do"),
    ("1: back to the old one-liner", "Quantity = exactly what they said, number words too (ek/do/teen/char/paanch, okati/rendu/moodu = 1–5). Never change it; above the limit, say the maximum and ask.",
     "Use quantity for add_to_cart."),
    ("2: 'never change it' removed", "Never change it; above the limit, say the maximum and ask.", "Above the limit, say the maximum and ask."),
    ("2: the model may pick a number above the limit", "above the limit, say the maximum and ask.", "above the limit, use the maximum."),
    ("3: the 'ask which one' rule removed", "- **Several options, none named** (\"book it\" after a list): ask which one; never choose. A rule they gave (\"the cheapest\") is fine.\n", ""),
    ("3: 'never choose' removed", "ask which one; never choose.", "ask which one."),
    ("3: the cheapest exception removed", " A rule they gave (\"the cheapest\") is fine.", ""),
    ("4: back to 'two dishes'", "- **Several dishes in one message**: one search_dishes per dish, then add_to_cart straight from those results.",
     "- **Two dishes in one request**: search each one separately."),
    ("4: 'straight from those results' removed", ", then add_to_cart straight from those results", ""),
    ("5: the ids rule removed", "- Use only ids a tool returned in this conversation. Never build one.\n", ""),
    ("5: 'never build one' removed", " Never build one.", ""),
    ("6: 'only' on a clear yes removed", "2. Only on their clear yes to the card now shown: confirm_cart", "2. On their yes: confirm_cart"),
    ("6: 'to the card now shown' removed", "2. Only on their clear yes to the card now shown: confirm_cart", "2. Only on their clear yes: confirm_cart"),
    ("old rule: the language rule is renamed", "# Rule 1: reply in the user's language AND script", "# Language"),
    ("old rule: no_clear_yes is dropped", "no_clear_yes", "no_yes"),
]


def run_tests() -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=ROOT,
                       capture_output=True, text=True, timeout=900)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]


def main() -> int:
    ok, last = run_tests()
    print(f"baseline: {'PASS' if ok else 'FAIL'}  {last}")
    if not ok:
        return 2
    original = FILE.read_bytes()
    text = original.decode("utf-8")
    crlf = "\r\n" in text
    probe = text.replace("\r\n", "\n")
    missed = []
    for name, old, new in MUTANTS:
        if probe.count(old) != 1:
            print(f"SKIP   {name}: the text to change appears {probe.count(old)} times")
            missed.append(name + " (not applied)")
            continue
        mutated = probe.replace(old, new)
        FILE.write_bytes((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
        try:
            passed, last = run_tests()
        finally:
            FILE.write_bytes(original)
        assert FILE.read_bytes() == original
        print(f"{'MISSED' if passed else 'caught'} {name}   [{last}]")
        if passed:
            missed.append(name)
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; missed or not applied: {missed or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
