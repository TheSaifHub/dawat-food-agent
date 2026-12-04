// R1a (Session 38): the pure part of signing in with an emailed code (lib/emailAuth.ts). Identity code, so tested hard:
//   address checking, masking, code cleaning, the resend cooldown, and the Supabase calls (exact request shape, every answer
//   mapped to one honest message, nothing sent when not configured, nothing logged, the address never in a URL).
import {
  CODE_LENGTH,
  EMAIL_MESSAGES,
  RESEND_COOLDOWN_SECONDS,
  cleanCode,
  cooldownLeft,
  createSupabaseEmailAuth,
  isCode,
  maskEmail,
  normalizeEmail,
} from '@/lib/emailAuth';

declare const __dirname: string;
const fs = require('fs');
const path = require('path');

const CFG = { url: 'https://proj.supabase.co', key: 'pk-public' };

describe('normalizeEmail', () => {
  test.each([
    ['asha@example.com', 'asha@example.com'],
    ['  Asha.Rao@Gmail.COM  ', 'asha.rao@gmail.com'],
    ['a+dawat@mail.co.in', 'a+dawat@mail.co.in'],
    ['first_last-1@sub.domain.org', 'first_last-1@sub.domain.org'],
    ["o'brien@mail.com", "o'brien@mail.com"],
  ])('%p -> %p', (input, out) => expect(normalizeEmail(input)).toBe(out));

  test.each([
    [''], ['   '], ['asha'], ['asha@'], ['@gmail.com'], ['asha@gmail'], ['asha@@gmail.com'], ['a@b@gmail.com'], ['asha@.com'], ['asha@gmail.'],
    ['asha@gmail..com'], ['as ha@gmail.com'], ['asha@gm ail.com'], ['asha@gmail.c'], ['asha@gmail.123'], ['asha@-gmail.com'], ['asha@gmail-.com'],
    ['<asha@gmail.com>'], ['asha@gmail.com,bob@gmail.com'], ['asha@gmail.com;bob@gmail.com'], ['"asha"@gmail.com'], ['asha@gmail.com\n'.replace('\n', ' x')],
    ['a@b.co@c.co'], // three parts: the first two must not be mistaken for an address
    ['ashа@gmail.com'], // a Cyrillic "а": not an address we accept
  ])('%p is not an email address', (input) => expect(normalizeEmail(input)).toBeNull());

  test('length limits: 254 in all, 64 before the @', () => {
    expect(normalizeEmail(`${'a'.repeat(64)}@example.com`)).not.toBeNull();
    expect(normalizeEmail(`${'a'.repeat(65)}@example.com`)).toBeNull();
    expect(normalizeEmail(`a@${'b'.repeat(250)}.com`)).toBeNull();
    const label = 'b'.repeat(60); // every label valid, so only the overall 254 limit can refuse this one
    expect(normalizeEmail(`a@${label}.${label}.${label}.${label}.${label}.com`)).toBeNull();
    const ok = `a@${label}.${label}.${label}.com`; // 2 + 3*61 + 3 = 188 characters, under the limit
    expect(normalizeEmail(ok)).toBe(ok);
  });
});

describe('maskEmail / isCode / cleanCode', () => {
  test('masks all but the first letter and the domain', () => {
    expect(maskEmail('asha.rao@gmail.com')).toBe('a•••@gmail.com');
    expect(maskEmail('x@y.co')).toBe('x•••@y.co');
    expect(maskEmail('not-an-address')).toBe('•••');
    expect(maskEmail('asha.rao@gmail.com')).not.toContain('rao');
  });
  test('a code is exactly six digits', () => {
    expect(CODE_LENGTH).toBe(6);
    expect(['123456', '000000'].map(isCode)).toEqual([true, true]);
    expect(['12345', '1234567', '12345a', '', ' 123456', '12 456'].map(isCode)).toEqual([false, false, false, false, false, false]);
  });
  test('the code box keeps only digits, at most six (a pasted "123 456" works)', () => {
    expect(cleanCode('123 456')).toBe('123456');
    expect(cleanCode('12a3-4 5678')).toBe('123456');
    expect(cleanCode('abc')).toBe('');
  });
});

describe('cooldownLeft', () => {
  test('the cooldown is 60 seconds', () => expect(RESEND_COOLDOWN_SECONDS).toBe(60));
  test('nothing sent yet: no wait', () => expect(cooldownLeft(null, 5_000)).toBe(0));
  test('counts down in whole seconds, rounding up, and ends exactly at the deadline', () => {
    const sent = 1_000_000;
    expect(cooldownLeft(sent, sent)).toBe(60);
    expect(cooldownLeft(sent, sent + 1)).toBe(60);
    expect(cooldownLeft(sent, sent + 1_000)).toBe(59);
    expect(cooldownLeft(sent, sent + 59_000)).toBe(1);
    expect(cooldownLeft(sent, sent + 59_001)).toBe(1);
    expect(cooldownLeft(sent, sent + 60_000)).toBe(0);
    expect(cooldownLeft(sent, sent + 600_000)).toBe(0);
  });
  test('a clock that went backwards never shows more than the full cooldown', () => {
    expect(cooldownLeft(1_000_000, 1_000_000 - 5 * 60_000)).toBe(60);
  });
  test('a custom length', () => expect(cooldownLeft(0, 10_000, 30)).toBe(20));
});

