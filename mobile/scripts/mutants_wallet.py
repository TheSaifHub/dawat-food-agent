"""Planted-bug runner for the W6 wallet screens (same method as mutants_privacy.py).

Usage (from mobile/):  python scripts/mutants_wallet.py data|profile|topup|pay|cancel|wording
Each mutant changes ONE thing in ONE source file, runs the group's Jest files, and must FAIL. The file is always restored
byte for byte (asserted). A mutant whose text is not found exactly once is reported as 'not applied' and counts as missed.
"""
import subprocess, sys, pathlib

SRC = pathlib.Path('.').resolve() / 'src'
W = "lib/wallet.ts"

GROUPS = {}

GROUPS["data"] = ("__tests__/wallet-data.test.ts", [
 ("loadWallet lets a thrown error escape", W, "  } catch {\n    return unreadable; // never leave a screen waiting on a wallet that threw\n  }", "  } finally {\n  }"),
 ("start topup sends an extra field", W, "body: { amount } })", "body: { amount, balance: 0 } })"),
 ("topup verify carries an amount", W, "body: { razorpay_order_id: p.razorpay_order_id, razorpay_payment_id: p.razorpay_payment_id, razorpay_signature: p.razorpay_signature },\n  });\n  if (ver.ok) {\n    const d = ver.data;\n    if ((d.status === 'ok' || d.status === 'already_paid') && Number.isInteger(d.amount)",
  "body: { razorpay_order_id: p.razorpay_order_id, razorpay_payment_id: p.razorpay_payment_id, razorpay_signature: p.razorpay_signature, amount: start.amount_rupees },\n  });\n  if (ver.ok) {\n    const d = ver.data;\n    if ((d.status === 'ok' || d.status === 'already_paid') && Number.isInteger(d.amount)"),
 ("topup balance computed in the app", W, "return { kind: 'added', amount: d.amount as number, balance: d.balance as number };", "return { kind: 'added', amount: d.amount as number, balance: (d.balance as number) + (d.amount as number) };"),
 ("already_paid treated as a failure", W, "(d.status === 'ok' || d.status === 'already_paid') && Number.isInteger(d.amount)", "d.status === 'ok' && Number.isInteger(d.amount)"),
 ("declined top-up shown as a plain error", W, "if (sim.status === 402) return { kind: 'declined', message: DECLINED };\n    if (sim.status === 422) return { kind: 'error', message: \"That payment couldn't be started. Please close", "if (sim.status === 402) return { kind: 'error', message: DECLINED };\n    if (sim.status === 422) return { kind: 'error', message: \"That payment couldn't be started. Please close"),
 ("a simulate answer without a signature goes on to verify", W, "|| !p.razorpay_payment_id || !p.razorpay_signature)\n    return { kind: 'error', message: \"That didn't work. Please try again.\" };\n\n  const ver = await request<{ status: string; amount", "|| !p.razorpay_payment_id)\n    return { kind: 'error', message: \"That didn't work. Please try again.\" };\n\n  const ver = await request<{ status: string; amount"),
 ("verify answer without numbers counts as added", W, "Number.isInteger(d.amount) && Number.isInteger(d.balance))\n      return { kind: 'added'", "true)\n      return { kind: 'added'"),
 ("network failure on verify says nothing may have happened", W, "Your test payment may have gone through: check your balance before trying again.", "Please try again."),
 ("network failure on verify is 'error'", W, "if (ver.kind !== 'http') return { kind: 'retry', message: `${ver.message} Your test payment", "if (ver.kind !== 'http') return { kind: 'error', message: `${ver.message} Your test payment"),
 ("wallet-full verify treated as success path", W, "if (ver.status === 409 && b.status === 'wallet_limit')\n    return { kind: 'full'", "if (ver.status === 409 && b.status === 'wallet_limit_x')\n    return { kind: 'full'"),
 ("bad signature treated as an error not a retry", W, "if (ver.status === 422 && b.status === 'bad_signature')\n    return { kind: 'retry'", "if (ver.status === 422 && b.status === 'bad_signature')\n    return { kind: 'error'"),
 ("wallet pay sends an amount", W, "body: { cart_id: cartId, quote_id: quoteId },", "body: { cart_id: cartId, quote_id: quoteId, amount: 0 },"),
 ("wallet pay accepts an ok with no orders", W, "d.orders && d.orders.length > 0 && typeof d.grand_total === 'number')\n      return { kind: 'paid'", "d.orders && typeof d.grand_total === 'number')\n      return { kind: 'paid'"),
 ("repeat tap (already_placed) refused", W, "(d.status === 'ok' || d.status === 'already_placed') && d.orders", "d.status === 'ok' && d.orders"),
 ("shortfall is computed in the app", W, "shortfall: b.shortfall,", "shortfall: 0,"),
 ("suggested top-up always shown even when null", W, "suggested: typeof b.suggested_topup === 'number' ? b.suggested_topup : null,", "suggested: typeof b.suggested_topup === 'number' ? b.suggested_topup : 100,"),
 ("stale quote not sent back to the cart", W, "b.status === 'stale_quote' || b.status === 'quote_changed'", "b.status === 'stale_quote_x' || b.status === 'quote_changed'"),
 ("wallet pay network failure forgets to say check Orders", W, "Check Orders before trying again: the order may have been placed.", "Try again."),
 ("cancel sends a body", W, "`/orders/${encodeURIComponent(orderId)}/cancel`, { method: 'POST' })", "`/orders/${encodeURIComponent(orderId)}/cancel`, { method: 'POST', body: { refund: 1 } })"),
 ("cancel repeat flag dropped", W, "repeat: d.repeat === true", "repeat: false"),
 ("cancel ok without numbers accepted", W, "if (d.status === 'ok' && Number.isInteger(d.refund) && Number.isInteger(d.balance))", "if (d.status === 'ok')"),
 ("too late looks like a generic error", W, "return { kind: 'too_late', message: 'This order can no longer be cancelled. Nothing was changed.' };", "return { kind: 'error', message: 'This order can no longer be cancelled. Nothing was changed.' };"),
 ("order id not encoded", W, "encodeURIComponent(orderId)", "orderId"),
 ("canCancel allows Preparing", W, "(o.order_status === 'placed' || o.order_status === 'confirmed')", "(o.order_status === 'placed' || o.order_status === 'confirmed' || o.order_status === 'preparing')"),
 ("canCancel ignores sample orders", W, "return !o.is_sample && o.payment_status === 'paid'", "return o.payment_status === 'paid'"),
 ("canCancel ignores payment status", W, "return !o.is_sample && o.payment_status === 'paid' && (", "return !o.is_sample && ("),
 ("loadWallet accepts a missing history", W, " || !Array.isArray(d.transactions))", ")"),
 ("loadWallet accepts a non-number balance", W, "!Number.isInteger(d.balance) || ", ""),
 ("offered amounts ignore the room left", W, " && w.balance + a <= w.max_balance", ""),
 ("offered amounts ignore the server minimum", W, "a >= w.min_topup && ", ""),
 ("a choice above the maximum is offered", W, "[100, 200, 500, 1000, 2000, 5000]", "[100, 200, 500, 1000, 2000, 5500]"),
 ("signed amounts always plus", W, "return amount < 0 ? `-₹${abs}` : `+₹${abs}`;", "return `+₹${abs}`;"),
 ("unknown kind shows the raw code", W, ": 'Wallet entry');", ": k);"),
 ("wallet label reworded", W, "'Test wallet. No real money.'", "'Wallet.'"),
 ("refund label dropped", W, "refund: 'Refund for a cancelled order',", "refund: 'Refund',"),
 ("topup limit message hides the daily number", W, "typeof b.per_day === 'number' ? b.per_day : 5", "99"),
])

