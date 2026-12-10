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
    expect(listOf('MARKERS').length).toBeGreaterThanOrEqual(15);
    expect(listOf('REQUIRED').length).toBeGreaterThanOrEqual(7);
  });
  test('no payment-gateway key or secret may be in a release bundle', () => {
    const forbidden = listOf('MARKERS');
    for (const m of ['rzp_live_', 'rzp_test_', 'key_secret', 'RAZORPAY_KEY']) expect(forbidden).toContain(m);
  });
  test('the wallet routes and the test-money label must be in a release bundle', () => {
    const required = listOf('REQUIRED');
    for (const m of ['/wallet/topup/start', '/wallet/topup/verify', '/payments/wallet', 'Test wallet. No real money.']) expect(required).toContain(m);
  });
  test('every REQUIRED wallet marker really exists in the source it guards (so a release cannot fail for a typo)', () => {
    const all = walk(path.join(root, 'src')).map((f) => fs.readFileSync(f, 'utf8') as string).join('\n');
    for (const m of ['/wallet/topup/start', '/wallet/topup/verify', '/payments/wallet', 'Test wallet. No real money.']) expect(all).toContain(m);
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
