import subprocess, sys, pathlib
ROOT = pathlib.Path('.').resolve()
SRC = ROOT / 'src'
M = [
 ("send ignores the pause", "lib/chat-context.tsx", "|| !userId || blockedRef.current) return;", "|| !userId) return;"),
 ("a 429 never starts the pause", "lib/chat-context.tsx", "if (failure.kind === 'limit' && failure.waitSeconds !== undefined) setBlockedUntil(Date.now() + failure.waitSeconds * 1000);", ""),
 ("the wait is read as minutes", "lib/chat-context.tsx", "Date.now() + failure.waitSeconds * 1000", "Date.now() + failure.waitSeconds * 60000"),
 ("the pause ends too early (half the wait)", "lib/chat-context.tsx", "Date.now() + failure.waitSeconds * 1000", "Date.now() + failure.waitSeconds * 500"),
 ("the pause never ends", "lib/chat-context.tsx", "const over = Date.now() >= blockedUntil;", "const over = false;"),
 ("coming back to the app does not re-check", "lib/chat-context.tsx", "const sub = AppState.addEventListener('change', (s) => s === 'active' && check());", "const sub = { remove: () => undefined };"),
 ("the timer is not set", "lib/chat-context.tsx", "const t = setTimeout(check, Math.max(0, blockedUntil - Date.now()) + 50);", "const t = setTimeout(() => undefined, 0);"),
 ("the old count survives the reset", "lib/chat-context.tsx", "        setLeft(null); // a new day: the old count no longer applies\n", ""),
 ("another account keeps the pause", "lib/chat-context.tsx", "    setLeft(null);\n    setBlockedUntil(null);", "    setLeft(null);"),
 ("hourly wait ignored", "lib/chat.ts", "const v = typeof b?.resets_in_s === 'number' ? b.resets_in_s : b?.retry_in_s;", "const v = b?.resets_in_s;"),
 ("a zero wait accepted", "lib/chat.ts", "v >= 1 && v <= MAX_WAIT_S", "v >= 0 && v <= MAX_WAIT_S"),
 ("a huge wait accepted", "lib/chat.ts", "v >= 1 && v <= MAX_WAIT_S", "v >= 1"),
 ("a fractional wait accepted", "lib/chat.ts", "typeof v === 'number' && Number.isInteger(v) && v >= 1", "typeof v === 'number' && v >= 1"),
 ("the box stays editable while paused", "app/(tabs)/chat.tsx", "editable={!sending && !blocked}", "editable={!sending}"),
 ("Send stays enabled while paused", "app/(tabs)/chat.tsx", "disabled={!draft.trim() || blocked}", "disabled={!draft.trim()}"),
 ("the paused placeholder is lost", "app/(tabs)/chat.tsx", "placeholder={blocked ? 'Chat is paused for now' : 'Message Dawat AI'}", "placeholder=\"Message Dawat AI\""),
 ("the link goes to Orders", "app/(tabs)/chat.tsx", "router.navigate('/cart')", "router.navigate('/orders')"),
 ("every notice gets a link", "app/(tabs)/chat.tsx", "onCart={m.cartLink ? () => router.navigate('/cart') : undefined}", "onCart={() => router.navigate('/cart')}"),
 ("an error notice also marked as a limit", "lib/chat-context.tsx", "...(failure.kind === 'limit' ? { cartLink: true } : {})", "...({ cartLink: true })"),
 ("the link shows without a destination", "components/ChatParts.tsx", "const parts = onCart ? splitCartLink(text) : null;", "const parts = splitCartLink(text);"),
 ("the link does nothing", "components/ChatParts.tsx", "onPress={onCart} style={{ color: colors.navy", "onPress={undefined} style={{ color: colors.navy"),
 ("the link has no role", "components/ChatParts.tsx", "<Text accessibilityRole=\"link\" accessibilityLabel=\"Open the Cart tab\"", "<Text accessibilityLabel=\"Open the Cart tab\""),
 ("the split is at the wrong place", "lib/chat.ts", "after: text.slice(i + 'Cart tab'.length)", "after: text.slice(i)"),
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
