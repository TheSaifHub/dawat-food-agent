# Deploy checklist (Phase 10) — for Saif

Claude prepared `render.yaml`, `backend/.python-version` and this list. **Nothing is connected, applied or deployed yet.**
Everything below that involves an account, a dashboard, a key or the Supabase database is yours. Do it **after 30 Oct**, in this
order. Never paste a key into chat: type it straight into the dashboard.

## 0. Before 30 Oct (no accounts needed)
- [ ] The full backend suite is green on the final code (Claude runs it).
- [ ] The live evals are run on the final prompt (Claude, with your per-day budget).
- [ ] The map contact address for the User-Agent in `mobile/src/lib/osm.ts` is decided (a real address you are happy to publish).

## 1. Supabase database (you approve each step; Claude shows the plan first)
1. [ ] Say "show the Supabase migration plan". Claude runs `migrate.py` **without** `--apply` and shows it. Expected pending: **0014** (payments), **0015** (`users.name_confirmed`), **0016** (`chat_user_daily_usage`). 0001–0013 must show as "applied" (the migration tool ignores line endings, D-081 addendum).
2. [ ] You approve; Claude runs `migrate.py --apply`. It stops by itself if any applied migration was edited.
3. [ ] Claude runs the read-only schema check (`verify_schema.py`): every table has Row Level Security, no browser grants.
4. [ ] Optional: decide whether to re-run the seed (`load_db.py`) for the "kodi guddu" alias; it only upserts. (Also reconcile the Hinglish number-word constants first, see D-080.)

## 2. Google sign-in (follow `docs/GOOGLE_AUTH_SETUP.md`, Parts A and B)
1. [ ] Google Cloud OAuth clients (web, and Android with the SHA-1 from the EAS build).
2. [ ] Supabase → Authentication → Google provider on; **Anonymous sign-ins OFF**; **Email OFF**; redirect URLs.
3. [ ] One light sign-in check (Claude reads the result only).

## 3. Render (the backend)
1. [ ] Create the free Render account. Connect the GitHub repo (you do the git/GitHub side yourself).
2. [ ] New → **Blueprint** → pick this repo: Render reads `render.yaml`. Plan **Free** (no card needed; if it asks for a card, stop and tell Claude).
3. [ ] Environment variables — names only; you type the values in the dashboard:

| Name | Where the value comes from | Secret? |
|---|---|---|
| `DATABASE_URL` | Supabase → Connect → **Session pooler** string (port 5432) | yes |
| `SUPABASE_URL` | Supabase → Project Settings → API | no |
| `SUPABASE_SECRET_KEY` | Supabase → API keys → secret key | yes |
| `GEMINI_API_KEY` | Google AI Studio | yes |
| `GROQ_API_KEY` | console.groq.com | yes |
| `PAYMENT_SIM_SECRET` | any long random string you make up | yes |
| `ALLOWED_ORIGINS` | a real origin or leave blank (never `*`) | no |
| `PAYMENT_GATEWAY` | `simulated` (already in the file) | no |
| `CHAT_DAILY_CAP` / `CHAT_USER_DAILY_CAP` / `LLM_MIDDLE_ENABLED` | `100` / `12` / `1` (already in the file) | no |
| `NUMBERED_PICKS` | **`1` in production since 2026-12-22**: numbered picks in chat, with the picks prompt (D-114, D-120); `0` = off, prompt v8 | no |
| `RAZORPAY_CHECKOUT` | `1` turns on Razorpay **test** checkout; blank or `0` = off | no |
| `RAZORPAY_KEY_ID` | Razorpay dashboard in Test Mode → API Keys; must start with `rzp_test_`, or the server refuses to start | no |
| `RAZORPAY_KEY_SECRET` | the same place | yes |
| `EXTRA_LANGUAGES` | not shipped yet: `ta` turns on Tamil (Preview) in the chat and in Profile; blank = off. `ta,kn` adds Kannada (Preview, D-123). Each language only after its own live eval run passes (D-119) | no |
| `DISH_RATINGS` | not shipped yet: may be `1` (migration 0020 is on Supabase since 2026-12-24); blank or `0` = off | no |

   Keep `PAYMENT_GATEWAY=simulated` with Razorpay on: the v1.0 apps use it. There is no callback URL variable (the app builds it from `EXPO_PUBLIC_API_URL`).
   Do **not** set: `TEST_DATABASE_URL`, `DAWAT_TEST_RUN`, a **live** Razorpay key, or anything starting with `EXPO_PUBLIC_`.
4. [ ] Deploy by hand (auto-deploy is off). Open `https://<your-service>.onrender.com/health`: it must answer `{"status":"ok",...}`. The free plan sleeps when idle, so the first call can take about a minute ("Waking up Dawat AI…").

## 4. Production safety check (Claude does it; you read the result)
- [ ] `/dev/auth/*` routes answer 404 on the deployed URL (the dev login cannot be switched on there), including `/dev/auth/phone/demo`, `/dev/auth/phone/start`, `/dev/auth/phone/verify`, `/dev/auth/email/start` and `/dev/auth/email/verify`.
- [ ] Email-code login (R1, `docs/EMAIL_LOGIN_SETUP.md`): Email provider on with sign-ups allowed; custom SMTP (Gmail) saved; **both** the Magic Link and the Confirm sign up templates contain `{{ .Token }}` and no `{{ .ConfirmationURL }}`; a real code arrives for a new address and signs in; `npm run check:release` passes (no dev login in the bundle, the real email login present).
- [ ] Phone sign-in: either Supabase test numbers work on the free plan (`docs/GOOGLE_AUTH_SETUP.md` Part C) and are set to expire, or the release build has no phone option. Never both a phone button and no working provider.
- [ ] A request without a token to a private route is 401; an anonymous Supabase token is 401.
- [ ] `/chat` with a real Google sign-in: one message works; message 13 of the day for one user returns `user_daily_limit` with the "resting" text.
- [ ] No secret appears in the Render logs (Claude greps the log text you paste).

## 5. The app build (see `docs/MOBILE_BUILD.md`)
1. [ ] `eas login`, `eas init` (already planned), then Claude sets the release `EXPO_PUBLIC_API_URL` to the **https** Render address (a release APK cannot use cleartext http) and the map contact address.
2. [ ] Build the APK profile; install it on the A56; test the sign-in, one chat, one payment (simulated) and tracking.
3. [ ] App Store / Google Play stay out of scope unless you decide to pay (CLAUDE.md).

## 6. After deploy
- [ ] Measure real Supabase egress and the real Gemini request counts for a day.
- [ ] Clean up old anonymous visitor accounts in Supabase (needs your approval).
- [ ] README, demo-video script, final interview prep.
