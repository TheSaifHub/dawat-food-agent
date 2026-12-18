"""Planted-bug runner for the app side of numbered picks (v1.1, D-114): each mutant breaks ONE thing in the list component, the chat
context or the chat screen and expects the Jest tests to fail. Files are put back byte for byte.

    .venv\\Scripts\\python backend\\tests\\mutants_picks_mobile.py"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "mobile" / "src"
PARTS, CTX, SCREEN = SRC / "components" / "ChatParts.tsx", SRC / "lib" / "chat-context.tsx", SRC / "app" / "(tabs)" / "chat.tsx"
MUTANTS = [
    ("a tap sends the wrong number", PARTS, "onPress={() => onPick(it.n)}", "onPress={() => onPick(it.n + 1)}"),
    ("an older list can be tapped", PARTS, "            disabled={!active}\n", "            disabled={false}\n"),
    ("the 'showing N of M' note is dropped", PARTS, "      {choices.total > choices.items.length ? (", "      {false ? ("),
    ("the price is dropped from a dish row", PARTS, "{price ? <AppText weight={600}>{price}</AppText> : null}", ""),
    ("the touch target shrinks below 44", PARTS, "style={{ minHeight: MIN_TARGET, flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 6,", "style={{ minHeight: 30, flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 6,"),
    ("the list from the server is dropped", CTX, "            choices: r.choices ?? null,\n", "            choices: null,\n"),
    ("the screen sends words, not the number", SCREEN, "onPick={(n) => submit(String(n))}", "onPick={(n) => submit(`Go with ${n}`)}"),
    ("the screen never shows the list", SCREEN, "{m.choices ? <ChoiceList", "{false ? <ChoiceList"),
]
JEST = ["__tests__/picks.test.tsx"]


def run_tests() -> tuple[bool, str]:
    cmd = "npx jest __tests__/picks.test.tsx && npx jest __tests__/chat.test.tsx -t \"numbered list\""
    r = subprocess.run(cmd, cwd=ROOT / "mobile", shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    tail = [ln for ln in ((r.stdout or "") + (r.stderr or "")).splitlines() if ln.startswith("Tests:")]
    return r.returncode == 0, tail[-1] if tail else "no summary"


def main() -> int:
    ok, last = run_tests()
    print(f"baseline: {'PASS' if ok else 'FAIL'}  {last}")
    if not ok:
        return 2
    missed = []
    for name, path, old, new in MUTANTS:
        original = path.read_bytes()
        probe = original.decode("utf-8").replace("\r\n", "\n")
        crlf = b"\r\n" in original
        if probe.count(old) != 1:
            print(f"SKIP   {name}: appears {probe.count(old)} times")
            missed.append(name + " (not applied)")
            continue
        mutated = probe.replace(old, new)
        path.write_bytes((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
        try:
            passed, last = run_tests()
        finally:
            path.write_bytes(original)
        print(("MISSED " if passed else "caught ") + f"{name}: {last}")
        if passed:
            missed.append(name)
    ok, last = run_tests()
    print(f"after restore: {'PASS' if ok else 'FAIL'}  {last}")
    print(f"{len(MUTANTS) - len(missed)} of {len(MUTANTS)} planted bugs caught" + (f"; NOT caught: {missed}" if missed else ""))
    return 0 if ok and not missed else 1


if __name__ == "__main__":
    sys.exit(main())
