// Simulated test payments (D-061, D-062). No real money, no real card.
//
// The rules (money and consent, so tested hard in __tests__/payment.test.tsx):
//  - The app NEVER sends an amount. /payments/start takes the cart id and answers with the amount the server
//    computed; that is the only figure ever shown. /payments/verify takes only the three values the gateway returned.
//  - Only the fixed test values of docs/API_CONTRACT.md can be chosen (INSTRUMENTS below). There is no text field, so a
//    real card number cannot be typed, stored or sent. No expiry, no CVV, nothing about the instrument is kept.
//  - "Pay" asks for a successful test payment, "Simulate failed payment" for a failed one, with the same instrument.
//  - /payments/verify is called only after the simulator said "paid", and with exactly what it returned. A declined
//    payment creates no order and changes nothing: the cart stays confirmed and the user can try again.
//  - The words shown are the app's own, never a tool's message (those are written for Dawat AI).

import type { ApiResult } from './api';

export const TEST_NOTICE = 'Test payment (simulated). No real money.';

export type Request = <T>(path: string, options?: { method?: 'GET' | 'POST' | 'PUT' | 'DELETE'; body?: unknown }) => Promise<ApiResult<T>>;

/** `razorpay` (v1.1 feature 6) is present (true) only when the server offers "Pay with Razorpay". */
export type Start = { razorpay_order_id: string; amount_rupees: number; gateway: string; cart_id: string; quote_id: string; razorpay?: boolean };
export type PaidOrder = { order_id: string; order_number: string; restaurant: string; branch_label: string; status: string; total: number };

export type StartResult = { ok: true; start: Start } | { ok: false; kind: 'changed' | 'unavailable' | 'error'; message: string };

type Body = { status?: string; message?: string; amount?: number } & Record<string, unknown>;
const bodyOf = (r: ApiResult<unknown>): Body => ((r.ok || r.kind === 'http' ? r.data : null) ?? {}) as Body;

/** Opens the payment for the confirmed cart. Sends the cart id and nothing else. */
export async function startPayment(request: Request, cartId: string): Promise<StartResult> {
  const r = await request<Start & { status: string }>('/payments/start', { method: 'POST', body: { cart_id: cartId } });
  if (r.ok && r.data.status === 'ok' && r.data.razorpay_order_id && Number.isInteger(r.data.amount_rupees)) return { ok: true, start: r.data };
  if (!r.ok && r.kind !== 'http') return { ok: false, kind: 'error', message: r.message };
  const b = bodyOf(r);
  if (b.status === 'not_confirmed' || b.status === 'quote_changed')
    return { ok: false, kind: 'changed', message: 'Your cart changed. Please check it and confirm again.' };
  if (b.status === 'not_found') return { ok: false, kind: 'changed', message: "We couldn't find that cart. Please check your cart." };
  if (b.status === 'payments_not_configured' || b.status === 'payment_unavailable')
    return { ok: false, kind: 'unavailable', message: 'Payments are not available right now. Nothing was charged. Please try again later.' };
  return { ok: false, kind: 'error', message: r.ok ? "That didn't work. Please try again." : r.message };
}
