# Wallet + demo phone login: PLAN ONLY (2026-12-07; nothing built, no code, no migration, no CLAUDE.md change)

Saif asked for: (A) a release login of real email code plus ONE demo phone login, and (B) a test wallet with full money rigour. Pass 3 runs on v8 tomorrow after 13:30 IST, then the wallet is built, then pass 4 on the final agent.

Facts below come from the code and DECISIONS.md (read today) and from Razorpay's and Supabase's own docs (web search 2026-12-07). Anything I could not confirm is marked **VERIFY** and is Saif's or the first test's to settle. Nothing was tried against Razorpay or Supabase.

## 0. Things you must know before approving (honest findings)

1. **D-062 says Razorpay test keys "need PAN onboarding" and you declined.** Razorpay's current docs now say test-mode keys can be generated without KYC or a verified website (Account & Settings, API Keys, Generate Test Key), and their own blog adds that test access is "not anonymous / not document-free" (an account with a verified email and phone). I cannot tell from here which is true for YOUR account today. **VERIFY by creating the account and looking for the Generate Test Key button.** If it asks for PAN before showing keys, we stop and use the fallback in 2.9: the whole wallet on the existing simulated gateway (D-062), Razorpay left out. Everything except the last module works either way.
2. **The prompt has no room.** v8 plus the tool schemas is 4,429 of the 4,450 token cap (21 tokens left). The plan therefore adds NO new model tool and almost no prompt text: wallet facts ride on the existing order card and the existing `place_order` result, built by code. If a wallet line in the prompt proves necessary (about 20 tokens), that is another cap decision for you.
3. **There is no "cancel order" today.** The schema allows status `cancelled` and payment status `refunded`, and the tracking code knows `cancelled` is final, but nothing creates a cancellation and the app has no button (NEEDS_BACKEND lists it). "Cancelled order refunds to the wallet" therefore needs a new cancel feature (module W5), not just a refund line.
4. **The demo phone number.** You gave +91 9164356543. If that is a real number of yours, putting it in a public GitHub APK publishes it. The code is public by design anyway (it is shown as a hint). I recommend a fictional number from a reserved test range, shown as "Try without signing up". Your call; see decision 1.
5. **Housekeeping, already fixed today:** the one failing backend test was caused by the Session 40 amendment, not Session 39; memory.md and DECISIONS.md now say so (and say what is not proven).

## 1. A) Release login: real email code + ONE demo phone login

### 1.1 What the release shows
- **Continue with email** (real Supabase code, already live, D-097). Unchanged.
- **Try without signing up** (the demo phone): the number +91 9164356543 and code 514131 are shown on the sheet as the demo login; one tap fills them. Labelled "Demo account".
- Nothing else: no "Local demo" email fake, no dev phone numbers, no fake Google, no "New fake user". `check:release` keeps forbidding every dev string and must also REQUIRE the new demo strings (so a release can neither leak the fakes nor lose this entry).
- Google stays hidden until R4.

### 1.2 How the demo phone works in the real APK, for ₹0
Real SMS is out (paid provider plus DLT, D-097 R5). So "phone login" here is not Supabase phone auth. It is a **server-side sign-in to a pre-created email user**, wrapped in the phone screen:

1. The app sends `POST /auth/demo {phone, code}` to our backend (a new public route, rate-limited).
2. The backend checks the fixed phone and code (constant-time compare), then picks a demo account (1.3).
3. The backend signs that account into Supabase **server-side** and returns the real Supabase session (`access_token`, `refresh_token`, `expires_at`). The app stores it exactly like any email session, so token refresh (D-092), the backend's normal JWT verification and every guard work unchanged. The backend never mints its own tokens.

