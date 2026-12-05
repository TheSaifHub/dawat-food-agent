import subprocess, sys, pathlib
ROOT = pathlib.Path('.').resolve()
SRC = ROOT / 'src'
M = [
 ("counter shows at 4 or fewer", "lib/chat.ts", "export const LOW_COUNTER_AT = 3;", "export const LOW_COUNTER_AT = 4;"),
 ("counter shows at 2 or fewer", "lib/chat.ts", "export const LOW_COUNTER_AT = 3;", "export const LOW_COUNTER_AT = 2;"),
 ("zero reads '0 messages'", "lib/chat.ts", "if (left === 0) return 'No Dawat AI messages left today';", ""),
 ("singular and plural swapped", "lib/chat.ts", "${left === 1 ? 'message' : 'messages'}", "${left === 1 ? 'messages' : 'message'}"),
 ("negative numbers accepted", "lib/chat.ts", "Number.isInteger(v) && v >= 0 ? v : null", "Number.isInteger(v) ? v : null"),
 ("fractions accepted", "lib/chat.ts", "typeof v === 'number' && Number.isInteger(v) && v >= 0 ? v : null", "typeof v === 'number' && v >= 0 ? v : null"),
 ("strings accepted", "lib/chat.ts", "typeof v === 'number' && Number.isInteger(v) && v >= 0 ? v : null", "Number.isInteger(Number(v)) && Number(v) >= 0 ? Number(v) : null"),
 ("the 429 remaining is ignored", "lib/chat.ts", "...(left === null ? {} : { remaining: left }),", ""),
 ("everyone-limit claims none left", "lib/chat-context.tsx", "if (failure.kind === 'limit' && failure.remaining !== undefined) setLeft(failure.remaining);", "if (failure.kind === 'limit') setLeft(failure.remaining ?? 0);"),
 ("start number not read", "lib/chat.ts", "          if (q !== null) handlers.onQuota?.(q);\n        }\n        else if (ev.event === 'step')", "        }\n        else if (ev.event === 'step')"),
 ("reply number not read", "lib/chat.ts", "          handlers.onReply(parsed as Reply);\n          const q = quotaLeft((parsed as { remaining?: unknown } | null)?.remaining);\n          if (q !== null) handlers.onQuota?.(q);", "          handlers.onReply(parsed as Reply);"),
 ("a new user keeps the old number", "lib/chat-context.tsx", "    setMessages([]);\n    setLeft(null);", "    setMessages([]);"),
 ("the server's wording replaced by the fallback", "lib/chat.ts", "message: typeof body?.message === 'string' && body.message ? body.message : \"You've reached the demo limit for now. Please try again later.\",", "message: \"You've reached the demo limit for now. Please try again later.\","),
 ("limit shown as an error", "lib/chat-context.tsx", "tone: failure.kind === 'limit' ? 'info' : 'error'", "tone: 'error'"),
 ("the line is not shown on the screen", "app/(tabs)/chat.tsx", "{leftLine(left) ? (", "{false ? ("),
 ("the screen shows the line at any number", "app/(tabs)/chat.tsx", "{leftLine(left) ? (\n          <AppText variant=\"caption\" color={colors.muted} accessibilityLiveRegion=\"polite\" style={{ paddingBottom: 4 }}>\n            {leftLine(left)}", "{left !== null ? (\n          <AppText variant=\"caption\" color={colors.muted} accessibilityLiveRegion=\"polite\" style={{ paddingBottom: 4 }}>\n            {`${left} Dawat AI messages left today`}"),
]
def run():
    r = subprocess.run('npx jest __tests__/chat.test.tsx', shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    out = (r.stdout + r.stderr)
    line = [l for l in out.splitlines() if l.startswith('Tests:')]
    return r.returncode == 0, (line[0] if line else out[-150:])
ok, last = run(); print('baseline', 'PASS' if ok else 'FAIL', last)
if not ok: sys.exit(2)
missed = []
for name, rel, old, new in M:
    p = SRC / rel
    orig = p.read_bytes(); t = orig.decode('utf-8'); crlf = '\r\n' in t; t = t.replace('\r\n', '\n')
    if t.count(old) != 1:
        print('SKIP', name, t.count(old)); missed.append(name + ' (not applied)'); continue
    p.write_bytes((t.replace(old, new).replace('\n', '\r\n') if crlf else t.replace(old, new)).encode('utf-8'))
    try: passed, last = run()
    finally: p.write_bytes(orig)
    assert p.read_bytes() == orig
    print('MISSED' if passed else 'caught', name, '[', last, ']')
    if passed: missed.append(name)
print(f'{len(M)-len(missed)} of {len(M)} caught; missed: {missed or "none"}')
