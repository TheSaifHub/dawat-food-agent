import subprocess, sys, pathlib
SRC = pathlib.Path('.').resolve() / 'src'
P = "lib/privacy.ts"
M = [
 ("wallet not listed as stored", P, "      'Your test wallet: its balance and its history of test top-ups, payments and refunds.',\n", ""),
 ("wallet history not mentioned", P, "its balance and its history of test top-ups, payments and refunds.", "its balance."),
 ("wallet money claim removed", P, "      'The test wallet holds test money only. It cannot be paid out or turned into real money.',\n", ""),
 ("wallet claim softened", P, "It cannot be paid out or turned into real money.", "It is not much money."),
 ("delete list forgets the wallet", P, "payment records, test wallet, chats", "payment records, chats"),
 ("email no longer mentioned", P, "the email address or phone number you sign in with", "the way you sign in"),
 ("phone no longer mentioned", P, "email address or phone number", "email address"),
 ("orders not mentioned", P, "Your cart, your orders, their (simulated) payment records, and the stars you give dishes.", "Your cart."),
 ("chats not mentioned", P, "'Your chats with Dawat AI, and how many messages you have sent today.',\n", ""),
 ("AI service disclosure removed", P, "      'To write its replies, Dawat AI sends the text of your chat to an AI service (Google Gemini, or Groq as a backup).',\n", ""),
 ("Groq not named", P, "(Google Gemini, or Groq as a backup)", "(Google Gemini)"),
 ("simulated claim removed", P, "Menus, prices, orders, payments and delivery tracking are all simulated. No real money moves and no food is delivered.", "Menus and prices are examples."),
 ("no-real-money line removed", P, " No real money moves and no food is delivered.", ""),
 ("OpenStreetMap line removed", P, "'Restaurant names and locations come from OpenStreetMap contributors. Dawat is not connected to any restaurant.',\n", ""),
 ("card-details warning removed", P, "      'Please do not type real card details, passwords or other private information into the chat.',\n", ""),
 ("delete instructions removed", P, "      'Go to Profile, then Delete my account. You type DELETE to confirm.',\n", ""),
 ("delete word wrong", P, "You type DELETE to confirm.", "You type YES to confirm."),
 ("delete list shortened", P, "profile, cart, orders, dish ratings, payment records, test wallet, chats, preferences, addresses and your sign-in", "profile and cart"),
 ("overclaim: encrypted", P, "'We do not sell your data, show ads or run analytics.',", "'We do not sell your data, show ads or run analytics. Everything is encrypted.',"),
 ("overclaim: never shared", P, "'We do not sell your data, show ads or run analytics.',", "'We do not sell your data, show ads or run analytics. It is never shared.',"),
 ("a fifth section added", P, "export const PRIVACY_TITLE", "PRIVACY_SECTIONS_EXTRA; export const PRIVACY_TITLE"),
 ("screen drops a section", "app/privacy.tsx", "{PRIVACY_SECTIONS.map(", "{PRIVACY_SECTIONS.slice(0, 3).map("),
 ("screen has no OSM credit", "app/privacy.tsx", "      <OsmCredit />\n", ""),
 ("back does nothing", "app/privacy.tsx", "onPress={back}", "onPress={() => undefined}"),
 ("login screen link removed", "app/welcome.tsx", "label=\"Privacy\"", "label=\"Terms\""),
 ("login screen link goes elsewhere", "app/welcome.tsx", "router.push('/privacy')", "router.push('/orders')"),
 ("Profile link removed", "app/(tabs)/profile.tsx", "label=\"Privacy\"", "label=\"Terms\""),
 ("route is guarded for guests", "components/AppStack.tsx", "      {/* The privacy notice is plain text, for guests too, and is linked from the log-in screen. Never guarded. */}\n      <Stack.Screen name=\"privacy\" />\n", ""),
]
def run():
    r = subprocess.run('npx jest __tests__/privacy.test.tsx', shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    out = r.stdout + r.stderr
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
