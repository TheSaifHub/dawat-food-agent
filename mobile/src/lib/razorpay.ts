// Razorpay checkout, TEST MODE ONLY (v1.1 feature 6, D-116). Android app only: the web app stays wallet-only, and the web bundle
// never contains this file (components/RazorpayPay.web.tsx stands in for the only module that imports it).
//
// The rules (money and consent, so tested hard in __tests__/razorpay.test.ts):
//  - The app NEVER sends a cart amount. /payments/razorpay/start takes the cart id; the amount shown and handed to checkout is
//    the one the server answered. A top-up sends only the amount the user picked from fixed chips (the server checks it again).
//  - Checkout runs Razorpay's own page (checkout.js) in a WebView with `redirect: true` and a `callback_url` on our backend, as
//    Razorpay recommends for WebViews (its `handler` is not supported there). The backend's /payments/razorpay/return page hands
//    the three values back with postMessage. Every message from the WebView is UNTRUSTED: parsed, shape-checked, and ignored
//    unless it is for the order this screen opened.
//  - Only the verify route decides: the server checks the signature AND fetches the payment from Razorpay before anything is
//    marked paid. A closed checkout, a failed payment or any odd message changes nothing.
//  - The checkout only ever opens with a Razorpay TEST key (the server refuses live keys too). "Test payment, no real money".
//  - The words shown are the app's own, never a tool's message.

import { Platform } from 'react-native';
import { API_URL } from './config';
import type { ApiResult } from './api';
import type { PaidOrder, Request } from './payments';

export const RAZORPAY_NOTICE = 'Test payment, no real money';
export const CHECKOUT_JS = 'https://checkout.razorpay.com/v1/checkout.js';
/** The page's origin inside the WebView (it is a local HTML string; nothing is loaded from this address). */
export const PAGE_BASE_URL = 'https://checkout.razorpay.com/';
export const RETURN_PATH = '/payments/razorpay/return';
export const returnUrl = (api: string = API_URL): string => api.replace(/\/+$/, '') + RETURN_PATH;
// Split so no key-shaped text sits in the bundle; check:release looks for whole keys.
const TEST_KEY = new RegExp('^rzp_' + 'test_[A-Za-z0-9]{6,40}$');

const ORDER_ID = /^order_[A-Za-z0-9]{1,40}$/;
const PAYMENT_ID = /^pay_[A-Za-z0-9]{1,40}$/;
const SIGNATURE = /^[0-9a-f]{64}$/;

/** "Pay with Razorpay" / "Add money with Razorpay" show only in the Android app and only when the server said so. */
export const razorpayOffered = (flag: unknown, os: string = Platform.OS): boolean => os === 'android' && flag === true;

export type RzpStart = { key_id: string; razorpay_order_id: string; amount: number; amount_rupees: number; currency: string };
export type Ids = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };

/** A start answer the checkout may open with: a TEST key, a Razorpay order id, a whole positive amount in INR. */
export function isRzpStart(d: unknown): d is RzpStart {
  const s = d as Partial<RzpStart> & { status?: string; gateway?: string } | null | undefined;
  return (
    !!s && s.status === 'ok' && s.gateway === 'razorpay' && typeof s.key_id === 'string' && TEST_KEY.test(s.key_id) &&
    typeof s.razorpay_order_id === 'string' && ORDER_ID.test(s.razorpay_order_id) && s.currency === 'INR' &&
    Number.isInteger(s.amount_rupees) && (s.amount_rupees as number) > 0 && s.amount === (s.amount_rupees as number) * 100
  );
}

// ---- the checkout page ---------------------------------------------------------------------------------------------------

