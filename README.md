# Dawat AI

**Dawat AI - order Hyderabadi food by just chatting with an AI (Android).**

Android · v1.0.0 · Free · Open source (MIT)

---

## Download & try

### [Download Dawat.AI.apk from GitHub Releases](https://github.com/TheSaifHub/dawat-food-agent/releases) (about 100 MB)

**On Android:**

1. Download `Dawat.AI.apk` on your Android phone.
2. Open it. Android will ask you to allow installs from your browser. This is needed because the app is not on the Play Store yet.
3. Open **Dawat AI**.
4. Log in with your email. Dawat sends you a 6-digit code. Check Spam the first time.

**On iPhone (no download):**

1. Open **[https://dawat.expo.app](https://dawat.expo.app)** in **Safari**.
2. Tap **Share**, then **Add to Home Screen**.
3. Open **Dawat AI** from your Home Screen and log in with your email, the same way.

You get **Rs 2,000 of test-wallet credit** to try ordering.

**This is a showcase project.** Restaurant names and locations are real (from OpenStreetMap, © OpenStreetMap contributors, ODbL). Menus, prices, orders and payments are simulated. No food is delivered and no real money is charged.

The first load can take about 1 minute, because the free server has to wake up.

---

## What you can do

- Order by chat in English, Hinglish or Telugu.
- Dawat AI asks you before it orders. Nothing is ordered without your yes.
- Log in with your real email and a 6-digit code.
- Use a test wallet with one-tap pay and instant refunds.
- Follow your order live on a map.
- See food photos on dishes (illustrative, not the restaurant's own). Tap one to zoom.
- Try a Razorpay **test** checkout in the Android app (no real money).

You can also browse restaurants and menus as a guest, without logging in.

---

## How it works

**The LLM understands. Code decides.**

The AI reads your message and works out what you want. Prices, delivery fees, limits and payments are checked in code, never by the AI. Nothing is ordered unless you clearly say yes to a confirmation card that the server built.

```
Android app (React Native, Expo)
        |
        v
FastAPI backend (Render)  -->  AI via LiteLLM: Gemini, Groq as fallback
        |
        v
PostgreSQL (Supabase)
```

---

## Quality

- Backend tests: 3,388 passed.
- Mobile app tests: 1,194 passed.
- AI evals: 66 scripted conversations. In the latest live run (pass 3, 2026-12-08), 52 of 60 clean cases passed. The hard-rule checks held: no order was placed without a yes, and plans stayed within budget and diet. One reply used a number ("at most 20") that came from the tool schema and not from a tool result. No wrong price, total or order was shown. Details are in `evals/results/` and `evals/CASE_CHANGES.md`.
- The wallet is an append-only ledger. The database refuses edits to past entries.
- Payments are tested with concurrent requests, so paying twice or racing a refund does not break the balance.

A test run is a snapshot. Some code changed after the eval run above.

---

## Coming next (v1.1)

- Voice ordering
- Tamil, Kannada, Malayalam and Odia
- Numbered restaurant picks in chat (reply "2" to choose)
- Dish ratings
- Help and support assistant

---

## Feedback

Found a bug or have an idea? Open a [GitHub Issue](https://github.com/TheSaifHub/dawat-food-agent/issues).

---

## Run it locally

For developers. Python 3.11, Node.js, PostgreSQL 17 and an Android phone or emulator are needed.

- Mobile setup and build: [`docs/MOBILE_DEVICE_SETUP.md`](docs/MOBILE_DEVICE_SETUP.md), [`docs/MOBILE_BUILD.md`](docs/MOBILE_BUILD.md)
- Email login setup: [`docs/EMAIL_LOGIN_SETUP.md`](docs/EMAIL_LOGIN_SETUP.md)
- Deploy steps: [`docs/DEPLOY_CHECKLIST.md`](docs/DEPLOY_CHECKLIST.md), [`docs/RELEASE_V1_STEPS.md`](docs/RELEASE_V1_STEPS.md)
- API: [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md)
- Design decisions: [`DECISIONS.md`](DECISIONS.md)

Copy `backend/.env.example` and `mobile/.env.example` to `.env` and fill them in yourself. Never commit them.

---

## Built by Saif Ibrahim

[LinkedIn](https://www.linkedin.com/in/saif-ibrahim-tech/) · [GitHub](https://github.com/TheSaifHub)

Built with Claude Code as a pair programmer.

---

## License

The code is released under the MIT license.

- Restaurant names and locations come from OpenStreetMap, © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [ODbL](https://opendatacommons.org/licenses/odbl/). Map tiles are © OpenStreetMap contributors.
- Food photos are from Pexels and Wikimedia Commons. Each photo's author and licence are listed in the app: Profile → About Dawat → Photo credits.
- Fonts: Plus Jakarta Sans, Outfit and Noto Sans Telugu (Google Fonts, open licences).
- Dawat is not affiliated with any restaurant or food delivery company.
