import type { ApiResult } from '@/lib/api';
import { INSTRUMENTS } from '@/lib/payments';
import {
  KIND_LABELS,
  TOPUP_AMOUNTS,
  WALLET_LABEL,
  canCancel,
  cancelOrder,
  kindLabel,
  loadWallet,
  offeredAmounts,
  payFromWallet,
  payTopup,
  signedRupees,
  spokenRupees,
  startTopup,
  whenLabel,
} from '@/lib/wallet';

// A scripted stand-in for the session's request function: records every call, answers from a table.
type Call = { path: string; method: string; body: unknown };
type Reply = { status: number; body?: unknown } | 'network';
function fake(table: Record<string, Reply>) {
  const calls: Call[] = [];
  const request = async <T,>(path: string, options: { method?: string; body?: unknown } = {}): Promise<ApiResult<T>> => {
    const method = options.method ?? 'GET';
    calls.push({ path, method, body: options.body });
    const r = table[`${method} ${path.split('?')[0]}`];
    if (!r || r === 'network') return { ok: false, kind: 'network', status: 0, data: null, message: "Can't reach Dawat right now. Check your connection and try again." };
    if (r.status < 300) return { ok: true, status: r.status, data: r.body as T };
    return { ok: false, kind: 'http', status: r.status, data: r.body ?? null, message: (r.body as { message?: string } | undefined)?.message ?? 'x' };
  };
  return { calls, request };
}

const VIEW = {
  status: 'ok', balance: 1000, label: WALLET_LABEL, min_topup: 100, max_topup: 5000, max_balance: 10000, topups_left_today: 5, topups_per_day: 5,
  transactions: [{ txn_id: 't1', amount: 1000, kind: 'demo_credit', balance_after: 1000, created_at: '2026-12-10T05:00:00+00:00' }],
};
const SIM = { status: 'ok', razorpay_order_id: 'order_T1', razorpay_payment_id: 'pay_T1', razorpay_signature: 'f'.repeat(64) };
const START = { status: 'ok', razorpay_order_id: 'order_T1', amount_rupees: 500, gateway: 'simulated' };
const VISA = INSTRUMENTS[0];

describe('labels and formatting', () => {
  test('the wallet label is exactly the words the backend uses', () => expect(WALLET_LABEL).toBe('Test wallet. No real money.'));
  test('every ledger kind has a plain-words label, and an unknown kind never shows a code name', () => {
    expect(Object.keys(KIND_LABELS).sort()).toEqual(['adjustment', 'demo_credit', 'order_payment', 'refund', 'topup']);
    expect(kindLabel('refund')).toBe('Refund for a cancelled order');
    expect(kindLabel('something_new')).toBe('Wallet entry');
  });
  test('signed amounts take the sign from the server number', () => {
    expect(signedRupees(200)).toBe('+₹200');
    expect(signedRupees(-408)).toBe('-₹408');
    expect(signedRupees(12500)).toBe('+₹12500');
    expect(spokenRupees(200)).toBe('plus ₹200');
    expect(spokenRupees(-408)).toBe('minus ₹408');
  });
  test('offered top-up amounts stay inside the range and inside the room left in the wallet', () => {
    const w = { balance: 0, min_topup: 100, max_topup: 5000, max_balance: 10000 };
    expect(offeredAmounts(w)).toEqual([...TOPUP_AMOUNTS]);
    expect(offeredAmounts({ ...w, balance: 9000 })).toEqual([100, 200, 500, 1000]);
    expect(offeredAmounts({ ...w, balance: 10000 })).toEqual([]);
    expect(offeredAmounts({ ...w, min_topup: 500 })).toEqual([500, 1000, 2000, 5000]);
  });
  test('every fixed choice is a whole number of rupees', () => TOPUP_AMOUNTS.forEach((a) => expect(Number.isInteger(a)).toBe(true)));
});

describe('whenLabel', () => {
  test('a real timestamp gives a day and a time; an unreadable one gives nothing, never a made-up date', () => {
    expect(whenLabel('2026-12-10T05:00:00+00:00')).toMatch(/^\d{1,2} Dec, \d{1,2}:\d{2}/);
    expect(whenLabel('not a date')).toBe('');
    expect(whenLabel('')).toBe('');
  });
});

