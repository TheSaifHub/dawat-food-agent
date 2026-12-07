<div align="center">

# dawat

**Food, your way.** Order by talking. Nothing is ordered until you say yes.

An agentic food-ordering app for Hyderabad. Chat in **English, Hinglish or Telugu**, and Dawat AI plans the meal, fills the cart and waits for your clear confirmation.

![Expo](https://img.shields.io/badge/Expo-SDK%2058-000020?logo=expo&logoColor=white)
![React Native](https://img.shields.io/badge/React%20Native-Android-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-Python%203.11-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Status](https://img.shields.io/badge/status-working%20demo%20(not%20deployed)-F7D78C)

<!-- TODO: replace with a real screenshot collage from a phone: docs/screenshots/overview.png -->
<img src="docs/design/mobile_flow_v2.png" alt="Dawat app design reference: welcome, home, chat, confirmation, menu, cart, payment, tracking, orders, profile" width="900">

</div>

> **Demo project.** Menus, prices, payments, users and orders are **simulated**. Restaurant names and locations are real, from OpenStreetMap. Not affiliated with any restaurant. No real money moves anywhere in this app.

---

## What it does

Instead of scrolling menus, you talk to it the way you would to a friend:

| You say | Dawat AI understands |
|---|---|
| `Bro I'm hungry, ₹500, 2 people, one veg, something spicy, Madhapur` | Budget, group size, diet, spice and area, then three meal plans |
| `rendu kodi biryani, karam lekunda` | Two chicken biryanis, not spicy (Telugu, romanised) |
| `Shah Ghouse ki mutton biryani order kar do` | A specific dish at a specific restaurant (Hinglish) |

- **Meal plans for groups.** Up to three options (Best match, Best value, Variety). The planner never exceeds the budget, always respects diets, and says so honestly when a request is impossible.
- **Browse like a normal food app.** Pick an area, see restaurants with distance and delivery fee, filter veg only, open a menu, add to cart. Guests can browse without logging in.
- **Several restaurants in one conversation.** Up to 3 restaurants per cart, paid once, placed as one order per restaurant.
- **"Order my usual."** Rebuilds your last fully paid checkout at today's prices; it still asks before anything is ordered.
- **Confirm, pay, track.** Review the bill, confirm, pay on a simulated test checkout, then follow the order on a timeline with a rider on an OpenStreetMap map. There are no delivery-time estimates, because none are real.
- **Remembers only what you ask it to.** Preferences (diet, spice, area, language) are saved only on explicit request, shown in Profile, and can be edited or forgotten.
- **Your data is yours.** Profile has "Delete my account" and a plain-language privacy notice.

## Screens

Welcome · Home · Dawat AI chat with plan cards · Confirmation card · Restaurant menu · Cart · Test payment · Order tracking · Orders · Profile

<!-- TODO: add screenshots from a real phone, for example:
<p>
  <img src="docs/screenshots/home.png" width="180">
  <img src="docs/screenshots/chat.png" width="180">
  <img src="docs/screenshots/confirm.png" width="180">
  <img src="docs/screenshots/tracking.png" width="180">
</p>
-->

*Screenshots and a short demo video: TODO. See `docs/design/` for the design reference.*

## The idea: the LLM understands, code decides

The model reads what you mean. **Code** decides everything that matters.

- **Prices, totals, fees and GST** come from the server, never from the model or the app. The app sends no price and no user id.
- **Identity** comes only from a verified login token. The model never sees a user id.
- **Consent** is enforced in code: an order can only move forward after a clear "yes" to a confirmation card that the *server* rendered. The card buttons send exactly `Yes` or `No` through the chat.
- **Diet rules** (a saved vegetarian is never silently given meat) are enforced in code and in database triggers.
- **Facts are grounded.** A restaurant, dish, price, total or order number is shown only if a tool returned it. Names in a reply are checked against the tool results before they are shown.

```mermaid
sequenceDiagram
    participant U as User
    participant A as App
    participant S as FastAPI
    participant L as Dawat AI (LLM)
    participant D as Postgres
    U->>A: "biryani for 2, one veg"
    A->>S: message + token
    S->>L: message (no user id, no prices)
    L->>S: tool calls (search, plan)
    S->>D: read menus, compute totals
    S-->>A: plan cards (server numbers)
    U->>A: "Yes"
    A->>S: exactly "Yes"
    S->>S: yes-check in code, quote fingerprint
    S-->>A: pay (test payment)
    A->>S: verify (HMAC signature)
    S->>D: create order
```

## Architecture

```mermaid
flowchart LR
    App["Expo app (Android)"] -->|"HTTPS + streaming, token"| API["FastAPI backend"]
    API --> Agent["Dawat AI agent"]
    Agent -->|"LiteLLM fallback chain"| LLM["Gemini Flash-Lite, Gemini Flash, Groq"]
    Agent --> Tools["17 tools"]
    API --> Planner["Meal planner (code)"]
    Tools --> Planner
    API --> Tools
    Tools --> DB[("PostgreSQL / Supabase")]
    API --> Pay["Simulated payment gateway (HMAC)"]
    App -->|"login"| Auth["Supabase Auth"]
    MCP["MCP server (experimental)"] --> Tools
```

| Layer | Tech |
|---|---|
| App | Expo (SDK 58), React Native, TypeScript, Expo Router |
| Backend | FastAPI (Python 3.11), server-sent events for chat streaming |
| Database | PostgreSQL 17 locally; Supabase Postgres + Auth for the hosted demo |
| AI | LiteLLM: Gemini 3.5 Flash-Lite first, then Gemini Flash, then Groq (all free tiers) |
| Maps | Leaflet in a WebView with OpenStreetMap tiles |
| Tests | pytest + Hypothesis (backend), Jest + Testing Library (app) |

## Safety design

| Risk | How it is handled |
|---|---|
| Ordering without a yes | `confirm_cart` needs a clear yes in the user's latest message, checked in code (English, Hinglish, Telugu, typos). A yes acts only on the card shown in the previous reply, and a confirmation lasts one turn. |
| Price changes after the yes | The cart gets a fingerprint of every line, fee and total. If anything changed, nothing is ordered and the user is asked again. |
| Wrong totals | Computed server-side in whole rupees (items + delivery + GST), per restaurant. |
| Meat for a vegetarian | Saved diet counts in planning; a non-veg add asks first; database triggers back it up. A vegetarian item never gets a non-veg photo. |
| Model lies in its own reply | Questions that matter (order, replace, diet, preference, remove) are drawn by code as cards, not by the model. |
| One user touching another's data | The backend connects as the table owner, so every query is scoped to the user id from the verified token; cross-user tests cover it. |
| Free-tier exhaustion | Per-user (12/day) and global (100/day) chat caps, a per-model circuit breaker, and a friendly "resting for today" message instead of a crash. |

## Evaluation

Scripted conversations in `evals/`: **65 cases** (64 when pass 1 ran), covering confirmation, search, clarifying questions, multilingual, memory and diet, planner, multi-restaurant and "usual" cases. Hard checks are automatic: budget never exceeded, diet never violated, no order without confirmation, every ₹ figure and name grounded in tool results. Each check was proven by breaking something on purpose and confirming it fails.

Model: Gemini 3.5 Flash-Lite only (no fallback answering), prompt v7, 10 requests a minute.

| Run | Date | Clean headline | Notes |
|---|---|---|---|
| Pass 1 | 2026-12-06 | **45 / 56 (80%)** | Hard rules held. 2 cases provider-failed (reported separately, not counted as pass or fail); 6 known-gap cases passed. 268 requests. |
| Pass 2 | TODO | TODO | Same frozen agent. |
| Pass 3 | TODO | TODO | After fixes for the real misses. |

Pass 1 is recorded exactly as it ran. Cases revised afterwards are logged with reasons in `evals/CASE_CHANGES.md` and apply from pass 2.

A near-perfect score would have been treated as a warning sign about the evals, not as proof. The misses seen in pass 1 (for example a quantity of "500" that the model turned into 20 on its own) are documented failure cases, not hidden: TODO full failure-case list in `evals/failure_cases.md` after pass 2. Offline stub runs test the eval runner itself and are not model results.

## Limitations (honest)

- **Free LLM tiers.** Gemini 3.5 Flash-Lite has roughly 15 requests/minute and 500/day; Gemini 3.8 Flash only 5/minute and 20/day. A normal turn costs about 2 model requests. The demo therefore caps chat per user and per day.
- **Groq cannot serve a full turn alone.** Its free chat models allow about 8,000 tokens a minute, and a turn with tools is larger than that. It exists only as a last-resort fallback.
- **Phone login is a demo.** It uses four fictional numbers and one fixed code, and runs only in local mode. Real SMS needs a provider and is not shipped.
- **Email-code login** works against real Supabase (tested on a phone). **Google sign-in is not built yet.**
- **Payments are simulated.** Fixed test cards only; no real gateway is called. Razorpay test mode needs PAN onboarding and was dropped.
- **Menus and prices are synthetic.** They are generated per cuisine from a fixed seed. No ratings, reviews, delivery times or photos of a restaurant's own food are shown.
- **Restaurant data is incomplete.** OpenStreetMap has gaps; cuisines were inferred from tags and names where missing.
- **Not deployed.** No public backend or installable APK yet. Android only; iOS was never tested.
- **Telugu coverage** is not verified by a native reader (restaurant names in Telugu script only offer "Did you mean…?").
- The meal planner can say "cheapest I found" but not prove global optimality.

## Data

- **Restaurants:** 1,112 restaurants (33 chains with 261 branches, plus standalone places) and 1,340 branches in Hyderabad, from [OpenStreetMap](https://www.openstreetmap.org/copyright) (snapshot 2026-09-30, relation 7868535), cleaned, deduplicated and grouped into chains with a reviewed mapping.
- **Menus and prices:** synthetic, 23,784 items, with English, Hinglish and Telugu aliases.
- **Food photos:** about 84 generic dish photos, illustrative only, from Pexels and Wikimedia Commons; each is credited with author and licence in Profile → About Dawat → Photo credits.

## Project status

| Area | Status |
|---|---|
| Data pipeline, database, tools, planner, Dawat AI agent | Done and tested |
| Simulated payments and order tracking | Done and tested |
| Android app: guest browse, login, menu, cart, chat, payment, tracking, orders, profile | Built, tested on two physical phones |
| Email-code login, delete account, privacy notice | Built; verified on a phone against real Supabase |
| Multi-restaurant orders, "order my usual" | Built and tested |
| MCP server | Experimental; browse and add-to-cart tools, ordering hand-off on hold |
| Voice ordering | Not decided |
| Google sign-in | Planned (`docs/GOOGLE_AUTH_SETUP.md`), not built |
| Live evals | Pass 1 done; passes 2 and 3 TODO |
| Hosted deployment, installable APK, demo video | Planned, last step |
| iOS | Not tested |

Last full test runs on record (2026-12-05): backend 2,858 passed, app 1,004 passed (45 suites), eval-runner tests 87 passed, 0 failures. Some code and tests changed afterwards; TODO rerun and update these numbers at the close-out.

**Not in this demo:** real payments, real restaurant menus, real delivery, iOS builds, a public live link.

## Run it locally (Windows)

You need Python 3.11, Node.js, PostgreSQL 17, and an Android phone with USB debugging (or an emulator).

```powershell
# 1. Backend (local PostgreSQL, loopback only)
python -m venv .venv
.venv\Scripts\pip install -r backend\requirements.txt
# create the local databases with backend\db\local_setup.py (see its --help)
.venv\Scripts\python backend\dev_server.py start

# 2. Phone over USB (nothing is exposed to your network)
adb reverse tcp:8000 tcp:8000
adb reverse tcp:8081 tcp:8081

# 3. App (local dev sign-in, loopback only)
cd mobile
npm ci
npm run dev:local
```

Then open **Expo Go** on the phone, choose *Enter URL*, and enter `exp://localhost:8081`.

Test payment values: card `4111 1111 1111 1111` pays, `4000 0000 0000 0002` always fails. No real card numbers are accepted.

Copy `backend/.env.example` and `mobile/.env.example` to `.env` and fill them in yourself. Never commit them. Daily work runs against local databases only.

```powershell
# Tests (backend tests run only against a local database)
.venv\Scripts\python -m pytest backend\tests -q
cd mobile; npx tsc --noEmit; npm run lint; npx jest; npm run check:release
```

## Repository layout

```
backend/        FastAPI app, agent, planner, tools, migrations, tests
mobile/         Expo React Native app (the product)
data_pipeline/  OpenStreetMap fetch, cleaning, chain mapping, menu generation
evals/          Scripted conversation evals, runner, results, case-change log
docs/           API contract, mobile rules, build and device setup, setup guides
frontend/       Legacy web frontend (not maintained)
frontend_old/   Earlier web frontend (read-only reference)
```

Useful docs: [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md), [`docs/MOBILE_RULES.md`](docs/MOBILE_RULES.md), [`docs/MOBILE_DEVICE_SETUP.md`](docs/MOBILE_DEVICE_SETUP.md), [`docs/MOBILE_BUILD.md`](docs/MOBILE_BUILD.md), [`DECISIONS.md`](DECISIONS.md).

## Roadmap

- Eval passes 2 and 3, then a published failure-case list
- Google sign-in (native)
- Hosted demo (Render + Supabase) and a release APK
- MCP ordering hand-off, voice ordering (undecided)

## Attributions

- Restaurant names and locations © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Map tiles © OpenStreetMap contributors.
- Food photos: Pexels and Wikimedia Commons, with per-photo credits and licences in the app (Profile → About Dawat → Photo credits). Photos are illustrative only.
- Fonts: Plus Jakarta Sans, Outfit and Noto Sans Telugu (Google Fonts, open licences).
- Dawat is not affiliated with Zomato, Swiggy or any restaurant, and uses none of their names, logos or designs.

## How it was built

Built by me with [Claude Code](https://www.anthropic.com/claude-code) as the implementation assistant. I set the architecture and safety rules, reviewed the work, and approved each decision. The tests, planted-bug checks and device testing are there so the claims above don't rest on trust.

## License

Not yet chosen. Until one is added, all rights are reserved. Restaurant data derived from OpenStreetMap is subject to the [ODbL](https://opendatacommons.org/licenses/odbl/).

## Author

**Saif**, [GitHub](https://github.com/TheSaifHub) · [LinkedIn](https://www.linkedin.com/in/saif-ibrahim-tech/)
