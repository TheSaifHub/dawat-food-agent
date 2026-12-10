// The test wallet (W3-W5, D-104). TEST MONEY ONLY. The words "Test wallet. No real money." go on every wallet surface.
//
// The rules (money and consent, so tested hard in __tests__/wallet-data.test.ts):
//  - The balance and every figure come from the server. The app adds nothing up, derives no balance and no refund: it
//    shows what GET /wallet, /payments/wallet, /wallet/topup/verify and /orders/{id}/cancel answered.
//  - The app NEVER sends an amount except the one a user chose for a top-up (a whole number of rupees; the server checks
//    the range and stores it). /wallet/topup/verify, /payments/wallet and cancel carry no amount at all.
//  - A top-up credits only after the simulator said "paid" and /wallet/topup/verify answered ok. Nothing is "added" in
//    the app before that.
//  - The Add money amounts are fixed choices (no free text), so a malformed amount cannot be typed.
//  - The words shown are the app's own, never a tool's message (those are written for Dawat AI).

import type { Request, Instrument } from './payments';
import { simulateBody } from './payments';

export const WALLET_LABEL = 'Test wallet. No real money.';

export type TxnKind = 'topup' | 'order_payment' | 'refund' | 'demo_credit' | 'adjustment';
export type Txn = { txn_id: string; amount: number; kind: TxnKind; balance_after: number; created_at: string };
export type WalletView = {
  status: string;
  balance: number;
  label: string;
  min_topup: number;
  max_topup: number;
  max_balance: number;
  topups_left_today: number;
  topups_per_day: number;
  transactions: Txn[];
};

/** What a ledger row is called. Unknown kinds never show a raw code name. */
export const KIND_LABELS: Record<TxnKind, string> = {
  topup: 'Added money',
  order_payment: 'Paid for an order',
  refund: 'Refund for a cancelled order',
  demo_credit: 'Starter test credit',
  adjustment: 'Adjustment',
};
export const kindLabel = (k: string): string => (k in KIND_LABELS ? KIND_LABELS[k as TxnKind] : 'Wallet entry');

/** "+₹200" / "-₹408": the sign comes from the server's signed amount. Written like every other rupee figure in the app (no commas). */
export function signedRupees(amount: number): string {
  const abs = Math.abs(amount);
  return amount < 0 ? `-₹${abs}` : `+₹${abs}`;
}

/** The same amount for a screen reader: "plus ₹200" / "minus ₹408". */
export const spokenRupees = (amount: number): string => (amount < 0 ? `minus ₹${Math.abs(amount)}` : `plus ₹${amount}`);

/** "10 Dec, 10:30 am" from the server's timestamp, or '' if it cannot be read (never a made-up date). */
export function whenLabel(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const day = d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
  const time = d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
  return `${day}, ${time}`;
}

/** The fixed top-up choices shown as chips. The server still checks the range; these only cannot be typed wrong. */
export const TOPUP_AMOUNTS: readonly number[] = [100, 200, 500, 1000, 2000, 5000];

/** Which choices to offer: inside the server's range, and not above the room left in the wallet (display help only; the server refuses too). */
export function offeredAmounts(w: Pick<WalletView, 'balance' | 'min_topup' | 'max_topup' | 'max_balance'>): number[] {
  return TOPUP_AMOUNTS.filter((a) => a >= w.min_topup && a <= w.max_topup && w.balance + a <= w.max_balance);
}

type Body = { status?: string; message?: string } & Record<string, unknown>;
const bodyOf = (r: { ok: boolean; data?: unknown; kind?: string }): Body => ((r.ok || r.kind === 'http' ? r.data : null) ?? {}) as Body;

/** True only for a well-formed GET /wallet answer. Anything else is "not loaded", never a made-up zero balance or an empty history. */
export function isWalletView(d: unknown): d is WalletView {
  const w = d as Partial<WalletView> | null | undefined;
  return !!w && w.status === 'ok' && Number.isInteger(w.balance) && Array.isArray(w.transactions);
}

export type LoadResult = { ok: true; wallet: WalletView } | { ok: false; message: string };

