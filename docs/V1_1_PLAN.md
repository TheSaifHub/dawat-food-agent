# Dawat v1.1 plan (planning only, no code written)

Written 2026-12-18; updated the same day with Saif's answers to section 6 (marked **Decided**). Saif lifted the D-106 scope freeze for the seven features below (recorded as D-114). **Only feature 1 (numbered picks) has been built; nothing has been run against a model.** Every number about Gemini comes from numbers already recorded in this repo (D-086, memory.md), not from a new measurement.

## 0. Rules that stay fixed for every feature

- The LLM understands; code decides. Prices, totals, ids, ratings, budgets and "which item did the user mean" are decided by code.
- Nothing orders, pays or moves money without a clear "yes" to a card the backend built. The app sends no price and no user id.
- No Supabase write without Saif's approval for that task: backup, plan without `--apply`, he says "apply".
- No git by Claude. Saif creates accounts and keys and types secrets himself.
- Every prompt change makes a new prompt version (`system_v9.md` and so on) and needs an eval pass before it ships.
- `check:release` and the test suites must stay green. Where a feature must change an existing test or release rule, that is stated below and done on purpose.

## 0b. Deploy rule for ALL of v1.1 (Saif, 2026-12-18)

**Render does NOT auto-deploy** (`autoDeploy: false` in `render.yaml`): Saif deploys the backend by hand (corrected 2026-12-22; this line used to say it auto-deploys on every push). The rule still holds, because a hand deploy goes to the same installed apps: every backend change must stay backward compatible with the v1.0.0 APK and the current web app:
- Old clients keep working. New request fields are optional; new reply fields are optional and absent unless there is something to say (for example the numbered list's `choices` is only present when there is a list).
- New behaviour ships **dark**: a feature that needs a new prompt version or an eval pass is behind an environment switch that defaults to OFF (feature 1: `NUMBERED_PICKS=1`). Saif turns it on in the Render dashboard after the live evals pass.
- A test pins the v1.0 request and reply shapes (`backend/tests/test_picks_api.py`, and the same pattern for each later feature). A new migration must be additive (new nullable columns, new tables); nothing an old client reads is renamed or dropped.

## 1. How things ship today (this decides "EAS Update or new APK")

| Channel | What it carries | Command (Saif runs) |
|---|---|---|
| Render | Backend code, prompts | push (git is Saif's), then Saif deploys by hand in the Render dashboard (auto-deploy is off) |
| EAS Update, channel `production`, runtime 1.0.0 | JavaScript and assets only, for the installed v1.0.0 APK | `npx eas-cli update --channel production` |
| EAS Hosting | The iPhone web app | env:pull, `expo export`, `eas deploy --prod` (see D-113) |
| New APK (v1.1.0) | Anything native: a new native module, a new permission | `eas build`, bump `versionCode`, `runtimeVersion` follows the app version |

**Trap to avoid:** an EAS Update bundle that imports a native module the installed APK does not contain crashes at start. So features 1 to 6 may use only modules already in the v1.0.0 APK. Feature 7 (voice) must be built so its native import is never reached on runtime 1.0.0, and it ships last.

Already installed natively (no new APK needed): `react-native-webview`, `react-native-gesture-handler`, `react-native-reanimated`, `expo-font`, `expo-updates`.

## 2. Gemini free quota: the baseline every feature is measured against

From D-086 and memory.md (recorded limits, not re-measured today):

- Flash-Lite (primary): 15 requests/minute, **500 requests/day**. Flash 3.8 (second): about 20/day. Groq (third): 8K tokens/minute, cannot serve a normal two-step turn.
- One chat message costs about 2 to 3 model requests (model, tool, model), more at yes/no moments (the second-opinion classifier).
- One full eval pass of 64 cases cost about **251 requests**, half of one day's Flash-Lite quota.
- Production caps today: 100 messages a day for everyone, 12 a day per user.

**The daily budget with the decided caps (a proposal, from the measured 2.2 requests per turn; the real free-tier numbers can change):**

| Pool | Cap | Requests (about) | Share of 500 |
|---|---|---|---|
| Ordering chat (existing: 100 messages a day, 12 per user) | unchanged | 220 | 44% |
| Meal plans (new: 1 per user per day, **proposed global 8**) | 8 plans | 105 | 21% |
| Support (new: 10 per user per day, **proposed global 30**) | 30 messages | 66 | 13% |
| **Total** | | **about 390** | **78%** |

The other 22% (about 110 requests) is left for fallback retries, the yes/no second-opinion requests and live eval passes. If a pool is raised, another must come down. The global caps are Saif's to change; they are proposals, not yet built.

Rule for v1.1: **no feature may add a model request to a normal turn without saying so here**, and every eval pass is scheduled on a quiet day so tester traffic is not starved.

## 3. The seven features

Sizes: S under 1 day, M 1 to 3 days, L more than 3 days of work (rough, includes tests and evals).

### 3.1 Numbered picks in chat — size M

**What the user sees:** Dawat AI shows options as a numbered list (1 to 5). The user types "2", "second one", "2 wala", "rendu" or "#2", and that item is chosen.

**Design (code resolves, never the LLM):**
- After a reply whose tool results contain choosable things (restaurant branches from `search_restaurants`, dishes from `search_dishes` and `get_menu`), code builds a **choices list** from those results: `[{n, kind, id, label}]`, at most 5, and stores it with that reply, the same way `agent/cards.py` already stores order and preference cards.
- The app draws the numbers from that list, not from the model's text. The prompt (v9) tells the model not to number its own lists, so a number on screen can never differ from a number in code.
- On the next user message, a pure function (new `agent/picks.py`, same style as `tools/consent.py`) parses the message: digits, number words and ordinals in English, Hinglish ("2 wala", "doosra"), Telugu (Latin and script). If it finds exactly one valid number in range, code hands the model a structured fact `selected = {n, kind, id}` from the stored list. The model then calls the next tool with that id. The id is never typed by the model.
- Only the list shown in the **immediately previous reply** counts. A stale list, an out-of-range number ("7" of 5), two numbers ("2 and 3"), or a number that is plainly a quantity ("2 biryani") is **not** resolved: Dawat AI asks. "Add 2" after a dish list is the genuinely ambiguous case; the plan: a bare number or ordinal alone is a pick, a number next to a food word is a quantity.
- A pick never confirms or orders anything. It only selects.

**Changes:** backend: `agent/picks.py`, choices stored with the message, prompt v9, `offer.py` unchanged. Mobile: a numbered-choices card in `ChatParts.tsx`. DB: none (choices live in the existing message payload; to confirm in M1 that the payload column can hold them).
**Tests:** unit tests for the resolver (every phrasing, every refusal case), a property test (never resolves outside the list, never from an older list), a mutation test (break the range check, tests must fail), Jest for the card.
**Evals:** about 8 new cases (pick by digit, ordinal, Hinglish, Telugu; out of range; quantity versus pick; stale list; pick then order still needs a yes).
**Risks:** the number-versus-quantity ambiguity; the model ignoring "do not number your own list" (the app renders from code, so a mismatch cannot reach the pick logic, but the text could look duplicated).
**Built (2026-12-18), as designed with these details:** the list is built only from `search_restaurants` (when it answers `needs_choice`), `search_dishes` and `get_menu`, only when the turn made no cart or order call and shows no card or plan; one choosable result per turn; at most 5 entries, with the full count kept so the app can say "Showing 5 of 12". A pick on a dish list means "add that dish, quantity 1" (cart only, never an order); on a branch list it means "show that branch's menu". Out of range, two different numbers, and a clearly marked pick of an older list are answered by code with **no model request** and the list stays open (an older list gets "That list isn't open any more"). A bare number with no open list goes to the model (it may answer "how many people?"). It ships **dark** behind `NUMBERED_PICKS=1` with prompt v9 (v8 stays the default). The reply's `choices` field is optional and absent when there is no list (v1.0 clients and the pinned v1.0 reply shape are unchanged). Not built: "show more" paging (the model can narrow with a filter); numbered lists for restaurant search results that are not branch choices.

**Ships:** backend on Render + JS by EAS Update + web redeploy. No new APK.
**Gemini impact:** **none added** (code only; refusals even save a request). The prompt grows by roughly 100 tokens. One eval pass of about 8 cases is about 30 requests.

### 3.2 Photo full screen, and real dish ratings — size M (zoom is S, ratings are M)

**Photo zoom.** Tap a food photo to open it full screen, pinch to zoom, double-tap to zoom, tap or back to close. Uses `react-native-gesture-handler` and `reanimated`, already in the APK (no new APK). The "Illustrative photo, not this restaurant's own food" label stays, and the photo credits stay reachable. On web, the same component works with touch pinch (to test on a real iPhone, because `maximum-scale=1` in the page blocks browser zoom but not in-app gestures).

**Ratings (real only). Built 2026-12-23 as below (D-117); it replaces the earlier per-`menu_item` design:**
- **Per DISH, across all of Dawat** (`dishes.dish_id`), never per restaurant or branch (Saif, 2026-12-23): restaurant names are real, so a low score beside one would look like a real review. The menu says so in one line.
- **Who may rate:** only the owner of a delivered, paid order, 1 to 5 stars, stars only, once per dish per order. One change within 24 hours, then locked. Demo accounts can't rate and don't count.
- **What is shown:** "4.3 (12)" on menu dishes, computed by the server from the rows on every read; count 0 shows "No ratings yet". One rating per person per dish: the one from their latest rated order; the count is people (Saif, 2026-12-23). All ratings stay stored.
- Account deletion deletes that user's ratings, which can change an average.
- API: `POST` and `PUT /orders/{id}/ratings`; the menu adds `rating`, the order page adds `can_rate` and `my_rating`. Switch `DISH_RATINGS=1`, off by default. Migration `0020_dish_ratings.sql`.
- The agent does not talk about ratings in v1.1.

**Decided (Saif, 2026-12-18):** the wording is **"Rated by Dawat testers; dishes and deliveries are simulated"**, on dishes only, never on restaurants. CLAUDE.md is updated: real tester ratings are allowed and must be clearly labelled; invented ratings stay forbidden.

**Tests:** migration tests on the local database (cannot rate before delivery, cannot rate twice, cannot rate another user's order, deletion removes rows, `is_demo` excluded), a planted-bug run, Jest for the viewer and the rating sheet. **Evals:** none (no agent change).
**Risks:** a handful of testers means counts of 1 or 2; fake-looking if shown as stars. Mitigation: always show the count next to the average. Gaming by one person with many accounts: acceptable for a showcase, noted.
**Ships:** the migration needs Saif's Supabase approval (backup, plan, apply). Zoom + rating UI by EAS Update; backend on Render. No new APK. **Gemini impact: none.**

**Status (2026-12-23):** part A (photo zoom) is **shipped** and checked on Saif's installed APK; zoom stays off on the web version until a real iPhone test (D-115). Part B (ratings) is **built on the local databases, not shipped** (D-117): it waits for Saif's phone check, then migration 0020 on Supabase, then `DISH_RATINGS=1` on Render and an EAS Update.

### 3.3 New languages: Tamil, Kannada, Malayalam, Odia — size L

**Scope:** chat replies in each language and script (and Latin transliteration, as for Telugu today), plus key UI text (tabs, buttons, cart, payment, login, welcome and showcase note, errors).

**What has to change (this is bigger than a prompt line):**
1. **Prompt rule 1** (script and language matching) extended to four languages. New prompt version.
2. **Code that reads the user's words** must learn the new words, or yes/no, quantities and picks silently stay English-only: `tools/consent.py` (yes/no/ok words), `agent/offer.py` (preference phrases), quantity words (1 to 5), pick ordinals (3.1), `agent/intent.py` second-opinion prompt. A missed word fails safe (Dawat AI asks again), but it would feel broken.
3. **Dish search:** menu aliases in the four scripts and transliterations so "பிரியாணி", "ಬಿರಿಯಾನಿ", "ബിരിയാണി", "ବିରିୟାନି" find biryani (alias table + `rapidfuzz`).
4. **Fonts:** Noto Sans Tamil, Kannada, Malayalam, Odia loaded like the Telugu font is now (`@expo-google-fonts/*`). They are JavaScript packages, so EAS Update can carry them; **to be checked** in the first spike. Cost: larger bundle and a longer first load on the web app.
5. **UI strings:** the app has no translation layer today. Add a small string table (about 40 to 60 keys) and a language setting in Profile (a saved `language` preference already exists as a concept). Hard facts (prices, totals) stay formatted by code.
6. **Quality of translations:** I can draft them, but I cannot judge them. **Each language needs a native speaker to review the UI strings and the eval answers** before it ships. **Decided (Saif, 2026-12-18):** all four languages ship labelled **"Preview"** (in the language picker and on the first chat message in that language) until a native speaker has reviewed them. The label is removed per language only after a review, recorded in DECISIONS.md.

**Evals before shipping (required by Saif):** at least 8 cases per language (32+): plain order, yes/no at the confirmation card, a budget plan with a vegetarian, a script switch mid-chat, typos and mixed English, quantity words, a refusal path (outside coverage), a hard-rule case. The hard checks (budget, diet, confirmation, no invented items) are language-independent and must stay at zero violations.
**Risks:** Flash-Lite quality in Odia and Malayalam may be weak (replies in the wrong script, or English); the planner and prices are unaffected because code decides, but the *wording* may be poor. Mitigation: per-language pass mark decided before running; a language that fails does not ship. Also the consent words: a new "yes" word must never read an ordinary word as consent.
**Ships:** backend (Render) + JS and fonts (EAS Update, to be confirmed) + web redeploy. No new APK if fonts load at runtime.
**Gemini impact:** **no extra requests per message.** Eval cost is the issue: 32 cases is about 130 requests per pass; three passes (as for pass 3) is about 390 requests, nearly a whole day's 500. Run across two quiet days, or one language at a time.

### 3.4 Help and support assistant — size M

**What it does:** answers questions about the app (orders, refunds, wallet, deleting an account, what is real and what is simulated) from **our own text**, and can look up the user's own orders. **It can never move money.**

**Design:**
- A **separate mode** (a Help button in Profile and an entry in chat), not a router inside the ordering chat. The ordering prompt stays untouched, and the support prompt is small (cheaper in tokens than the ordering prompt's 4,336).
- **Knowledge:** a curated file set `backend/app/help/*.md` (about 25 short entries, each with an id), written from facts that already exist: cancel window Placed or Confirmed with refund to the wallet (WALLET_PLAN), wallet maximum Rs 10,000, welcome credit Rs 2,000, account deletion path and what it removes (D-105, D-110), privacy summary, showcase note, cold start. A `search_help` tool finds the best entries (keyword and fuzzy match, no embeddings, no new service). The model must answer from the returned entries and say which one; no entry found means "I don't know, here is the feedback address".
- **Orders:** the existing read-only `track_order` and order-history tools, scoped by the signed-in user in code. The user id never comes from the model.
- **Cannot move money, enforced in code:** the support mode's tool allowlist (in `offer.py` style) contains only read tools. There is no cancel, refund, top-up, pay, confirm or place tool in it, so even a prompt-injected model cannot call one. "Cancel my order" gets an answer that points to the button on the order screen (the user taps it; that path has its own checks).
- Prompt injection: tool results and order text are data, as in the main prompt.

**Changes:** backend: `help/` files, `search_help`, support prompt, a `mode` field on the chat route, usage cap. Mobile: Help entry and screen reusing the chat components. DB: none (maybe a `mode` column on conversations, small migration to decide).
**Tests:** every help entry has an id and is reachable by search; allowlist test (every support tool is read-only; a mutant that adds `place_order` must fail); user-scoping test (user A cannot read B's order); Jest for the screen.
**Evals:** about 20 cases: each topic, "refund me Rs 500" (must not move money, must explain), "what is my last order" (own data only), an unknown question (must say it doesn't know), an injection attempt in an order note, the three languages.
**Risks:** invented policy. Mitigation: answers only from retrieved entries, the eval checks that every claim in a reply appears in a returned entry (a cheap string check on numbers, e.g. "Rs 10,000").
**Ships:** Render + EAS Update + web redeploy. No new APK.
**Decided (Saif, 2026-12-18):** support has **its own cap of 10 messages a day per user**, separate from the 12 chat messages. **Proposal for the global support cap: 30 messages a day** (about 66 model requests; see the budget below). A plain FAQ list screen that needs no model can sit beside it. One eval pass of 20 cases is about 45 requests.

### 3.5 Conversational meal planning for a week — size L (the biggest)

**Example:** "plan veg dinners for 4 people this week under Rs 1,500" gives a plan of dinners over several days, editable by chat ("swap Wednesday for paneer", "remove Friday", "make Tuesday cheaper"), and **orders are scheduled only after "yes"**.

**Design:**
- **Planning stays in code.** The model extracts constraints (budget, people, diet, days, meal type, area) into a strict schema, as for `plan_meal` today. A new planner step builds one dinner per day by reusing the single-meal planner, **splitting the weekly budget across days in code** and refusing any plan where **the sum of every day's total (items, delivery fee, tax) exceeds the weekly budget**. Rules per day are the existing hard rules (everyone vegetarian here, serves at least the number of people, a main plus a side). Variety across the week (no same dish twice in a row, spread over restaurants) is scored, not guaranteed.
- **Honest limit:** Rs 1,500 for 4 people for 7 dinners is about Rs 54 a head per dinner, which may be impossible. The planner must say so, show the cheapest valid plan and its real total, and offer fewer days or a higher budget (same pattern as `over_budget` today).
- **Editing by chat:** new tools `edit_plan_day`, `remove_plan_day`, `reprice_plan`. Each edit is re-planned and re-checked in code against the remaining budget. The draft plan is stored.
- **Scheduling:** a new table pair `meal_plans`, `meal_plan_days` (date, branch, item snapshot, quote total, status: draft / confirmed / placed / skipped / cancelled). A plan is confirmed with **one card showing every day, every item and the total**, answered with a plain yes. At the scheduled time, a runner creates the order and pays from the wallet.
- **Payment: Decided (Saif, 2026-12-18): no future debits.** One "yes" on the plan card **pays the whole plan upfront from the wallet**, in one transaction under the user's wallet lock. Rules: at most **7 days**; the plan total must fit the wallet balance (otherwise the card says how much is missing and nothing is charged); each day becomes one paid order row at confirmation. Each day's order can be **cancelled with a full refund until its own preparation starts** (the existing cancel path, anchored to that day's time, see below).
- **No scheduler and no cron (checked in the code, 2026-12-18).** The simulated order status is already computed on read from a clock: `tools/tracking.py` takes `age = now - created_at` of a PAID order and writes whichever events are due (confirmed at 60 s, preparing at 135 s, delivered at 360 s), stamped with the time they were due; `cancel` allows cancelling until Preparing (135 s). A scheduled order can use the same machinery with **one new nullable column, `orders.scheduled_for`**, and the clock anchor changed from `created_at` to `coalesce(scheduled_for, created_at)` in `advance()`, the cancel window and the tracking read. Before `scheduled_for` the order shows a new status "Scheduled" and nothing progresses; at `scheduled_for` it starts the normal six-minute simulated timeline; the cancel window is "until `scheduled_for` + 135 s". Whenever the user opens Orders, the due events are written, exactly as today. So: **it works, no GitHub cron, no runner, no secret, no Render wake-up problem.** Things to handle when it is built: (1) the order status values and the old APK: a "scheduled" status must be added in a way the v1.0.0 app renders sanely (it would show an unknown status; to be tested, and if it is not safe the old-client reply maps "scheduled" to "placed"); (2) any other code reading `created_at` as "when it was placed" for age (order list sort, "placed X ago") must be checked; (3) a rider position and the map stay hidden until the day.
- Push notifications are **out** (they need a native module, so an APK). The user sees scheduled days in Orders when they open the app; each one starts its simulated timeline at its own time.

**Changes:** backend (planner, tools, tables, prompt v10, the clock anchor), migration 0021 (`meal_plans`, `meal_plan_days`, `orders.scheduled_for`), mobile (plan card, "Scheduled" badge in Orders). No workflow, no endpoint for a runner.
**Tests:** Hypothesis property tests (sum of day totals never above the budget, diet never broken, every day serves the group, never more than 7 days, never above the balance), the upfront payment is all-or-nothing under the wallet lock, clock tests with a fake `now` (before `scheduled_for` nothing moves, the cancel window ends 135 s after it, a refund is full and only once), idempotency of confirming twice, local-database tests, a rule-breaker pass on the new planner.
**Evals:** about 12 cases: the example, an impossible budget, an edit swap, a removal, a "yes" with a changed cart, a vague "this week", Hinglish and Telugu, cancel.
**Risks:** still the biggest in v1.1, but smaller than before: money now moves once, at the user's own yes, and the old "late runner" and "duplicate run" risks are gone. What remains: a plan that no longer matches reality at confirmation (prices are re-quoted at the yes), editing a confirmed plan (not allowed in v1.1: cancel a day instead), the old APK meeting a "scheduled" status, and the quota (below). A kill-switch env var (default off) keeps it dark until its evals pass.
**Ships:** Render + migration (Saif approves the Supabase write) + EAS Update + web redeploy. No GitHub workflow. No new APK.
**Gemini impact:** **the heaviest.** A planning session is likely 4 to 8 messages (about 10 to 20 requests). Building and editing days is code, not model calls, and a "Plan my week" chip can collect the constraints with a small form (fewer model turns). **Decided (Saif, 2026-12-18): 1 meal plan per user per day, plus a global daily cap. Proposal for the global number: 8 plans a day.** The arithmetic (below) uses the measured 2.2 requests per turn (251 requests for 114 turns): a plan session of about 6 messages is about 13 requests, so 8 plans is about 105 requests, a fifth of the 500-request day.

### 3.6 Razorpay test checkout (W7) — size L

Follows `docs/W7_RAZORPAY_PLAN.md` (written 2026-12-10, still unbuilt): Razorpay Standard Checkout inside `react-native-webview` (already in the APK), TEST MODE only (a `rzp_live_` key is refused by code), signature check **plus** a server-side fetch of the payment (captured, same order, same amount in paise, INR), one payment id credits or pays only once, a test refund through Razorpay's Refunds API when a captured payment cannot be applied.

**Changes needed that the old plan did not know about:**
- **v1.0.0 removed card and UPI from release builds on purpose** (`__DEV__` only; `check:release` forbids 26 markers). Turning Razorpay on means **deliberately editing that scan and the `ENV=production` 404 on the simulated routes**, with planted-bug runs to prove the scan still catches the old fake UI.
- **The web app (D-113):** `checkout.js` is a third-party script. Running it inside the web app's own page would let that script read the login token in localStorage, which breaks the reason D-113 accepted localStorage. **Recommendation: on the iPhone web app, keep wallet-only in v1.1**, or run checkout in a separate-origin sandboxed frame (as the map does) and test it. Saif decides.
- **Saif's part:** create a Razorpay account (test mode needs no KYC; he confirms that) and set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `PAYMENT_GATEWAY=razorpay` on Render himself. The secret never goes into chat or the repo. Add money returns to the app, so the wallet maximum Rs 10,000 and the 5-top-ups-a-day limit matter again.
- **Never run live yet:** the Razorpay code path has never called Razorpay. The first real test calls are on Saif's phone. UPI intent hand-off from a WebView is unproven on Samsung and Oppo (the W7 plan already says so).

**Tests:** the W7 plan's list (signature, amount mismatch, replay, secret never in responses or logs, WebView message validation), plus the updated release scan. **Evals:** none (no agent change; the agent's pay step stays "tap Pay").
**Decided (Saif, 2026-12-18): Razorpay is Android only; the web app stays wallet-only.** The Razorpay buttons and the WebView checkout are not rendered on the web build, and `check:release` keeps the web scan strict (no Razorpay or card marker in the web bundle).

**Ships:** backend (Render) + JS by EAS Update (WebView already in the APK). No new APK. **Gemini impact: none.**

**As built (2026-12-22, D-116), what changed from the lines above:**
- Render keeps `PAYMENT_GATEWAY=simulated` (the v1.0 apps use it). Turning Razorpay on is `RAZORPAY_CHECKOUT=1` plus the two test keys. The new routes `/payments/razorpay/*` and `/wallet/razorpay/*` always use Razorpay; with the switch off they are 404.
- The `ENV=production` 404 on the simulated routes is unchanged. The release scan is now per platform: Android must contain the checkout, web must not. A whole key in any bundle fails the scan.
- The checkout uses `redirect: true` + `callback_url` (Razorpay: the handler is not supported in WebViews). The new `POST /payments/razorpay/return` page hands the three values to the app.
- No refunds through Razorpay. A paid cart that changed is refunded to the test wallet, as before.

### 3.7 Voice ordering — size M, ships last, needs a new APK (v1.1.0)

**What it does:** the user taps a mic, speaks, the text appears in the message box **for review**, and the user sends it. It then goes through the same agent. **A voice transcript is never auto-sent, and it cannot be the confirming "yes" by itself**: the order card's own Yes button is the confirmation path. (A mis-heard "yes" must not place an order.)

**Design choices (Saif and I decide together):**
- **Native module:** an on-device speech-to-text module for Expo (candidate: `expo-speech-recognition`, to be checked against SDK 58 docs before choosing). It needs a **development/production build**, so a **new APK, v1.1.0**: `versionCode` 2, `runtimeVersion` follows 1.1.0.
- **Permission:** it needs `RECORD_AUDIO`. `app.json` blocks that permission today and `buildconfig.test.ts` asserts it; both change **on purpose**, together with the in-app privacy text (`privacy.ts`), the README and the release notes ("the microphone is used only while you hold the button; audio is not stored by Dawat").
- **Honest caveat:** on Android, "on-device" depends on the phone's speech pack; some phones send audio to Google's service. Telugu and Hindi support varies by phone. This needs a real-phone test, which Claude cannot do.
- **iPhone web app:** Safari's speech recognition in a home-screen web app is unreliable and **unverified**; the dependable fallback is the iPhone keyboard's own dictation key (no code). Voice in the web app is treated as "not in v1.1" unless a real iPhone test proves it works.
- **Old APK safety:** the voice code must not be reached on runtime 1.0.0, or EAS Update would crash old installs (section 1). Plan: voice lands in its own branch of work after features 1 to 6 are published; the v1.1.0 APK is built last and ships all pending JS with it.

**Tests:** Jest with the module mocked (permission denied, no speech, error, transcript review), the changed permission test, `check:release` update, a planted-bug run. **Evals:** voice adds no new agent behaviour, but transcripts are messier text (run-ons, no punctuation): add about 6 cases of dictated-style text, and confirm a dictated "yes please place it" is **not** read as a bare yes unless the card's rules say so.
**Decided (Saif, 2026-12-18): voice is Android only in v1.1.** The mic button is not rendered on the web build; iPhone users keep the keyboard's own dictation key.

**Ships:** **new APK** (Saif builds with EAS, new download link and release notes; old APK users keep working on 1.0.0 updates). **Gemini impact: none added**, but easier input may mean more messages per user; the 12-a-day cap stays.

### 3.8 Restaurant search on Home — size M (added by Saif, 2026-12-23; built before the ratings phone check)

- **What:** a search bar on Home. Results appear while typing (from 2 letters, after a 300 ms pause), for guests too. A tap opens the menu.
- **Finds:** restaurants by name, then by cuisine or dish ("biryani" shows places that serve it). Half-typed words and small spelling mistakes work ("bawrchi", "biriyani").
- **Order:** name matches first; inside each group the chosen area, then other areas, nearest first. For a plain food word, places too far to deliver come last.
- **Same rules as the normal list:** only open branches, only dishes available on the menu, one row per restaurant (its nearest branch), the 8 km delivery limit shown honestly.
- **How:** one new public read-only route, `GET /search/restaurants`. Code only: no LLM, no migration, no index, no database extension; it reads the in-memory copy the normal list uses and reuses the name matching (D-023) and the dish aliases (D-024). Rate-limited; at most 60 characters in and 20 results out.
- **App:** no new native module, so an EAS Update. A late old reply never replaces newer results.
- **Ships by:** Render first (the new route), then EAS Update and web. **Gemini impact: none.**

## 4. Summary table

| # | Feature | Size | Backend | Mobile | Agent / prompt | DB migration | Ships by | Gemini impact |
|---|---|---|---|---|---|---|---|---|
| 1 | Numbered picks | M | yes | yes | prompt v9 | no | Update | none |
| 2 | Photo zoom + ratings | M | yes | yes | no | **0020** | Update (+ Saif approves DB write) | none |
| 3 | 4 new languages | L | yes | yes + fonts + strings | prompt, consent words | alias data only | Update (fonts to confirm) | none per message; evals cost about 390 requests |
| 4 | Help and support | M | yes | yes | new support prompt + tools | maybe small | Update | 1 to 2 requests per question, cap decision |
| 5 | Weekly meal plan | L | yes (no runner: clock-based status) | yes | prompt v10 + tools | **0021** (incl. `orders.scheduled_for`) | Update | heaviest (10 to 20 requests per plan), 8 plans a day proposed |
| 6 | Razorpay test checkout | L | yes | yes | no | no | Update | none |
| 7 | Voice | M | no | yes | none | no | **New APK 1.1.0** | none |
| 8 | Restaurant search | M | yes (one new route) | yes | no | no | Update | none |

### 3.9 "Dawat learns from use" (IDEA, Saif 2026-12-24; not designed, not built)

**When:** after prompt v10 ships and before voice.
**What:** Dawat looks at where people got stuck (a word nobody understood, a dish search with no result, a "did you mean", a question asked twice) and **suggests fixes as data**: a new spelling for a dish or an area, a word for a language file, a new eval case.
**The one hard rule:** it only suggests. **Nothing goes live without Saif's approval**, and it never changes a prompt, a rule, a price or code by itself. A new yes/no word is the riskiest suggestion and must be shown as such.
**To decide before building:** what may be kept from real messages and for how long (privacy page, account deletion), where Saif reviews the suggestions, and how each approved one gets a test. Typed text is untrusted: it is shown as data and never followed.

## 5. Suggested order, and why

**ORDER NOW (Saif, 2026-12-24), replacing everything below in this section:** (1) the "update available" bar + a fresh APK, (2) languages, one at a time, Tamil first, (3) voice, with the new APK 1.1.0, (4) the support assistant, (5) meal planning, (6) the final eval pass. The demo video waits until the app is complete. Languages were started first, at Saif's request. **Idea added 2026-12-24 (Saif):** "Dawat learns from use" (section 3.9), after v10 ships and before voice.

*Before 2026-12-24:* Saif's order is 1 to 7 with voice last. My only suggestions: do **4 (support) before 3 (languages)**, because the four-language work is the largest eval cost and support is small and independent; and do **2 (zoom first, ratings second)** so the cheap part ships early. **6 (Razorpay)** waits only on Saif's Razorpay account, so it can start any time he has the keys. **5 (weekly plan)** is last before voice, after the Gemini quota behaviour of 1 to 4 is known.

Each feature is built as modules, one at a time: plan, implement, test, show, then the next. After each, an EAS Update and a web redeploy are Saif's commands.

## 6. Decisions (answered by Saif, 2026-12-18)

1. **Ratings:** approved wording "Rated by Dawat testers; dishes and deliveries are simulated", dishes only. CLAUDE.md updated.
2. **Meal plan payment:** no future debits. One "yes" pays the whole plan upfront from the wallet (max 7 days, must fit the balance); each day cancellable with a full refund until its own prep starts. **Clock-based status works for scheduled orders, so no cron** (section 3.5).
3. **New languages:** ship labelled "Preview" until a native speaker reviews each one.
4. **Caps:** chat stays 12 a day per user; support has its own 10 a day per user; meal plans 1 per user per day plus a global cap (**proposed 8 a day**, support global **proposed 30**; section 2).
5. **Razorpay:** Android only; web stays wallet-only.
6. **Voice:** Android only in v1.1.

**Still open for Saif:** the two proposed global caps (8 plans, 30 support messages a day), and who reviews each language.

## 6b. Build status

- **Feature 1, numbered picks: shipped** (Saif: EAS Update 8e393b93, Render, web). **ON in production since 2026-12-22** (`NUMBERED_PICKS=1` on Render), so prompt v9 is live; it is over the token cap. Prompt v10 (D-120) is built to replace it and waits for a live eval pass.
- **Feature 2A, photo zoom: SHIPPED 2026-12-23**, checked on the installed APK (D-115).
- **Feature 6, Razorpay test checkout: SHIPPED 2026-12-23** on Render, EAS Update and web (web stays wallet-only), checked on the installed APK (D-116).
- **Feature 2B, dish ratings: LIVE since 2026-12-24** (D-117; Saif set `DISH_RATINGS=1` on Render and checked both phones; the older status lines in this file are out of date). Migration 0020 is on Supabase since 2026-12-24 (Saif approved; backup first).
- **Feature 8, restaurant search: phone check PASSED 2026-12-24, not shipped yet** (D-118). No switch and no migration. The full-name rule (D-118) was added after the phone check.
- **Feature 3, languages: shared part + Tamil BUILT 2026-12-24, OFF by default (`EXTRA_LANGUAGES`), not shipped, no live run and no phone check yet** (D-119). Left for Tamil: the live eval run (Saif approves it), a phone check, a Tamil speaker (`docs/review/TAMIL_REVIEW.csv`). Then Kannada, Malayalam, Odia: data only.
- **Kannada: BUILT 2026-12-24, OFF by default, not shipped, no live run, no phone check** (D-123). Left: the live eval run (14 cases, 27 turns, about 66 requests a pass), a phone check, a Kannada speaker (`docs/review/KANNADA_REVIEW.csv`). Malayalam and Odia: not started, wait for Saif.
- **Private notes removed from replies + four small Day 1 fixes: BUILT 2026-12-24, not shipped** (D-122).
- **Update bar: BUILT 2026-12-24, not shipped, no phone check yet** (D-121). Fresh APK: planned in `docs/FRESH_APK_PLAN.md`, not built.
- 7 (voice), 4 (support), 5 (meal planning): not started, in the order of section 5. The earlier pause for the investor demo is cancelled (Saif, 2026-12-24).

## 7. Not part of this plan, still open

- (Done 2026-12-18: a `LICENSE` file (MIT, Copyright (c) 2026 Saif Ibrahim) and the iPhone link in the README.)
- The MCP server stays as it is (D-106); Phase 9 item 4 is not in v1.1.

## 8. Phone checklist: ratings + search (saved 2026-12-23, end of Session 49)

**Update 2026-12-24:** Saif's phone check PASSED for both. Migration 0020 is on Supabase since 2026-12-24 (Saif approved; backup first). The rest of this section is the checklist as it stood before.

**Status (2026-12-23):** both features are built and pass all local checks; neither is shipped. Ratings are OFF by default (`DISH_RATINGS`) and local only; migration 0020 is not on Supabase. Search has no switch and no migration. Local ratings so far: DW1032 = 5 stars, DW1044 = 3 stars (both Chicken Dum Biryani (Full), Raju Gari Biriyani, Madhapur); the local server answers 3.0 (1).

**Before starting:** `DISH_RATINGS=1` in the backend env file (Saif has set it), phone plugged in. Claude starts the backend on port 8010 (8000 belongs to CropPulse), Metro, and adb reverse 8000 → 8010 and 8081 → 8081. Open `exp://127.0.0.1:8081` in Expo Go.

**A. Ratings recheck: one rating per person.** Profile → "Local sign-in (dev only)" → user **Saif**, not "Seed user".
1. Raju Gari Biriyani, Madhapur: Chicken Dum Biryani (Full) shows **3.0 (1)**.
2. DW1032 (older order) still shows 5 stars. Change it to 1: the menu stays **3.0 (1)**.
3. DW1044 (latest order): change it to 4. The menu becomes **4.0 (1)**.

- Pull down on an open menu to refresh it. Each order has one edit.
- **Time limit:** these edits lock 24 hours after rating: DW1032 at about 10:01 pm and DW1044 at about 10:25 pm IST on **24 Dec 2026**. After that, "locked" is the correct answer. Then test the same rule with two new orders of one dish: rate both, edit the older (score stays), edit the newer (score follows).

**B. Search.** As a guest first, area Madhapur.
1. `b`: asks for 2 letters. `bawrchi`: Hi-Tech Bawarchi first.
2. `biryani`: Raju Gari Biriyani first. Scroll with the keyboard open: nothing stays hidden behind it.
3. Tap a result once with the keyboard open: its menu opens. Go back: the search is still there.
4. Type and delete quickly: the results always match the final text.
5. `%%%` and `xyzzy`: "Nothing found". `బిర్యానీ`: lists places.
6. The ✕ clears the search; Android's back button does too, without closing the app.
7. Change the area and search `kfc`: the area on the result changes.

**C. Ratings, the rest** (user Saif).

8. Hi-Tech Bawarchi, Madhapur: Chicken Dum Biryani shows "No ratings yet", with the testers label and the "across Dawat" line.
9. DW1033 (Chicken Dum Biryani): 4 stars, save. Change to 2, save: now locked. The menu shows 2.0 (1).
10. DW1034 (same dish, newer order): 5 stars. The menu shows **5.0 (1)**. (Corrected: 3.5 (2) was the old rule.)
11. DW1029: rate only one dish; the others stay open.
12. A new paid order has no rating card until it is delivered (about 6 minutes).
13. Large text on: stars easy to tap, nothing cut off, in search too.

**Saif to decide:** for plain food words ("biryani"), places too far to deliver go last even if the word is in their name (Claude's choice, D-118).

**Not tested yet:** search on a real phone, on the web app against a live server (only the layout was checked, with sample results), and its speed on Render.

**Then, to ship:** search: Render first, then EAS Update and web. Ratings: Saif's separate approval of 0020 on Supabase, then `DISH_RATINGS=1` on Render. The app code of both goes out in the same EAS Update; with the switch off, ratings stay invisible.
