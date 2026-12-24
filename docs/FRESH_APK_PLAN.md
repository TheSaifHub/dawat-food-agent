# Fresh APK: 1.0.0, versionCode 2 (plan, 2026-12-24; nothing built, nothing shipped)

**Why:** new installs start on the code of 18 December and only get the rest after a download and a restart. A fresh APK starts them on the current app.

| | Now | Fresh APK |
|---|---|---|
| `version` | 1.0.0 | **1.0.0** (unchanged) |
| runtimeVersion | 1.0.0 (follows `version`) | **1.0.0** (unchanged), so both APKs get the same EAS Updates |
| `android.versionCode` | 1 | **2** (Android installs it over the old one) |
| Native packages | as in the first APK | **the same.** The waiting Expo package updates stay for 1.1.0 |

**Rule: no native package changes in this APK.** Both APKs share runtime 1.0.0, so one update must fit both. New native code belongs in 1.1.0.
**The bar and installed phones:** the bar needs no new native code (`expo-updates` is in the first APK), so it can also ship as an EAS Update. A phone shows it from the update **after** the one that brings it.
**Order matters:** Render, then the EAS Update, then the APK. The APK is then the newest, so a new install doesn't open with "New version ready".

## Before (not today)
1. Both live-run days are read and you decide about prompt v10. If v10 isn't approved, the Render deploy must keep v9: ask Claude to set that first.
2. You say "go" for the fresh APK. Claude then sets `versionCode` to 2 in `mobile/app.json` (and the test that checks for 1), and runs all app tests, the release check and lint.
3. You commit and push.

## Commands (you run them)
```
cd D:\dawat-food-agent\mobile
npx eas-cli@24.9.0 whoami
npx eas-cli@24.9.0 env:list --environment production
```
The list must show `EXPO_PUBLIC_API_URL`, `EXPO_PUBLIC_SUPABASE_URL` and `EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, and must **not** show `EXPO_PUBLIC_DAWAT_DEV_LOGIN`.

1. **Render:** deploy, wait, open `/health`.
2. **Installed phones:**
```
npx eas-cli@24.9.0 update --channel production --environment production --platform android --message "Search, ratings, new version bar"
```
3. **The APK:**
```
npx eas-cli@24.9.0 build --platform android --profile apk
```
   It must use the **existing** keystore. If it offers to make a new one, stop: phones could not install it over the old app.
4. **Check the file** (in the download folder):
```
ren <downloaded file>.apk Dawat.AI.apk
certutil -hashfile Dawat.AI.apk SHA256
```

## Phone check before you publish it
1. Install it **over** the old app. It must not ask to uninstall, and you must still be signed in.
2. Android Settings, Apps, Dawat AI: version 1.0.0.
3. Uninstall, install again: welcome screen, sign in, one wallet order, one Razorpay test order, search.
4. The bar: publish one more small update, open the app, wait on Home. "New version ready" appears; it is not on Cart, Review order or Payment; nothing restarts until you tap Restart.

## Publish
GitHub Releases: a new release (for example `v1.0.0-build2`) with `Dawat.AI.apk` and its SHA-256, marked latest. Keep the old release, so you can go back.