WP = "components/WalletParts.tsx"
PR = "app/(tabs)/profile.tsx"
GROUPS["profile"] = ("__tests__/wallet-profile.test.tsx", [
 ("tile shows a made-up balance", WP, "{rupees(wallet.balance)}\n      </AppText>", "{rupees(1000)}\n      </AppText>"),
 ("tile loses the test-money label", WP, "{WALLET_LABEL}\n      </AppText>", "Wallet\n      </AppText>"),
 ("tile spoken label loses the figure", WP, "Test wallet balance: ${rupees(wallet.balance)}. ${WALLET_LABEL}", "Test wallet. ${WALLET_LABEL}"),
 ("tile text turns muted on navy (contrast fail)", WP, "<AppText variant=\"caption\" color={colors.white}>\n        {WALLET_LABEL}", "<AppText variant=\"caption\" color={colors.muted}>\n        {WALLET_LABEL}"),
 ("tile heading turns coral on navy", WP, "<AppText weight={700} color={colors.white}>\n        Test wallet", "<AppText weight={700} color={colors.accent}>\n        Test wallet"),
 ("tile becomes a plain Pressable", WP, "{onAdd ? <Button label=\"Add money\"", "{onAdd ? <Pressable accessibilityRole=\"button\" onPress={onAdd}><AppText>Add money</AppText></Pressable> : null}{false ? <Button label=\"Add money\""),
 ("add money button loses its spoken name", WP, "accessibilityLabel=\"Add money to the test wallet\" ", ""),
 ("history shown oldest first", WP, "{transactions.map((t) => (", "{[...transactions].reverse().map((t) => ("),
 ("amount sign dropped", WP, "{signedRupees(t.amount)}", "{rupees(Math.abs(t.amount))}"),
 ("spoken sign dropped", WP, "${spokenRupees(t.amount)}", "${rupees(Math.abs(t.amount))}"),
 ("balance-after dropped", WP, "Balance {rupees(t.balance_after)}", ""),
 ("raw kind code shown", WP, "const label = kindLabel(t.kind);", "const label = t.kind;"),
 ("empty ledger message removed", WP, "return <AppText color={colors.muted}>No wallet activity yet.</AppText>;", "return null;"),
 ("amount text turns coral on white (contrast fail)", WP, "<AppText weight={700}>{signedRupees(t.amount)}</AppText>", "<AppText weight={700} color={colors.accent}>{signedRupees(t.amount)}</AppText>"),
 ("date made up when unreadable", WP, "const when = whenLabel(t.created_at);", "const when = whenLabel(t.created_at) || 'Today';"),
 ("profile trusts any 'ok' answer (crashes on a missing history)", PR, "{wallet.status === 'ok' && isWalletView(wallet.data) ? (", "{wallet.status === 'ok' ? ("),
 ("profile shows no error for a malformed 'ok' answer", PR, "{wallet.status === 'ok' && !isWalletView(wallet.data) ? <ErrorBox", "{false ? <ErrorBox"),
 ("profile reads a different wallet route", PR, "'/wallet?limit=20'", "'/wallet?limit=50'"),
 ("profile hides the wallet error", PR, "{wallet.status === 'error' ? <ErrorBox", "{false ? <ErrorBox"),
 ("profile retry does nothing", PR, "<ErrorBox message={wallet.message} onRetry={wallet.reload} />", "<ErrorBox message={wallet.message} onRetry={() => undefined} />"),
 ("profile pull-to-refresh skips the wallet", PR, "        addresses.reload();\n        wallet.reload();", "        addresses.reload();"),
 ("profile shows the tile before it loads (zero balance)", PR, "{wallet.status === 'ok' && isWalletView(wallet.data) ? (\n        <>\n          <WalletTile wallet={wallet.data} onAdd", "{wallet.status !== 'error' ? (\n        <>\n          <WalletTile wallet={wallet.status === 'ok' && isWalletView(wallet.data) ? wallet.data : { balance: 0 }} onAdd"),
 ("profile never shows the history", PR, "<WalletHistory transactions={wallet.data.transactions} />", "{null}"),
])

