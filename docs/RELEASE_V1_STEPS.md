# Release v1.0.0 (dawatAi.apk): what YOU do, in order

Prepared 2026-12-17, updated 2026-12-18 to match what was actually done. v1.0.0 is released: Supabase migrations 0017-0019 applied, backend live on Render, APK built with EAS and published on GitHub Releases. Sections 1b, 2 and 3 below are now a RECORD of that, not a to-do list.
Rules that still hold: no real money, no real secrets in the repo, never paste a key into chat (type it into the dashboard).

**What v1 is:** wallet-only. Every new account gets a ₹2,000 "Welcome credit" in the test wallet (wallet maximum stays ₹10,000). No card/UPI, no Add money.
**Since 2026-12-23 (v1.1):** photo zoom and Razorpay **test** checkout are live, by EAS Update on the same APK (D-115, D-116). Razorpay is Android only; the web app stays wallet-only.

**Know these limits before you invite people (honest, not fixed):**
- A cart over ₹2,000 cannot be paid by a new user (no top-up in v1). Cancelling an order refunds its test money.
  Once the credit is spent the wallet stays empty. Accounts that already existed are NOT credited.
- `/health` does not touch the database. Keep-alive for Supabase (free projects pause after about a week of inactivity) is the new
  `GET /health/db` plus the GitHub Actions workflow in step 4a.
- The map sends `Referer` and `User-Agent` = `DawatAI/1.0 (+https://github.com/TheSaifHub/dawat-food-agent)` (`MAP_USER_AGENT` in `mobile/src/lib/osm.ts`; the old "DawatDemoApp/0.1" is gone). The repository must be **public** for that address to mean anything to OpenStreetMap.
- In production (`ENV=production` on Render) the simulated gateway's test routes `/payments/simulate` and `/wallet/topup/*` answer **404**. The app no longer calls them, and the wallet payment, cancel/refund and the welcome credit are unaffected.
- Android only. About 8 to 20 testers a day before everyone sees "resting for today" (Gemini free quota).

## 1. Supabase (dashboard, then one migration run with Claude)

### 1a. Auth settings
1. Authentication → Providers → Email: **on**. **Confirm email** on is fine. **Anonymous sign-ins: off**. Phone: **off** (v1 has no phone login).
2. Email OTP length **6**, Email OTP expiration **600** seconds (10 minutes). (Docs allow up to 86400; shorter is safer.)
3. Authentication → Email Templates → **Magic Link** (this is the template Email OTP uses; it must contain `{{ .Token }}`):
   - Subject: `Your Dawat code`
   - Body (HTML):
     ```html
     <h2>Your Dawat code</h2>
     <p>Enter this 6-digit code in the Dawat AI app:</p>
     <p style="font-size:28px;font-weight:700;letter-spacing:4px">{{ .Token }}</p>
     <p>It works for 10 minutes. If you did not ask for it, ignore this email.</p>
     <p>Dawat is a showcase app. Nothing you order is real or delivered.</p>
     ```
   - Do **not** put `{{ .ConfirmationURL }}` in it: the app only has a code box, no link.
   - Also set the **Confirm signup** template to the same body: a brand-new address may be sent that one first.
