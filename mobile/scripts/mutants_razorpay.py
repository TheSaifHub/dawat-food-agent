"""Planted bugs for v1.1 feature 6 (Razorpay checkout in TEST MODE, Android only), D-116.

Each mutant changes one thing in one app file (never a test), runs the related Jest files, and restores the file byte for byte
(asserted). A mutant that still passes is MISSED. Run from the repo root:
    .venv\\Scripts\\python mobile\\scripts\\mutants_razorpay.py [group]
Groups: lib (src/lib/razorpay.ts), ui (the checkout window, the Pay screen, Add money), release (check-release.js). No group = all.
"""
import pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
L = 'mobile/src/lib/razorpay.ts'
CO = 'mobile/src/components/RazorpayCheckout.tsx'
RP = 'mobile/src/components/RazorpayPay.tsx'
RW = 'mobile/src/components/RazorpayPay.web.tsx'
PAY = 'mobile/src/app/payment.tsx'
CR = 'mobile/scripts/check-release.js'

LIB = [
    ('offered on every platform', L, "os === 'android' && flag === true", "flag === true"),
    ('offered for any truthy flag', L, "os === 'android' && flag === true", "os === 'android' && !!flag"),
    ('a live key opens checkout', L, "new RegExp('^rzp_' + 'test_[A-Za-z0-9]{6,40}$')", "new RegExp('^rzp_[a-z]+_[A-Za-z0-9]{6,40}$')"),
    ('paise not compared to rupees', L, " && s.amount === (s.amount_rupees as number) * 100", ""),
    ('any currency', L, "s.currency === 'INR' &&", ""),
    ('the simulator counts as Razorpay', L, "s.gateway === 'razorpay' && ", ""),
    ('the handler instead of the callback', L, "    redirect: true,\n", ""),
    ('no callback url', L, "    callback_url: callbackUrl,\n", ""),
    ('no UPI intent', L, "    webview_intent: true,\n", ""),
    ('the notice is not the checkout description', L, "    description: RAZORPAY_NOTICE,\n", "    description: 'Dawat order',\n"),
    ('values can close the script', L, "JSON.stringify(options).replace(/</g, '\\\\u003c')", "JSON.stringify(options)"),
    ('closed is not reported', L, "o.modal={ondismiss:function(){send({type:'closed'});}};", "o.modal={};"),
    ('a paid message for another order is accepted', L, "if (o !== orderId || !ORDER_ID.test(o)", "if (!ORDER_ID.test(o)"),
    ('a simulated payment id is accepted', L, "const PAYMENT_ID = /^pay_[A-Za-z0-9]{1,40}$/;", "const PAYMENT_ID = /^pay_\\w{1,40}$/;"),
    ('any signature is accepted', L, "|| !SIGNATURE.test(s)) return { kind: 'error' };", ") return { kind: 'error' };"),
    ('extra fields pass on', L, "return { kind: 'paid', ids: { razorpay_order_id: o, razorpay_payment_id: p, razorpay_signature: s } };", "return { kind: 'paid', ids: { ...(m as Ids) } };"),
    ('a failed message for another order is a plain failure', L, "return m.razorpay_order_id != null && m.razorpay_order_id !== orderId ? { kind: 'error' } : { kind: 'failed' };", "return { kind: 'failed' };"),
    ('any https host loads', L, "return host === 'razorpay.com' || host.endsWith('.razorpay.com') ? 'load' : 'block';", "return 'load';"),
    ('a look-alike host loads', L, "host === 'razorpay.com' || host.endsWith('.razorpay.com')", "host.includes('razorpay.com')"),
    ('http allowed', L, "const HTTPS_HOST = /^https:\\/\\/", "const HTTPS_HOST = /^https?:\\/\\/"),
    ('the callback prefix is loose', L, "url.startsWith(callbackUrl + '?')", "url.startsWith(callbackUrl)"),
    ('any app scheme is handed out', L, "return scheme && UPI_SCHEMES.includes(scheme) ? 'external' : 'block';", "return scheme ? 'external' : 'block';"),
    ('any intent is handed out', L, "return scheme && UPI_SCHEMES.includes(scheme) ? `${scheme}://${m[1]}` : null;", "return scheme ? `${scheme}://${m[1]}` : null;"),
    ('the cart start sends an amount', L, "body: { cart_id: cartId } });\n  return startResult", "body: { cart_id: cartId, amount: 1 } });\n  return startResult"),
    ('verify sends an amount', L, "const r = await request<unknown>('/payments/razorpay/verify', { method: 'POST', body: { ...ids } });", "const r = await request<unknown>('/payments/razorpay/verify', { method: 'POST', body: { ...ids, amount: 1 } });"),
    ('the top-up verify goes to the cart route', L, "request<unknown>('/wallet/razorpay/verify'", "request<unknown>('/payments/razorpay/verify'"),
    ('paid without orders', L, "&& Array.isArray(d.orders) && d.orders.length > 0 && Number.isInteger(d.grand_total))", "&& Array.isArray(d.orders))"),
    ('pending is final', L, "if (b.status === 'payment_pending') return { kind: 'retry', message: PENDING };", "if (b.status === 'payment_pending') return { kind: 'error', message: PENDING };"),
    ('no answer is a failure', L, "if (!r.ok && r.kind !== 'http') return { kind: 'retry', message: NO_ANSWER };", "if (!r.ok && r.kind !== 'http') return { kind: 'error', message: r.message };"),
    ('the tool message is shown at verify', L, "  return { kind: 'error', message: \"That didn't work, so nothing was marked paid. You can try again.\" };", "  return { kind: 'error', message: r.ok ? 'x' : r.message };"),
    ('the tool message is shown at start', L, "  return { ok: false, kind: 'error', message: \"That didn't work. Nothing was charged. Please try again.\" };", "  return { ok: false, kind: 'error', message: r.message };"),
    ('the refund shows the app’s own guess', L, "The ₹${amount} was added to your test wallet (now ₹${b.balance as number})", "The ₹${amount} was added to your test wallet (now ₹${(b.balance as number) + 1})"),
    ('a top-up without a balance is added', L, "&& Number.isInteger(d.amount) && Number.isInteger(d.balance))", "&& Number.isInteger(d.amount))"),
]

