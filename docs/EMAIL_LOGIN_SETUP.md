# Email-code login: what Saif sets up (R1, Session 38)

Real login with an emailed 6-digit code. The app talks to Supabase Auth directly (`POST /auth/v1/otp`, then `POST /auth/v1/verify`
with `type: "email"`); the backend then checks the signed token it gets, exactly as for any Supabase sign-in. Cost: Rs 0
(Supabase free plan + the Gmail account you already made).

**You type the Gmail app password into Supabase yourself. Nobody else needs it, and it never goes in a file, a chat or the app.**

Everything below was checked against Supabase's and Google's own documentation on 2026-12-04. Anything that was NOT settled by a
document is marked **(not verified)** so you know to look at it.

---

## Part 1. Supabase dashboard (about 10 minutes)

Open your project (the one that is **Healthy**). Menu names in the dashboard change now and then; the doc paths are given too.

### 1. Turn the Email provider on, and set how long a code lasts
**Authentication → Providers** (older layout: Sign In / Up) → **Email**.
- **Enable Email provider:** ON (it is on by default).
- **Allow new users to sign up:** ON. The app sends `create_user: true`, so a first-time address becomes an account. (If this is OFF, Supabase answers `signup_disabled` and the app says "Email sign-in isn't available right now".)
- **Email OTP Expiration:** the documented place is *Authentication → Providers → Email → Email OTP Expiration*. Supabase refuses more than 86400 seconds (one day). **Recommended: 600 (10 minutes).** A shorter life leaves less time to guess a code. Leave the default if you cannot find the field.
- **Confirm email:** leave as it is. **(not verified)** whether it changes anything for code sign-in; the docs describe the code flow without mentioning it.
- Keep these OFF: **Phone** provider, **Anonymous sign-ins**. (Google comes later, plan R4.)

### 2. Custom SMTP with Gmail  (Authentication → Emails → **SMTP Settings**; doc path `/dashboard/project/_/auth/smtp`)
Without this, Supabase's built-in mailer only delivers to members of your Supabase organisation (error `email_address_not_authorized`), so real users would never get a code.

| Field | Value |
|---|---|
| Enable custom SMTP | ON |
| Sender email | `saif.dawat.app@gmail.com` |
| Sender name | `Dawat` |
| Host | `smtp.gmail.com` |
| Port | `587` (Google lists 587 for TLS/STARTTLS and 465 for SSL; Supabase's own example uses 587) |
| Username | `saif.dawat.app@gmail.com` (the full address) |
| Password | the 16-character Gmail **app password**. Paste it without spaces. This is the one thing you type yourself. |
| Minimum interval between emails | leave the default |

Press **Save**. Google requires 2-Step Verification for app passwords (you did that already). The sender address must be the Gmail account itself.

**Limits to know:** Supabase starts a custom SMTP project at **30 emails per hour** (they raise it on the Rate Limits page, *Authentication → Rate Limits*). Gmail's own help page says a Gmail account may send about **500 emails a day** (mail apps connecting by SMTP may be held lower; Google's pages do not give a number for that). More than enough for a demo with a few testers. If the demo ever needs more, Supabase's SMTP guide lists free-tier senders (for example Brevo); that is a later decision, and yours.

### 3. Make the email contain the CODE, not a link  (Authentication → Emails → **Templates**; doc path `/dashboard/project/_/auth/templates`)
Supabase sends a code instead of a link only when the template contains `{{ .Token }}`. Edit **both** of these templates the same way:

1. **Magic Link** (the documented template for email codes), and
2. **Confirm sign up**. **(not verified)** whether a first-time user gets this one or the Magic Link one: the docs do not say. Setting both makes it work either way.

For each: **Subject** `Your Dawat code: {{ .Token }}`, and **Body**:

```html
<h2>Your Dawat sign-in code</h2>
<p>Enter this code in the app:</p>
<p style="font-size:28px;letter-spacing:6px"><strong>{{ .Token }}</strong></p>
<p>It works once and expires soon. If you did not ask for it, ignore this email.</p>
<p>Dawat is a demo project. Menus, prices and orders are simulated.</p>
```

Do **not** put `{{ .ConfirmationURL }}` in either one. (A link in the email can be "used up" by a mail scanner before you read it, which is why the code is better.)

### 4. Nothing to set under URL Configuration
Codes need no redirect URL.

---

## Part 2. Point the app at Supabase for ONE real test (you do this; I never touch `.env`)

Daily work stays local (D-059): the egress warning is why. A real test uses a handful of tiny requests; do it deliberately, a few times, not all day.

1. `mobile/.env`: set `EXPO_PUBLIC_SUPABASE_URL` (the project URL) and `EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (the `sb_publishable_...` key). Both are public by design.
2. Start the backend against Supabase: `python backend/dev_server.py start --supabase` (so it verifies Supabase's signing keys, not the local dev key).
3. Start Expo **without** the dev-login switch (do not set `EXPO_PUBLIC_DAWAT_DEV_LOGIN`). The welcome sheet then shows the real **Continue with email**.
4. Afterwards put `mobile/.env` back to empty Supabase values and go back to local mode.

## Part 3. What to try, and what good looks like

| # | Do this | Good looks like |
|---|---|---|
| 1 | A **new** address of yours → Send code | an email "Your Dawat code: 123456" from *Dawat* within about a minute; a code, no link. Check Spam once. |
| 2 | Type the code | you land on **Confirm your name** (an email account has no name), then back where you were |
| 3 | Profile | **Signed in with email** and `a•••@gmail.com` (first letter and domain only) |
| 4 | Sign out, sign in again with the same address | no name screen the second time; same account |
| 5 | Type a wrong code | "That code didn't work. It may be wrong or expired…" (Supabase gives ONE error for wrong and expired, so the app cannot say which) |
| 6 | Tap **Send a new code** early | it is greyed with "Send a new code in 42s"; after 60 s it works and the old code stops working |
| 7 | As a guest tap **Add** on a dish, log in by email | after the name step you are back on the same menu with the dish added once |
| 8 | Supabase → Authentication → Users | your address is listed, provider **Email** |

If no email arrives: *Authentication → Logs* in the dashboard shows the SMTP error. The usual causes are a mistyped app password, 2-Step Verification off, or a template without `{{ .Token }}`.

## What I could not verify from documents (please look)
- Which template a first-time user receives (so both are edited).
- The exact default for *Email OTP Expiration* and the minimum interval between codes (the docs show placeholders). The app waits 60 s before offering a new code, which is our own choice; if Supabase's real interval is longer, the app shows "Too many tries. Please wait a few minutes" and restarts its wait.
- Whether the Confirm email switch matters for code sign-in.
- That a free Gmail account keeps allowing SMTP sign-in from Supabase's servers over time. Google can block a new app password it thinks is abused; the symptom is the SMTP error in the Logs.