/** The local page the WebView shows: Razorpay's checkout.js, opened for exactly the server's order and amount. */
export function checkoutHtml(start: RzpStart, callbackUrl: string = returnUrl()): string {
  const options = {
    key: start.key_id,
    order_id: start.razorpay_order_id,
    amount: start.amount,
    currency: start.currency,
    name: 'Dawat',
    description: RAZORPAY_NOTICE,
    callback_url: callbackUrl,
    redirect: true,
    webview_intent: true,
    theme: { color: '#21364B' },
  };
  const json = JSON.stringify(options).replace(/</g, '\\u003c');
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font-family:sans-serif;margin:0;padding:24px;color:#050D1A;background:#E8F6FD}</style></head><body>
<p>Opening the Razorpay test checkout. ${RAZORPAY_NOTICE}.</p>
<script>function send(m){try{window.ReactNativeWebView.postMessage(JSON.stringify(m))}catch(e){}}</script>
<script src="${CHECKOUT_JS}" onerror="send({type:'load_failed'})"></script>
<script>(function(){
if(typeof Razorpay!=='function'){send({type:'load_failed'});return;}
var o=${json};
o.modal={ondismiss:function(){send({type:'closed'});}};
var r=new Razorpay(o);
r.on('payment.failed',function(x){var e=(x&&x.error)||{};send({type:'failed',razorpay_order_id:(e.metadata&&e.metadata.order_id)||null});});
r.open();
})();</script></body></html>`;
}

export type CheckoutEvent = { kind: 'paid'; ids: Ids } | { kind: 'failed' } | { kind: 'closed' } | { kind: 'load_failed' } | { kind: 'error' };

/** A message from the WebView, for the order `orderId`. Anything unreadable is ignored (null); anything for another order is an error. */
export function parseCheckoutMessage(raw: unknown, orderId: string): CheckoutEvent | null {
  if (typeof raw !== 'string' || raw.length > 2000) return null;
  let m: Record<string, unknown>;
  try {
    const v: unknown = JSON.parse(raw);
    if (!v || typeof v !== 'object' || Array.isArray(v)) return null;
    m = v as Record<string, unknown>;
  } catch {
    return null;
  }
  switch (m.type) {
    case 'paid': {
      const o = m.razorpay_order_id, p = m.razorpay_payment_id, s = m.razorpay_signature;
      if (typeof o !== 'string' || typeof p !== 'string' || typeof s !== 'string') return { kind: 'error' };
      if (o !== orderId || !ORDER_ID.test(o) || !PAYMENT_ID.test(p) || !SIGNATURE.test(s)) return { kind: 'error' };
      return { kind: 'paid', ids: { razorpay_order_id: o, razorpay_payment_id: p, razorpay_signature: s } };
    }
    case 'failed':
      return m.razorpay_order_id != null && m.razorpay_order_id !== orderId ? { kind: 'error' } : { kind: 'failed' };
    case 'closed':
      return { kind: 'closed' };
    case 'load_failed':
      return { kind: 'load_failed' };
    case 'error':
      return { kind: 'error' };
    default:
      return null;
  }
}

// ---- where the WebView may go ------------------------------------------------------------------------------------------

/** UPI apps a test checkout may hand over to (Razorpay `webview_intent`). Everything else that is not Razorpay is blocked. */
const UPI_SCHEMES = ['upi', 'tez', 'phonepe', 'paytmmp', 'paytm', 'gpay', 'bhim', 'credpay'];
const HTTPS_HOST = /^https:\/\/([a-z0-9.-]+)(?::\d+)?(?:[/?#]|$)/i;

export type UrlDecision = 'load' | 'external' | 'block';

export function urlDecision(url: string, callbackUrl: string = returnUrl()): UrlDecision {
  if (url === 'about:blank' || url === PAGE_BASE_URL) return 'load';
  if (url === callbackUrl || url.startsWith(callbackUrl + '?')) return 'load';
  const host = HTTPS_HOST.exec(url)?.[1]?.toLowerCase();
  if (host) return host === 'razorpay.com' || host.endsWith('.razorpay.com') ? 'load' : 'block';
  const scheme = /^([a-z][a-z0-9+.-]*):/i.exec(url)?.[1]?.toLowerCase();
  if (scheme === 'intent') return intentToUrl(url) ? 'external' : 'block';
  return scheme && UPI_SCHEMES.includes(scheme) ? 'external' : 'block';
}

/** Android `intent://…#Intent;scheme=upi;…;end` → `upi://…` (Linking cannot open intent: links). null if it is not a UPI app's. */
export function intentToUrl(url: string): string | null {
  const m = /^intent:\/\/([^#]*)#Intent;(.*)$/i.exec(url);
  if (!m) return null;
  const scheme = /(?:^|;)scheme=([a-z][a-z0-9+.-]*)(?:;|$)/i.exec(m[2])?.[1]?.toLowerCase();
  return scheme && UPI_SCHEMES.includes(scheme) ? `${scheme}://${m[1]}` : null;
}

// ---- what the user reads ------------------------------------------------------------------------------------------------

export const CHECKOUT_MESSAGES = {
  closed: 'Payment cancelled. Nothing was charged.',
  failed: "The payment didn't go through. Nothing was charged. You can try again.",
  load_failed: "The Razorpay test checkout didn't open. Check that the phone is online and try again. Nothing was charged.",
  error: "Something went wrong in the checkout, so nothing was marked paid. You can try again.",
  no_app: "No UPI app could be opened on this phone. Choose another way to pay in the checkout.",
} as const;

// ---- the server calls -------------------------------------------------------------------------------------------------

type Body = { status?: string; detail?: unknown } & Record<string, unknown>;
const bodyOf = (r: ApiResult<unknown>): Body => ((r.ok || r.kind === 'http' ? r.data : null) ?? {}) as Body;
const UNAVAILABLE = 'The Razorpay test checkout is not available right now. Nothing was charged.';

export type StartResult = { ok: true; start: RzpStart } | { ok: false; kind: 'changed' | 'error'; message: string };

function startResult(r: ApiResult<unknown>, refusals: (b: Body) => StartResult | null): StartResult {
  if (r.ok && isRzpStart(r.data)) return { ok: true, start: r.data };
  if (r.ok) return { ok: false, kind: 'error', message: UNAVAILABLE };
  if (r.kind !== 'http') return { ok: false, kind: 'error', message: r.message };
  const b = bodyOf(r);
  const refused = refusals(b);
  if (refused) return refused;
  if (r.status === 404 || b.status === 'payments_not_configured' || b.status === 'payment_unavailable')
    return { ok: false, kind: 'error', message: UNAVAILABLE };
  // Never the server's own text (lib/api.ts passes a tool's message through): the app's words only.
  return { ok: false, kind: 'error', message: "That didn't work. Nothing was charged. Please try again." };
}

/** Opens a Razorpay order for the confirmed cart. Sends the cart id and nothing else. */
export async function startCartCheckout(request: Request, cartId: string): Promise<StartResult> {
  const r = await request<unknown>('/payments/razorpay/start', { method: 'POST', body: { cart_id: cartId } });
  return startResult(r, (b) => {
    if (b.status === 'not_confirmed' || b.status === 'quote_changed' || b.status === 'not_found')
      return { ok: false, kind: 'changed', message: 'Your cart changed. Please check it and confirm again. Nothing was charged.' };
    return null;
  });
}

/** Opens a Razorpay order for a top-up of one of the fixed amounts. */
export async function startTopupCheckout(request: Request, amount: number): Promise<StartResult> {
  const r = await request<unknown>('/wallet/razorpay/start', { method: 'POST', body: { amount } });
  return startResult(r, (b) => {
    if (b.status === 'wallet_limit')
      return { ok: false, kind: 'error', message: `That would take the test wallet above ₹${typeof b.max_balance === 'number' ? b.max_balance : 10000}. Nothing was charged.` };
    if (b.status === 'topup_limit') return { ok: false, kind: 'error', message: "You can't add more test money today. Please try again tomorrow. Nothing was charged." };
    if (b.status === 'invalid_amount') return { ok: false, kind: 'error', message: 'That amount cannot be added. Nothing was charged.' };
    return null;
  });
}

export type VerifyResult =
  | { kind: 'paid'; orders: PaidOrder[]; grandTotal: number }
  | { kind: 'added'; amount: number; balance: number }
  | { kind: 'refund'; message: string }
  | { kind: 'retry'; message: string }
  | { kind: 'error'; message: string };

const NOT_MARKED = {
  payment_mismatch: "The payment didn't match, so nothing was marked paid. It was a test payment: no real money moved.",
  payment_failed: "The payment didn't go through, so nothing was marked paid. Nothing was charged. You can try again.",
  bad_signature: "The payment could not be verified, so nothing was marked paid. You can try again.",
  payment_conflict: 'This was already paid with a different payment. Nothing new was marked paid.',
  not_found: "We couldn't find this payment, so nothing was marked paid.",
  invalid_input: "The payment details were not in the expected form, so nothing was marked paid.",
} as Record<string, string>;
const PENDING = 'The payment is still being confirmed, so nothing is marked paid yet. Nothing is lost. Check again in a minute.';
const NO_ANSWER = "We couldn't confirm the payment yet, so nothing is marked paid yet. Nothing is lost. Check again.";

function verifyRefusal(r: ApiResult<unknown>, own: (b: Body) => VerifyResult | null): VerifyResult {
  if (!r.ok && r.kind !== 'http') return { kind: 'retry', message: NO_ANSWER };       // the same three values can be sent again
  const b = bodyOf(r);
  const mine = own(b);
  if (mine) return mine;
  if (b.status === 'payment_pending') return { kind: 'retry', message: PENDING };
  if (b.status === 'payment_unavailable' || b.status === 'payments_not_configured') return { kind: 'retry', message: NO_ANSWER };
  if (typeof b.status === 'string' && b.status in NOT_MARKED) return { kind: 'error', message: NOT_MARKED[b.status] };
  // Never the server's own text (lib/api.ts passes a tool's message through): the app's words only.
  return { kind: 'error', message: "That didn't work, so nothing was marked paid. You can try again." };
}

/** The three values from checkout → the orders, only if the server and Razorpay's own record agree. Never an amount. */
export async function verifyCart(request: Request, ids: Ids): Promise<VerifyResult> {
  const r = await request<unknown>('/payments/razorpay/verify', { method: 'POST', body: { ...ids } });
  const d = (r.ok ? r.data : null) as { status?: string; orders?: PaidOrder[]; grand_total?: number } | null;
  if (d && (d.status === 'ok' || d.status === 'already_paid') && Array.isArray(d.orders) && d.orders.length > 0 && Number.isInteger(d.grand_total))
    return { kind: 'paid', orders: d.orders, grandTotal: d.grand_total as number };
  return verifyRefusal(r, (b) => {
    if (b.status !== 'needs_refund') return null;
    const amount = Number.isInteger(b.amount) ? (b.amount as number) : null;
    return {
      kind: 'refund',
      message:
        b.refunded_to_wallet === true && amount !== null && Number.isInteger(b.balance)
          ? `Your test payment of ₹${amount} went through, but your cart changed before it finished, so no order was placed. The ₹${amount} was added to your test wallet (now ₹${b.balance as number}). No real money moved.`
          : 'Your test payment went through, but your cart changed before it finished, so no order was placed. No real money moved. Please check your cart.',
    };
  });
}

/** The three values from checkout → the STORED top-up amount credited once, only if the server and Razorpay agree. */
export async function verifyTopup(request: Request, ids: Ids): Promise<VerifyResult> {
  const r = await request<unknown>('/wallet/razorpay/verify', { method: 'POST', body: { ...ids } });
  const d = (r.ok ? r.data : null) as { status?: string; amount?: number; balance?: number } | null;
  if (d && (d.status === 'ok' || d.status === 'already_paid') && Number.isInteger(d.amount) && Number.isInteger(d.balance))
    return { kind: 'added', amount: d.amount as number, balance: d.balance as number };
  return verifyRefusal(r, (b) =>
    b.status === 'wallet_limit' ? { kind: 'error', message: 'The test wallet filled up while you were paying, so nothing was added. No real money moved.' } : null,
  );
}
