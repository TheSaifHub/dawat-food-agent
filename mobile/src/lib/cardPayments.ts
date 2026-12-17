// Card / UPI test payments and wallet top-ups (D-061, D-062, W3). NOT part of the v1 release: v1 ships wallet-only, so this module
// is only ever pulled in by an inline `__DEV__ ?` require (payment screen, Add money). The release scan fails if any of its
// strings (fixed test cards, success@razorpay, "Simulate failed payment", the top-up routes) is found in a release bundle.
// Razorpay checkout (W7) will replace it and arrive by EAS Update.
//
// The rules (money and consent, so tested hard in __tests__/payment.test.tsx and wallet-data.test.ts):
//  - The app NEVER sends an amount to pay: /payments/start takes the cart id; /payments/verify only the gateway's three values.
//  - Only the fixed test values can be chosen (INSTRUMENTS). There is no text field, so a real card number cannot be typed.
//  - A top-up credits only after the simulator said "paid" and /wallet/topup/verify answered ok.

import type { ApiResult } from './api';
import type { Request, Start, PaidOrder } from './payments';

type Body = { status?: string; message?: string; amount?: number } & Record<string, unknown>;
const bodyOf = (r: ApiResult<unknown>): Body => ((r.ok || r.kind === 'http' ? r.data : null) ?? {}) as Body;

export type Method = 'card' | 'upi';
export type Instrument = { id: string; method: Method; label: string; hint: string; value: string; alwaysFails: boolean };

/** The only values the simulated gateway accepts. Anything else is refused by the server and cannot be chosen here. */
export const INSTRUMENTS: readonly Instrument[] = [
  { id: 'visa', method: 'card', label: 'Visa test card', hint: 'ending 1111', value: '4111 1111 1111 1111', alwaysFails: false },
  { id: 'mastercard', method: 'card', label: 'Mastercard test card', hint: 'ending 4444', value: '5555 5555 5555 4444', alwaysFails: false },
  { id: 'declined', method: 'card', label: 'Test card that is always declined', hint: 'ending 0002', value: '4000 0000 0000 0002', alwaysFails: true },
  { id: 'upi-ok', method: 'upi', label: 'Test UPI id', hint: 'success@razorpay', value: 'success@razorpay', alwaysFails: false },
  { id: 'upi-fail', method: 'upi', label: 'Test UPI id that always fails', hint: 'failure@razorpay', value: 'failure@razorpay', alwaysFails: true },
];

export type PayResult =
  | { kind: 'paid'; orders: PaidOrder[]; grandTotal: number }
  | { kind: 'declined'; message: string }
  | { kind: 'retry'; message: string }
  | { kind: 'refund'; message: string }
  | { kind: 'error'; message: string };

const DECLINED = "The test payment didn't go through. Nothing was charged and no order was placed. You can try again.";

/** The simulate body: exactly these fields. Card: the card number only. UPI: the UPI id only. Never an amount. */
export function simulateBody(start: Pick<Start, 'razorpay_order_id'>, instrument: Instrument, outcome: 'success' | 'failure') {
  return {
    razorpay_order_id: start.razorpay_order_id,
    outcome,
    method: instrument.method,
    ...(instrument.method === 'card' ? { card_number: instrument.value } : { upi_id: instrument.value }),
  };
}

/** One tap on Pay (or on Simulate failed payment): simulate, and only if that paid, verify. */
export async function payAndVerify(request: Request, start: Start, instrument: Instrument, outcome: 'success' | 'failure'): Promise<PayResult> {
  const sim = await request<{ status: string; razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }>('/payments/simulate', {
    method: 'POST',
    body: simulateBody(start, instrument, outcome),
  });
  if (!sim.ok) {
    if (sim.kind !== 'http') return { kind: 'error', message: sim.message };
    if (sim.status === 402) return { kind: 'declined', message: DECLINED };
    if (sim.status === 422) return { kind: 'error', message: "That payment couldn't be started. Please go back and try again." };
    return { kind: 'error', message: sim.message };
  }
  const p = sim.data;
  if (p.status !== 'ok' || !p.razorpay_order_id || !p.razorpay_payment_id || !p.razorpay_signature)
    return { kind: 'error', message: "That didn't work. Please try again." };

  const ver = await request<{ status: string; orders?: PaidOrder[]; grand_total?: number }>('/payments/verify', {
    method: 'POST',
    body: { razorpay_order_id: p.razorpay_order_id, razorpay_payment_id: p.razorpay_payment_id, razorpay_signature: p.razorpay_signature },
  });
  if (ver.ok) {
    const d = ver.data;
    if ((d.status === 'ok' || d.status === 'already_paid') && d.orders && d.orders.length > 0 && typeof d.grand_total === 'number')
      return { kind: 'paid', orders: d.orders, grandTotal: d.grand_total };
    return { kind: 'error', message: "That didn't work. Please try again." };
  }
  if (ver.kind !== 'http') return { kind: 'retry', message: `${ver.message} Your test payment may have gone through: tap Pay again to finish.` };
  const b = bodyOf(ver);
  if (ver.status === 409 && b.status === 'needs_refund') {
    const amount = typeof b.amount === 'number' ? ` of ₹${b.amount}` : '';
    return { kind: 'refund', message: `Your cart or a price changed while you were paying, so no order was placed. The test payment${amount} is refunded (simulated). Please check your cart.` };
  }
  if (ver.status === 422 && b.status === 'bad_signature')
    return { kind: 'retry', message: "The payment couldn't be confirmed, so no order was placed. Nothing is owed. You can pay again." };
  if (ver.status === 409 && b.status === 'payment_conflict')
    return { kind: 'error', message: 'A different payment is already recorded for this order. Please check your orders.' };
  if (ver.status === 503) return { kind: 'retry', message: 'Payments are busy right now. Nothing was ordered. Please try again in a moment.' };
  return { kind: 'error', message: ver.message };
}

