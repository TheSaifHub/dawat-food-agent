# W7 plan: real Razorpay checkout (TEST MODE) replaces ALL fake payment UI

Written 2026-12-10. **A plan only: nothing in this document has been built.** Saif's decision (2026-12-10): no fixed test cards, no fixed UPI ids and no "Simulate failed payment" button anywhere in the app, dev or release. The Payment screen and the Add money sheet show only:

- **"Pay ₹X from test wallet"** (kept as it is today)
- **"Pay ₹X with Razorpay"** → Razorpay Standard Checkout, TEST MODE

Everything stays test money. Razorpay's test mode moves no real money, and a `rzp_live_` key is refused by code (`razorpay.key_id()` already does this).

## 0. What exists today (read from the code, 2026-12-10)

| Piece | Where | State |
|---|---|---|
| Gateway switch (`simulated` default / `razorpay`) | `backend/app/payments/gateway.py`, `config.PAYMENT_GATEWAY` | to be removed |
| Razorpay order creation (stdlib `urllib`, 15 s timeout, test keys only, amount in paise from our DB) | `backend/app/payments/razorpay.py` | **kept and extended** |
| HMAC signature check (`order_id\|payment_id`, constant time, shape-checked) | `razorpay.verify_signature` | **kept** |
| Simulated gateway, fixed instruments | `backend/app/payments/simulated.py` | **deleted** |
| `/payments/simulate`, `/wallet/topup/simulate` | `api/payments.py`, `api/wallet.py`, `tools/payments.simulate_payment`, `tools/topups.simulate_topup` | **deleted** |
| Top-up start/verify, cart start/verify, wallet pay, cancel/refund | `tools/topups.py`, `tools/payments.py`, `tools/wallet_pay.py`, `tools/cancel.py` | verify paths changed, the rest unchanged |
| DB uniqueness: `payment_attempts(razorpay_payment_id)`, `wallet_topups(razorpay_payment_id)`, `wallet_txn_topup_once`, `wallet_txn_checkout_once`, one refund per order | migrations 0014, 0017 | **kept**, one cross-table claim added (section 4) |
| App fake UI: `INSTRUMENTS`, `InstrumentPicker`, "Simulate failed payment", the fixed test values in the Add money sheet | `mobile/src/lib/payments.ts`, `components/InstrumentPicker.tsx`, `AddMoneySheet.tsx`, `app/payment.tsx` | **deleted** |
| `react-native-webview` 14.0.1 | already a dependency, already used by `components/TrackingMap.tsx` | **reused** |

## 1. How checkout runs in Expo Go AND in the APK (no native Razorpay SDK)

The official `react-native-razorpay` SDK is a native module: it does not exist in Expo Go and would force a development build. Rejected, because Saif tests in Expo Go.

**Chosen: Razorpay Standard Checkout (`checkout.js`) inside `react-native-webview`.** The WebView is already in the project and already works in Expo Go and in the APK (the tracking map uses it), so there is no new native code and no `expo install` is needed. Razorpay documents `checkout.js` as a web integration, and a WebView is a browser, so it runs unchanged.

How it works:

1. The app calls the backend: `POST /payments/start` (cart) or `POST /wallet/topup/start` (amount). The backend creates the Razorpay order (Orders API, `amount` in paise computed from OUR database, `currency: INR`) and answers with **`razorpay_order_id`, `key_id` (public) and display fields only**. No secret, no signing material.
2. The app opens a full-screen `RazorpayCheckout` component: a `WebView` with `source={{ html, baseUrl: 'https://checkout.razorpay.com' }}`. The HTML is one fixed template that loads `https://checkout.razorpay.com/v1/checkout.js` and calls `new Razorpay({ key, order_id, name: 'Dawat', description: 'Test payment (no real money)', handler, modal: { ondismiss } })`, then `.open()`.
3. The page talks back only through `window.ReactNativeWebView.postMessage(JSON.stringify(...))` with three message kinds: `success` (the three values `razorpay_order_id`, `razorpay_payment_id`, `razorpay_signature`), `failed` (from the `payment.failed` event; only a short code, never shown raw) and `closed` (the user dismissed the window).
4. The app sends the three values to `/payments/verify` or `/wallet/topup/verify`. **The app never sends an amount, and a message from the WebView is treated as untrusted input** (parsed, shape-checked, ignored if the order id is not the one this screen opened).
5. WebView safety: `originWhitelist` limited to `https://*.razorpay.com` plus the bank/UPI hosts Razorpay's test checkout navigates to; `onShouldStartLoadWithRequest` blocks everything else, and a `upi://` or `intent://` link is handed to `Linking.openURL` (UPI apps on a real phone). Back button closes the checkout (= `closed`). The user's own card or UPI entry happens inside Razorpay's page, so **our app never sees, stores or logs an instrument**.