describe('loadWallet', () => {
  test('reads GET /wallet and returns the server view untouched', async () => {
    const f = fake({ 'GET /wallet': { status: 200, body: VIEW } });
    const r = await loadWallet(f.request);
    expect(r).toEqual({ ok: true, wallet: VIEW });
    expect(f.calls).toEqual([{ path: '/wallet?limit=20', method: 'GET', body: undefined }]);
  });
  test('a failed or malformed answer is a failure, never a made-up zero balance', async () => {
    expect((await loadWallet(fake({}).request)).ok).toBe(false);
    expect((await loadWallet(fake({ 'GET /wallet': { status: 200, body: { status: 'ok', balance: '12', transactions: [] } } }).request)).ok).toBe(false);
    expect((await loadWallet(fake({ 'GET /wallet': { status: 200, body: { status: 'ok', balance: 5 } } }).request)).ok).toBe(false);
    expect((await loadWallet(fake({ 'GET /wallet': { status: 500, body: { message: 'boom' } } }).request)).ok).toBe(false);
  });
});

describe('loadWallet never leaves a screen waiting', () => {
  test('a request that throws, or answers with nothing at all, is "not loaded" (never a thrown error, never a zero balance)', async () => {
    const throws = (async () => { throw new Error('boom'); }) as never;
    const nothing = (async () => undefined) as never;
    for (const req of [throws, nothing]) {
      const r = await loadWallet(req);
      expect(r).toEqual({ ok: false, message: "The wallet didn't load. Please try again." });
    }
  });
});

describe('startTopup', () => {
  test('sends {amount} and nothing else', async () => {
    const f = fake({ 'POST /wallet/topup/start': { status: 200, body: START } });
    expect(await startTopup(f.request, 500)).toEqual({ ok: true, start: START });
    expect(f.calls).toEqual([{ path: '/wallet/topup/start', method: 'POST', body: { amount: 500 } }]);
  });
  test.each([
    ['topup_limit', 429, { status: 'topup_limit', per_day: 5 }, 'limit', /5 times a day/],
    ['wallet_limit', 409, { status: 'wallet_limit', max_balance: 10000 }, 'full', /at most ₹10000/],
    ['payments_not_configured', 503, { status: 'payments_not_configured' }, 'unavailable', /not available/],
    ['payment_unavailable', 503, { status: 'payment_unavailable' }, 'unavailable', /not available/],
    ['invalid_amount', 422, { status: 'invalid_amount' }, 'error', /one of the amounts/],
  ])('%s is refused in the app\'s own words', async (_n, status, body, kind, words) => {
    const r = await startTopup(fake({ 'POST /wallet/topup/start': { status, body } }).request, 500);
    expect(r.ok).toBe(false);
    if (!r.ok) {
      expect(r.kind).toBe(kind);
      expect(r.message).toMatch(words);
    }
  });
  test('a network failure is an error with the network message', async () => {
    const r = await startTopup(fake({ 'POST /wallet/topup/start': 'network' }).request, 500);
    expect(r).toMatchObject({ ok: false, kind: 'error' });
  });
});

