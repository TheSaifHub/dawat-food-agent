"""Planted-bug runner for the reply name corrector and the final-reply name check (2026-12-06).

    .venv\Scripts\python evals\mutants_names.py

Each mutant changes ONE thing, runs the tests that must notice (and, for the original bug, the stub eval case too) and
expects a failure; the file is put back and compared byte for byte. Local test database only; no provider request."""

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
N = "backend/app/agent/names.py"
C = "evals/checks.py"
PY = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x"]
NAMES_TESTS = PY + ["backend/tests/test_names_every_restaurant.py", "backend/tests/test_names.py"]
CHECK_TESTS = PY + ["evals/test_checks.py"]
STUB = [sys.executable, "evals/run_evals.py", "--stub", "--only", "stub-dashed-name-survives-the-corrector"]

MUTANTS = [
    ("THE ORIGINAL BUG: windows built from letters-only words but sized with split()", N, 'r"\S+")', 'r"[A-Za-z][A-Za-z\'’&.-]*")', NAMES_TESTS, STUB),
    ("no exact-first pass: an earlier fuzzy window beats the exact name", N, "if not idx & taken and _norm(written) == _norm(name):\n                taken |= idx", "pass", NAMES_TESTS, None),
    ("first window above the threshold wins, not the best", N, "for _score, start, idx, end, written in sorted(found):", "for _score, start, idx, end, written in found:", NAMES_TESTS, None),
    ("a closing bracket is never cut by balance", N, "if c in CLOSERS and w.count(c) > w.count(CLOSERS[c]):", "if False:", NAMES_TESTS, None),
    ("a leading bracket or quote is never cut", N, "while start < end and reply[start] in LEAD and not name.startswith(reply[start]):", "while False:", NAMES_TESTS, None),
    ("a trailing full stop is not cut", N, "elif c in TRAIL and not name.endswith(c):", "elif False:", NAMES_TESTS, None),
    ("numbers in a name may be changed", N, "or _DIGITS.findall(written) != _DIGITS.findall(name)", "or False", NAMES_TESTS, None),
    ("a name that starts with a digit is never corrected", N, "written[:1].isupper() or written[:1].isdigit()", "written[:1].isupper()", NAMES_TESTS, None),
    ("a name glued to a letter is corrected", N, "if (start and reply[start - 1].isalnum()) or (end < len(reply) and reply[end].isalnum()):", "if False:", NAMES_TESTS, None),
    ("threshold 60: far names are 'corrected'", N, "THRESHOLD = 85", "THRESHOLD = 60", NAMES_TESTS, None),
    ("another similar name is ignored", N, "if score < THRESHOLD or any(fuzz.ratio(a, _norm(other)) >= score for other in names if other != name):", "if score < THRESHOLD:", NAMES_TESTS, None),
    ("check: stray brackets are not looked for", C, 'if not _brackets_balanced(LIST_MARKER.sub("", line)):', "if False:", CHECK_TESTS, None),
    ("check: cut-short names are not flagged", C, "cut = len(words) >= 3 and not whole and", "cut = False and", CHECK_TESTS, None),
    ("check: list markers count as brackets", C, '_brackets_balanced(LIST_MARKER.sub("", line))', "_brackets_balanced(line)", CHECK_TESTS, None),
    ("check: not part of every turn's checks", C, "for extra in (final_reply_names(reply, tool_results_so_far), ", "for extra in (", CHECK_TESTS, None),
    ("check: a one-sided bracket is balanced", C, "return not stack\n", "return True\n", CHECK_TESTS, None),
]


def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, ((r.stdout or "") + (r.stderr or ""))


def main() -> int:
    missed = []
    for name, rel, old, new, tests, stub in MUTANTS:
        f = ROOT / rel
        orig = f.read_bytes()
        digest = hashlib.sha256(orig).hexdigest()
        old_b, new_b = old.encode("utf-8"), new.encode("utf-8")
        if b"\r\n" in orig:                                  # a file with Windows line ends: make the target match
            old_b, new_b = old_b.replace(b"\n", b"\r\n"), new_b.replace(b"\n", b"\r\n")
        if orig.count(old_b) != 1:
            print(f"NOT APPLIED {name}: target found {orig.count(old_b)} times")
            missed.append(name)
            continue
        try:
            f.write_bytes(orig.replace(old_b, new_b))
            code, out = run(tests)
            caught = code != 0
            how = "tests" if caught else ""
            if stub:
                scode, sout = run(stub)
                if "FAIL   stub-dashed-name-survives-the-corrector" in sout:
                    how += " + stub eval case"
                    caught = True
            print(f"{'caught' if caught else 'MISSED'} {name}   [{how or 'nothing noticed it'}]")
            if not caught:
                missed.append(name)
        finally:
            f.write_bytes(orig)
        assert hashlib.sha256(f.read_bytes()).hexdigest() == digest, f"{rel} not restored"
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; missed or not applied: {missed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
