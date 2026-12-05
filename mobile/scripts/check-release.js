// Fails if a RELEASE bundle contains any trace of the local dev login (D-059 idea, docs/MOBILE_RULES.md rule 6).
// It exports a production Android bundle with the dev switch deliberately ON (the worst case) and scans every output
// file for the markers. Run: npm run check:release
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const MARKERS = ['dawat-dev-login-marker', '/dev/auth', 'Local sign-in (dev only)', 'New fake user', 'DevLoginPanel',
  // D-088: until a real phone provider is verified at deploy (C5), a release build must not offer the phone option at all.
  'Continue with mobile number', 'phone/verify',
  // R1 (Session 38): the email login's local fake and its labels. Only the REAL email login may be in a release build.
  'Local demo', 'no email is sent', 'email/verify', 'email/start',
  // Session 39: Google sign-in is not built (R4), so its non-working button must not ship.
  'Continue with Google', "Google sign-in isn't set up yet"];
// ...and the real email-code login MUST be there (it talks to Supabase Auth), so a release can never quietly lose it.
const REQUIRED = ['/auth/v1/otp', '/auth/v1/verify', 'Continue with email'];
const out = fs.mkdtempSync(path.join(os.tmpdir(), 'dawat-release-'));

const r = spawnSync('npx', ['expo', 'export', '--platform', 'android', '--output-dir', out], {
  shell: true,
  stdio: ['ignore', 'ignore', 'inherit'],
  env: { ...process.env, EXPO_PUBLIC_DAWAT_DEV_LOGIN: '1', CI: '1' },
});
if (r.status !== 0) {
  console.error('Release export failed; nothing was checked.');
  process.exit(2);
}

function* walk(dir) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) yield* walk(p);
    else yield p;
  }
}

let files = 0;
let bytes = 0;
const hits = [];
const found = new Set();
for (const f of walk(out)) {
  const buf = fs.readFileSync(f);
  files += 1;
  bytes += buf.length;
  const text = buf.toString('latin1');
  for (const m of MARKERS) if (text.includes(m)) hits.push(`${m}  in  ${path.relative(out, f)}`);
  for (const m of REQUIRED) if (text.includes(m)) found.add(m);
}
fs.rmSync(out, { recursive: true, force: true });
const missing = REQUIRED.filter((m) => !found.has(m));
console.log(`Scanned ${files} files, ${(bytes / 1e6).toFixed(1)} MB, for ${MARKERS.length} forbidden markers and ${REQUIRED.length} required ones.`);
if (hits.length) {
  console.error('DEV LOGIN FOUND IN RELEASE BUNDLE:\n' + hits.join('\n'));
  process.exit(1);
}
if (missing.length) {
  console.error('THE REAL EMAIL LOGIN IS MISSING FROM THE RELEASE BUNDLE (not found: ' + missing.join(', ') + ')');
  process.exit(1);
}
console.log('OK: no dev-login code in the release bundle, and the real email login is there.');
