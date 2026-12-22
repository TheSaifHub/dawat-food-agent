// v1.1 feature 6 (D-116): the Razorpay TEST checkout's logic (lib/razorpay.ts). Money and consent: every rule has a test that
// fails when it is broken (planted bugs: scripts/mutants_razorpay.py).
import type { ApiResult } from '@/lib/api';
import {
  CHECKOUT_JS,
  CHECKOUT_MESSAGES,
  PAGE_BASE_URL,
  RAZORPAY_NOTICE,
  checkoutHtml,
  intentToUrl,
  isRzpStart,
  parseCheckoutMessage,
  razorpayOffered,
  returnUrl,
  startCartCheckout,
  startTopupCheckout,
  urlDecision,
  verifyCart,
  verifyTopup,
  type RzpStart,
} from '@/lib/razorpay';

const KEY = 'rzp_' + 'test_AbCdEf123456'; // built here so no key-shaped literal sits in a file
const LIVE = 'rzp_' + 'live_AbCdEf123456';
const START = { status: 'ok', gateway: 'razorpay', key_id: KEY, razorpay_order_id: 'order_Rz0001', amount: 41700, amount_rupees: 417, currency: 'INR' };
const IDS = { razorpay_order_id: 'order_Rz0001', razorpay_payment_id: 'pay_Rz0001', razorpay_signature: 'a'.repeat(64) };
const CB = 'https://api.example.test/payments/razorpay/return';

type Sent = { path: string; options?: { method?: string; body?: unknown } };
function fakeRequest(reply: ApiResult<unknown>) {
  const sent: Sent[] = [];
  const request = (async (path: string, options?: { method?: string; body?: unknown }) => {
    sent.push({ path, options });
    return reply;
  }) as never;
  return { request, sent };
}
const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, status: 200, data });
const http = (status: number, data: unknown): ApiResult<unknown> => ({ ok: false, kind: 'http', status, data, message: `server said ${status}` });
const offline: ApiResult<unknown> = { ok: false, kind: 'network', status: 0, data: null, message: 'No connection.' };

describe('who sees it', () => {
  test('only the Android app, and only when the server sent exactly true', () => {
    expect(razorpayOffered(true, 'android')).toBe(true);
    for (const os of ['ios', 'web', 'windows']) expect(razorpayOffered(true, os)).toBe(false);
    for (const flag of [undefined, null, false, 'true', 1, {}]) expect(razorpayOffered(flag, 'android')).toBe(false);
  });
});

describe('a start answer the checkout may open with', () => {
  test('a test key, a Razorpay order, INR, a whole amount whose paise match', () => {
    expect(isRzpStart(START)).toBe(true);
  });
  test.each([
    ['a live key', { key_id: LIVE }],
    ['no key', { key_id: undefined }],
    ['a short test key', { key_id: 'rzp_' + 'test_ab' }],
    ['the simulator', { gateway: 'simulated' }],
    ['not ok', { status: 'payment_unavailable' }],
    ['a simulated order id', { razorpay_order_id: 'order_TEST_x!' }],
    ['another currency', { currency: 'USD' }],
    ['paise that do not match', { amount: 41800 }],
    ['zero', { amount_rupees: 0, amount: 0 }],
    ['a fraction', { amount_rupees: 417.5, amount: 41750 }],
    ['a text amount', { amount_rupees: '417', amount: 41700 }],
  ])('refused: %s', (_n, over) => {
    expect(isRzpStart({ ...START, ...over })).toBe(false);
  });
});