AS = "components/AddMoneySheet.tsx"
IP = "components/InstrumentPicker.tsx"
GROUPS["topup"] = ("__tests__/wallet-addmoney.test.tsx __tests__/keyboard.test.tsx", [
 ("Add enabled with no amount", AS, "disabled={amount === null || busy || noneLeft || full}", "disabled={busy}"),
 ("Add enabled when no top-ups are left", AS, "disabled={amount === null || busy || noneLeft || full}", "disabled={amount === null || busy || full}"),
 ("same-instant double tap makes two top-ups", AS, "if (amount === null || busy || inFlight.current || noneLeft) return; // one request at a time", "if (amount === null || noneLeft) return;"),
 ("sends a different amount than chosen", AS, "await startTopup(request, amount);", "await startTopup(request, amount + 100);"),
 ("always uses the first instrument", AS, "await payTopup(request, s.start, picked);", "await payTopup(request, s.start, INSTRUMENTS[0]);"),
 ("profile not told to reload after adding", AS, "      onAdded(r.balance);\n", ""),
 ("result shows a balance computed in the app", AS, "The test wallet now has ${rupees(done.balance)}.", "The test wallet now has ${rupees(wallet.balance + done.amount)}."),
 ("a failed payment shows no message", AS, "      haptic('failure');\n      setMessage(r.message);", "      haptic('failure');"),
 ("a refused start shows no message", AS, "      haptic('failure');\n      setMessage(s.message);\n      return;", "      haptic('failure');\n      return;"),
 ("a declined payment is shown as added", AS, "if (r.kind === 'added') {", "if (r.kind === 'added' || r.kind === 'declined') {"),
 ("notice loses the test-money label", AS, "<AppText weight={700}>{WALLET_LABEL}</AppText>", "<AppText weight={700}>Wallet</AppText>"),
 ("foot line loses the notices", AS, "{`${WALLET_LABEL} ${TEST_NOTICE}`}\n          </AppText>", "{''}\n          </AppText>"),
 ("notice turns coral", AS, "backgroundColor: colors.butter", "backgroundColor: colors.accent"),
 ("white text on the result", AS, "<AppText weight={700}>{WALLET_LABEL}</AppText>", "<AppText weight={700} color={colors.white}>{WALLET_LABEL}</AppText>"),
 ("Close button shrinks below 44pt", AS, "style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>\n          <AppText weight={700} color={colors.navy}>\n            Close", "style={{ minHeight: 20, minWidth: 20, justifyContent: 'center', alignItems: 'center' }}>\n          <AppText weight={700} color={colors.navy}>\n            Close"),
 ("a free-text field appears", AS, "<AppText weight={700}>Choose an amount</AppText>", "<AppText weight={700}>Choose an amount</AppText><TextInput accessibilityLabel=\"Amount\" />"),
 ("amounts are not limited to what fits", AS, "{amounts.map((a) => (", "{[100, 200, 500, 1000, 2000, 5000, 9000].map((a) => ("),
 ("full wallet message removed", AS, "{full ? <AppText weight={600}>{`The test wallet is full", "{false ? <AppText weight={600}>{`The test wallet is full"),
 ("no-top-ups-left message removed", AS, "{noneLeft ? <AppText weight={600}>", "{false ? <AppText weight={600}>"),
 ("top-ups-left line removed", AS, "{`${wallet.topups_left_today} of ${wallet.topups_per_day} top-ups left today", "{`${''} top-ups left today"),
 ("suggested amount used even if not offered", AS, "useState<number | null>(initialAmount !== null && amounts.includes(initialAmount) ? initialAmount : null)", "useState<number | null>(initialAmount)"),
 ("sheet is not a modal for screen readers", AS, "accessibilityViewIsModal ", ""),
 ("sheet loses its translucent navigation bar", AS, " statusBarTranslucent navigationBarTranslucent>", " statusBarTranslucent>"),
 ("Android back does nothing", AS, "onRequestClose={onClose} accessibilityViewIsModal", "onRequestClose={() => undefined} accessibilityViewIsModal"),
 ("Done does not close", AS, "<Button label=\"Done\" onPress={onClose} />", "<Button label=\"Done\" onPress={() => undefined} />"),
 ("switching to UPI keeps the card", AS, "onMethod={(m) => { setMethod(m); setPicked(firstOf(m)); }}", "onMethod={(m) => { setMethod(m); }}"),
 ("radio rows lose their role", IP, "accessibilityRole=\"radio\"", "accessibilityRole=\"button\""),
 ("test values can be typed", IP, "Only these fixed test values work. No card details are typed, saved or sent.", "Type your card."),
 ("profile does not open the sheet", PR, "onAdd={() => setAdding(true)}", "onAdd={() => undefined}"),
 ("profile never reloads after adding", PR, "onAdded={() => wallet.reload()}", "onAdded={() => undefined}"),
 ("sheet closes the wrong way", PR, "onClose={() => setAdding(false)}", "onClose={() => setAdding(true)}"),
])