Is there a better way? Not under the constraints. A hosted checkout page opened in a Custom Tab would need a public URL (it fits the Render deploy, not local USB mode). The native SDK needs a development build. The WebView keeps one code path for Expo Go, the APK and Jest.

Things to prove on a phone, not assumed (I could not test them): UPI intent hand-off from inside a WebView on Samsung/Oppo, and the test-mode bank page. **The phone needs real internet access** for `checkout.razorpay.com`: the USB `adb reverse` only forwards `localhost:8000` and `:8081`, so Wi-Fi or mobile data must be on.

## 2. Backend: the Razorpay order and the key

- `create_order` stays as it is (amount = `rupees * 100` from the server-computed total or the validated top-up amount; the answer's id, amount and currency are checked before use).
- Response to the app: `{status, razorpay_order_id, key_id, amount_rupees, amount (paise, display only), currency, label}`. `key_id` is the public `rzp_test_…` id. **`RAZORPAY_KEY_SECRET` lives only in `backend/.env`** and is read in one function (`razorpay._secret()`). It never appears in a response, a log line, an exception message, a test, a fixture, an eval or this report. A test scans every route's response and the log output of a full flow for the secret string and for `key_secret`.
- **Create the Razorpay order only when the user taps "Pay ₹X with Razorpay", not when the Payment screen opens.** Today `app/payment.tsx` (line 59) calls `/payments/start` on mount, so every screen open creates a gateway order and a `created` attempt even when the user then pays from the wallet. I found this in `dawat_dev`: three wallet-paid orders each have an orphan `created` attempt beside them, plus an abandoned one. With the simulator that is harmless clutter; with real Razorpay it would create a real (test) Razorpay order per screen open. The screen needs only the cart total and the wallet balance to render, both of which it already gets from the cart and `GET /wallet`. Same rule for the Add money sheet (the top-up is already created only on tap).
- Without keys: the routes answer `payments_not_configured` (503 style, already so) and the app shows "Payments are not available right now. Nothing was charged." The wallet-pay button keeps working for anyone who has balance.
- No `razorpay` Python SDK is added: the stdlib client already in `razorpay.py` stays (one fewer dependency, and the project's `post=` seam already lets tests avoid the network). If Saif prefers the SDK, `client.payment.fetch` and `client.utility.verify_payment_signature` map one-to-one onto the two functions below.

## 3. Verify: signature AND a server-side fetch of the payment

A payment is accepted only when **all** of these hold, checked in this order, nothing written until the last step:

1. The three ids have the expected shape (existing `ids_look_valid`).
2. The order id belongs to this user's stored attempt or top-up (another user's id looks like "not found").
3. **HMAC signature** over `order_id|payment_id` with the key secret matches (constant time).
4. **Fetch the payment from Razorpay** (`GET https://api.razorpay.com/v1/payments/{payment_id}`, Basic auth, 15 s timeout, no retry loop) and require:
   - `status == "captured"` (`authorized` is "pending", not paid; `failed`/`created` are refused),
   - `order_id` equals our stored Razorpay order id,
   - `amount` equals **the paise we stored** (`stored_rupees * 100`), never the request's, never the fetched amount trusted blindly,
   - `currency == "INR"`.
5. Only then, in one transaction under the user's wallet lock: claim the payment id (section 4), then credit the wallet with the **stored** amount (top-up) or create the order(s) and mark the attempt paid (cart).

Outcomes the user sees, each tested, each moving **no money**:

| What happened | Backend status | App text (the app's own words) |
|---|---|---|
| User closed checkout | none (no call) | "Payment cancelled. Nothing was charged." |
| `payment.failed` event | none (no call) | "The payment didn't go through. Nothing was charged. You can try again." |
| Wrong signature | `bad_signature` | "We couldn't verify the payment, so nothing was added/placed." |
| Fetched amount ≠ stored | `payment_mismatch` (logged, no ids echoed) | "The payment didn't match this order, so nothing was added/placed." |
| Wrong currency / order id / not captured | `payment_mismatch` or `payment_pending` | same, or "Your payment is still being confirmed. Nothing is lost; check again in a minute." |
| Razorpay unreachable during the fetch | `payment_unavailable` | "We can't confirm the payment right now. If you were charged, it will be applied automatically." (reconcile, section 5) |
| Captured but cannot be applied (wallet would exceed ₹10,000, cart changed) | `needs_refund` / `wallet_limit` | clear message; a test-mode **refund via Razorpay's Refunds API** is issued and recorded (today the payment is only marked, not refunded at the gateway) |

## 4. Idempotency: one payment id credits or pays only once

Layers, innermost first:

1. **Existing database constraints stay**: unique `razorpay_payment_id` on `payment_attempts` and on `wallet_topups`, `wallet_txn_topup_once`, `wallet_txn_checkout_once`, one refund per order.
2. **New migration 0020 (additive):** table `gateway_payments(razorpay_payment_id text primary key, kind text check in ('topup','cart'), ref_id uuid not null, amount_paise integer not null, claimed_at timestamptz)`. Verify first does `insert … on conflict do nothing` and continues only if it inserted the row (or the existing row has the same `kind` and `ref_id`, which is a harmless repeat answering "already added"). This closes the one gap the per-table indexes leave: the same payment id used once for a top-up and once for a cart. Append-only, RLS on, no delete grant, covered by the `local_setup`/migrate drift test.
3. **Per-user advisory lock** (`wallet._lock`, already used) so two parallel verifies of the same payment serialise.
4. **Tests:** the existing two-connection race test pattern (`test_wallet_concurrency.py`) extended: two real connections verify the same payment id at the same instant, the second answers "already added", exactly one ledger row, balance up once. A second race test: the same payment id used for a top-up and for a cart across two connections, exactly one succeeds.

## 5. Reconcile: a payment finished after the app closed

A user can pay in the checkout and the app can die before it calls verify. Without a fix, money is taken and nothing is credited.

- **New `POST /payments/reconcile`** (signed in, no body, strictly rate limited, e.g. 6 per minute per user): for this user's attempts and top-ups still `created` and younger than 24 h (the 30-minute reuse window is about reusing an order, not about how long a payment can finish later), ask Razorpay `GET /v1/orders/{id}/payments`, and for a `captured` payment run **the same verify-by-fetch** as section 3 (amount, currency, order id, claim). There is no signature in this path (the app never got one), so the fetch from Razorpay with our secret is the proof. It credits or pays exactly once through the same claim.
- **When the app calls it:** Profile (wallet) when it opens, the Payment screen when it opens, and an order screen for an order that is `awaiting payment`. One call per screen open, never a loop.
- **Webhook:** `payment.captured` → `POST /webhooks/razorpay` with `X-Razorpay-Signature` checked over the raw body using a separate webhook secret. It needs a public HTTPS URL, so it is a **deploy-time step (Render)**, noted here and not built now. The reconcile step is what makes local mode correct today.

## 6. Limits

- **Top-up limits are checked before the Razorpay order is created** (existing `start_topup`: whole rupees, ₹100 to ₹5,000, wallet would not exceed ₹10,000, 5 starts per Indian day, reuse of an open top-up) **and again at verify** under the user's lock (existing `credit_topup`). A limit hit at verify becomes the refund path in section 3.
- Cart payment: the amount is the confirmed cart's server-computed total at the quote id; a changed cart is refused at start and at verify (existing `_still_matches`).

## 7. Removals

Backend: `payments/simulated.py`, the `simulated` branch and `PAYMENT_GATEWAY` switch in `gateway.py` and `config.py` (the gateway becomes "Razorpay or not configured"), `simulate_payment`, `simulate_topup`, the two `/simulate` routes, the simulated bits in `mcp_server.py`, `demo.py`, `history.py`, `tracking.py`, `orders.py`, `cancel.py` (they only reference the gateway name).

Mobile: `INSTRUMENTS`, `Instrument`, `Method`, `simulateBody`, `payTopup` (simulate then verify), `InstrumentPicker.tsx`, the picker and "Simulate failed payment" in `payment.tsx`, the test values and decline example in `AddMoneySheet.tsx`, "Test payment (simulated)" wording.

**Tests use a fake Razorpay client, no network, ever.** A `FakeRazorpay` helper in `backend/tests/conftest.py` implements the two calls the code makes (`create_order`, `fetch_payment`, later `order_payments` and `refund`), keeps its own table of payments, and **signs with a throwaway test secret that is not a Razorpay key**. The seam is one module-level client object that tests replace with a fixture; it is not readable from the environment, so production cannot be pointed at a fake. Today about 14 backend test files and 10 mobile test files use the simulator and must be rewritten onto this helper; that is most of the cost of W7.

## 8. `check:release` fails if a fake instrument comes back

`mobile/scripts/check-release.js` gets these **forbidden markers** (production Android bundle): `4111 1111 1111 1111`, `5555 5555 5555 4444`, `4000 0000 0000 0002`, `success@razorpay`, `failure@razorpay`, `Simulate failed payment`, `/payments/simulate`, `/wallet/topup/simulate`, `Test payment (simulated)`, plus the existing gateway-key markers (`rzp_live_`, `rzp_test_`, `key_secret`, `RAZORPAY_KEY`). **Required markers** gain `checkout.razorpay.com/v1/checkout.js` and `/payments/reconcile`. The release scan is run with the dev-login switch ON (as today), so it proves the rule for dev builds too, which is Saif's "dev or release" requirement. `wallet-release.test.ts` and its planted bugs are extended to cover each new marker.

## 9. Wallet history shows the order number

`GET /wallet` rows gain `order_numbers: ["DW1045", …]`:

- `order_payment` rows: orders of that `checkout_id` (one checkout can create several orders, so a list; the app writes "Paid for order DW1045", or "Paid for orders DW1045, DW1046").
- `refund` rows: the order via `order_id`; "Refund for order DW1045". A refund of a failed card payment has no order and reads "Refund for a payment that could not become an order".
- Top-ups unchanged ("Added money").
- No money arithmetic in the app; the number is a server field. Orders deleted with an account never matter, since the wallet goes with the account (D-110).

## 10. Failure-path tests (backend and app), each asserting "no money moved"

Checkout closed, payment failed event, wrong signature, tampered amount (fetch says another amount), wrong currency, order id mismatch, not captured (`authorized`), Razorpay unreachable during the fetch, replay of the same payment id (once only), same payment id across top-up and cart (once only), another user's order id, wallet-limit hit at verify (refund issued), cart changed between start and verify (refund issued), reconcile finds a captured payment (credited once, a second reconcile adds nothing). In the app: each message above appears in its own words, the balance and the cart do not change, "Try again" works, and no raw Razorpay text or ids are shown.

## 11. Planted bugs on verify (each must make a test fail)

1. skip the signature check; 2. accept the request's amount (or the fetched amount) instead of the stored one; 3. skip the fetch; 4. skip the amount compare; 5. skip the currency compare; 6. skip the order-id compare; 7. accept `authorized` as paid; 8. drop the `gateway_payments` claim (double credit); 9. credit before the checks finish; 10. log the key secret; 11. reconcile credits without the fetch; 12. top-up limit checked only at start; 13. a refund path that refunds twice. Any mutant that survives means a missing test, and the test is added before W7 is called done.

## 12. Files to change

Backend: `app/payments/razorpay.py` (add `fetch_payment`, `order_payments`, `refund_payment`), `payments/gateway.py` (simplify), delete `payments/simulated.py`, `app/config.py`, `tools/topups.py`, `tools/payments.py`, `tools/wallet.py` (history order numbers), `app/api/payments.py` (add `/reconcile`, drop `/simulate`), `app/api/wallet.py`, new `db/migrations/0020_gateway_payments.sql`, `docs/API_CONTRACT.md`, `.env.example` (comments only), tests as in section 7.

Mobile: new `components/RazorpayCheckout.tsx` and `lib/checkout.ts` (message parsing and safety rules, unit tested), `lib/payments.ts`, `lib/wallet.ts`, `app/payment.tsx`, `components/AddMoneySheet.tsx`, `components/WalletParts.tsx` (order numbers in rows), delete `InstrumentPicker.tsx`, `scripts/check-release.js`, and the affected `__tests__` and mutant scripts.

## 13. Order of work (each step ends green, tested and with planted bugs, before the next)

| Step | What | Done when |
|---|---|---|
| R0 | **Saif:** Razorpay account, TEST API keys, put them in `backend/.env` (never in chat); phone has internet | `dev_server.py status` healthy and `/payments/start` answers `ok` with a `rzp_test_` key id |
| R1 | `FakeRazorpay` test helper; `fetch_payment`, `order_payments`, `refund_payment` in `razorpay.py` (with `post`/`get` seams) | unit tests with no network |
| R2 | Migration 0020 + top-up verify rewritten (signature + fetch + claim) | top-up failure-path tests, race tests, verify mutants 1 to 9 caught |
| R3 | Cart payment verify rewritten the same way; refunds through the gateway | same, on the cart path |
| R4 | `/payments/reconcile` | reconcile tests and mutant 11 |
| R5 | Delete the simulator in the backend; rewrite the ~14 test files onto `FakeRazorpay`; full suite green | backend suite green, no `simulate` left (grep) |
| R6 | Wallet history order numbers | route and app tests |
| R7 | App: `RazorpayCheckout`, the new Payment screen and Add money sheet, delete the fake UI; rewrite the ~10 test files | mobile suite green |
| R8 | `check:release` markers, release test and mutants; full mobile suite, `tsc`, lint, production-bundle scan | scan OK, bundle has no fake instrument |
| R9 | Saif on the phone, TEST MODE only: Razorpay's own test card and test UPI typed into Razorpay's window: success, failure, closing the window, killing the app mid-payment (reconcile) | Saif's report |

Honest limits to expect: Razorpay's checkout inside a WebView has been designed from its documented behaviour and has not been run; the UPI intent hand-off and the test bank page need the phone (R9). Test mode only; real money stays out of scope.