4. Authentication → Rate Limits (names as the dashboard shows them; values are my recommendation):
   - Emails sent per hour: **30** if you use your own SMTP (Gmail SMTP allows about 500 a day; default Supabase mailer only 2 an hour and only to team members, so it will not work for strangers).
   - OTP / magic-link request frequency: keep **60 seconds** per user (the app's resend timer is 60 s too).
   - Token verifications per 5 minutes per IP: **30** (stops guessing a 6-digit code).
   - Sign-ups and sign-ins: leave the defaults; turn on **CAPTCHA** only if you see spam.
5. Authentication → SMTP Settings: your Gmail app-password SMTP, sender name **Dawat**.
6. Authentication → URL Configuration: Site URL = your public repo URL (it is not used by the code flow).
7. Demo phone login (`+91 9164356543` / `514131`): **not in v1**. It lives only in the dev panel, and `check:release` forbids `phone/verify` and "Continue with mobile number".
   Claude could not verify it against hosted Supabase (no network writes allowed); a test-OTP number also needs the Phone provider on plus Supabase's test-number list, which we are not enabling.

### 1b. Migrations 0017, 0018, 0019: DONE on 2026-12-17 (Saif approved the Supabase writes for this task only)
What was actually done, in order:
1. **Backup first:** `pg_dump` of Supabase (client 17.11 = server 17.11) to `D:\dawat-backups\supabase_before_0017_20261217.dump`, 901,927 bytes, `pg_restore --list` showed 864 entries. Free-plan Supabase has no automatic point-in-time restore, so this dump is the way back.
2. **Plan, nothing applied:** `backend\db\migrate.py` without `--apply` showed 0001 to 0016 applied and 0017, 0018, 0019 pending, no edited file, no gap.
3. **Apply:** `migrate.py --apply` ran one transaction per file with a ledger row and sha256 each. The ledger now reads 0001 to 0019 with matching hashes.
4. **Check:** 3 new wallet tables with Row Level Security on and no grants to the browser roles; 4 append-only triggers present; the only existing table that changed was `schema_migrations` (16 rows to 19).
5. Why 0017 to 0019 had to come before the Render deploy: the welcome credit and every wallet call need the wallet tables. 0018 lets a ledger row be deleted only inside account deletion; 0019 relaxes one deferred check. Both were also applied to the local dev and test databases and are covered by tests.
6. **Keys:** the database password, Supabase secret key, Gemini key and Groq key were rotated by Saif afterwards and typed into `backend/.env` and the Render dashboard by him (nothing was printed).
Future migrations follow the same routine: backup, plan without `--apply`, Saif says "apply", verify.

## 2. Render (backend)
1. Free Render account. Connect the repo (you do the GitHub side). New → **Blueprint** → this repo: it reads `render.yaml` (free web service, Python 3.11.9, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/health`, region Singapore). If it asks for a card, stop.
2. Environment variable **names** Render needs (type the values in the dashboard):
   - Secrets: `DATABASE_URL` (Supabase **Session pooler**, port 5432, because Render free has no IPv6 and the direct connection is IPv6-only), `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `PAYMENT_SIM_SECRET` (any long random string).
   - Settings (already in the file, values visible): `PYTHON_VERSION=3.11.9`, `ENV=production`, `PAYMENT_GATEWAY=simulated`, `CHAT_DAILY_CAP=100`, `CHAT_USER_DAILY_CAP=12`, `LLM_MIDDLE_ENABLED=1`, `WELCOME_CREDIT_RUPEES=2000`.
   - `ALLOWED_ORIGINS`: a real origin or blank, never `*`.
   - Razorpay test checkout (live since 2026-12-23): `RAZORPAY_CHECKOUT=1`, `RAZORPAY_KEY_ID` (must start with `rzp_test_`, or the server refuses to start) and `RAZORPAY_KEY_SECRET`. `PAYMENT_GATEWAY` stays `simulated` (the v1.0 apps use it); `ENV` and `PAYMENT_SIM_SECRET` do not change. There is no callback URL variable: the app builds it from `EXPO_PUBLIC_API_URL`. To turn it off, set `RAZORPAY_CHECKOUT=0`. **Test keys only, never live ones.**
   - Restaurant search (not shipped yet): no setting and no migration. Deploy Render first, then the EAS Update and web; an app that reaches an older server only says search isn't available.
   - Dish ratings (live since 2026-12-24): `DISH_RATINGS=1`. Migration 0020 is on Supabase since 2026-12-24.
   - Never set: `TEST_DATABASE_URL`, `DAWAT_TEST_RUN`, `EXPO_PUBLIC_*`.
   **Done:** the service is https://dawat-backend-7m3j.onrender.com. `ALLOWED_ORIGINS` must list the web app origin `https://dawat.expo.app` (plus `http://localhost:3000`); the native APK sends no Origin, so it is unaffected.
3. Deploy. Open `https://<your-service>.onrender.com/health`: it must answer `{"status":"ok",...}`. The first call after sleep takes up to a minute.
4. Check `https://<your-service>.onrender.com/health/db`: it must answer `{"status":"ok"}` (it runs `select 1`; needs no sign-in; more than 10 calls a minute get 429).
   a. **Keep-alive:** `.github/workflows/keepalive.yml` calls that address every 3 days (06:17 UTC; 90 s timeout, one retry). In GitHub: Settings → Secrets and variables → Actions → **Variables** → New repository variable `RENDER_URL` = `https://<your-service>.onrender.com` (https, no path, no trailing slash needed). Then Actions → keepalive → Run workflow once to prove it is green. No secret is used. (GitHub may switch off scheduled workflows on a repo with no activity for 60 days: run it by hand or push a change then.)

## 3. EAS / Expo (the APK)
1. Free Expo account. In `mobile/`: `npx eas-cli login`, then `npx eas-cli init` (creates the project id).
2. **Run this yourself, once:** `npx eas-cli update:configure`  (adds `updates.url` and the project id to `app.json`; `runtimeVersion` and the `production` channel are already set).
3. Set the three public values as EAS environment variables for the **production** environment (Expo dashboard → Environment variables, visibility "Plain text" is fine, they are public by design; never put a secret key here):
   - `EXPO_PUBLIC_API_URL` = your Render URL (https)
   - `EXPO_PUBLIC_SUPABASE_URL` = your Supabase project URL
   - `EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY` = the **publishable** key (never the secret key)
   - Do NOT set `EXPO_PUBLIC_DAWAT_DEV_LOGIN`.
4. Decide the map Referer URL (see limits above) and tell Claude to put it in `osm.ts` first.
5. Build: `npx eas-cli build --platform android --profile apk` (first time EAS makes and keeps the signing key: **never lose it**; every update must be signed with it). Package name `com.saifibrahim.dawatai` is permanent.
6. Download the APK, rename it `dawatAi-1.0.0.apk`, note its SHA-256 (`certutil -hashfile dawatAi-1.0.0.apk SHA256`).
7. Later JavaScript-only changes (zoom and Razorpay shipped this way on 2026-12-23): `npx eas-cli update --channel production --environment production --message "..."` (SDK 55 and later need `--environment`) works only for builds with the same `runtimeVersion` (1.0.0). Anything native, or a version bump, needs a new APK with `versionCode` raised by hand in `app.json`.

## 4. GitHub (you)
1. Public repo, README first lines = what Dawat is, what is real and simulated, no delivery, no money.
2. Choose a licence line (the README still says "not yet chosen, all rights reserved"). OSM data (ODbL) and photo credits are already in the app's About.
3. Release `v1.0.0`: attach `dawatAi-1.0.0.apk`, the SHA-256, the install steps ("allow installs from this source", Play Protect may warn), known limits above, privacy summary, how to delete an account (Profile → Delete my account), feedback address.

## 5. Phone check before you share (Claude cannot do this)
Install the APK on your phone and confirm: welcome screen once only; email code arrives (subject "Your Dawat code"), 6 digits, typed in the app; wrong code message; resend timer; new account shows **Welcome credit +₹2,000** in Profile; order under ₹2,000 paid from the wallet; cancel refunds; no card/UPI, no Add money, no "Local data", no yellow banner; airplane mode then on: "Waking up the Dawat server" and it recovers.

## 6. What Claude verified for this release (2026-12-17)
See the summary Claude gave at the end of the session (test counts, the release scan, what was not run).