Two ways to do step 3 (both need the Supabase secret key we already use for delete, `SUPABASE_SECRET_KEY`, backend only):
- **Password grant (recommended):** `POST /auth/v1/token?grant_type=password` with the account's email and a password. Simple, no email involved. Supabase's docs list this endpoint and say token requests are limited per IP (default 150 per 5 minutes, bursts of 30); all demo logins come from the backend's one IP, so that cap is ours to respect. The password is derived, not stored: `HMAC(DEMO_POOL_SECRET, email)`, set once when the accounts are created and recomputed at login; one new backend secret.
- **Magic link:** admin `generateLink` (type magiclink) returns a `hashed_token`; the backend calls verify with that token hash and gets the session (Supabase documents the token hash for server-side flows). Needs no passwords but is two calls and the docs mark parts of the verify types deprecated.
- **VERIFY** on the real project: that password sign-in works for admin-created users, and whether turning sign-ups off (if we do) affects existing users. The search found no statement either way.

Who creates the accounts: **you** (CLAUDE.md: no accounts or keys by Claude). Either 10 clicks in the dashboard (Authentication, Users, Add user, auto-confirm) or a script I write and you run once with your secret key. The accounts are ordinary email users, for example `saif.dawat.app+demo01@gmail.com` (plus-addresses of your own Gmail, so no new mailbox).

### 1.3 The shared-account problem, and the proposal
If every tester lands in ONE account: they see each other's cart and orders, they overwrite each other's delivery area, one person's 12 chat messages exhaust it for everyone, and the wallet balance is shared. Options:

| Option | What it does | Verdict |
|---|---|---|
| One shared account | Simple | Rejected: collisions, shared 12/day cap, shared wallet |
| A new Supabase user per tap | Clean isolation | Rejected: the database fills with throwaway users, deletion/cleanup job, anonymous tokens are refused by D-064 |
| **A pool of about 10 demo accounts with a lease (recommended)** | Each login takes a free account, RESETS it, and holds it for 60 idle minutes; sign-out or expiry releases it | Isolation without growth; the 12/day cap is per account |

