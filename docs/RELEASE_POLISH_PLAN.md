# Release polish: PLAN ONLY (2026-12-07; nothing built, no code, no CLAUDE.md change yet)

**Goal:** an APK published on GitHub Releases for real people to try and give feedback. It should look and feel like a real, finished app, and stay **honest**: real restaurant names (OpenStreetMap), simulated menus, prices, orders and payments, nothing is delivered, no real money moves.

**Honesty rules that do not change** (every proposal below is checked against them): no real ratings, reviews, delivery times or "arriving in N minutes"; no copied brand assets; "Not affiliated with any restaurant" stays; OpenStreetMap attribution on map screens and in About; photo credits stay; a stranger must be able to learn within the first minute, and again at payment, that nothing is real.

Sources for the facts in section 3: Render's and Supabase's own docs (checked 2026-12-07 through Context7). Items marked **VERIFY** were not confirmed.

## 1. What a RELEASE build shows today (from the source)

| # | Element | Where | Release-visible? | Proposal |
|---|---|---|---|---|
| 1 | Big demo banner: "Demo project. Menus, prices and orders are simulated. Not affiliated with any restaurant." | `Screen.tsx` (every screen), `AreaPicker.tsx` (`DemoBanner.tsx`) | Yes, on every screen | Replace by the first-launch screen + subtle lines (section 2). Needs your approval of the CLAUDE.md wording. |
| 2 | No first-launch introduction. The app opens straight on Home as a guest. | `index.tsx` | Missing | New one-time "Welcome to Dawat" screen (2.1). |
| 3 | Login sheet tiles: "Order by talking. Done when you say yes." plus the Telugu line and "Menus, prices and orders are simulated." | `welcome.tsx` | Yes | Keep (they are good copy); drop the simulated line there once the first-launch screen exists, since it is no longer the first place people read it. |
| 4 | Profile footer: "Dawat is a demo project. Menus, prices, orders and payments are simulated…" | `profile.tsx:129` | Yes | Move into **About Dawat** (title "About Dawat", the full honest text, version, credits, feedback). |
| 5 | Payment screen: "Choose a test card / UPI id", a list of fixed test values with hints, a **"Simulate failed payment"** button, a `TEST_NOTICE` line | `payment.tsx` | Yes | Clean sheet (2.4): one clear "Pay ₹X (simulated)" button, the first test card preselected, one plain sentence above the button, the failed-payment path kept as a small text link "Try a failed payment". |
| 6 | "Next: pay with a test payment…" in the cart tile, the review screen and the chat card | `cart.tsx`, `review-order.tsx`, `ChatParts.tsx` | Yes | Same wording everywhere: "Next: pay. This is a simulated payment, no real money moves." |
| 7 | "Paid: ₹X … This was a test payment and no real money moved." | `payment.tsx:124` | Yes | Title "Payment complete (simulated)", keep the second sentence. |
| 8 | Order tracking: "Demo: progress is simulated." | `orders/[orderNo].tsx:101` | Yes | "Tracking is simulated. No food is being delivered." |
| 9 | "Demo order" tag on legacy sample orders | `orders.tsx:98` | Only for old rows | Keep the tag but reword "Sample order"; also clean old sample rows in the hosted database before release. |
| 10 | Chat limit fallback: "You've reached the demo limit for now…" | `lib/chat.ts:198` | Yes (fallback text) | "You've reached today's limit for this showcase. Please try again tomorrow." (the D-098 messages already cover the main cases). |
| 11 | "Illustrative photo(s)" label under many cards | `FoodImage.tsx`, `RestaurantCard.tsx`, `ChatParts.tsx`, menu top note | Yes, repeated | **One subtle note per screen** (2.5), credits stay in About → Photo credits. |
| 12 | Map placeholders: `MAP_BASE_URL = https://dawat-demo.example/` and a User-Agent saying "DawatDemoApp/0.1 (demo project…)" | `lib/osm.ts` | Sent to OpenStreetMap, not seen by users | Needs a real, stable URL you own (for example the GitHub repository page) as the Referer, and a User-Agent like `Dawat/0.1.0 (showcase app; contact: …)`. **Your decision (a public URL).** |
| 13 | Email login placeholder `you@example.com`, "6-digit code" | `EmailLogin.tsx` | Yes | Fine (normal). Check the **email itself**: sender name and the Supabase template wording (dashboard, yours). |
| 14 | "Waking up Dawat AI…" on slow requests | `LoadState.tsx` | Yes | Keep. It becomes important with Render's cold start (section 3). |
| 15 | No app version anywhere | n/a | Missing | Show "Version 0.1.0 (build N)" in About (read from `expo-constants`, already installed). |