UI = [
    ('origin list hands links to the phone', CO, "originWhitelist={['*']}", "originWhitelist={['https://*']}"),
    ('every URL loads', CO, "return d === 'load';", "return true;"),
    ('a UPI link is loaded in the WebView', CO, "if (d === 'external') return handOver(req.url);", "if (d === 'external') return true;"),
    ('a popup can open anything', CO, "if (urlDecision(url, callback) === 'external') handOver(url);", "handOver(url);"),
    ('messages are not checked for this order', CO, "parseCheckoutMessage(e.nativeEvent.data, start.razorpay_order_id)", "parseCheckoutMessage(e.nativeEvent.data, JSON.parse(e.nativeEvent.data).razorpay_order_id)"),
    ('a later message overrides the first', CO, "    if (done.current) return;\n", ""),
    ('Close does nothing', CO, "onPress={() => finish({ kind: 'closed' })}", "onPress={() => {}}"),
    ('no notice in the checkout', CO, "<AppText weight={700}>{RAZORPAY_NOTICE}</AppText>", "<AppText weight={700}>Razorpay</AppText>"),
    ('no UPI app is silent', CO, ".catch(() => setHint(CHECKOUT_MESSAGES.no_app))", ".catch(() => undefined)"),
    ('closed checkout verifies', RP, "    if (e.kind === 'paid') {\n      void check(e.ids);\n      return;\n    }", "    if (e.kind === 'paid' || e.kind === 'closed') {\n      void check((e as { ids: Ids }).ids);\n      return;\n    }"),
    ('the amount on screen is not compared', RP, "if (s.ok && s.start.amount_rupees === amountShown) {", "if (s.ok) {"),
    ('retry opens a new payment', RP, "retry={retry ? () => { onBusy(true); void flow.check(retry); } : null}", "retry={retry ? () => void open() : null}"),
    ('two taps start twice', RP, "    if (inFlight.current) return null; // one request at a time\n", ""),
    ('a refund is not sent back to the cart', RP, "      else if (r.kind === 'refund') onRefund(r.message);", ""),
    ('shown on iOS too', RP, "  if (!razorpayOffered(offered)) return null;", "  if (offered !== true) return null;"),
    ('Add money ignores the flag', RP, "  if (!razorpayOffered(wallet.razorpay_topup)) return null;", ""),
    ('the top-up shows the picked amount, not the server’s', RP, "setDone({ amount: r.amount, balance: r.balance });", "setDone({ amount: amount ?? 0, balance: r.balance });"),
    ('the web twin renders the checkout', RW, "export function RazorpayCartPay(_props: CartProps): null {\n  return null;\n}", "export function RazorpayCartPay(_props: CartProps): null {\n  return 'Pay with Razorpay' as never;\n}"),
    ('the Pay screen paid note loses the notice', PAY, "Paid with Razorpay in test mode. Test payment, no real money moved.", "Paid with Razorpay."),
    ('the Pay screen ignores the server flag', PAY, "offered={stage.start.razorpay}", "offered"),
    ('Razorpay paid goes through the wallet', PAY, "setStage({ s: 'paid', orders, total, via: 'razorpay', balance: null });", "void payWallet();"),
]

