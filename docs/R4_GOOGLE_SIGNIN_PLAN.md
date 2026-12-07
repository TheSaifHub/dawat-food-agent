# R4: native Google sign-in. PLAN ONLY (written 2026-12-07; nothing built, nothing installed)

Goal: a "Continue with Google" button that works in the real (release or development) Android app, gives a Supabase session, and lands in the same flow as email login: `/me`, "Confirm your name" (name prefilled from the Google token), Home. Local mode keeps its fake Google user; daily work never touches this.

## 1. What was checked, and where (nothing here is from memory alone)

Checked on 2026-12-07 against the library's and Supabase's own docs and source (through Context7). Items marked **VERIFY** were not confirmed and must be re-checked at build time.

| Fact | Source |
|---|---|
| Supabase's own guide for Expo: get an ID token with `@react-native-google-signin/google-signin`, then pass it to Supabase (`signInWithIdToken`). | Supabase docs, "Login with Google", Expo section |
| The library **cannot run in Expo Go** (native code, both its "Original" and "Universal" modules). It needs a **development build**, and that is also what a release APK is. | Library docs, Expo setup |
| `GoogleSignin.configure({ webClientId })`: with no `webClientId`, **no ID token is returned**. `webClientId` must be the **Web** client ID, not the Android one (a wrong type gives `DEVELOPER_ERROR`, code 10). On Android the app passes no Android client ID in code; the Android OAuth client must still exist in the same Google Cloud project (package name + SHA-1). | Library docs: configure, troubleshooting, Android setup |
| The Expo config plugin: with no options it expects Firebase config files (`google-services.json`). Without Firebase it requires an `iosUrlScheme` option that starts with `com.googleusercontent.apps.` (it only affects iOS). So an **Android-only, Firebase-less app still has to pass an `iosUrlScheme`**. | Library plugin source |
| SHA-1 (not SHA-256) is what Google wants. With EAS, `eas credentials` shows the keystore's SHA-1. Each keystore (a local debug build, an EAS development build, an EAS release build) has a different SHA-1, so each needs its own Android OAuth client or entry. | Library docs, "Collect SHA-1" |
| Supabase's ID-token grant (`POST /auth/v1/token?grant_type=id_token`) accepts the token only if its **audience** equals the Google provider's client ID (the Web one) or one listed under authorized client IDs. | Supabase Auth source (`token_oidc.go`) |
| Nonce: Supabase rejects the token if it has a nonce and the request passes none (or the reverse), unless "Skip nonce check" is on. The free "Original" library module has no nonce option on Android, so the token should carry none and no nonce should be sent. **VERIFY on the first real attempt** before touching "Skip nonce check". | Supabase Auth source; library Android source; Supabase docs |
| The app uses plain `fetch` to Supabase (no `supabase-js`), like email login. So the exchange would be a direct call to the endpoint above with `{ provider: "google", id_token }`. The response has `access_token`, `refresh_token`, `expires_in`, `user`. **VERIFY** the exact body field names against the live endpoint. | Supabase Auth source; existing `emailAuth.ts` |
| `config-doctor` (the library's diagnosis tool) is listed as needing "an active license". **Not used**; treat it as possibly paid. | Library docs |
| That the "Universal" module is the paid/sponsor one is **my belief, not checked**. The plan uses the "Original" module. **VERIFY** the licence before installing. | (unchecked) |

## 2. Conflicts with what is already live (fix before you follow any old doc)

- **`docs/GOOGLE_AUTH_SETUP.md` Part A step 4 says to turn the Email provider off.** That is now wrong: email-code login (R1) runs on the Email provider. **Do not turn it off.** Keep the Email provider on; keep anonymous sign-ins off (the backend refuses them anyway).
- Part A's website redirect steps (site URL, `localhost:3000` redirect URLs, JavaScript origins) are legacy web. The native flow needs none of them. The only redirect URI that matters is Supabase's own callback on the **Web** client (Google requires one for that client type): `https://<ref>.supabase.co/auth/v1/callback`.
- The Welcome screen shows the Google button only in development builds today (D-097 addendum). R4 would show it in release builds only when the Google web client ID is configured.

## 3. What YOU create, step by step (Claude cannot do any of this)

Budget rule: all of this is free. If any step asks for a card, billing account or paid plan, **stop and tell Claude** (do not enter payment details). Creating OAuth clients is expected to need no billing, but that is **not verified**.

Never paste a client secret into chat or a repo file. The only secret here is the **Web client secret**, and it goes only into the Supabase dashboard (step E).

**A. Expo/EAS (needed for the SHA-1 and for any real build)**
1. `npx eas-cli@24.9.0 login`, then `eas init` in `mobile/` (your free Expo account exists already; `eas init` is not done). Claude gives the exact commands from `docs/MOBILE_BUILD.md`.
2. Decide the build route for the first real test: an EAS cloud **development** build (free tier has a build queue and monthly limits; **VERIFY current limits**) or a local Android Studio build (no EAS limits, more setup). Claude recommends EAS for the first one.
3. After the first EAS build exists (or after credentials are generated), run `eas credentials`, choose Android, and note the **SHA-1** of the keystore that build uses. Send Claude the SHA-1 only (it is public information, not a secret).

**B. Google Cloud: project and consent screen** (the project `Dawat` may already exist; if not, create it)
1. <https://console.cloud.google.com/> → project `Dawat`.
2. **Google Auth Platform → Branding** (older name: OAuth consent screen): External, app name `Dawat`, support and developer contact email = `saif.dawat.app@gmail.com`. Scopes: only `openid`, `email`, `profile`.
3. **Audience:** leave on **Testing** and add each Google account you will test with as a test user. Publishing (so strangers can sign in) is a separate decision with basic scopes; **VERIFY Google's current rules at that time**, including the consent-screen wording that every account will see.

**C. Google Cloud: three OAuth client IDs** (APIs & Services → Credentials → Create credentials → OAuth client ID)
1. **Web application**, name `Dawat web (Supabase)`. Authorized redirect URI: exactly `https://<ref>.supabase.co/auth/v1/callback`. No JavaScript origins needed. Keep the **Client ID** and **Client secret**.
2. **Android**, name `Dawat Android (EAS dev)`: package name `com.dawat.app`, SHA-1 from step A3. Make a second one later for the release keystore (names `... (release)`).
3. **iOS**, name `Dawat iOS`: bundle ID `com.dawat.app`. Needed only for its reversed client ID (the `iosUrlScheme` the plugin insists on) and for any future iOS build; creating it needs no Apple account (per Part B). **Alternative:** a free Firebase project (another console and `google-services.json`); Claude does not recommend it for one button.

**D. Tell Claude these public values** (client IDs are not secrets): the Web client ID, the iOS client ID, and the Android SHA-1(s). They go into `mobile/.env` as `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` and, if the plugin needs it, the iOS one. Never the secret.

**E. Supabase dashboard** (Authentication → Sign In / Providers)
1. **Google:** enable; paste the Web **Client ID** and **Client secret**; Save. Under authorized client IDs, add the Android and iOS IDs too (harmless; the Web one is what Android's token will carry).
2. Leave **Skip nonce check off** unless the first real attempt fails with a nonce error (see section 1). Skipping it is a small security downgrade; that is **your decision**, not Claude's.
3. Keep **Email on** and **Allow anonymous sign-ins off**.

**F. Your one real test** (light; Supabase egress counts)
1. Install the development build on the Samsung; start the backend with `dev_server.py start --supabase` and Metro **without** the dev-login flag; loopback and `adb reverse` as before.
2. Tap **Continue with Google**, choose a test-user account.
3. Expected: back in Dawat, "Confirm your name" with the Google name prefilled, then Home. Sign out and in again: no name screen. Profile says "Signed in with Google".
4. Also try: cancel the Google sheet (stays on Welcome, no error spam), and sign in with the same Google account as an existing email user (**VERIFY** what Supabase does with two logins sharing one email: it may link or create a second account; report what you see before anything is merged).

## 4. What Claude would build (after you have done A to E and approved each install)

All local-first, with the same rigour as R1 (identity code, full planted-bug testing).

1. **Install** `@react-native-google-signin/google-signin` (exact pin; age and licence check first; **you approve the install**) and `expo-dev-client` (also not installed yet; same approval). Add the plugin entry to `app.json`. Run `expo-doctor`.
2. **`mobile/src/lib/googleAuth.ts`:** `GoogleSignin.configure({ webClientId })` once; `signIn()` returns an ID token or a typed result (`cancelled`, `in_progress`, `play_services_missing`, `network`, `failed`). No token or email is ever logged or shown. A late answer after sign-out is ignored (same rule as D-092).
3. **Exchange:** one call to Supabase's token endpoint (no supabase-js), mapped to the same session object email login produces, stored through `tokenStore` (secure store). Errors become the same calm messages as email login.
4. **Welcome screen:** the real Google button appears in a release build only when the Web client ID is set; the development fake stays dev-only. `check:release` is updated: it must find the real button label when configured and must still fail on any fake login, secret-looking value or `EXPO_PUBLIC_` secret name.
5. **Sign-out:** also calls `GoogleSignin.signOut()` so the next tap offers the account chooser (otherwise it may silently reuse the last account). **Delete account:** unchanged (already handles any provider; **VERIFY** with a Google user on real Supabase).
6. **Backend:** expected to need no change (it verifies the Supabase token, not Google's). **VERIFY** from a real token that `app_metadata.provider` is `google` and the name claim is where `/me` expects it (D-064, D-094), so Profile shows "Signed in with Google" and the name prefill works. If not, the fix is small and gets the full identity-code rigour.
7. **Tests:** the native module is mocked. Cases: success, cancel, in-progress, offline, token missing, Supabase 4xx, double tap, answer arriving after sign-out, token never in logs, release scan. Planted bugs for each.
8. **Docs:** replace Part A/B of `docs/GOOGLE_AUTH_SETUP.md` with the steps in section 3, record the decision in DECISIONS.md, update README (status row and limitations) and the privacy notice (Google as a sign-in provider, what it receives).

## 5. Order, cost, risks

- **Order:** A (EAS login/init) → first dev build → B, C (needs the SHA-1) → D → E → Claude builds (section 4) → F. Claude can build the app side (steps 1 to 5) against mocks before the Google console is done; only the real test needs it.
- **Cost:** ₹0 expected. Unverified: whether any Google Cloud step asks for billing; EAS free-build limits. Stop on any card prompt.
- **Not testable here:** iOS (no Mac; no paid Apple account). The iOS client ID is created only for the plugin's URL scheme.
- **Risks:** (1) SHA-1 mismatch between the build you install and the Android OAuth client gives `DEVELOPER_ERROR` code 10; each new keystore needs its own client. (2) A nonce mismatch (section 1). (3) Test-user limit while the consent screen is in Testing. (4) The same person using email login and Google with one address (step F4). (5) The library or the Expo plugin changing between now and build time; re-check the docs then.
- **Decisions for you:** Firebase-less with the iOS client ID (recommended) vs Firebase; EAS cloud vs local build for the first dev build; whether and when to publish the consent screen; whether "Skip nonce check" is acceptable if the first attempt needs it.