**Already hidden in a release build (checked in code, and by `npm run check:release`):** the "Local data" badge (`__DEV__` only), the whole dev login panel, the **demo phone login** (it lives only inside the dev panel, so a release build has email login only, as D-088 requires), and the "Continue with Google" button (hidden until R4).

**Looks unfinished or dev-only, to fix in the same pass:** the payment test-values list (5), repeated photo notes (11), placeholder map URL (12), no feedback route, no version line, the 120-line "Profile → About" mix of legal text and settings.

## 2. Proposed replacements (all honest, none built)

### 2.1 First-launch welcome (replaces the banner)
Shown **once per install**, full screen, before Home; reachable again from Profile → About Dawat. The "seen" flag is device-wide (it must survive sign-out, unlike the per-user things the sign-out wipe clears).

> **Welcome to Dawat**
> Dawat is a showcase app for ordering food by chat, in English, Hinglish or Telugu.
> • Restaurant names and locations are **real**, from OpenStreetMap.
> • Menus, prices, orders and payments are **simulated**.
> • **No food is delivered** and **no real money is charged**.
> • Not affiliated with any restaurant.
>
> [ Got it, let's explore ]   Read more

### 2.2 Subtle lines on the screens that matter
One small muted line, not a banner:
- Restaurant menu (top): "Showcase app: menus and prices are simulated." (this replaces the separate "Photos are illustrative" line by joining it: "Menus, prices and photos are illustrative.")
- Cart and review: "Showcase app: nothing here will be delivered."
- Payment: a normal-size sentence **above** the Pay button, not a caption: "This is a simulated payment. No real money is charged, and nothing will be delivered."
- Order tracking: "Tracking is simulated."
- Any map screen: "© OpenStreetMap contributors" (unchanged, required).

### 2.3 Exact wording for your approval: the CLAUDE.md rule change
Today CLAUDE.md says (Data → Rules) "A visible **demo banner** on every app screen" and (Phase 7) "Every screen: demo banner". Proposed replacement for both places:

> **Showcase notice (replaces the every-screen demo banner; Saif-approved on <date>).** (1) On first launch a one-time "Welcome to Dawat" screen states that restaurant names and locations are real (OpenStreetMap), that menus, prices, orders and payments are simulated, that no food is delivered and no real money is charged, and that Dawat is not affiliated with any restaurant; it stays reachable from Profile → About Dawat. (2) The restaurant menu, cart, review, payment and order-tracking screens each carry a plain one-line simulated-data notice, and the payment screen states in normal-size text above the Pay button that no real money is charged. (3) Profile → About Dawat carries the full text, the version, "© OpenStreetMap contributors" and the photo credits. (4) "© OpenStreetMap contributors" stays on every map screen. (5) The README and the GitHub release notes begin with the same honest summary. A test checks that each of these notices exists and that no screen claims a delivery time, a rating or a real payment.

I will not edit CLAUDE.md until you approve (or change) that text.

### 2.4 Payment sheet (still no real money, no card typed)
- Header "Pay ₹X" with the server amount; the sentence from 2.2.
- Card / UPI chips as today; the first fixed test value preselected and shown as "Test card ending 1111" (the list stays one tap away under "Other test options").
- Primary navy button "Pay ₹X (simulated)". Secondary text link "Try a failed payment" (testers like to see the decline path; it is not a prominent button).
- The wording "test" stays honest; nothing implies a real gateway.

### 2.5 Photos
One note per screen: a single "Illustrative photos" line at the bottom of a list or under the first card, not one per card. About → Photo credits stays (author and licence per photo, the CC BY-SA terms). Rule kept: a vegetarian item never gets a non-veg photo (existing tests).

### 2.6 Send feedback (new)
Profile → **Send feedback** (and a link in About):
- **Email:** opens the mail app (`mailto:saif.dawat.app@gmail.com`) with a prefilled subject "Dawat feedback (v0.1.0)" and a short body template ("What happened / What did you expect / Your phone"). It adds the app version only. **It never adds the user's name, email or id**; the user can edit everything before sending.
- **GitHub Issues:** a second row, "Report a problem on GitHub", to `https://github.com/<owner>/<repo>/issues/new`. Needs the repository name and that it is public (**your decision**; I do not know the repo name).
- If no mail app exists, show the address as selectable text with a Copy button.
- Your address becomes public in the app; it is already used as the map contact. **Decision for you:** keep this mailbox for feedback (spam risk is yours to accept).
- The privacy notice gets one line: feedback by email goes to that mailbox, nothing is sent from the app itself.

### 2.7 Small things I would also do
- Version in About; app name, icon and splash are already set (wordmark on navy).
- Release strings go through one test: every screen with money has a simulated notice; no string contains "delivery in", "arrives", "ETA", a star rating or the word "real" next to a payment.
- Remove "Demo" wording from the places in table rows 8 to 10.

## 3. What a public GitHub release needs

**Backend (Render, free plan)**
- A deployed HTTPS backend. A release APK cannot talk to `http://` (cleartext is blocked), so nothing works until Render is up and `EXPO_PUBLIC_API_URL` points at it.
- **Cold starts:** a free web service spins down after 15 minutes without traffic and takes about a minute to spin back up (Render docs). The first request of a session can therefore take about a minute. The app already shows "Waking up Dawat AI…". Proposal: when the app opens, send one `GET /health` in the background so the server is waking before the user taps anything; make sure the app's request timeout is longer than a cold start (**VERIFY** the current value; the API client used 70 s earlier).
- **750 free instance hours a month** per workspace (Render docs). One service awake all month is about 720 to 744 hours, so an **always-on keep-alive ping would use almost the whole allowance**. Recommendation: no always-on ping; accept the cold start.
- `render.yaml` and `docs/DEPLOY_CHECKLIST.md` exist; you connect the repo and type the secrets, as before.

**Database (Supabase, free plan)**
- Free projects are paused after low activity over 7 days; Supabase says a few user queries a day is usually enough to avoid it (Supabase docs). Pause means the app is down until you press Resume (restorable for up to a year).
- **Keep-alive:** a once-a-day scheduled call that runs a real (tiny) database query. Free options: a scheduled GitHub Actions workflow in your repository, or a free cron service. It must hit a route that really touches the database: **VERIFY** that `/health` does; if not, a tiny new route is needed (a backend change, after the eval passes).
- Egress: you already got a warning once. Measure real egress after a few testers; the in-memory menu cache helps (D-053).
- Remove or hide from the hosted database: the old anonymous visitor accounts, the old sample orders, and the 3 fictional demo users if you do not want them there.

**Quota with strangers** (numbers from our own records, D-086, D-081)
- Flash-Lite allows about 500 requests a day; a chat turn costs about 2.2 requests; the global cap is **100 chat messages a day** and **12 per user**. In practice about **8 to 20 testers a day** before everyone sees "resting for today". Say so in the release notes; raise the caps only after you have measured a real day.
- Email login: every new user needs one email through your Gmail SMTP. **VERIFY** Gmail's and Supabase's daily sending and rate limits before inviting many people. Public sign-up can be spammed; **VERIFY** Supabase's sign-up rate limits and whether you want a CAPTCHA.
- Gemini and Groq receive the chat text; the privacy notice already says so.

**Build, versions, updates**
- `app.json`: `version` (what people see, for example 0.1.0) and `android.versionCode` (must increase by 1 every release; the `apk` EAS profile does this automatically). Tag the GitHub release `v0.1.0` and name the file `dawat-0.1.0.apk`.
- **Signing:** always build with the same EAS-managed keystore. If it changes, people cannot update over the old app (they must uninstall and lose local data). R4's Google client is also tied to that keystore's SHA-1.
- **Updates:** `expo-updates` is **not** installed, so installed apps never update by themselves. An update means a new APK on Releases; people install it over the old one (same package, same signing, higher versionCode) and keep their data. Later options: an in-app "New version available" check against the GitHub Releases page (small, no key; **VERIFY** rate limits), or EAS Update for JavaScript-only fixes (adds a runtime-version rule and a free-tier limit, **VERIFY**). My recommendation: ship v0.1.0 with manual updates, add the in-app check in the next release.
- **EAS cloud builds do not see `mobile/.env`.** The public values (`EXPO_PUBLIC_API_URL`, the Supabase URL and publishable key) must be set in the EAS build environment (**VERIFY** the current EAS way to do that); the `apk` profile currently has `env: {}`.
- Install friction for strangers: Android asks to allow "install unknown apps" and may show a Play Protect warning for an app not from the Play Store (**VERIFY** wording). The release notes should show the steps with screenshots and the APK's SHA-256 so people can check the file.

**Release notes and README (the same honesty, first)**
- First lines: what Dawat is, "showcase app", what is real and what is simulated, no delivery, no money.
- Install steps, known limits (daily quota, cold start of about a minute, Android only), how to give feedback, privacy summary (what is collected, how to delete the account), attributions (OpenStreetMap, photo credits), and the licence statement. **The README says "License: not yet chosen, all rights reserved".** Distributing an APK to the public raises that question, so **decide a licence or an explicit terms line before publishing** (CC BY-SA photos and ODbL data have their own attribution duties, which the app and notes already cover).

## 4. Proposed order (each its own module, tests and planted bugs; agent, prompt and backend stay frozen until eval passes 2 and 3 are done)

1. **R-1** First-launch welcome + About Dawat page + version (device-wide "seen" flag; tests: shown once, survives sign-out, reachable from About, accessibility).
2. **R-2** Replace the banner with the subtle notices (2.2); update `a11y` and copy tests; a "honesty scan" test over every string.
3. **R-3** Payment sheet clean-up (2.4) and the wording in rows 6 to 10.
4. **R-4** Photo notes: one per screen (2.5).
5. **R-5** Send feedback (2.6).
6. **R-6** Map URL and User-Agent (needs your public URL); warm-up `GET /health` at launch.
7. **R-7** (backend, after passes 2 and 3) a database-touching keep-alive route if `/health` does not touch the database.
8. **R-8** Release docs: `docs/RELEASE.md` (build, version bump, SHA-256, GitHub release, notes template), README top section, a pre-release checklist run by Claude, then your phone check.
9. Then R4 (Google sign-in, `docs/R4_GOOGLE_SIGNIN_PLAN.md`) and the deploy, as already planned.

## 5. Decisions for you

1. Approve or edit the **CLAUDE.md showcase-notice wording** (2.3) and the **first-launch text** (2.1).
2. Keep a failed-payment link on the payment sheet, or remove it from the public release?
3. Feedback: email only, or email + GitHub Issues? (If Issues: the repository name, and that it is public.)
4. A real public URL for the map Referer (for example the repository page).
5. A licence or terms line for the public release.
6. Manual APK updates for v0.1.0, with an in-app update check later (recommended), or something else.
7. Whether to hide the 3 fictional demo users and old sample orders in the hosted database before release.