PAY = "app/payment.tsx"
CP = "components/ChatParts.tsx"
CH = "app/(tabs)/chat.tsx"
GROUPS["pay"] = ("__tests__/wallet-pay.test.tsx __tests__/payment.test.tsx __tests__/chat.test.tsx", [
 ("wallet pay button shown whatever the balance", PAY, "wallet.wallet.balance >= stage.start.amount_rupees ? (", "true ? ("),
 ("wallet pay needs one rupee more than the total", PAY, "wallet.wallet.balance >= stage.start.amount_rupees ? (", "wallet.wallet.balance > stage.start.amount_rupees ? ("),
 ("wallet pay sends the wrong quote id", PAY, "stage.start.cart_id, stage.start.quote_id)", "stage.start.cart_id, 'q-old')"),
 ("paid screen shows a balance worked out in the app", PAY, "balance: Number.isFinite(r.balance) ? r.balance : null });", "balance: 1000 - r.grandTotal });"),
 ("paid by wallet is worded like a card payment", PAY, "stage.via === 'wallet'\n              ?", "false\n              ?"),
 ("short answer does not re-read the wallet", PAY, "      setSuggested(r.suggested);\n      void readWallet();", "      setSuggested(r.suggested);"),
 ("suggested top-up not passed to the sheet", PAY, "initialAmount={suggested}", "initialAmount={null}"),
 ("same-instant double tap makes two wallet payments", PAY, "async function payWallet() {\n    if (stage.s !== 'ready' || inFlight.current) return;", "async function payWallet() {\n    if (stage.s !== 'ready') return;"),
 ("card button stays enabled during a wallet payment", PAY, "<Button label={`Pay ${rupees(stage.start.amount_rupees)}`} loading={busy === 'success'} disabled={busy !== null}", "<Button label={`Pay ${rupees(stage.start.amount_rupees)}`} loading={busy === 'success'} disabled={busy === 'success'}"),
 ("failed-card button stays enabled during a wallet payment", PAY, "variant=\"secondary\" loading={busy === 'failure'} disabled={busy !== null}", "variant=\"secondary\" loading={busy === 'failure'} disabled={busy === 'failure'}"),
 ("changed cart has no way back", PAY, "setRefund(r.kind === 'changed');", "setRefund(false);"),
 ("unavailable wallet says nothing", PAY, "{wallet.s === 'unavailable' ? (", "{false ? ("),
 ("wallet card never shown", PAY, "{wallet.s === 'ok' ? (\n        <Card>", "{false ? (\n        <Card>"),
 ("wallet card loses the test-money label", PAY, "            {WALLET_LABEL}\n          </AppText>\n          {wallet.wallet.balance", "            Wallet\n          </AppText>\n          {wallet.wallet.balance"),
 ("balance line loses the figure", PAY, "Balance {rupees(wallet.wallet.balance)}</AppText>", "Balance</AppText>"),
 ("card heading removed", PAY, "        Pay by card or UPI\n", "        Pay\n"),
 ("less-than message hidden", PAY, "<AppText weight={600}>{`The test wallet has ${rupees(wallet.wallet.balance)}, which is less than", "<AppText weight={600}>{`${''}, which is less than"),
 ("wallet card text turns coral", PAY, "<AppText variant=\"caption\" color={colors.muted}>\n            {WALLET_LABEL}", "<AppText variant=\"caption\" color={colors.accent}>\n            {WALLET_LABEL}"),
 ("note: shortfall worked out in the app", CP, "which is ${rupees(wallet.shortfall)} short", "which is ${rupees(total - wallet.balance)} short"),
 ("note: ignores whether it covers", CP, "{wallet.covers\n", "{true\n"),
 ("note: hides the wallet line", CP, "      {wallet ? (\n        <AppText accessibilityLabel", "      {false ? (\n        <AppText accessibilityLabel"),
 ("note: label dropped", CP, "          {WALLET_LABEL}\n        </AppText>\n      ) : null}", "        </AppText>\n      ) : null}"),
 ("note: muted text on sage", CP, "<AppText accessibilityLabel={`${WALLET_LABEL} The test wallet has", "<AppText color={colors.muted} accessibilityLabel={`${WALLET_LABEL} The test wallet has"),
 ("note: chat screen drops the wallet", CH, "wallet={m.payment.wallet} ", ""),
 ("note: the chat pays by itself", CP, "<Button label={`Pay ${rupees(total)}`} onPress={onPay} />", "<Button label={`Pay ${rupees(total)}`} onPress={() => { void fetch('/payments/wallet'); onPay(); }} />"),
])

