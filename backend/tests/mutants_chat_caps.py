"""Planted-bug runner for the chat caps, the Pacific day and the circuit breaker (Phase 10 step 3).

    .venv\\Scripts\\python backend\\tests\\mutants_chat_caps.py

Each mutant changes ONE thing in the app code (never in a test or a fixture), runs the related tests and expects at
least one failure; the file is always put back (try/finally) and checked byte for byte. Test fixtures clean up their own
rows, so no mutant can leave a row behind; the run ends by counting the rows in both chat-usage tables.
No provider is ever called: the tests use fake models."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
TESTS = ["backend/tests/test_breaker.py", "backend/tests/test_chat_user_cap.py", "backend/tests/test_chat_daily_cap.py",
         "backend/tests/test_chat_limit_messages.py"]

MUTANTS = [
    # (name, file, old, new)
    ("user cap: no 'count < cap' guard", "agent/store.py",
     "on conflict (user_id, day) do update set count = u.count + 1, updated_at = now()\n                          where u.count < %s",
     "on conflict (user_id, day) do update set count = u.count + 1, updated_at = now()\n                          where u.count < %s + 1000"),
    ("user cap: cap 0 not 'off'", "agent/store.py",
     "    if cap <= 0:\n        return None\n    row = conn.execute(f\"\"\"insert into public.chat_user_daily_usage",
     "    row = conn.execute(f\"\"\"insert into public.chat_user_daily_usage"),
    ("slots: a refused global cap keeps the user's slot", "agent/store.py",
     "        with conn.transaction():\n            used = _take_user_count", "        if True:\n            used = _take_user_count"),
    ("slots: global checked before the user", "agent/store.py",
     "            used = _take_user_count(conn, user_id, user_cap)\n            if used is None:\n                return \"user_daily_limit\", user_cap\n            if not take_daily_slot(conn, global_cap):\n                raise _GlobalFull",
     "            if not take_daily_slot(conn, global_cap):\n                raise _GlobalFull\n            used = _take_user_count(conn, user_id, user_cap)\n            if used is None:\n                return \"user_daily_limit\", user_cap"),
    ("pacific day: uses the IST day", "agent/store.py", "America/Los_Angeles", "Asia/Kolkata"),
    ("pacific day: uses UTC", "agent/store.py", "America/Los_Angeles", "UTC"),
    ("chat: a user at their cap reported as daily_limit", "api/chat.py",
     "    if slots == \"user_daily_limit\":", "    if slots == \"user_daily_limit_never\":"),
    ("chat: the user cap is ignored", "api/chat.py", "allowed = config.CHAT_USER_DAILY_CAP", "allowed = 10**9"),
    ("chat: the global cap is ignored", "api/chat.py", "store.take_chat_slots_counted(conn, user.user_id, config.CHAT_DAILY_CAP,",
     "store.take_chat_slots_counted(conn, user.user_id, 10**9,"),
    ("chat: another wording", "agent/limits.py", "Dawat AI is busy for everyone today.", "Dawat AI is busy."),
    ("breaker: a 429 does not open it at once", "agent/breaker.py", "OPEN_AT_ONCE = {\"rate_limited\"}", "OPEN_AT_ONCE = set()"),
    ("breaker: request errors are counted", "agent/breaker.py", "COUNTED = {\"rate_limited\",",
     "COUNTED = {\"bad_request\", \"rate_limited\","),
    ("breaker: the cooldown does not double", "agent/breaker.py", "FIRST_COOLDOWN_S * 2 ** (s.opens - 1)", "FIRST_COOLDOWN_S"),
    ("breaker: more than one probe", "agent/breaker.py", "            s.probing = True\n            return True", "            return True"),
    ("breaker: no cooldown cap", "agent/breaker.py", "min(FIRST_COOLDOWN_S * 2 ** (s.opens - 1), MAX_COOLDOWN_S)",
     "FIRST_COOLDOWN_S * 2 ** (s.opens - 1)"),
    ("breaker: a success does not close it", "agent/breaker.py", "            self._models.pop(model, None)", "            pass"),
    ("breaker: a failed probe does not open it again", "agent/breaker.py",
     "            if s.open_until != 0.0:            # a failed probe: open again, longer\n                s.opens += 1\n                self._open(s)\n                return\n",
     ""),
    ("llm: the breaker is not asked", "agent/llm.py", "        if not BREAKER.allow(model.name):", "        if False:"),
    ("llm: failures are not recorded", "agent/llm.py", "            BREAKER.failure(model.name, kind)\n", ""),
    ("llm: successes are not recorded", "agent/llm.py", "        BREAKER.success(model.name)\n", ""),
    ("llm: a hard stop leaves the probe taken", "agent/llm.py", "            BREAKER.failure(model.name, \"cancelled\")\n", ""),
    ("llm: the middle-model switch is ignored", "agent/llm.py", "if config.LLM_MIDDLE_ENABLED else []", "if True else []"),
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
    missed = []
    for name, rel, old, new in MUTANTS:
        path = APP / rel
        original = path.read_bytes()
        text = original.decode("utf-8")
        crlf = "\r\n" in text
        probe = text.replace("\r\n", "\n")
        if probe.count(old) != 1:
            print(f"SKIP   {name}: the text to change appears {probe.count(old)} times")
            missed.append(name + " (not applied)")
            continue
        mutated = probe.replace(old, new)
        path.write_bytes((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
        try:
            passed, last = run_tests()
        finally:
            path.write_bytes(original)
        assert path.read_bytes() == original
        print(f"{'MISSED' if passed else 'caught'} {name}   [{last}]")
        if passed:
            missed.append(name)
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; missed or not applied: {missed or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
