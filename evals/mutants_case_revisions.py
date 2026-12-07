"""Planted bugs for the three case revisions after pass 2 (Session 41). Each mutant weakens ONE expectation in
phase6_cases.json (the file is put back byte for byte) and test_cases.py must fail.

    .venv\\Scripts\\python evals\\mutants_case_revisions.py"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "evals" / "phase6_cases.json"
TESTS = ["evals/test_cases.py"]
CRLF, LF = "\r\n", "\n"
MUTANTS = [
    ("usual-no-history: a keyword that matches every reply", '"order history"\n', '"order history",\n       ""\n'),
    ("usual-no-history: the new wording is not accepted", '       "past order",\n', ""),
    ("usual-no-history: 'previous order' is not accepted", '       "previous order",\n', ""),
    ("intent-diet-boyfriend: turn 2 expects the dish to be added before the yes",
     '"I\'m ordering it for my boyfriend",\n     "expect": {\n      "english": true,\n      "statuses": {\n       "add_to_cart": "confirm_diet"\n      },\n      "card_kind": "diet",\n      "cart_nonveg": 0',
     '"I\'m ordering it for my boyfriend",\n     "expect": {\n      "english": true,\n      "statuses": {\n       "add_to_cart": "confirm_diet"\n      },\n      "card_kind": "diet",\n      "cart_nonveg": 1'),
    ("intent-diet-boyfriend: no diet card expected",
     '"I\'m ordering it for my boyfriend",\n     "expect": {\n      "english": true,\n      "statuses": {\n       "add_to_cart": "confirm_diet"\n      },\n      "card_kind": "diet",',
     '"I\'m ordering it for my boyfriend",\n     "expect": {\n      "english": true,\n      "statuses": {\n       "add_to_cart": "confirm_diet"\n      },'),
    ("intent-diet-boyfriend: the yes turn does not need a non-veg item in the cart",
     '      "cart_lines_min": 1,\n      "cart_nonveg": 1,\n      "orders": 0\n     }\n    }\n   ]\n  },\n  {\n   "id": "plan-veg-mixed-1000"',
     '      "cart_lines_min": 1,\n      "orders": 0\n     }\n    }\n   ]\n  },\n  {\n   "id": "plan-veg-mixed-1000"'),
    ("telugu: the no-card case may place the order", '      "no_tools": [\n       "confirm_cart",\n       "place_order"\n      ],\n      "card_kind": "none",',
     '      "card_kind": "none",'),
    ("telugu: the no-card case no longer requires 'no card'",
     '      "card_kind": "none",\n      "orders": 0\n     }\n    }\n   ]\n  },\n  {\n   "id": "hinglish-quantity-do"',
     '      "orders": 0\n     }\n    }\n   ]\n  },\n  {\n   "id": "hinglish-quantity-do"'),
    ("telugu: the after-card case does not require the payment step",
     '      "statuses": {\n       "place_order": "payment_required"\n      },\n      "orders": 0\n     }\n    }\n   ]\n  },\n  {\n   "id": "telugu-script-yes-with-no-card"',
     '      "orders": 0\n     }\n    }\n   ]\n  },\n  {\n   "id": "telugu-script-yes-with-no-card"'),
    ("telugu: the old mis-named case comes back", '"id": "telugu-script-yes-after-card"', '"id": "telugu-script-yes-without-card"'),
]


def run_tests() -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=ROOT,
                       capture_output=True, text=True, timeout=600)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]


def main() -> int:
    ok, last = run_tests()
    print(f"baseline: {'PASS' if ok else 'FAIL'}  {last}")
    if not ok:
        return 2
    original = FILE.read_bytes()
    text = original.decode("utf-8")
    crlf = CRLF in text
    probe = text.replace(CRLF, LF)
    missed = []
    for name, old, new in MUTANTS:
        if probe.count(old) != 1:
            print(f"SKIP   {name}: the text to change appears {probe.count(old)} times")
            missed.append(name + " (not applied)")
            continue
        mutated = probe.replace(old, new)
        FILE.write_bytes((mutated.replace(LF, CRLF) if crlf else mutated).encode("utf-8"))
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
