# Backlog: later phases

Ideas and requirements decided along the way, kept for the phase where they belong. Phase 2 items live in `docs/phase2_backlog.md`.

## Areas and regions
- **"Old City" region (Saif, 2026-09-30):** a named region grouping Charminar, Purani Haveli, Afzalgunj, Falaknuma and nearby areas. It lets users say "old city" and see or be asked about those areas.
  - It is a grouping *above* `data/reference/localities.csv`, not a single point.
  - "Old City" was deliberately **not** made an alias of Charminar, because the old city is larger than the area around the monument (D-009).
  - Decide the member list with Saif when this is built (likely Phase 4 tools or Phase 7 UI).

## Phase 3 — Menus & Database (from Phase 2, 2026-09-30)
- ~~Veg-only restaurants must get veg-only menus.~~ **Done (D-019):** `validate_menus.py` fails on any non-veg item on a veg-only menu (37 restaurants).
- ~~Multi-cuisine template~~ **Done (D-017):** the generic Hyderabad family-restaurant template (biryanis, Chinese basics, North Indian curries, breads).
- ~~Minerva Coffee Shop is veg-only from general knowledge~~ **Done (D-014 addendum 2):** Saif verified it as pure vegetarian; its cuisine is now South Indian + Cafe and its menu was regenerated.
- **Chains share one menu across all their branches** (`restaurants` is the brand level, `branches` the place level). Done in `menus.json`; the DB schema (3d) must model menu_items per restaurant, not per branch.
- **menus.json is about 8.5 MB** because aliases are repeated per item. If the seed or repo size becomes a problem, move aliases to a `dishes` table and join.

## Phase 4 — Tools layer
- **Done in 4b (D-023):** repeated standalone names come back as separate `choices` labelled by area.
- ~~**Repeated standalone names:**~~ 43 exact names (46 ignoring case) are shared by 95 (105) separate restaurants (e.g. "Hot Chips"; D-015). Compare names case-insensitively. `search_restaurants` must return them as distinct results labelled by area. The agent should ask "which one: Madhapur or KPHB?" just as it does for chain branches.
- **Done in 4b:** branch results include `street`.
- ~~**Numbered branch labels**~~ ("Madhapur 1", "Madhapur 2") exist for 47 branches. Show the street (`branches.csv` → `street`) where available to help the user choose.

- **Done in 4c (D-024):** `search_dishes` answers `search_restaurants`' `dish_query` status ("biryani in Madhapur").
- **Done in 4f/4g (D-027):** order history, saved preferences (saved only when the user asks) and the website routes (`app/api/`). Phase 4 is complete.

