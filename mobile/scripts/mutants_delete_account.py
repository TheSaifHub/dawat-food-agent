import subprocess, sys, pathlib
ROOT = pathlib.Path('.').resolve()
SRC = ROOT / 'src'
S = "app/delete-account.tsx"
L = "lib/delete-account.ts"
M = [
 ("any word enables the button", L, "!busy && typed === CONFIRM_WORD", "!busy && typed.length > 0"),
 ("lower case accepted", L, "!busy && typed === CONFIRM_WORD", "!busy && typed.toUpperCase() === CONFIRM_WORD"),
 ("spaces around the word accepted", L, "!busy && typed === CONFIRM_WORD", "!busy && typed.trim() === CONFIRM_WORD"),
 ("a prefix is enough", L, "!busy && typed === CONFIRM_WORD", "!busy && typed.startsWith(CONFIRM_WORD)"),
 ("the button works while busy", L, "!busy && typed === CONFIRM_WORD", "typed === CONFIRM_WORD"),
 ("the confirm word changed", L, "export const CONFIRM_WORD = 'DELETE';", "export const CONFIRM_WORD = 'delete';"),
 ("the body carries a user id", L, "export const deleteBody = () => ({ confirm: CONFIRM_WORD });", "export const deleteBody = () => ({ confirm: CONFIRM_WORD, user_id: 'u1' });"),
 ("the list forgets the orders", L, "  'Your orders and their payment records',\n", ""),
 ("the list forgets the test wallet", L, "  'Your test wallet and its history (test money only)',\n", ""),
 ("the list forgets the chats", L, "  'Your Dawat AI chats and messages',\n", ""),
 ("the list forgets the sign-in", L, "  'Your sign-in itself',\n", ""),
 ("the list forgets preferences", L, "  'Your saved preferences and addresses',\n", ""),
 ("the list forgets the cart", L, "  'Your cart',\n", ""),
 ("the press ignores the typed word", S, "if (running.current || !canDelete(typed, busy)) return;", "if (running.current) return;"),
 ("a double press runs twice", S, "if (running.current || !canDelete(typed, busy)) return;", "if (!canDelete(typed, busy)) return;"),
 ("the guard is never released after a failure", S, "    running.current = false;\n    setBusy(false);", "    setBusy(false);"),
 ("signed out BEFORE the server answers", S, "    const r = await request<Answer>('/me/delete', { method: 'POST', body: deleteBody() });", "    await signOut(DONE_NOTICE);\n    const r = await request<Answer>('/me/delete', { method: 'POST', body: deleteBody() });"),
 ("signs out on any answer", S, "if (r.ok && r.data?.status === 'deleted') {", "if (true) {"),
 ("signs out on a 200 that is not 'deleted'", S, "if (r.ok && r.data?.status === 'deleted') {", "if (r.ok) {"),
 ("no sign-out after success", S, "      await signOut(DONE_NOTICE); // back to guest: the account no longer exists\n", ""),
 ("no navigation after success", S, "      router.navigate('/');\n      return;", "      return;"),
 ("the success notice is lost", S, "await signOut(DONE_NOTICE);", "await signOut();"),
 ("the button stays busy after a failure", S, "    running.current = false;\n    setBusy(false);", "    running.current = false;"),
 ("a 500 shows server internals", S, "r.kind === 'http' && r.status < 500 ? r.message : r.kind === 'http' ? FAILED_LINE : r.message", "r.message"),
 ("a failure is silent", S, "    setProblem(r.ok ?", "    if (false) setProblem(r.ok ?"),
 ("DELETE input autocapitalize off", S, "autoCapitalize=\"characters\"", "autoCapitalize=\"none\""),
 ("the input has no label", S, "accessibilityLabel={`Type ${CONFIRM_WORD} to confirm`}", ""),
 ("Keep my account deletes", S, "<Button label=\"Keep my account\" variant=\"secondary\" disabled={busy} onPress={back} />", "<Button label=\"Keep my account\" variant=\"secondary\" disabled={busy} onPress={() => void run()} />"),
 ("the delete button is always enabled", S, "disabled={!canDelete(typed, busy)} loading={busy}", "loading={busy}"),
 ("the screen is open to guests", "components/AppStack.tsx", "        <Stack.Screen name=\"orders/[orderNo]\" />\n        <Stack.Screen name=\"delete-account\" />", "        <Stack.Screen name=\"orders/[orderNo]\" />"),
 ("Profile has no delete button", "app/(tabs)/profile.tsx", "<Button label=\"Delete my account\"", "<Button label=\"Remove\""),
 ("Profile button goes to Orders", "app/(tabs)/profile.tsx", "router.push('/delete-account')", "router.push('/orders')"),
]
def run():
    r = subprocess.run('npx jest __tests__/delete-account.test.tsx', shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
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