describe('payTopup', () => {
  const ok = { 'POST /wallet/topup/simulate': { status: 200, body: SIM }, 'POST /wallet/topup/verify': { status: 200, body: { status: 'ok', amount: 500, balance: 1500 } } };

  test('simulate then verify; verify carries exactly the three gateway values and NO amount', async () => {
    const f = fake(ok);
    expect(await payTopup(f.request, START, VISA)).toEqual({ kind: 'added', amount: 500, balance: 1500 });
    expect(f.calls.map((c) => c.path)).toEqual(['/wallet/topup/simulate', '/wallet/topup/verify']);
    expect(f.calls[0].body).toEqual({ razorpay_order_id: 'order_T1', outcome: 'success', method: 'card', card_number: VISA.value });
    expect(f.calls[1].body).toEqual({ razorpay_order_id: 'order_T1', razorpay_payment_id: 'pay_T1', razorpay_signature: 'f'.repeat(64) });
    expect(JSON.stringify(f.calls)).not.toMatch(/amount/);
  });
  test('the balance shown is the server\'s, not the old balance plus the amount', async () => {
    const f = fake({ ...ok, 'POST /wallet/topup/verify': { status: 200, body: { status: 'ok', amount: 500, balance: 777 } } });
    expect(await payTopup(f.request, START, VISA)).toMatchObject({ balance: 777 });
  });
  test('a repeat (already_paid) counts as added once, with the server numbers', async () => {
    const f = fake({ ...ok, 'POST /wallet/topup/verify': { status: 200, body: { status: 'already_paid', amount: 500, balance: 1500 } } });
    expect(await payTopup(f.request, START, VISA)).toEqual({ kind: 'added', amount: 500, balance: 1500 });
  });
  test('a declined test payment never calls verify and adds nothing', async () => {
    const f = fake({ 'POST /wallet/topup/simulate': { status: 402, body: { status: 'payment_failed' } } });
    const r = await payTopup(f.request, START, VISA);
    expect(r.kind).toBe('declined');
    expect(f.calls.map((c) => c.path)).toEqual(['/wallet/topup/simulate']);
  });
  test('a simulate answer missing a value never reaches verify', async () => {
    const f = fake({ 'POST /wallet/topup/simulate': { status: 200, body: { ...SIM, razorpay_signature: '' } } });
    expect((await payTopup(f.request, START, VISA)).kind).toBe('error');
    expect(f.calls).toHaveLength(1);
  });
  test('a verify answer without the numbers is not "added"', async () => {
    const f = fake({ ...ok, 'POST /wallet/topup/verify': { status: 200, body: { status: 'ok' } } });
    expect((await payTopup(f.request, START, VISA)).kind).toBe('error');
  });
  test('a network failure on verify says the payment may have gone through, and never claims money was added', async () => {
    const f = fake({ 'POST /wallet/topup/simulate': { status: 200, body: SIM }, 'POST /wallet/topup/verify': 'network' });
    const r = await payTopup(f.request, START, VISA);
    expect(r.kind).toBe('retry');
    if (r.kind === 'retry') expect(r.message).toMatch(/may have gone through/);
  });
  test.each([
    [422, { status: 'bad_signature' }, 'retry'],
    [409, { status: 'wallet_limit' }, 'full'],
    [409, { status: 'payment_conflict' }, 'error'],
    [503, { status: 'payment_unavailable' }, 'retry'],
  ])('verify %i %j is %s', async (status, body, kind) => {
    const f = fake({ 'POST /wallet/topup/simulate': { status: 200, body: SIM }, 'POST /wallet/topup/verify': { status, body } });
    expect((await payTopup(f.request, START, VISA)).kind).toBe(kind);
  });
  test('a UPI instrument sends the UPI id and no card number', async () => {
    const upi = INSTRUMENTS.find((i) => i.method === 'upi' && !i.alwaysFails)!;
    const f = fake(ok);
    await payTopup(f.request, START, upi);
    expect(f.calls[0].body).toEqual({ razorpay_order_id: 'order_T1', outcome: 'success', method: 'upi', upi_id: upi.value });
  });
});

describe('payFromWallet', () => {
  const PAID = { status: 'ok', orders: [{ order_id: 'o1', order_number: 'DW1', restaurant: 'R', branch_label: 'B', status: 'placed', total: 408 }], grand_total: 408, balance: 592 };
  test('sends {cart_id, quote_id} and nothing else, and shows the server balance', async () => {
    const f = fake({ 'POST /payments/wallet': { status: 200, body: PAID } });
    expect(await payFromWallet(f.request, 'c1', 'q1')).toEqual({ kind: 'paid', orders: PAID.orders, grandTotal: 408, balance: 592 });
    expect(f.calls).toEqual([{ path: '/payments/wallet', method: 'POST', body: { cart_id: 'c1', quote_id: 'q1' } }]);
  });
  test('a repeat tap (already_placed) shows the same orders', async () => {
    const f = fake({ 'POST /payments/wallet': { status: 200, body: { ...PAID, status: 'already_placed' } } });
    expect((await payFromWallet(f.request, 'c1', 'q1')).kind).toBe('paid');
  });
  test('an ok answer with no orders is not a payment', async () => {
    const f = fake({ 'POST /payments/wallet': { status: 200, body: { status: 'ok', orders: [], grand_total: 408 } } });
    expect((await payFromWallet(f.request, 'c1', 'q1')).kind).toBe('error');
  });
  test('not enough money: the server shortfall and suggested top-up are shown, nothing is claimed as paid', async () => {
    const f = fake({ 'POST /payments/wallet': { status: 409, body: { status: 'insufficient_balance', balance: 300, total: 408, shortfall: 108, suggested_topup: 200 } } });
    const r = await payFromWallet(f.request, 'c1', 'q1');
    expect(r).toMatchObject({ kind: 'short', balance: 300, shortfall: 108, suggested: 200 });
    if (r.kind === 'short') expect(r.message).toMatch(/Nothing was charged/);
  });
  test('no single top-up could cover it: suggested is null (card or UPI is the way)', async () => {
    const f = fake({ 'POST /payments/wallet': { status: 409, body: { status: 'insufficient_balance', balance: 0, total: 9000, shortfall: 9000, suggested_topup: null } } });
    expect(await payFromWallet(f.request, 'c1', 'q1')).toMatchObject({ kind: 'short', suggested: null });
  });
  test.each(['stale_quote', 'quote_changed', 'not_confirmed', 'not_found'])('%s sends the user back to the cart', async (status) => {
    const f = fake({ 'POST /payments/wallet': { status: status === 'not_found' ? 404 : 409, body: { status } } });
    expect((await payFromWallet(f.request, 'c1', 'q1')).kind).toBe('changed');
  });
  test('a network failure tells the user to check Orders before trying again', async () => {
    const r = await payFromWallet(fake({ 'POST /payments/wallet': 'network' }).request, 'c1', 'q1');
    expect(r.kind).toBe('error');
    if (r.kind === 'error') expect(r.message).toMatch(/Check Orders/);
  });
});