// ─── the Supabase calls ─────────────────────────────────────────────────────────────────────────────────────────
type Sent = { url: string; init: RequestInit & { headers: Record<string, string> } };
let sent: Sent[];
let answer: { status: number; body?: unknown; text?: string } | 'throw' | 'hang';

beforeEach(() => {
  sent = [];
  answer = { status: 200, body: {} };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn((url: string, init: Sent['init']) => {
    sent.push({ url, init });
    if (answer === 'throw') return Promise.reject(new TypeError('Network request failed'));
    if (answer === 'hang') {
      return new Promise((_resolve, reject) => init.signal?.addEventListener('abort', () => reject(new Error('aborted'))));
    }
    const a = answer;
    return Promise.resolve({ ok: a.status < 300, status: a.status, text: async () => a.text ?? JSON.stringify(a.body ?? {}) });
  });
});

const provider = () => createSupabaseEmailAuth(CFG);
const TOKENS = { access_token: 'acc-1', refresh_token: 'ref-1', expires_in: 3600, user: { id: 'u' } };

describe('requestCode', () => {
  test('posts the address to /auth/v1/otp with the public key, creating the user if new', async () => {
    const r = await provider().requestCode('asha@example.com');
    expect(r).toEqual({ ok: true, data: null });
    expect(sent).toHaveLength(1);
    expect(sent[0].url).toBe('https://proj.supabase.co/auth/v1/otp');
    expect(sent[0].init.method).toBe('POST');
    expect(sent[0].init.headers).toEqual({ 'Content-Type': 'application/json', apikey: 'pk-public' });
    expect(JSON.parse(sent[0].init.body as string)).toEqual({ email: 'asha@example.com', create_user: true });
  });

  test('the address is never in the URL, and no token or Authorization header is sent', async () => {
    await provider().requestCode('asha@example.com');
    expect(sent[0].url).not.toContain('asha');
    expect(sent[0].url).not.toContain('@');
    expect(Object.keys(sent[0].init.headers).map((h) => h.toLowerCase())).not.toContain('authorization');
  });

  test.each([
    [429, { error_code: 'over_email_send_rate_limit' }, 'rate_limited'],
    [429, { error_code: 'over_request_rate_limit' }, 'rate_limited'],
    [429, {}, 'rate_limited'],
    [400, { error_code: 'over_email_send_rate_limit' }, 'rate_limited'],
    [400, { error_code: 'email_address_invalid' }, 'invalid_email'],
    [400, { error_code: 'validation_failed' }, 'invalid_email'],
    [422, { error_code: 'email_address_invalid' }, 'invalid_email'],
    [400, {}, 'invalid_email'],
    [422, { error_code: 'signup_disabled' }, 'unavailable'],
    [422, { error_code: 'email_provider_disabled' }, 'unavailable'],
    [422, { error_code: 'otp_disabled' }, 'unavailable'],
    [400, { error_code: 'email_address_not_authorized' }, 'unavailable'],
    [500, { error_code: 'unexpected_failure' }, 'unavailable'],
    [500, {}, 'unavailable'],
    [502, {}, 'unavailable'],
    [401, { message: 'bad key' }, 'unavailable'],
    [403, {}, 'unavailable'],
  ])('status %i %j -> %s', async (status, body, kind) => {
    answer = { status, body };
    const r = await provider().requestCode('asha@example.com');
    expect(r).toEqual({ ok: false, kind, message: EMAIL_MESSAGES[kind as keyof typeof EMAIL_MESSAGES] });
  });

  test('an unreadable error body still gives a failure, never a crash', async () => {
    answer = { status: 500, text: '<html>Bad gateway</html>' };
    expect(await provider().requestCode('a@b.co')).toMatchObject({ ok: false, kind: 'unavailable' });
    answer = { status: 429, text: 'slow down' };
    expect(await provider().requestCode('a@b.co')).toMatchObject({ ok: false, kind: 'rate_limited' });
  });

  test('offline: the request failing is "offline", not a verdict on the address', async () => {
    answer = 'throw';
    expect(await provider().requestCode('a@b.co')).toMatchObject({ ok: false, kind: 'offline' });
  });

  test('a request that never answers times out as offline', async () => {
    answer = 'hang';
    const r = await createSupabaseEmailAuth({ ...CFG, timeoutMs: 20 }).requestCode('a@b.co');
    expect(r).toMatchObject({ ok: false, kind: 'offline' });
  });

  test.each([[{ url: '', key: 'k' }], [{ url: 'https://p.supabase.co', key: '' }], [{ url: '', key: '' }]])('not configured %j: nothing is sent', async (cfg) => {
    const r = await createSupabaseEmailAuth(cfg).requestCode('a@b.co');
    expect(r).toMatchObject({ ok: false, kind: 'unavailable' });
    expect(sent).toHaveLength(0);
  });
});