ORD = "app/orders/[orderNo].tsx"
AC = "lib/account.ts"
GROUPS["cancel"] = ("__tests__/wallet-cancel.test.tsx __tests__/wallet-data.test.ts __tests__/account.test.tsx __tests__/tracking.test.tsx", [
 ("cancel offered on every order", ORD, "const cancellable = canCancel(order);", "const cancellable = true;"),
 ("cancel window from the server ignored", W, "  if (o.cancellable_for_s !== undefined && !(typeof o.cancellable_for_s === 'number' && o.cancellable_for_s > 0)) return false;\n", ""),
 ("window of 0 still counts as open", W, "o.cancellable_for_s > 0))", "o.cancellable_for_s >= 0))"),
 ("no confirm step", ORD, "onPress={() => { setResult(null); setConfirming(true); }}", "onPress={() => void doCancel()}"),
 ("Keep my order does not go back", ORD, "disabled={cancelling} onPress={() => setConfirming(false)}", "disabled={cancelling} onPress={() => undefined}"),
 ("cancels by the order number, not the id", ORD, "await cancelOrder(request, order.order_id);", "await cancelOrder(request, order.order_number);"),
 ("refund shown is the order total, not the server's refund", ORD, "`${rupees(result.refund)} was added to your test wallet", "`${rupees(order.total)} was added to your test wallet"),
 ("balance shown is made up", ORD, "which now has ${rupees(result.balance)}. Test money", "which now has ${rupees(1000)}. Test money"),
 ("order not read again after cancelling", ORD, "    setResult(r);\n    haptic(r.kind === 'cancelled' ? 'success' : 'failure');\n    setReloadN((n) => n + 1);", "    setResult(r);\n    haptic(r.kind === 'cancelled' ? 'success' : 'failure');"),
 ("a repeat claims a refund again", ORD, "subtitle={result.repeat ? 'This order was already cancelled. Nothing more was changed.' :", "subtitle={false ? 'This order was already cancelled. Nothing more was changed.' :"),
 ("a refused cancel shows nothing", ORD, "{result && result.kind !== 'cancelled' ? (", "{false ? ("),
 ("same-instant double tap sends two cancels", ORD, "if (!order || cancelInFlight.current) return;", "if (!order) return;"),
 ("Keep my order is enabled while cancelling", ORD, "<Button label=\"Keep my order\" variant=\"secondary\" disabled={cancelling}", "<Button label=\"Keep my order\" variant=\"secondary\" disabled={false}"),
 ("cancelled order has no refund line", ORD, "{order.payment_status === 'refunded' ? <AppText>", "{false ? <AppText>"),
 ("map still shown for a cancelled order", ORD, "{cancelled ? null : <TrackingMap", "{false ? null : <TrackingMap"),
 ("offer loses the test-money label", ORD, " goes back to your test wallet. ${WALLET_LABEL}`}\n          </AppText>\n          <Button label=\"Cancel this order\"", " goes back to your test wallet.`}\n          </AppText>\n          <Button label=\"Cancel this order\""),
 ("confirm drops 'cannot be undone'", ORD, " This cannot be undone.", ""),
 ("result is not sage", ORD, "fill=\"sage\"\n          title=\"Order cancelled\"", "fill=\"accent\"\n          title=\"Order cancelled\""),
 ("failure box has white text", ORD, "<AppText weight={600}>{result.message}</AppText>", "<AppText weight={600} color={colors.white}>{result.message}</AppText>"),
 ("cancel button has no spoken name", ORD, "accessibilityLabel={`Cancel order ${order.order_number}`} ", ""),
 ("cancelled status tile shows the raw code", ORD, "title={cancelled ? 'Cancelled' : (STEPS[current]?.label ?? order.order_status)}", "title={STEPS[current]?.label ?? order.order_status}"),
 ("list says Status unavailable for cancelled", AC, "  cancelled: 'Cancelled',\n", ""),
 ("a different word for cancelled", AC, "cancelled: 'Cancelled',", "cancelled: 'Cancelled (refund pending)',"),
 ("the chat can cancel", "components/ChatParts.tsx", "export function PaymentNote(", "const cancelOrder = () => '/cancel';\nexport function PaymentNote("),
])