describe('cancelOrder and canCancel', () => {
  test('POST with no body; the refund and balance shown are the server numbers', async () => {
    const f = fake({ 'POST /orders/o1/cancel': { status: 200, body: { status: 'ok', repeat: false, refund: 408, balance: 1408 } } });
    expect(await cancelOrder(f.request, 'o1')).toEqual({ kind: 'cancelled', refund: 408, balance: 1408, repeat: false });
    expect(f.calls).toEqual([{ path: '/orders/o1/cancel', method: 'POST', body: undefined }]);
  });
  test('a repeat is flagged so the screen does not claim a second refund', async () => {
    const f = fake({ 'POST /orders/o1/cancel': { status: 200, body: { status: 'ok', repeat: true, refund: 408, balance: 1408 } } });
    expect(await cancelOrder(f.request, 'o1')).toMatchObject({ kind: 'cancelled', repeat: true });
  });
  test('too late, unknown order and no answer are each said plainly and claim no refund', async () => {
    expect(await cancelOrder(fake({ 'POST /orders/o1/cancel': { status: 409, body: { status: 'not_cancellable' } } }).request, 'o1')).toMatchObject({ kind: 'too_late' });
    expect(await cancelOrder(fake({ 'POST /orders/o1/cancel': { status: 404, body: { status: 'not_found' } } }).request, 'o1')).toMatchObject({ kind: 'error' });
    expect(await cancelOrder(fake({ 'POST /orders/o1/cancel': 'network' }).request, 'o1')).toMatchObject({ kind: 'error' });
  });
  test('an ok answer without numbers is not a cancellation', async () => {
    expect((await cancelOrder(fake({ 'POST /orders/o1/cancel': { status: 200, body: { status: 'ok' } } }).request, 'o1')).kind).toBe('error');
  });
  test('the order id is encoded into the path', async () => {
    const f = fake({});
    await cancelOrder(f.request, 'a/b?c');
    expect(f.calls[0].path).toBe('/orders/a%2Fb%3Fc/cancel');
  });
  test.each([
    ['placed', 'paid', false, true],
    ['confirmed', 'paid', false, true],
    ['preparing', 'paid', false, false],
    ['delivered', 'paid', false, false],
    ['cancelled', 'refunded', false, false],
    ['placed', 'unpaid', false, false],
    ['placed', 'paid', true, false],
  ])('canCancel(%s, %s, sample=%s) is %s', (order_status, payment_status, is_sample, expected) => {
    expect(canCancel({ order_status, payment_status, is_sample })).toBe(expected);
  });
  test.each([
    [100, true],
    [1, true],
    [0, false],
    [-5, false],
    [null, false],
    [undefined, true], // an older server that sends no window: the status alone decides (the server checks again)
  ])('the server window cancellable_for_s=%s makes canCancel %s', (cancellable_for_s, expected) => {
    expect(canCancel({ order_status: 'placed', payment_status: 'paid', is_sample: false, cancellable_for_s })).toBe(expected);
  });
  test('a window never makes a Preparing, sample or unpaid order cancellable', () => {
    expect(canCancel({ order_status: 'preparing', payment_status: 'paid', is_sample: false, cancellable_for_s: 50 })).toBe(false);
    expect(canCancel({ order_status: 'placed', payment_status: 'paid', is_sample: true, cancellable_for_s: 50 })).toBe(false);
    expect(canCancel({ order_status: 'placed', payment_status: 'unpaid', is_sample: false, cancellable_for_s: 50 })).toBe(false);
  });
});