/** GET /wallet. Anything that is not a well-formed answer is a failure, never a made-up zero balance. */
export async function loadWallet(request: Request, limit = 20): Promise<LoadResult> {
  const unreadable: LoadResult = { ok: false, message: "The wallet didn't load. Please try again." };
  try {
    const r = await request<WalletView>(`/wallet?limit=${limit}`);
    if (!r || !r.ok) return r && !r.ok ? { ok: false, message: r.message } : unreadable;
    return isWalletView(r.data) ? { ok: true, wallet: r.data } : unreadable;
  } catch {
    return unreadable; // never leave a screen waiting on a wallet that threw
  }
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

const DECLINED = "The test payment didn't go through. Nothing was charged and nothing was added. You can try again.";

/** One tap on Add: simulate, and only if that paid, verify. The verify body is exactly the three gateway values. */
export async function payTopup(request: Request, start: TopupStart, instrument: Instrument): Promise<TopupResult> {
  const sim = await request<{ status: string; razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }>('/wallet/topup/simulate', {
    method: 'POST',
    body: simulateBody(start, instrument, 'success'),
  });
  if (!sim.ok) {
    if (sim.kind !== 'http') return { kind: 'error', message: sim.message };
    if (sim.status === 402) return { kind: 'declined', message: DECLINED };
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

// ---- Pay a cart from the wallet --------------------------------------------------------------------------------------

export type WalletPaid = { order_id: string; order_number: string; restaurant: string; branch_label: string; status: string; total: number };
export type WalletPayResult =
  | { kind: 'paid'; orders: WalletPaid[]; grandTotal: number; balance: number }
  | { kind: 'short'; balance: number; shortfall: number; suggested: number | null; message: string }
  | { kind: 'changed'; message: string }
  | { kind: 'error'; message: string };

/** One tap on "Pay from wallet". The body is {cart_id, quote_id}: never an amount. */
export async function payFromWallet(request: Request, cartId: string, quoteId: string): Promise<WalletPayResult> {
  const r = await request<{ status: string; orders?: WalletPaid[]; grand_total?: number; balance?: number }>('/payments/wallet', {
    method: 'POST',
    body: { cart_id: cartId, quote_id: quoteId },
  });
  if (r.ok) {
    const d = r.data;
    if ((d.status === 'ok' || d.status === 'already_placed') && d.orders && d.orders.length > 0 && typeof d.grand_total === 'number')
      return { kind: 'paid', orders: d.orders, grandTotal: d.grand_total, balance: typeof d.balance === 'number' ? d.balance : NaN };
    return { kind: 'error', message: "That didn't work. Please try again." };
  }
  if (r.kind !== 'http') return { kind: 'error', message: `${r.message} Check Orders before trying again: the order may have been placed.` };
  const b = bodyOf(r) as Body & { balance?: number; shortfall?: number; suggested_topup?: number | null };
  if (b.status === 'insufficient_balance' && typeof b.balance === 'number' && typeof b.shortfall === 'number')
    return {
      kind: 'short',
      balance: b.balance,
      shortfall: b.shortfall,
      suggested: typeof b.suggested_topup === 'number' ? b.suggested_topup : null,
      message: `The test wallet has ₹${b.balance}, which is ₹${b.shortfall} short. Nothing was charged and nothing was ordered.`,
    };
  if (b.status === 'stale_quote' || b.status === 'quote_changed' || b.status === 'not_confirmed' || b.status === 'not_found')
    return { kind: 'changed', message: 'Your cart changed. Please check it and confirm again. Nothing was charged.' };
  return { kind: 'error', message: r.message };
}

// ---- Cancel an order --------------------------------------------------------------------------------------------------

export type CancelResult =
  | { kind: 'cancelled'; refund: number; balance: number; repeat: boolean }
  | { kind: 'too_late'; message: string }
  | { kind: 'error'; message: string };

/**
 * The cancel button shows only while the order is Placed or Confirmed, paid, real (not a sample), and, when the server sent
 * `cancellable_for_s`, while that window is still open (a status can lag the clock by a moment). The server decides again.
 */
export function canCancel(o: { order_status: string; payment_status: string; is_sample: boolean; cancellable_for_s?: number | null }): boolean {
  if (o.cancellable_for_s !== undefined && !(typeof o.cancellable_for_s === 'number' && o.cancellable_for_s > 0)) return false;
  return !o.is_sample && o.payment_status === 'paid' && (o.order_status === 'placed' || o.order_status === 'confirmed');
}

/** POST /orders/{id}/cancel: no body. The refund shown is the number the server returned. */
export async function cancelOrder(request: Request, orderId: string): Promise<CancelResult> {
  const r = await request<{ status: string; refund?: number; balance?: number; repeat?: boolean }>(`/orders/${encodeURIComponent(orderId)}/cancel`, { method: 'POST' });
  if (r.ok) {
    const d = r.data;
    if (d.status === 'ok' && Number.isInteger(d.refund) && Number.isInteger(d.balance))
      return { kind: 'cancelled', refund: d.refund as number, balance: d.balance as number, repeat: d.repeat === true };
    return { kind: 'error', message: "That didn't work. Please try again." };
  }
  if (r.kind !== 'http') return { kind: 'error', message: `${r.message} Check the order before trying again.` };
  const b = bodyOf(r);
  if (r.status === 409 && b.status === 'not_cancellable')
    return { kind: 'too_late', message: 'This order can no longer be cancelled. Nothing was changed.' };
  if (r.status === 404) return { kind: 'error', message: "We couldn't find that order." };
  return { kind: 'error', message: r.message };
}