CR = "../scripts/check-release.js"
GROUPS["release"] = ("__tests__/wallet-release.test.ts", [
 ("a Razorpay live key is no longer forbidden", CR, "'rzp_live_', ", ""),
 ("a whole Razorpay test key is no longer caught", CR, "const KEY_PATTERN = /rzp_(?:test|live)_[A-Za-z0-9]{8,}/;", "const KEY_PATTERN = /rzp_live_[A-Za-z0-9]{8,}/;"),
 ("key_secret is no longer forbidden", CR, "'key_secret', ", ""),
 ("RAZORPAY_KEY is no longer forbidden", CR, "'key_secret', 'RAZORPAY_KEY',", "'key_secret',"),
 # Since v1 is wallet-only (2026-12-17) the top-up routes are FORBIDDEN in a release, no longer required (fixed 2026-12-22).
 ("the simulated top-up route is no longer forbidden", CR, "'/payments/simulate', '/wallet/topup', ", "'/payments/simulate', "),
 ("the simulated pay route is no longer forbidden", CR, "  '/payments/simulate', '/wallet/topup'", "  '/wallet/topup'"),
 ("the wallet payment route is no longer required", CR, "'/payments/wallet', ", ""),
 ("the test-money label is no longer required", CR, ", 'Test wallet. No real money.'];", "];"),
 ("the dev login marker is dropped", CR, "'dawat-dev-login-marker', ", ""),
 ("the real email login is no longer required", CR, "'Continue with email',\n", "\n"),
 ("required list typo (marker that cannot exist)", CR, "'/payments/wallet', 'Test wallet. No real money.'", "'/payments/wallett', 'Test wallet. No real money.'"),
 ("a gateway key appears in the app source", "lib/wallet.ts", "export const WALLET_LABEL", "const K = 'rzp_test_abc';\nexport const WALLET_LABEL"),
 ("a key id is read in the wallet code", "lib/wallet.ts", "export const WALLET_LABEL", "export const KEY = (x: { key_id: string }) => x.key_id;\nexport const WALLET_LABEL"),
])

