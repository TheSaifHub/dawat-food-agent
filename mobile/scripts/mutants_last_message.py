import subprocess, sys, pathlib
ROOT = pathlib.Path('.').resolve()
MOB = [
 ("the wait is read as minutes", "mobile/src/lib/chat-context.tsx", "Date.now() + wait * 1000); // the last", "Date.now() + wait * 60000); // the last"),
 ("no pause on the last message", "mobile/src/lib/chat-context.tsx", "if (n === 0 && wait !== undefined) setBlockedUntil", "if (false) setBlockedUntil"),
 ("wait taken without validation", "mobile/src/lib/chat.ts", "q === 0 ? (waitSecondsFrom(parsed) ?? undefined) : undefined);\n        }\n        else if (ev.event === 'step')", "q === 0 ? ((parsed as {resets_in_s?: number}).resets_in_s) : undefined);\n        }\n        else if (ev.event === 'step')"),
]
BACK = [
 ("reset time on every message", "backend/app/agent/limits.py", "    if left == 0:\n        out[\"resets_in_s\"]", "    if True:\n        out[\"resets_in_s\"]"),
 ("reset time one message too early", "backend/app/agent/limits.py", "    if left == 0:\n        out[\"resets_in_s\"]", "    if left <= 1:\n        out[\"resets_in_s\"]"),
 ("reset time in minutes", "backend/app/agent/limits.py", "out[\"resets_in_s\"] = seconds_until(next_reset(now), now)", "out[\"resets_in_s\"] = seconds_until(next_reset(now), now) // 60"),
 ("reset time never added", "backend/app/agent/limits.py", "    if left == 0:\n        out[\"resets_in_s\"]", "    if False:\n        out[\"resets_in_s\"]"),
 ("route ignores the helper", "backend/app/api/chat.py", "limits.quota_fields(allowed, used, store.db_now(conn))", "{\"remaining\": limits.remaining(allowed, used), \"allowed\": allowed}"),
]
def run(kind):
    cmd = ('cd mobile && npx jest __tests__/chat.test.tsx' if kind == 'm' else '.venv\Scripts\python -m pytest -p no:cacheprovider backend/tests/test_chat_limit_messages.py -q -x -W ignore')
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
    return r.returncode == 0
missed = []
for kind, L in (('m', MOB), ('b', BACK)):
    ok = run(kind)
    if not ok: print('baseline', kind, 'FAILED'); sys.exit(2)
    for name, rel, old, new in L:
        p = ROOT / rel
        orig = p.read_bytes(); t = orig.decode('utf-8'); crlf = '\r\n' in t; t = t.replace('\r\n', '\n')
        if t.count(old) != 1:
            print('SKIP', name, t.count(old)); missed.append(name); continue
        p.write_bytes((t.replace(old, new).replace('\n', '\r\n') if crlf else t.replace(old, new)).encode('utf-8'))
        try: passed = run(kind)
        finally: p.write_bytes(orig)
        assert p.read_bytes() == orig
        print('MISSED' if passed else 'caught', name)
        if passed: missed.append(name)
print(f'{len(MOB)+len(BACK)-len(missed)} of {len(MOB)+len(BACK)} caught; missed: {missed or "none"}')
