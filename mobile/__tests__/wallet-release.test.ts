// W6 release rules, read straight from scripts/check-release.js (the scanner itself is run by `npm run check:release`, which
// exports a production bundle). This test keeps the scanner's lists honest: nobody can quietly drop a wallet check.
declare const __dirname: string;
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..');
const scan = (fs.readFileSync(path.join(root, 'scripts', 'check-release.js'), 'utf8') as string).replace(/\r\n/g, '\n');
const listOf = (name: string): string[] => {
  const m = new RegExp(`const ${name} = \\[([\\s\\S]*?)\\];`).exec(scan);
  return m ? [...m[1].matchAll(/(['"])((?:(?!\1).)+)\1/g)].map((x) => x[2]) : [];
};
const src = (rel: string) => fs.readFileSync(path.join(root, 'src', rel), 'utf8') as string;
const walk = (d: string): string[] => fs.readdirSync(d, { withFileTypes: true }).flatMap((e: { isDirectory: () => boolean; name: string }) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));

describe('the release scanner covers the wallet', () => {
  test('it reads its two lists (a pattern that matched nothing would pass silently)', () => {
    expect(listOf('MARKERS').length).toBeGreaterThanOrEqual(25);
    expect(listOf('REQUIRED').length).toBeGreaterThanOrEqual(5);
  });
  test('no payment-gateway key or secret may be in a release bundle', () => {
    const forbidden = listOf('MARKERS');
    for (const m of ['rzp_live_', 'key_secret', 'RAZORPAY_KEY']) expect(forbidden).toContain(m);
    // A whole test or live key is caught by KEY_PATTERN, on every platform (the bare test prefix is allowed: the app checks it).
    const key = /const KEY_PATTERN = \/(.*)\/;/.exec(scan);
    expect(key).not.toBeNull();
    const re = new RegExp(key![1]);
    expect(re.test('rzp_' + 'test_AbCdEf123456')).toBe(true);
    expect(re.test('rzp_' + 'live_AbCdEf123456')).toBe(true);
    expect(re.test('new RegExp("^rzp_' + 'test_[A-Za-z0-9]{6,40}$")')).toBe(false);
    expect(scan).toMatch(/const key = KEY_PATTERN\.exec\(text\);\n\s*if \(key\) hits\.push/);
  });
  test('feature 6: the Razorpay checkout must be in the Android bundle and must NOT be in the web bundle', () => {
    const android = listOf('ANDROID_REQUIRED');
    const web = listOf('WEB_FORBIDDEN');
    for (const m of ['checkout.razorpay.com/v1/checkout.js', '/payments/razorpay/verify', '/wallet/razorpay/verify', 'Test payment, no real money', 'Razorpay test checkout'])
      expect(android).toContain(m);
    for (const m of ['checkout.razorpay.com', '/payments/razorpay', '/wallet/razorpay', 'Razorpay test checkout', 'Add money with Razorpay']) expect(web).toContain(m);
    expect(scan).toMatch(/android: \{ markers: \[\], required: ANDROID_REQUIRED \}, web: \{ markers: WEB_FORBIDDEN, required: \[\] \}/);
    expect(scan).toMatch(/const markers = \[\.\.\.MARKERS, \.\.\.PER_PLATFORM\[platform\]\.markers\];/);
    expect(scan).toMatch(/const required = \[\.\.\.REQUIRED, \.\.\.PER_PLATFORM\[platform\]\.required\];/);
    expect(scan).toMatch(/for \(const m of markers\) if/);
    expect(scan).toMatch(/for \(const m of required\) if/);
    // every Android-required string really exists in the source (a typo would fail every release)
    const all = walk(path.join(root, 'src')).map((f) => fs.readFileSync(f, 'utf8') as string).join('\n');
    for (const m of android) expect(all).toContain(m);
  });
  test('the wallet payment route and the test-money label must be in a release bundle', () => {
    const required = listOf('REQUIRED');
    for (const m of ['/payments/wallet', 'Test wallet. No real money.']) expect(required).toContain(m);
  });
  test('v1 is wallet-only: the card / UPI and top-up strings are forbidden in a release bundle (and are not required)', () => {
    const forbidden = listOf('MARKERS');
    for (const m of ['success@razorpay', 'failure@razorpay', 'Simulate failed payment', '4111 1111 1111 1111', '/payments/simulate', '/wallet/topup', 'top-ups left today'])
      expect(forbidden).toContain(m);
    for (const m of listOf('REQUIRED')) expect(m).not.toMatch(/topup|\/simulate|Simulate/); // ("are simulated" in the ratings label is fine)
    expect(listOf('REQUIRED')).toContain('Rated by Dawat testers; dishes and deliveries are simulated'); // feature 2B
  });
  test('every forbidden card marker really exists in the dev-only source (so the scan is not guarding a typo)', () => {
    const all = walk(path.join(root, 'src')).map((f) => fs.readFileSync(f, 'utf8') as string).join('\n');
    for (const m of ['success@razorpay', 'failure@razorpay', 'Simulate failed payment', '4111 1111 1111 1111', '/payments/simulate', '/wallet/topup', 'top-ups left today']) expect(all).toContain(m);
  });
  test('the card modules are only ever required inline under __DEV__ (payment screen, Profile), never imported at the top', () => {
    const own = /lib\/cardPayments\.ts|components\/(InstrumentPicker|AddMoneySheet)\.tsx/;
    for (const f of walk(path.join(root, 'src')).filter((x: string) => /\.tsx?$/.test(x))) {
      const rel = path.relative(root, f).replace(/\\/g, '/');
      if (own.test(rel)) continue;
      const t = fs.readFileSync(f, 'utf8') as string;
      expect(t).not.toMatch(/^import (?!type)[^\n]*['"]@\/(lib\/cardPayments|components\/(InstrumentPicker|AddMoneySheet))['"]/m);
      if (/require\('@\/(lib\/cardPayments|components\/(InstrumentPicker|AddMoneySheet))'\)/.test(t)) expect(t).toMatch(/__DEV__ \? require\(/);
    }
  });
  test('every REQUIRED wallet marker really exists in the source it guards (so a release cannot fail for a typo)', () => {
    const all = walk(path.join(root, 'src')).map((f) => fs.readFileSync(f, 'utf8') as string).join('\n');
    for (const m of ['/payments/wallet', 'Test wallet. No real money.']) expect(all).toContain(m);
  });
  test('the existing dev-login and email-login rules are still there', () => {
    expect(listOf('MARKERS')).toEqual(expect.arrayContaining(['dawat-dev-login-marker', '/dev/auth', 'DevLoginPanel', 'phone/verify', 'email/start']));
    expect(listOf('REQUIRED')).toEqual(expect.arrayContaining(['/auth/v1/otp', '/auth/v1/verify', 'Continue with email']));
  });
});

describe('no gateway key anywhere in the app source or its config', () => {
  test('no key, secret or Razorpay key name in src, app.json, eas.json', () => {
    const files = [...walk(path.join(root, 'src')), path.join(root, 'app.json'), path.join(root, 'eas.json')];
    const bad: string[] = [];
    for (const f of files) {
      const t = (fs.readFileSync(f, 'utf8') as string).replace(/\/\/.*$/gm, '');
      if (/rzp_(live|test)_|key_secret|RAZORPAY_KEY/i.test(t)) bad.push(path.relative(root, f));
    }
    expect(bad).toEqual([]);
  });
  test('the app has no EXPO_PUBLIC_ name that holds a payment key', () => {
    const all = walk(path.join(root, 'src')).map((f) => fs.readFileSync(f, 'utf8') as string).join('\n');
    const names = [...all.matchAll(/EXPO_PUBLIC_[A-Z0-9_]+/g)].map((m) => m[0]);
    expect(names.length).toBeGreaterThan(0);
    for (const n of names) expect(n).not.toMatch(/RAZORPAY|PAYMENT|KEY_SECRET|SECRET/);
  });
  test('the wallet never reads a gateway key id: the checkout is the simulator and needs none', () => {
    expect(src('lib/wallet.ts')).not.toMatch(/key_id/);
    expect(src('lib/payments.ts')).not.toMatch(/key_id|rzp_/);
  });
});