TESTS_PREFIX = ''

def run(tests):
    r = subprocess.run(f'npx jest {tests}', shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
    out = r.stdout + r.stderr
    line = [l for l in out.splitlines() if l.startswith('Tests:')]
    return r.returncode == 0, (line[0] if line else out[-200:])

def main(group):
    tests, M = GROUPS[group]
    ok, last = run(tests); print('baseline', 'PASS' if ok else 'FAIL', last)
    if not ok: sys.exit(2)
    missed = []
    for name, rel, old, new in M:
        p = SRC / rel
        orig = p.read_bytes(); t = orig.decode('utf-8'); crlf = '\r\n' in t; t = t.replace('\r\n', '\n')
        if t.count(old) != 1:
            print('SKIP', name, t.count(old)); missed.append(name + ' (not applied)'); continue
        p.write_bytes((t.replace(old, new).replace('\n', '\r\n') if crlf else t.replace(old, new)).encode('utf-8'))
        try: passed, last = run(tests)
        finally: p.write_bytes(orig)
        assert p.read_bytes() == orig
        print('MISSED' if passed else 'caught', name, '[', last, ']', flush=True)
        if passed: missed.append(name)
    print(f'{len(M)-len(missed)} of {len(M)} caught; missed: {missed or "none"}')

if __name__ == '__main__':
    main(sys.argv[1])