## Phase 6 — Dawat AI Agent
- **From 4f (D-027), preferences:**
  - The runtime, not the LLM, fills `user_message` (the user's latest message) for `save_preference` / `delete_preference`.
  - The agent's tool schema offers only `chat_request` / `chat_confirmed` as the source, never `settings`.
  - The agent may *offer* to save ("Want me to remember you're vegetarian?") but saves only on the user's yes.
  - Phase 10 eval cases:
    - "I'm vegetarian, show me biryani" saves nothing;
    - "remember I'm vegetarian" saves diet;
    - a yes to the offer saves it as `chat_confirmed`;
    - "forget my spice level" deletes only `max_spice`.
- **From 4c (D-024):** the agent must act on `search_dishes`' fields:
  - `typo_corrections` → mention them;
  - `unmatched_words` → say we don't have that;
  - `quantity` → use it in add_to_cart;
  - `people` → use plan_meal;
  - `confirm_dish` / `confirm_area` → ask before searching again.
  - Requests naming two dishes are split into two calls.
- **From 4e (D-026):** ordering is always view_cart → show the summary → a clear "yes" → `confirm_cart(cart_id, quote_id)` → `place_order(cart_id)`.
  - On `stale_quote` or `quote_changed`, show the new summary and ask again; never retry silently.
  - `confirmation_cleared` means the same.
  - The agent must never call `confirm_cart` without a yes in the user's own latest message: an eval case for Phase 10.
- **Out-of-coverage areas (Saif, 2026-09-30):** when a user asks for an area outside our coverage, Dawat AI must **say so clearly**. It must not silently snap the request to the nearest covered area, and must not invent restaurants there.
  - Coverage means OSM relation 7868535 (D-005). Known examples just outside it are **Bowenpally**, which is left out of the area list (D-009), and **Manikonda**.
  - **Done in 4b (D-023):** `resolve_area` returns `outside_coverage`, `unknown_area`, `confirm_area` or `needs_area`, and `search_restaurants` stops on any of them. Still to do: a Phase 10 eval case.
  - The check belongs in code, in the tools layer: an unknown or out-of-coverage area returns an explicit "not covered" result, and the agent explains it. It should also be one of the Phase 10 eval cases.
- **From Phase 5 (D-028/D-029), the planner:**
  - The `MealRequest` field descriptions in `app/planner/request.py` become the `plan_meal` tool schema. The LLM sends whole numbers, never "₹1,000" as text.
  - Set `non_spicy_veg_count` **only** when the user said who ("the vegetarian one can't eat spicy"); otherwise leave it null.
  - `needs_info`: ask for `missing[0]` only, one question at a time.
  - `over_budget`: quote `cheapest_total` and `largest_group_within_budget` exactly. Offer to raise the budget or plan for fewer people. Never present `cheapest_plan` as the user's plan.
  - `no_valid_plan`: explain `reasons`. `planner_error`: apologise, offer a dish search instead.
  - Show plans as options with their totals as given, plus each plan's `diet_note` line.
  - On a pick: `add_plan_to_cart(request, plan_id)` with the **same** request. Then:
    - `cart_not_empty` → ask whether to replace, then pass `replace=true` only on a yes;
    - `plan_changed` → show the fresh plans;
    - then the usual summary → yes → `confirm_cart` gate.
  - Phase 10 eval cases:
    - the ₹500 spicy + one vegetarian demo request;
    - ₹150 for 4 (honest over-budget answer with the real price);
    - an unclear overlap (the note says "whoever");
    - "for 12 people" (refused: max 10);
    - "₹1000" written as text;
    - a group where everyone is veg (no non-veg anywhere);
    - the agent picking a plan and then the user changing the budget (plan_changed).
- **From Session 12 (D-028 addendum, D-030, D-031):**
  - **`confirm_cart` from chat.** The runtime, not the LLM, passes `source="chat"` and `user_message`, which is the user's own latest message. Neither appears in the tool schema the LLM sees. Never pass `source="website"` from the agent: it skips the yes check.
  - On `no_clear_yes`:
    - `consent = no`: ask what to change.
    - `consent = unclear`: show the summary again and ask for a clear yes.
    - Never retry `confirm_cart` in the same turn.
  - **`add_plan_to_cart(replace=true)`** gets the same treatment (Session 13, D-030 addendum, enforced in code): the runtime passes `source="chat"` and `user_message`. `no_clear_yes` → ask "replace your cart?" again. Phase 10 eval case: "ok thanks" to the replace question must not replace.
  - **`over_budget`:** say "the cheapest plan I found costs ₹X". Never say that no plan can exist; the planner is a heuristic (D-029 Session 12 addendum).
  - **Models:** `gemini/gemini-3.5-flash-lite` primary, `groq/openai/gpt-oss-120b` fallback. A Gemini 503 "high demand" was seen live on 3.8 Flash, so the fallback path must be tested with a simulated 503 and 429.
  - Phase 10 eval cases:
    - "yes" to a summary two messages back (must not count);
    - "yes but change the address" (unclear);
    - a Hinglish "haan kar do" and a Telugu "sare, order pettu" (yes);
    - "ok wait" (no);
    - an emoji-only "👍" (unclear: Dawat AI asks again).
- **From 6a (D-032), the LLM client:**
  - The agent loop calls only `app.agent.llm.chat()`; on `LLMUnavailable` it shows `user_message` and logs `attempts` to `agent_traces` (already scrubbed).
  - Send back the assistant's `raw_message` unchanged (Gemini 3 thought signatures).
  - Test a conversation that switches provider mid-way (Gemini → Groq and back) in 6c.
  - Tool `arguments` arrive as a raw JSON string: parse and validate them in 6c; malformed JSON goes back to the model as a correction, never a crash.
- **From 6b (D-033), the tools layer for the agent:**
  - 6c calls `run_tool(name, arguments, ToolContext(conn, user_id, user_message))`. `user_message` is the user's latest message, taken from the conversation.
  - `run_tool` doesn't commit: the loop commits after each successful write tool, and rolls back plus returns a generic error on an exception.
  - Keep tool results compact before sending them back (same token budget as the tool list).
  - `set_delivery` is area-only; a saved-address picker is a later decision (Phase 7/9).
- **From 6c (D-034), seen live, for 6d and 6f:**
  - **Language:** Gemini answered English questions in Telugu or Hinglish (twice), and Groq slipped into Devanagari partway through a Hinglish reply. The 6d prompt must say: reply in the user's language **and script**; English stays English.
  - **Grounding check (6f):** match every number shown next to a dish, not only "₹N". Groq put prices in a "Price (₹)" table column.
  - 6e: run `run_turn` on an **autocommit** connection (each tool commits on its own), and persist `Turn.messages` and `Turn.traces`.
- **From 6d/6e (D-035 to D-037), for 6f:**
  - Grounding checks must cover **names** as well as numbers: the 6e live run spelled "Annapura" for "Annapurna".
  - Check that each plan's `diet_note` is copied word for word.
  - Show order ids in a friendlier form: Phase 7's tracking page can link to them instead of showing the raw UUID in chat.
- **Phase 9 (memory), partly done early:** the saved **diet** is now used in plans and chat adds (D-039, Session 16). Saved **max_spice** is still not applied. a saved `diet = vegetarian` (or `max_spice`) must flow into `plan_meal` automatically: the user counts as vegetarian / non-spicy in `veg_count` / `non_spicy_count`. Not done in Phase 5 because applying preferences is Phase 9's job.

## Phase 7 — Web App
- **From 6e (D-037), the chat widget:**
  - Sign-in is required to chat, so add a one-click "Try the demo account" login (Saif's choice). Signed-out visitors see a sign-in prompt in the widget.
  - Read `POST /chat` as a server-sent event stream: `start` → `step`* (the thinking panel) → `reply` → `done`, or `error`.
  - HTTP 429 means the hourly demo limit: show its message.
  - Keep `conversation_id` from `start` and send it with the next message.
- **Order numbers (Saif, Session 15):** show a short order number like **#DW1042**, never the full UUID. This needs a short, human-friendly number per order, generated in code. Dawat AI's replies should use it too.
- **From 4g (D-027):** the website calls the routes in D-027's table.
  - Ordering is `GET /cart` → the user confirms that summary → `POST /cart/confirm {cart_id, quote_id}` → `POST /orders`.
  - A 409 response carries the fresh cart to show (stale quote, quote changed, item unavailable).
  - Preferences live at `/me/preferences`, and each one comes with `how_saved` text for the profile page.
  - Browsing routes are public; how sign-in looks is still to be decided.

## Phase 8 — Payments, Orders & Tracking
- **From D-045 (Session 16): resolved in D-061.** A chat message no longer re-opens a confirmed cart while its payment attempt is open (live, < 30 min, same quote).
- Open from D-061: no Razorpay webhook; refunds are recorded not called; re-run the 6f live evals on prompt v6; apply migration 0014 to Supabase after 30 Oct.

## Mobile M8 — fix before the APK build
- **M8.1 DONE (Session 34, 2026-12-01): intermittent Jest failure, cause found and fixed.** The original failing test's name was never captured, so the link to it is by matching symptoms, not proven. What was proven: 4 normal runs passed 367 of 367; with all 12 cores busy, a cold-cache run failed 13 tests and a warm-cache run failed 1 (`identity-ui` "Welcome … switch = undefined", 20 s timeout). Every timed-out test was the **first test in its file to `require` a screen**, which compiles the whole module tree inside that test's time limit (the others were knock-on failures). **Fix:** a top-level `beforeAll` (180 s limit) in `identity-ui`, `account`, `cart`, `chat`, `payment` and `tracking` tests loads those screens first. The same two loaded runs then passed 367 of 367. Not changed: the act(...) console noise below is not the cause and was left alone. The notes below are the original record.
  - **What happened:** `npx jest` in `mobile/` gave 13 of 14 suites and 336 of 337 tests passing on the first run, and 337 of 337 on the immediate rerun. No code changed between the two runs. The name of the failing test was **not captured** on the first run (only the summary was read), so it is unknown.
  - **What the logs show (second, passing run, `account.test.tsx`):** repeated `console.error` "The current testing environment is not configured to support act(...)", with a stack through `dispatchSetState` at `src/lib/userload.ts:37` (`setHeld`) and from the preference handler's `setProblem` in the profile screen. They appear in a passing run too, so they are noise to clean up, not a proven cause. The first run also ended with "A worker process has failed to exit gracefully ... tests leaking due to improper teardown".
  - **Earlier flake for comparison:** Session 28 (D-078), a 5 s per-test limit on a cold transform cache, fixed with `testTimeout: 20000`. This one may be the same family (the first run came straight after a 25-minute backend suite, so the machine may have been busy), but that is a guess.
  - **Next step:** rerun `npx jest` several times with the full output saved to a file, then `--detectOpenHandles`; set `IS_REACT_ACT_ENVIRONMENT` in the Jest setup and wrap or await the state updates in the userload tests; record the failing test name before changing anything.
- **M8.2 DONE (Session 34):** per-restaurant bills on the chat card (see D-084 addendum, API_CONTRACT).
- **M8.3 DONE (Session 34):** the Orders tab groups the orders of one checkout under "N orders · one payment" with "Together ₹…". The figure is the server's `grand_total` from `GET /orders` (shown only when it is a real number; never summed on the phone). No backend change was needed. Single-order checkouts look as before. `orderGroups` in `mobile/src/lib/account.ts`; 6 new tests; planted bugs 9 of 10 caught, the tenth (checkout id used only as a React key) is equivalent.
- **M8.4 DONE (Session 34):** the card text (and the model's history note) names the restaurant and its branch: "Mehfil · Madhapur: Veg Dum Biryani ×1 ₹270", grouped per branch; bills text names the branch too. Card lines now also carry `branch_label` (server's own). A line stored without a restaurant is listed plainly as before. 9 new backend tests; 37 of 37 planted bugs caught (6 new, 2 stale patterns updated).
- **M8.7 DONE (Session 34):** `chat_cli.py` prints the payment step (`payment_line`) and takes `user_turn_lock` around each turn (4 tests in `test_chat_cli.py`). The new Orders group header wraps and shrinks at narrow widths/large text. Jest cannot measure real layout, so the on-phone narrow-width look is part of M8.5.
- **Status correction (2026-12-04):** M8.5, M8.6, M8.8 and M8.9 are all DONE and **M8 was signed off by Saif on 2026-12-03** (Session 36 morning; recorded late, see DECISIONS.md "M8 sign-off"). M8.5: the multi-restaurant phone check (2 chat turns) placed orders **DW1037** (Hi-Tech Bawarchi, Rs 387) and **DW1038** (Kritunga, Rs 387), one checkout and one payment, Rs 774 together; the bills card and the grouped Orders tab passed. M8.8: the cart-bar phone check passed, backend 2,511 passed, mobile 605 passed (figures from Saif; the order rows were verified in the local `dawat_dev` database, the test counts were not re-run). The line below is the old "still open" list, kept as history.
- **(History) Still open then:** M8.5 on-phone checks (need approved real chat turns), M8.6 map contact address in `mobile/src/lib/osm.ts` (Saif's contact), M8.8 close-out, ledger glyphs on a phone, then M8.9 (decisions in memory.md Session 34).

## Mobile — SDK 58 follow-ups (Saif, 2026-12-02)
The app moved from Expo SDK 57 to **SDK 58** (expo 58.0.26, react-native 0.88.1, react 19.3.0, expo-router 58.0.32, jest 30.5.2). The SDK 57 files are backed up in `_archive/mobile-sdk57-backup-2026-12-02/` (197 files; the `.env` secrets file is not in it).
- **ON HOLD (Saif, 2026-12-24): do (a) together with the next new APK, not before.**
- **(a) On or after 2026-12-10:** remove the `expo.install.exclude` block from `mobile/package.json` and update the four held-back packages (`expo`, `expo-router`, `expo-splash-screen`, `jest-expo`). Their newer versions (expo 58.1.0, expo-router 58.0.33, expo-splash-screen 58.0.15, jest-expo 58.0.16) were published 2026-11-26 and failed the 14-day rule on 2026-12-02. Re-check each against the 14-day rule at that time (and `npm audit` for a known advisory, which beats the age rule, D-085), then run `tsc`, lint, the full suite, `npx expo-doctor`, `npx expo install --check` and the Android export (must still list 84 WebP assets).
- **(b) Before the APK build:** re-run the transitive 14-day audit over the whole `package-lock.json` (compare every name+version with the registry publish dates; on 2026-12-02 it covered 360 new or changed packages, found 70 under 14 days, none with install scripts), **and run `npm audit`**. **Rule (Saif, 2026-12-02, DECISIONS D-085): a known published advisory beats the 14-day age rule.** The age rule is for unknown risk; if a package under 14 days is the fix for a published advisory, take it, and if an older version has a known advisory, move to the fixed one even if it is young. Record any such exception in DECISIONS.md with the audit numbers. Do not hold a package back with an npm `override` for age alone.
  - **Overrides: none (all three removed 2026-12-02, D-085).** `cross-spawn` 7.1.2, `node-forge` 1.4.4 and `ws` 8.23.1 are now installed. Audit after: 0 high, 0 critical, 20 moderate (glob/minimatch inside Jest and Expo tooling; the only fixes offered are downgrades).
  - Accepted by Saif on 2026-12-02 as young transitive tooling: the Babel 7.29.15/7.29.16 family, typescript-eslint 8.74.0 and the Expo 58.0.x tooling packages.
- **SDK 58 notes for the APK build:** Android release builds enable the R8 shrinker by default (reflection-based libraries may need keep rules); `react-native-webview` 14.0.1 types its class as `WebView<P = undefined>`, so `TrackingMap` uses `WebView<object>` (remove that workaround if a later webview fixes the typings).

## Dawat AI prompt — v7 candidates (Saif, 2026-12-02)
- **STATUS (2026-12-04): DONE. Prompt v7 is live (`CURRENT = "v7"`, D-089, Session 36).** It is no longer a blocker. Still unproven against a real model: it is checked on the first live eval day, and if v7 still repeats card contents the fix moves into code (D-089). The text below is the original note, kept as history; "Not changed now" no longer applies.
- **Chat text repeats the plan cards.** On the SDK 58 phone check (real turn: "Bro, I'm hungry. Rs.500, 2 people, something spicy, one person is vegetarian, Madhapur"), the assistant's text bubble listed all three plans in words ("1. **Best value** from Tiffin center (₹230 total) - Ghee Karam Idli (x2), Sambar ...") and then the three plan cards showed the same plans again with prices and photos. The text adds nothing the cards do not already show, and it makes the reply long. For prompt v7: when plan cards are returned, say one short line (what was found, e.g. "Here are 3 options within ₹500 for Madhapur") and ask which one, without re-listing dishes or prices.
  - **Not changed now:** Saif said not to change the prompt. The prompt, and the evals that were run on it, stay as they are until v7 is done deliberately and the 6f live evals are re-run on it.
  - **Side effects already handled in the app (no prompt change):** the model wrote `**bold**`, which now renders as bold in the chat bubble (`mobile/src/lib/markdown.ts`) instead of showing raw asterisks.

## Evals - blockers and prep (Saif, 2026-12-02, DECISIONS D-087)
- **~~BLOCKER: decide prompt v7~~ RESOLVED (v7 applied, D-089, 2026-12-03); the live evals must still run on v7.** Original note: decide prompt v7 before the first live eval day. Candidate: the chat text repeats the plan cards (see "Dawat AI prompt - v7 candidates"). If v7 changes the prompt, the 6f live evals are re-run on it anyway; the numbers must describe the shipped prompt.
- **DONE 2026-12-04 (D-096), tested with `--stub`, no quota used.** **Build before day 1 (no quota needed, `--stub` tests):** raise `MAX_DAILY_BUDGET` in `evals/budget.py` from 150 to 350 (keep the 10 a minute cap) and its test; add `--primary-only` to `evals/run_evals.py` (Flash-Lite only, no middle, no Groq); add `answered_by` to every turn and `fallback_answered` / `provider_failed` to every case; report both in their own tables, never in the headline score; a provider-failed turn is re-run later, not answered by another model.
- **Schedule (approved):** 3 Pacific quota days. Day 1 smoke (5 cases, about 11 requests) then pass 1 of 64 cases; Day 2 pass 2 plus provider-failed re-runs; Day 3 failing, flaky and known-gap cases plus an optional fallback sample (at most about 20 live requests, reported apart). About 600 to 700 requests in total. In winter the Pacific reset is about 1:30 PM IST.
- **On eval days:** no manual chat (the 500 a day is shared with the app); 350 a day, 10 a minute.
- **README (Phase 10):** add the free-tier limitation wording in D-087 item 5 (Groq cannot serve a typical Dawat turn; the middle fallback is 20 requests a day; under load users see "Dawat AI is busy").

## Mobile - "Real-app auth flow" (PLAN ONLY, Saif, 2026-12-02; nothing built)
**Goal:** the app behaves like a real app. Guests browse without logging in; the personal parts need a login.
- **Guests (no login) can:** open Home, the restaurant list, restaurant menus and dishes.
- **Logged-out users see a "Log in to continue" screen instead of:** Dawat AI, Cart, Orders and Profile (the four tabs), until signed in.
- **Sign-in options:** (1) **Google**: name and email fetched automatically from the Google account; (2) **mobile number** (OTP).
- **Today's code, for the estimate:** `src/app/_layout.tsx` wraps everything, tabs included, in `Stack.Protected` guards on the signed-in state, so a signed-out user only ever sees Welcome. The plan changes that: the tabs and browse screens must be reachable as a guest, and only the four tabs show the gate. The cart, chat and area providers already key on the signed-in user id; a guest has none, so they must behave as "nobody".
- **Open questions for Saif (decide before building):**
  1. **Phone OTP and the Rs 0 budget.** Real SMS OTP costs money. Options: (a) **demo test numbers** only (Supabase supports fixed test phone numbers with a fixed OTP, so no SMS is sent and nothing is billed; fine for a portfolio demo, but a real stranger cannot sign up by phone); (b) **email OTP** instead of mobile number (free, but email sending on the free plan has tight rate limits: check before relying on it); (c) **Google only** for the deployed app, with phone as a dev/demo option. Claude's suggestion is (a) for the demo plus Google for real users, but this is Saif's call; any paid SMS provider is out of scope under the Rs 0 budget.
  2. **Date of birth:** Google gives it only through a sensitive scope (extra Google review; not fetched). Plan: an **optional** DOB field the user can fill in themselves, never required, never used for ordering decisions. Is it needed at all (an age check for anything)? Saif to say.
  3. **What happens when a guest taps "Add" on a dish?** (a) ask them to log in at that moment, or (b) keep a local guest cart and merge it after login. Option (a) is simpler and keeps "the server owns the cart".
  4. **Where does the "Log in to continue" screen send them back after login?** To the tab they tried to open (suggested).
- **Rules that still apply:** no secrets in the app; the dev-login stays dev-only (D-059, five locks); every new package goes through the age rule and `npm audit` (D-085: a known advisory beats the age rule); email and phone are personal data, so store the minimum and keep RLS; the demo banner and OSM credit stay on every screen.
- **Suggested modules when approved (one at a time, tests and planted bugs after each):** (1) a `guest` session state and the gate component with tests; (2) re-route `_layout` so browse is open and the four tabs gate; (3) Google name and email into the profile; (4) the phone option per Saif's answer; (5) the optional DOB field; (6) a real-router back-stack test for the login round trip.

## Mobile - backlog from the C1-C3 phone check (Saif, 2026-12-03)
- **Login as a half-height bottom sheet (polish, later):** today "Log in" opens the full Welcome page as a modal (D-091 known limit). A real half-height sheet over the current screen would feel lighter. Needs a sheet library or a custom `Modal`; no behaviour change (pending intent, close rules and tests stay the same).
- **Double `GET /cart` right after login (found 2026-12-03; harmless, not fixed):** reproduced in a probe test (2 calls) and the cause confirmed (removing one trigger gives 1). The two triggers: (1) `CartProvider` loads the cart when the user id appears (`src/lib/cart.tsx`); (2) a screen's `useFocusEffect(() => refresh())` (menu, and the same pattern on other screens) re-runs because `refresh` is rebuilt when `userId` changes. Cost: one extra small read, once per login. Why not fixed now: the clean fix is to de-duplicate in-flight refreshes inside the cart provider, and that sits in the cart-ordering code (the write queue); a de-dupe that returns an older in-flight read to a caller who asked after a write would show a stale cart. Do it later with a dedicated test for "refresh asked after a write never returns the pre-write cart".

## Mobile - found in the C4 phone check (2026-12-03, Samsung over adb)
- **DONE 2026-12-04 (D-094; wording by Saif: "Signed in with mobile number" + masked number; not yet seen on a phone).** **Profile says "Signed in with Google" for a phone account (wrong label, small fix):** a user who signed in by phone (name "Saif Test") sees "Signed in with Google" under their name. The label is fixed text. Fix: show how they signed in (Google, mobile number, or the dev login), from the account's provider if the backend sends it, otherwise just drop the line for non-Google accounts. Needs a decision on wording, so not changed yet.
- **DONE 2026-12-04 (D-094; Home scrolls to the top on sign-out; not yet seen on a phone).** **Home looks blank after sign-out if it was scrolled down:** after signing out, the Home tab kept its old scroll position, and the shorter guest page was scrolled past its end, so it showed an empty screen until pulled down. No crash and no log error; a swipe down shows "Hi there" normally. Fix: scroll Home to the top when the user signs out (or when the page gets shorter). Cosmetic.

## Phase 10 — Deploy checklist
- **Re-check Supabase sign-in once before deploying (Saif, Session 20):** daily work uses the local dev login (D-059), so Supabase's own sign-in isn't exercised day to day. Before deploy, in the browser against Supabase: "Try as Priya" and "Try as Arjun" (anonymous sign-in + `/demo/start`), email sign-up and sign-in, sign-out, and a token refresh (stay signed in past an hour, then use the cart).
- **Dev login is absent from the deployed app (D-059, lock 5):** the Render service has no `DAWAT_DEV_LOGIN`; `/dev/auth/*` answers 404 on the live backend; the Vercel build passed `npm run check:no-dev-auth`.

## Session 40 (2026-12-06): found during the live smoke run (NOT fixed, waiting for Saif)
- **Restaurant names with unbalanced brackets: 0 in the data.** Counted read-only: 0 of 1,387 named elements in the raw snapshot, 0 of 1,112 in `restaurants.csv`, 0 in `branches.csv` (`restaurant_name`, `osm_name`, `area_name`). So there is nothing to fix in the cleaning pipeline for brackets.
- **The stray bracket in "Drive N' Dine - Drive in Restaurant Nagar)" is a CODE bug in the reply name corrector (`backend/app/agent/names.py`, `correct_names`, D-041), not data.** The model wrote "Drive N' Dine - Drive in Restaurant (Izzat Nagar)". The corrector counts a name's words with `str.split()` (the standalone "-" counts as a word) but finds words in the reply with a regex that skips a standalone "-", so its window for this 7-"word" name ran one word too far, matched "Drive N' Dine - Drive in Restaurant (Izzat" at fuzzy ratio ≥ 85, and replaced it with the exact name, eating "(Izzat" and leaving " Nagar)". The run file records it: `name_corrections: [["Drive N' Dine - Drive in Restaurant (Izzat", "Drive N' Dine - Drive in Restaurant"]]` (`evals/results/phase6_2026-12-06T120124Z.json`, case `hinglish-dish-search`). The case still PASSED: no check looks at the shape of the final reply after correction.
- **How wide:** 56 of 1,060 distinct restaurant names have a word count that differs between `split()` and the corrector's regex (a standalone "-" or "&" or "/" token, or a leading digit such as "4 Seasons", "13 Dhaba"). That is a necessary condition for the bug, not proof each one is corrupted (it also needs a fuzzy near-match window). It can only change text that is within a few words of a known restaurant name.
- **Proposed fix (needs approval):** make the corrector count words the same way it finds them (use the regex on the name too, and skip names whose regex-word count is 0), add a test with this exact reply, and an eval check that a corrected reply keeps every bracket balanced and drops no word it did not need to. Then re-check the 5 smoke replies.

- **DIET_YES vocabulary review (from D-103):** "Yes, it's for my boyfriend/girlfriend/husband" is read as unclear by the rules. Decide whether to widen the words, and check with a rule-breaker run.

## Direction (Saif, 2026-12-22)
- **Dawat stays a DEMO** for LinkedIn and investors for now. The real platform (a restaurant app, a rider app, an admin website) comes **after funding**. No plan is written for it yet.

## Razorpay checkout follow-ups (from D-116, 2026-12-22; NOT built)
- **Reconcile:** if the app dies after Razorpay took a test payment but before verify, nothing is marked paid and the attempt stays open. A "check my last payment" (server fetches `GET /v1/orders/{id}/payments`) or a webhook would close that gap.
- **Refunds through Razorpay's Refunds API** (today a paid-but-changed cart is refunded to the test wallet, D-104 (5)).
- **Order numbers in wallet history** for Razorpay top-ups.

## v1.2 ideas (Saif, 2026-12-22; NOT now)
- **Several photos per dish, swipe between them in the photo viewer** (builds on v1.1 feature 2A, D-115).
  - **Licensing, same rule as today:** every photo must be freely licensed and carry its own credit and licence link, exactly like the current 84 (`src/data/photoData.ts`, the Photo credits list in Profile > About Dawat). No photo without a recorded source, author and licence.
  - **The viewer:** the label "Illustrative photo, not this restaurant's own food" and the credit shown must follow the photo on screen; zoom resets on swipe; a swipe must not fight the pan of a zoomed photo; screen readers need a way to change photo without swiping.
  - **Check the size cost on EAS Update first:** every bundled photo is downloaded by every installed app in the update. Today 84 WebP photos, 640 px on the long side. Measure the added megabytes and the update download time before deciding how many photos per dish, and whether extra photos should be bundled or loaded on demand.
  - **Sizes:** each new photo needs its size in `src/data/photoSizes.ts` (rerun `node mobile/scripts/make-photo-sizes.js`); the test re-reads every WebP header.

## Found while building languages (2026-12-24), not fixed
- ~~"chicken 65 ₹150" is read as a budget of ₹65~~ **Fixed 2026-12-24 (D-120).**

## Found while fixing dish numbers (2026-12-24), not fixed
- **`plan_changed`: the model never gets the fresh plans.** The answer says "show the plans from `planner`", but `planner` is one of the fields removed before the model reads a result (`DROP_KEYS` in `agent/loop.py`), and no plan cards are shown for it. Rare (a price or the delivery point changed between showing and picking a plan); nothing wrong is ordered. v9 had the same gap.
- **Home search: "biryani 150"** (no ₹, no "under") finds nothing, because the parser asks whether 150 is a budget and the search cannot ask.
- **Paneer 65 is in the dish list but on no menu.**

## Found in the Day 1 live run (2026-12-24), not fixed
- **False "no Madhapur branch" reply** (`multi-combined-card-two-bills`): the model said Annapurna has no branch in Madhapur, although `search_restaurants` had just returned "Annapurna, Madhapur". No check catches a wrong "we don't have it". Idea: a code check that a reply never denies a branch a tool returned in the same turn.
- **"do" we leave alone (D-122):** "mujhe do biryani" can mean "give me biryani" or "two biryanis". The model decides, as before.