RELEASE = [
    ('the web may carry the checkout', CR, "web: { markers: WEB_FORBIDDEN, required: [] }", "web: { markers: [], required: [] }"),
    ('android need not carry it', CR, "android: { markers: [], required: ANDROID_REQUIRED }", "android: { markers: [], required: [] }"),
    ('checkout.js not required', CR, "const ANDROID_REQUIRED = ['checkout.razorpay.com/v1/checkout.js', ", "const ANDROID_REQUIRED = ["),
    ('the notice not required', CR, "'/payments/razorpay/return', 'Test payment, no real money', ", "'/payments/razorpay/return', "),
    ('no key scan', CR, "    if (key) hits.push(", "    if (false) hits.push("),
    ('web routes allowed', CR, "const WEB_FORBIDDEN = ['checkout.razorpay.com', '/payments/razorpay', '/wallet/razorpay', ", "const WEB_FORBIDDEN = ['checkout.razorpay.com', "),
]

GROUPS = {
    'lib': (LIB, ['__tests__/razorpay.test.ts']),
    'ui': (UI, ['__tests__/razorpay-ui.test.tsx']),
    'release': (RELEASE, ['__tests__/wallet-release.test.ts']),
}


def run(tests):
    cmd = 'npx jest ' + ' '.join(tests)
    r = subprocess.run(cmd, shell=True, cwd=ROOT / 'mobile', capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
    return r.returncode == 0


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    wanted = sys.argv[1:] or list(GROUPS)
    missed, total = [], 0
    for g in wanted:
        mutants, tests = GROUPS[g]
        if not run(tests):
            print('baseline FAILED for', g)
            sys.exit(2)
        for name, rel, old, new in mutants:
            total += 1
            p = ROOT / rel
            orig = p.read_bytes()
            text = orig.decode('utf-8')
            crlf = '\r\n' in text
            out = text.replace('\r\n', '\n')
            if out.count(old) != 1:
                print(f'SKIP ({out.count(old)} matches):', name, flush=True)
                missed.append(name)
                continue
            out = out.replace(old, new)
            p.write_bytes((out.replace('\n', '\r\n') if crlf else out).encode('utf-8'))
            try:
                passed = run(tests)
            finally:
                p.write_bytes(orig)
            assert p.read_bytes() == orig, f'{rel} not restored'
            print('MISSED' if passed else 'caught', f'[{g}]', name, flush=True)
            if passed:
                missed.append(name)
    print(f'{total - len(missed)} of {total} caught; missed: {missed or "none"}')
    sys.exit(1 if missed else 0)


if __name__ == '__main__':
    main()