describe('verifyCode', () => {
  test('posts type email, the address and the code to /auth/v1/verify and returns both tokens', async () => {
    answer = { status: 200, body: TOKENS };
    const r = await provider().verifyCode('asha@example.com', '123456');
    expect(r).toEqual({ ok: true, data: { accessToken: 'acc-1', refreshToken: 'ref-1' } });
    expect(sent[0].url).toBe('https://proj.supabase.co/auth/v1/verify');
    expect(sent[0].init.headers.apikey).toBe('pk-public');
    expect(JSON.parse(sent[0].init.body as string)).toEqual({ type: 'email', email: 'asha@example.com', token: '123456' });
    expect(sent[0].url).not.toContain('123456');
    expect(sent[0].url).not.toContain('asha');
  });

  test.each([
    [403, { error_code: 'otp_expired', msg: 'Token has expired or is invalid' }, 'wrong_code'],
    [403, {}, 'wrong_code'],
    [400, { error_code: 'validation_failed' }, 'wrong_code'],
    [401, {}, 'wrong_code'],
    [422, {}, 'wrong_code'],
    [429, { error_code: 'over_request_rate_limit' }, 'rate_limited'],
    [429, {}, 'rate_limited'],
    [500, {}, 'unavailable'],
    [503, {}, 'unavailable'],
    [422, { error_code: 'otp_disabled' }, 'unavailable'],
  ])('status %i %j -> %s', async (status, body, kind) => {
    answer = { status, body };
    const r = await provider().verifyCode('asha@example.com', '123456');
    expect(r).toEqual({ ok: false, kind, message: EMAIL_MESSAGES[kind as keyof typeof EMAIL_MESSAGES] });
  });

  test('a rejected code never returns tokens', async () => {
    answer = { status: 403, body: { error_code: 'otp_expired', access_token: 'sneaky', refresh_token: 'sneaky' } };
    const r = await provider().verifyCode('a@b.co', '123456');
    expect(r.ok).toBe(false);
    expect(JSON.stringify(r)).not.toContain('sneaky');
  });

  test.each([
    [{}], [{ access_token: 'a' }], [{ refresh_token: 'r' }], [{ access_token: '', refresh_token: 'r' }], [{ access_token: 'a', refresh_token: '' }],
    [{ access_token: 5, refresh_token: 'r' }], [{ access_token: 'a', refresh_token: null }],
  ])('a 200 without both tokens (%j) is not a sign-in', async (body) => {
    answer = { status: 200, body };
    expect(await provider().verifyCode('a@b.co', '123456')).toMatchObject({ ok: false, kind: 'offline' });
  });

  test('a 200 that is not JSON is not a sign-in', async () => {
    answer = { status: 200, text: 'OK' };
    expect(await provider().verifyCode('a@b.co', '123456')).toMatchObject({ ok: false, kind: 'offline' });
  });

  test('offline and timeout are "offline"; the code is not blamed', async () => {
    answer = 'throw';
    expect(await provider().verifyCode('a@b.co', '123456')).toMatchObject({ ok: false, kind: 'offline' });
    answer = 'hang';
    expect(await createSupabaseEmailAuth({ ...CFG, timeoutMs: 20 }).verifyCode('a@b.co', '123456')).toMatchObject({ ok: false, kind: 'offline' });
  });

  test('not configured: nothing is sent', async () => {
    expect(await createSupabaseEmailAuth({ url: '', key: '' }).verifyCode('a@b.co', '123456')).toMatchObject({ ok: false, kind: 'unavailable' });
    expect(sent).toHaveLength(0);
  });
});

describe('messages', () => {
  test('one plain message per failure, none naming Supabase, a token or a status code', () => {
    for (const m of Object.values(EMAIL_MESSAGES)) {
      expect(m.length).toBeGreaterThan(10);
      expect(m).not.toMatch(/supabase|token|\b[45]\d\d\b|error_code/i);
    }
    expect(new Set(Object.values(EMAIL_MESSAGES)).size).toBe(Object.keys(EMAIL_MESSAGES).length);
  });
  test('the code message says "wrong or expired" (Supabase gives one error for both) and offers a new code', () => {
    expect(EMAIL_MESSAGES.wrong_code).toMatch(/wrong or expired/);
    expect(EMAIL_MESSAGES.wrong_code).toMatch(/new code/);
  });
});

describe('the module never logs', () => {
  test('no console use in emailAuth.ts', () => {
    const src = fs.readFileSync(path.join(__dirname, '../src/lib/emailAuth.ts'), 'utf8');
    expect(src).not.toMatch(/console\./);
  });
});