// ---- Add money ----------------------------------------------------------------------------------------------------

export type TopupStart = { razorpay_order_id: string; amount_rupees: number; gateway: string };
export type TopupStartResult = { ok: true; start: TopupStart } | { ok: false; kind: 'limit' | 'full' | 'unavailable' | 'error'; message: string };

/** Opens a top-up for the amount the user chose. The body is {amount} and nothing else. */
export async function startTopup(request: Request, amount: number): Promise<TopupStartResult> {
  const r = await request<TopupStart & { status: string }>('/wallet/topup/start', { method: 'POST', body: { amount } });
  if (r.ok && r.data.status === 'ok' && r.data.razorpay_order_id && Number.isInteger(r.data.amount_rupees)) return { ok: true, start: r.data };
  if (!r.ok && r.kind !== 'http') return { ok: false, kind: 'error', message: r.message };
  const b = bodyOf(r);
  if (b.status === 'topup_limit') return { ok: false, kind: 'limit', message: `You can add money to the test wallet ${typeof b.per_day === 'number' ? b.per_day : 5} times a day. Try again tomorrow.` };
  if (b.status === 'wallet_limit') return { ok: false, kind: 'full', message: `The test wallet holds at most ₹${typeof b.max_balance === 'number' ? b.max_balance : 10000}, so that amount does not fit. Nothing was charged.` };
  if (b.status === 'payments_not_configured' || b.status === 'payment_unavailable')
    return { ok: false, kind: 'unavailable', message: 'Payments are not available right now. Nothing was charged. Please try again later.' };
  if (b.status === 'invalid_amount' || r.status === 422) return { ok: false, kind: 'error', message: 'Please pick one of the amounts shown.' };
  return { ok: false, kind: 'error', message: r.ok ? "That didn't work. Please try again." : r.message };
}

export type TopupResult =
  | { kind: 'added'; amount: number; balance: number }
  | { kind: 'declined'; message: string }
  | { kind: 'retry'; message: string }
  | { kind: 'full'; message: string }
  | { kind: 'error'; message: string };

const TOPUP_DECLINED = "The test payment didn't go through. Nothing was charged and nothing was added. You can try again.";

/** One tap on Add: simulate, and only if that paid, verify. The verify body is exactly the three gateway values. */
export async function payTopup(request: Request, start: TopupStart, instrument: Instrument): Promise<TopupResult> {
  const sim = await request<{ status: string; razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }>('/wallet/topup/simulate', {
    method: 'POST',
    body: simulateBody(start, instrument, 'success'),
  });
  if (!sim.ok) {
    if (sim.kind !== 'http') return { kind: 'error', message: sim.message };
    if (sim.status === 402) return { kind: 'declined', message: TOPUP_DECLINED };
    if (sim.status === 422) return { kind: 'error', message: "That payment couldn't be started. Please close this and try again." };
    return { kind: 'error', message: sim.message };
  }
  const p = sim.data;
  if (p.status !== 'ok' || !p.razorpay_order_id || !p.razorpay_payment_id || !p.razorpay_signature)
    return { kind: 'error', message: "That didn't work. Please try again." };

  const ver = await request<{ status: string; amount?: number; balance?: number }>('/wallet/topup/verify', {
    method: 'POST',
    body: { razorpay_order_id: p.razorpay_order_id, razorpay_payment_id: p.razorpay_payment_id, razorpay_signature: p.razorpay_signature },
  });
  if (ver.ok) {
    const d = ver.data;
    if ((d.status === 'ok' || d.status === 'already_paid') && Number.isInteger(d.amount) && Number.isInteger(d.balance))
      return { kind: 'added', amount: d.amount as number, balance: d.balance as number };
    return { kind: 'error', message: "That didn't work. Please try again." };
  }
  if (ver.kind !== 'http') return { kind: 'retry', message: `${ver.message} Your test payment may have gone through: check your balance before trying again.` };
  const b = bodyOf(ver);
  if (ver.status === 409 && b.status === 'wallet_limit')
    return { kind: 'full', message: 'The test wallet was already full, so nothing was added. This was a test payment: no real money moved.' };
  if (ver.status === 422 && b.status === 'bad_signature')
    return { kind: 'retry', message: "The payment couldn't be confirmed, so nothing was added. You can try again." };
  if (ver.status === 409) return { kind: 'error', message: 'A different payment is already recorded for this top-up. Please check your balance.' };
  if (ver.status === 503) return { kind: 'retry', message: 'Payments are busy right now. Nothing was added. Please try again in a moment.' };
  return { kind: 'error', message: ver.message };
}