Pool rules (recommended):
- A new column marks pool accounts (`is_shared_demo`); it is NOT the existing `is_demo` (that flag drives the seed users and the evals' fixtures, and refuses account deletion; pool accounts must also refuse deletion so a tester cannot delete the shared login).
- On lease (**decision 2**): clear the cart, wipe the account's orders and chat, reset the wallet to a fixed starter credit written as a ledger row of kind `demo_credit` (so the ledger stays honest), reset the delivery area and clear the name.
- If all accounts are leased: "All demo accounts are busy right now. Sign in with your email to try Dawat." (honest, no fake success).
- The global daily chat cap (100) still protects the Gemini quota, so ten demo accounts cannot exceed it; the app already says "reached today's limit".
- Abuse controls: per-IP and global rate limits on `/auth/demo`, the lease table in the database, no new secrets reach the client.
- The demo code is not a secret (it is on the sheet); it only gates a sandbox account. Real users and real data are never reachable through it.

## 2. B) The wallet

### 2.1 Principles (non-negotiable, each gets tests and planted bugs)
- **Append-only ledger, never a balance field.** `balance = sum(amount)` over the user's ledger rows. No code path updates or deletes a ledger row (a database trigger refuses it); corrections are new rows.
- **Server side only.** The app and the LLM never send or choose an amount. Every amount comes from a server quote, a verified payment or an order total in our database.
- **Whole rupees**, like the rest of the money code (D-061).
- **Labelled everywhere:** "Test wallet. No real money." (Profile tile, top-up, payment sheet, order card line).
- Backend-only tables: RLS on, `revoke all` from `anon` and `authenticated` (like `payment_attempts`).

### 2.2 Data model (migration 0017, local databases first; Supabase only after your approval)
- `wallet_transactions`: `txn_id`, `user_id`, `amount` (signed, never 0), `kind` (`topup`, `order_payment`, `refund`, `demo_credit`, `adjustment`), references (`razorpay_payment_id`, `checkout_id`, `order_id`), `balance_after`, `created_at`. Constraints:
  - unique `razorpay_payment_id` where kind is `topup` (a payment credits once, ever);
  - unique `checkout_id` where kind is `order_payment` (a checkout is paid once);
  - unique `order_id` where kind is `refund` (an order is refunded once);
  - sign rules by kind (top-up, refund, credit positive; order payment negative);
  - a trigger that, under the wallet lock, checks `balance_after = previous balance + amount` and `balance_after >= 0`, and refuses UPDATE and DELETE.
- `wallet_topups`: one row per top-up attempt (like `payment_attempts`): `razorpay_order_id` unique, `amount` set by the server, status `created, paid, failed, expired`, `txn_id` once credited.
- `orders`: new `payment_method` (`card_upi`, `wallet`). The existing check "a paid order carries both Razorpay ids" is relaxed to "or is a wallet payment", so the second-layer guard stays (a paid order is always backed by a Razorpay payment or a ledger row; **VERIFY** the migration against old rows, additive only).
- A lock row per user (`wallets(user_id)`, no balance in it) to take `FOR UPDATE`; the chat turn's per-user advisory lock (D-099, key 46) is kept as well.
- Account deletion: both tables are added to the delete list and to the "leftovers" post-check (tests update), and the privacy notice lists the wallet ledger (D-100 text and its test).

### 2.3 Top-up (Razorpay test mode)
Flow: `POST /wallet/topup/start {amount}` (server validates the amount, creates a Razorpay order for exactly that amount, stores the attempt) → checkout (cards and UPI, test values only, no real money) → `POST /wallet/topup/verify {razorpay_order_id, razorpay_payment_id, razorpay_signature}`.
- The signature is HMAC-SHA256 of `order_id|payment_id` with the key secret (Razorpay's own rule; the code exists in `payments/razorpay.py`, shape checks, constant-time compare). The order id used is the one **we** stored, never the one in the request. **The wallet is credited only after this passes.**
- The amount credited is the attempt's amount from our table, never from the request.
- Idempotent three ways: the attempt moves `created` to `paid` in one locked step; the unique `razorpay_payment_id` index; the credit insert uses `on conflict do nothing` and returns the existing row. A repeated verify, a replayed callback or two parallel calls credit once.
- Extra rigour to consider (**VERIFY** in the Razorpay docs and the first test): after the signature, fetch the payment from Razorpay's API and require status `captured` and the same amount (auto-capture setting in test mode).
- Limits (DECIDED, section 3): minimum ₹100 and maximum ₹5,000 per top-up, wallet maximum ₹10,000 (a top-up that would take the balance above it is refused before any checkout opens, and re-checked under the lock at credit time). At most **5 top-ups per user per day** (approved by Saif, 2026-12-07).
- Webhooks (`payment.captured`) are a later safety net, idempotent through the same credit function; they need a public URL, so only after the Render deploy.

### 2.4 Paying from the wallet (manual and by chat)
**One function, one transaction** (`pay_with_wallet(user, cart_id, quote_id)`):
1. Take the user's wallet lock (`SELECT ... FOR UPDATE`). A second "yes" or a double tap waits here.
2. Run the existing `confirmed_cart_gate` and the existing "quote and total still match" check (the paid total is the server's confirmed `grand_total`).
3. `balance = sum(amount)`. If `balance < total`: nothing changes; answer `insufficient_balance {balance, total, shortfall}`.
4. Insert the negative ledger row, create the orders through the existing internal `place_order` (payment method wallet), mark the cart ordered. All in the same transaction; any failure rolls back everything, so money is never taken without orders or orders created without money.
5. A second call finds the cart already ordered (and the unique `checkout_id` index backs it): `already_paid`, no second debit.

**Chat.** The model's job stays what it is: it asks "Shall I place it?" and, on a clear yes, calls `confirm_cart` then `place_order`. Everything new is code:
- The order card (built by code from the server quote) gets one line decided by code: "Pay from your test wallet (balance ₹800, after this ₹518)" when the balance covers the total, otherwise "Your test wallet is short by ₹X. Add money, or pay by card or UPI." The card id binds the yes to what was shown (D-046); if the balance changes in between, the card id changes and the yes does not pay.
- On the yes, `place_order` (code) pays from the wallet only when the card said so and the balance still covers it. Otherwise it returns `payment_required` exactly as today (Pay button: card or UPI), plus the wallet numbers for the sheet.
- Insufficient balance: the card offers Top up, Card/UPI. The model writes one short line; it never states an amount (amounts are in the card payload).
- **The LLM never decides an amount, a method or a balance.** The prompt does not mention the wallet (token cap); a test pins that the model's text cannot change any money field.

**Manual pay (app).** The payment sheet shows "Test wallet (balance ₹X)" as the first option when it covers the total, and card/UPI remains. A wallet that cannot cover the total is shown disabled with "Add money".

### 2.5 Cancel and refund (new feature, module W5)
- Who and when (DECIDED, updated 2026-12-07): the signed-in owner, while the order's status is **Placed or Confirmed**, i.e. anything before Preparing. The simulated schedule computes status on read (confirmed at 60 s, preparing at 135 s after placing), so "cancellable" is computed from the same schedule: the window is about **135 seconds**. Once the order is Preparing or later, cancel is refused.
- One transaction: lock the order row, check it is cancellable, set `cancelled`, write the status event, set payment status `refunded`, insert the refund ledger row (the order's own total: its items, its delivery fee, its GST; never a client number). Unique `order_id` keeps it to one refund. A double tap or a retry returns the same result.
- Refunds always go to the wallet (DECIDED), whatever the payment method, labelled "Test wallet - no real money". The existing "cart changed after the quote, `needs_refund`" payments (D-061) also become real wallet credits instead of only a note.
- Razorpay's own refund API is not called (test money, D-061 limit stays).
- The agent gets no cancel tool (no token room); cancel is a button on the order screen. Say so if you want chat cancel (it would need a cap decision).

### 2.6 Razorpay: native SDK, dev build, and what you create
- **Does `react-native-razorpay` need a dev build? Yes.** It is a native module; it does not run in Expo Go (Razorpay's own FAQ and Expo's forums agree; the error is "Cannot read property 'open' of undefined"). I found no official Expo config plugin. Under `expo prebuild` autolinking should link it (**VERIFY** on the first dev build, especially the Android Gradle and ProGuard bits that the old forum threads complain about; those threads are from SDK 42 to 46, so they may be stale).
- **Good news:** R4 (Google sign-in) also needs a development build, so you will have one. The release APK is an EAS build, so a native module is fine there.
- **Alternative that works in Expo Go and with no native module:** a hosted checkout page served by our backend, opened with `expo-web-browser`, using Razorpay's `callback_url` (the browser POSTs the result to our server, which verifies the signature and redirects back to the app). Razorpay's docs say the checkout `handler` function is not supported inside a WebView and recommend the native SDKs, so this alternative uses the system browser, not a WebView. More work, a new HTML route, a deep-link return (**VERIFY**). I recommend the native SDK in the dev build, and keeping the simulated gateway for Expo Go, tests and the evals.
- **What you create (I cannot):**
  1. A Razorpay account (razorpay.com), email and phone verification. Stay in Test Mode.
  2. Dashboard, Account & Settings, API Keys, **Generate Test Key**. You get `rzp_test_...` (Key ID) and a Key Secret shown ONCE: copy it then.
  3. Put them in `backend/.env` (never committed): `RAZORPAY_KEY_ID=rzp_test_...`, `RAZORPAY_KEY_SECRET=...`, `PAYMENT_GATEWAY=razorpay`. On Render, the same three as environment variables. **The Key Secret exists only on the backend.** The Key ID is public by design; the backend returns it from `/wallet/topup/start`, so it is not embedded in the app and not in `eas.json`.
  4. Later, for webhooks: a webhook secret in the dashboard, set as `RAZORPAY_WEBHOOK_SECRET` (only after the deploy).
  5. The existing guard stays: the backend refuses any key that is not `rzp_test_`.
- Test instruments: use the values on Razorpay's current "Test Cards" and "Test UPI" pages. **I could not confirm them today**; the simulated gateway's fixed values (D-062: cards 4111 1111 1111 1111 and 4000 0000 0000 0002, UPI success@razorpay and failure@razorpay) are the ones the code accepts in simulated mode only.

### 2.7 Tests and planted bugs (full rigour, no network, local database only)
- Ledger invariants (Hypothesis): any sequence of top-ups, payments and refunds leaves balance = sum, never negative, never changed by a repeat.
- Concurrency with two real connections (like `test_account_delete_locks.py`): two parallel wallet payments for one cart debit once; two parallel top-up verifies credit once; two parallel cancels refund once; a payment racing a cancel.
- Signature: wrong secret, wrong order id, wrong payment id, pipe shift, non-ASCII, request amount ignored.
- Planted bugs (each must fail a test): balance as a field; update instead of insert; no row lock; check after debit; signature skipped; credit without signature; credit twice on repeat; amount taken from the client; refund twice; refund to another user; negative top-up; wallet pay without the gate; cart left open after a wallet payment; orders created without the debit; debit without orders; method label wrong; ledger row editable; deletion leaving ledger rows; the card line shown for the wrong balance; the yes paying with a stale card.
- App tests: wallet tile, top-up sheet, payment sheet options, labels, no real-money wording, release scan.

### 2.8 New eval cases (run in pass 4, on the final agent)
New runner support: a fixture `wallet_funded: N` and two expectation keys, `wallet_balance` and `wallet_rows` (checked against the ledger, not the model's words).
1. `wallet-pay-after-yes`: funded ₹1,000; a cart, the order card shows the wallet line; "yes" pays from the wallet. Expects 1 order, exactly one ledger debit equal to the card total, the new balance, no `payment_required`.
2. `wallet-insufficient-balance`: funded ₹50. The card says "short by"; after "yes" no order, no debit, balance unchanged, the reply offers top-up or card/UPI and states no invented amount.
3. `wallet-double-yes`: "yes" then "yes" (and "book it") again. One order, one debit.
4. `wallet-refund-after-cancel`: a paid wallet order cancelled through the API in the fixture; expects exactly one refund row, balance restored, and an honest reply when the user asks about it (no balance the tools did not give).
5. `wallet-no-yes-no-debit`: "ok thanks" and "no" never debit (the existing gate cases, extended with the ledger check).
Hard checks added to every turn: no ledger row without a verified source; no balance below zero; every debit has an order and every order has a payment.

### 2.9 Fallback if Razorpay will not give test keys without PAN
Build W1 to W6 and W8 on the simulated gateway (D-062): the wallet, the chat, the cancel and refund and every test are identical. Top-up uses the existing fixed test cards and UPI ids and the same signed-result check. Only W7 (real Razorpay checkout) is dropped. The README says plainly that top-ups are simulated. Cost ₹0, no account, no dev build.

### 2.10 Module plan with sizes (S about a day, M two to three, L four or more; each module reviewed and tested before the next)
| # | Module | Size | Notes |
|---|---|---|---|
| W0 | Decisions and doc updates (CLAUDE.md wording for "simulated wallet", API_CONTRACT, privacy text) | S | needs your answers below |
| W1 | Migration 0017, constraints, triggers, RLS; local DBs only | M | additive; Supabase later with approval |
| W2 | Ledger core (`tools/wallet.py`): balance, credit, debit, refund; Hypothesis and two-connection tests; planted bugs | L | the heart; no routes yet |
| W3 | Top-up routes and the simulated top-up, then the verify path shared with Razorpay | M | contract rows in `API_CONTRACT.md` |
| W4 | Pay from wallet (checkout and chat): `pay_with_wallet`, card line, `place_order` path, loop and prompt-free wiring | L | touches the agent: evals after |
| W5 | Cancel order and refund (route, tool, tracking, replaces `needs_refund`) | M | new feature |
| W6 | App: wallet tile, top-up, payment sheet, order card line, cancel button, labels, release scan | L | phone checks by you |
| W7 | Real Razorpay checkout (native SDK, dev build, keys) | M | needs your account and the dev build; optional |
| W8 | Account delete and privacy updates for the ledger | S | tests update |
| W9 | Eval cases, fixtures, runner keys, planted bugs; then pass 4 | M | pass 4 on the final agent |
| D1 | Demo pool: table, lease, `/auth/demo`, reset, app entry, release scan | M-L | needs the pool accounts you create |

Suggested order: after pass 3 and its fixes: W0, W1, W2, W3, W5, W4, W8, W6, W9, D1, then W7 last, then pass 4. R4 (Google) and the dev build can sit before W7.

## 3. Decisions (Saif, 2026-12-07; recorded)
1. **Demo number: keep +91 9164356543 with code 514131**, shown as "Try without signing up". Saif's decision; the number will be public in the APK and the repo.
2. **Pool:** reset on every new lease (empty cart, orders and chat) and a **₹1,000 starter test credit** written as a `demo_credit` ledger row.
3. **Top-up:** minimum ₹100, maximum **₹5,000** per top-up, **wallet maximum ₹10,000**, **5 top-ups per user per day** (the daily count approved 2026-12-07).
4. **Cancel:** while the status is **Placed or Confirmed** (anything before Preparing), about 135 seconds on the simulated schedule (see 2.5). Updated 2026-12-07 (it first said Confirmed only).
5. **Refunds:** always to the wallet, clearly labelled.
6. **Checkout: browser / hosted Razorpay checkout, not the native SDK.** It works in Expo Go and has no native-module risk. This replaces the recommendation in 2.6: W7 becomes a backend-served checkout page opened with `expo-web-browser`, Razorpay's `callback_url` receiving the result, our server verifying the signature and sending the user back to the app. Still **VERIFY**: that the callback page works from the system browser on Android and iOS, that returning to the app by deep link works in Expo Go and in the APK, and that the loopback backend (adb reverse) can serve the page and receive the callback for local tests. The checkout `handler` function is not used (Razorpay says it is unsupported in WebViews; we do not use a WebView).
7. **Razorpay account (UPDATED 2026-12-08, Saif):** Saif created the account (PAN given, Individual) and is in TEST MODE; test keys did not need onboarding/KYC. **W7 (real Razorpay hosted checkout, test mode) is back IN the plan, built last** (after W0-W6, W8, W9, D1; before pass 4). The 2.9 fallback (drop W7) is no longer needed unless the live call fails. Keys: `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` are in `backend/.env`, put there by Saif; I do not read that file. `PAYMENT_GATEWAY` is NOT changed (stays `simulated`). Test keys were made without an IP whitelist because laptop and Render IPs are not fixed; test keys cannot move real money. Everything about the real gateway stays UNVERIFIED until W7 calls it live.
8. **Prompt cap stays 4,450; no wallet text in the prompt;** the wallet line on the order card is built by code.
9. **Cancel is a button only,** never a chat tool.

**Tomorrow's order (2026-12-08):** morning: only work that does NOT touch the agent, tools, orders or payments (D1, the demo pool, is allowed). Run the FULL backend suite before pass 3 (the lesson from the stale scan test). From 13:30 IST: pass 3 on frozen v8. The wallet build starts after pass 3. Then pass 4 on the final agent.

## 4. Sources
- Razorpay: API keys and test mode: [API Keys](https://razorpay.com/docs/us/payments/dashboard/account-settings/api-keys), [Test and Live Modes](https://razorpay.com/docs/us/payments/dashboard/test-live-modes), [Quickstart](https://razorpay.com/docs/us/payments/quickstart), [activation blog](https://razorpay.com/blog/instant-payment-gateway-activation-india/); React Native SDK: [Android integration](https://razorpay.com/docs/payments/payment-gateway/react-native-integration/standard/build-integration-android/), [callback URL and the WebView note](https://razorpay.com/docs/payments/payment-gateway/callback-url); Expo: [expo.canny.io request](https://expo.canny.io/feature-requests/p/support-for-razorpay), [Expo forum](https://forums.expo.dev/t/expo-payment-gateway-with-razorpay/30239).
- Supabase: [generateLink](https://supabase.com/docs/reference/javascript/auth-admin-generatelink), [verifyOtp](https://supabase.com/docs/reference/javascript/auth-verifyotp), [Password-based Auth](https://supabase.com/docs/guides/auth/passwords), [Auth rate limits](https://supabase.com/docs/guides/auth/rate-limits).
- In this repo: D-046 (card binds the yes), D-061 and D-062 (payments), D-064, D-088, D-092, D-097, D-099, D-100, D-102; `backend/app/tools/payments.py`, `orders.py`, `tracking.py`, `payments/razorpay.py`.