describe('the checkout page', () => {
  const html = checkoutHtml(START as RzpStart, CB);
  const options = JSON.parse(/var o=(\{.*\});/.exec(html)![1]) as Record<string, unknown>;
  test("loads Razorpay's own checkout.js and opens it for exactly the server's order, key and amount", () => {
    expect(html).toContain(`<script src="${CHECKOUT_JS}"`);
    expect(options).toMatchObject({ key: KEY, order_id: 'order_Rz0001', amount: 41700, currency: 'INR', name: 'Dawat' });
  });
  test("uses Razorpay's WebView setup: redirect to our callback page (the handler is not supported in WebViews), UPI intent on", () => {
    expect(options).toMatchObject({ redirect: true, callback_url: CB, webview_intent: true });
    expect(html).not.toMatch(/handler/);
  });
  test('says "Test payment, no real money", and reports closed / failed / not loaded', () => {
    expect(options.description).toBe(RAZORPAY_NOTICE);
    expect(html).toContain(RAZORPAY_NOTICE);
    expect(html).toMatch(/ondismiss:function\(\)\{send\(\{type:'closed'\}\);\}/);
    expect(html).toMatch(/r\.on\('payment\.failed'/);
    expect(html).toMatch(/onerror="send\(\{type:'load_failed'\}\)"/);
    expect(html).toMatch(/typeof Razorpay!=='function'\)\{send\(\{type:'load_failed'\}\)/);
  });
  test('nothing in the values can close the script', () => {
    const evil = checkoutHtml({ ...(START as RzpStart), razorpay_order_id: 'order_</script><script>alert(1)' }, CB);
    expect(evil).not.toContain('</script><script>alert');
    expect(evil.match(/<\/script>/g)).toHaveLength(3);
  });
  test('the callback page is on our API', () => {
    expect(returnUrl('https://x.test/')).toBe('https://x.test/payments/razorpay/return');
    expect(returnUrl('http://localhost:8000')).toBe('http://localhost:8000/payments/razorpay/return');
  });
});

describe('messages from the WebView are untrusted', () => {
  const msg = (m: unknown) => JSON.stringify(m);
  test('a paid message for THIS order with the exact shapes', () => {
    expect(parseCheckoutMessage(msg({ type: 'paid', ...IDS }), 'order_Rz0001')).toEqual({ kind: 'paid', ids: IDS });
  });
  test('only the three values pass on, never anything else the page put in', () => {
    const ev = parseCheckoutMessage(msg({ type: 'paid', ...IDS, amount: 1, user_id: 'x' }), 'order_Rz0001');
    expect(ev).toEqual({ kind: 'paid', ids: IDS });
  });
  test.each([
    ['another order', { ...IDS, razorpay_order_id: 'order_Other1' }],
    ['a simulated payment id', { ...IDS, razorpay_payment_id: 'pay_TEST_abc' }],
    ['an upper-case signature', { ...IDS, razorpay_signature: 'A'.repeat(64) }],
    ['a short signature', { ...IDS, razorpay_signature: 'a'.repeat(63) }],
    ['a number', { ...IDS, razorpay_payment_id: 12345 }],
    ['a missing value', { razorpay_order_id: IDS.razorpay_order_id, razorpay_payment_id: IDS.razorpay_payment_id }],
  ])('paid but %s → error, never paid', (_n, ids) => {
    expect(parseCheckoutMessage(msg({ type: 'paid', ...ids }), 'order_Rz0001')).toEqual({ kind: 'error' });
  });
  test('closed, failed, not loaded', () => {
    expect(parseCheckoutMessage(msg({ type: 'closed' }), 'order_Rz0001')).toEqual({ kind: 'closed' });
    expect(parseCheckoutMessage(msg({ type: 'failed', razorpay_order_id: null }), 'order_Rz0001')).toEqual({ kind: 'failed' });
    expect(parseCheckoutMessage(msg({ type: 'failed', razorpay_order_id: 'order_Rz0001' }), 'order_Rz0001')).toEqual({ kind: 'failed' });
    expect(parseCheckoutMessage(msg({ type: 'failed', razorpay_order_id: 'order_Other1' }), 'order_Rz0001')).toEqual({ kind: 'error' });
    expect(parseCheckoutMessage(msg({ type: 'load_failed' }), 'order_Rz0001')).toEqual({ kind: 'load_failed' });
    expect(parseCheckoutMessage(msg({ type: 'error' }), 'order_Rz0001')).toEqual({ kind: 'error' });
  });
  test.each([['not JSON', '{oops'], ['an array', '[1]'], ['null', 'null'], ['a number', 5], ['unknown type', msg({ type: 'hello' })], ['huge', 'x'.repeat(3000)]])(
    'ignored: %s',
    (_n, raw) => {
      expect(parseCheckoutMessage(raw, 'order_Rz0001')).toBeNull();
    },
  );
});

describe('where the checkout may go', () => {
  test.each([
    'about:blank',
    PAGE_BASE_URL,
    'https://checkout.razorpay.com/v1/checkout.js',
    'https://api.razorpay.com/v1/payments/x/authenticate',
    'https://razorpay.com/',
    CB,
    CB + '?x=1',
  ])('loads %s', (url) => {
    expect(urlDecision(url, CB)).toBe('load');
  });
  test.each([
    'https://evil.test/',
    'https://api.razorpay.com.evil.test/',
    'https://evilrazorpay.com/',
    'https://evil.test/?u=https://api.razorpay.com/',
    'https://api.razorpay.com@evil.test/',
    'http://api.razorpay.com/',
    CB + '-evil',
    'https://api.example.test/payments/razorpay/verify',
    'javascript:alert(1)',
    'file:///data/x',
    'data:text/html,hi',
    'tel:123',
    'market://details?id=x',
    'intent://x#Intent;scheme=https;end',
    'content://x',
  ])('blocks %s', (url) => {
    expect(urlDecision(url, CB)).toBe('block');
  });
  test.each(['upi://pay?pa=x@y', 'tez://upi/pay?pa=x', 'phonepe://pay?pa=x', 'paytmmp://pay?pa=x', 'intent://pay?pa=x#Intent;scheme=upi;package=com.x;end'])(
    'hands %s to a UPI app',
    (url) => {
      expect(urlDecision(url, CB)).toBe('external');
    },
  );
  test('intent: links become the UPI app link Linking can open, and only for UPI schemes', () => {
    expect(intentToUrl('intent://pay?pa=x@y&am=1#Intent;scheme=upi;package=com.x;end')).toBe('upi://pay?pa=x@y&am=1');
    expect(intentToUrl('intent://pay#Intent;package=com.x;scheme=phonepe;end')).toBe('phonepe://pay');
    expect(intentToUrl('intent://x#Intent;scheme=https;end')).toBeNull();
    expect(intentToUrl('intent://x#Intent;scheme=upi-evil;end')).toBeNull();
    expect(intentToUrl('upi://pay')).toBeNull();
  });
});

describe('the server calls', () => {
  test('cart start sends the cart id and nothing else (never an amount)', async () => {
    const { request, sent } = fakeRequest(ok(START));
    expect(await startCartCheckout(request, 'c1')).toEqual({ ok: true, start: START });
    expect(sent).toEqual([{ path: '/payments/razorpay/start', options: { method: 'POST', body: { cart_id: 'c1' } } }]);
  });
  test('a start answer with a live key never opens a checkout', async () => {
    const { request } = fakeRequest(ok({ ...START, key_id: LIVE }));
    expect(await startCartCheckout(request, 'c1')).toMatchObject({ ok: false, kind: 'error' });
  });
  test('a changed cart, a switched-off server, no connection', async () => {
    expect(await startCartCheckout(fakeRequest(http(409, { status: 'quote_changed' })).request, 'c1')).toMatchObject({ ok: false, kind: 'changed' });
    expect(await startCartCheckout(fakeRequest(http(404, { detail: 'Not Found' })).request, 'c1')).toMatchObject({ ok: false, kind: 'error', message: expect.stringMatching(/not available/) });
    expect(await startCartCheckout(fakeRequest(http(503, { status: 'payment_unavailable' })).request, 'c1')).toMatchObject({ ok: false, message: expect.stringMatching(/Nothing was charged/) });
    expect(await startCartCheckout(fakeRequest(offline).request, 'c1')).toEqual({ ok: false, kind: 'error', message: 'No connection.' });
  });
  test('top-up start sends {amount} only, and its refusals are the app’s own words', async () => {
    const { request, sent } = fakeRequest(ok({ ...START, amount: 50000, amount_rupees: 500 }));
    await startTopupCheckout(request, 500);
    expect(sent).toEqual([{ path: '/wallet/razorpay/start', options: { method: 'POST', body: { amount: 500 } } }]);
    expect(await startTopupCheckout(fakeRequest(http(409, { status: 'wallet_limit', max_balance: 10000 })).request, 500)).toMatchObject({ message: expect.stringMatching(/above ₹10000/) });
    const limit = await startTopupCheckout(fakeRequest(http(429, { status: 'topup_limit' })).request, 500);
    expect(limit).toMatchObject({ ok: false, message: expect.stringMatching(/today/) });
    expect(JSON.stringify(limit)).not.toMatch(/top-ups left today/);
  });

  test('cart verify sends exactly the three values (no amount) and paid comes only from the server', async () => {
    const paid = { status: 'ok', grand_total: 417, orders: [{ order_id: 'o1', order_number: 'DW1', restaurant: 'R', branch_label: 'B', status: 'placed', total: 417 }] };
    const { request, sent } = fakeRequest(ok(paid));
    expect(await verifyCart(request, IDS)).toEqual({ kind: 'paid', orders: paid.orders, grandTotal: 417 });
    expect(sent).toEqual([{ path: '/payments/razorpay/verify', options: { method: 'POST', body: IDS } }]);
    expect(await verifyCart(fakeRequest(ok({ ...paid, status: 'already_paid' })).request, IDS)).toMatchObject({ kind: 'paid' });
    expect(await verifyCart(fakeRequest(ok({ ...paid, orders: [] })).request, IDS)).toMatchObject({ kind: 'error' });
    expect(await verifyCart(fakeRequest(ok({ ...paid, grand_total: '417' })).request, IDS)).toMatchObject({ kind: 'error' });
  });
  test.each([
    ['payment_mismatch', 422, 'error', /didn't match.*nothing was marked paid/],
    ['payment_failed', 402, 'error', /didn't go through/],
    ['bad_signature', 422, 'error', /could not be verified/],
    ['payment_conflict', 409, 'error', /different payment/],
    ['not_found', 404, 'error', /couldn't find/],
    ['payment_pending', 409, 'retry', /still being confirmed/],
    ['payment_unavailable', 503, 'retry', /Check again/],
  ])('cart verify %s → %s', async (status, code, kind, words) => {
    const r = await verifyCart(fakeRequest(http(code as number, { status, message: 'TOOL TEXT' })).request, IDS);
    expect(r.kind).toBe(kind);
    expect((r as { message: string }).message).toMatch(words as RegExp);
    expect((r as { message: string }).message).not.toContain('TOOL TEXT');
  });
  test('a status the app does not know: its own words, never the server text (api.ts would pass a tool message through)', async () => {
    const odd = http(409, { status: 'something_new', message: 'TOOL TEXT' });
    const odd2 = { ...odd, message: 'TOOL TEXT' } as ApiResult<unknown>;
    for (const r of [await verifyCart(fakeRequest(odd2).request, IDS), await verifyTopup(fakeRequest(odd2).request, IDS)]) {
      expect(r.kind).toBe('error');
      expect((r as { message: string }).message).toBe("That didn't work, so nothing was marked paid. You can try again.");
    }
    for (const s of [await startCartCheckout(fakeRequest(odd2).request, 'c1'), await startTopupCheckout(fakeRequest(odd2).request, 500)]) {
      expect(s).toEqual({ ok: false, kind: 'error', message: "That didn't work. Nothing was charged. Please try again." });
    }
  });
  test('no answer at verify means "check again" with the same values, never "failed"', async () => {
    expect(await verifyCart(fakeRequest(offline).request, IDS)).toMatchObject({ kind: 'retry' });
  });
  test('a cart that changed while paying: no order, the server’s refund numbers', async () => {
    const r = await verifyCart(fakeRequest(http(409, { status: 'needs_refund', amount: 417, refunded_to_wallet: true, balance: 1417 })).request, IDS);
    expect(r).toEqual({ kind: 'refund', message: expect.stringMatching(/no order was placed. The ₹417 was added to your test wallet \(now ₹1417\)/) });
    const vague = await verifyCart(fakeRequest(http(409, { status: 'needs_refund', amount: 417, refunded_to_wallet: false })).request, IDS);
    expect(vague).toMatchObject({ kind: 'refund' });
    expect((vague as { message: string }).message).not.toMatch(/₹/);
  });
  test('top-up verify: the server’s amount and balance; a full wallet adds nothing', async () => {
    const { request, sent } = fakeRequest(ok({ status: 'ok', amount: 500, balance: 1500 }));
    expect(await verifyTopup(request, IDS)).toEqual({ kind: 'added', amount: 500, balance: 1500 });
    expect(sent).toEqual([{ path: '/wallet/razorpay/verify', options: { method: 'POST', body: IDS } }]);
    expect(await verifyTopup(fakeRequest(ok({ status: 'already_paid', amount: 500, balance: 1500 })).request, IDS)).toMatchObject({ kind: 'added' });
    expect(await verifyTopup(fakeRequest(ok({ status: 'ok', amount: 500 })).request, IDS)).toMatchObject({ kind: 'error' });
    expect(await verifyTopup(fakeRequest(http(409, { status: 'wallet_limit' })).request, IDS)).toMatchObject({ kind: 'error', message: expect.stringMatching(/nothing was added/) });
    expect(await verifyTopup(fakeRequest(http(409, { status: 'payment_pending' })).request, IDS)).toMatchObject({ kind: 'retry' });
  });
  test('the user-facing words say nothing was charged when the checkout ends without a payment', () => {
    expect(CHECKOUT_MESSAGES.closed).toBe('Payment cancelled. Nothing was charged.');
    expect(CHECKOUT_MESSAGES.failed).toMatch(/Nothing was charged/);
    expect(CHECKOUT_MESSAGES.load_failed).toMatch(/Nothing was charged/);
  });
});
