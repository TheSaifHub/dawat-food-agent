// Signing in with an EMAIL CODE (R1, Session 38). REAL login: Supabase Auth sends a 6-digit code to the person's inbox,
// they type it, and Supabase answers with a signed-in session (access + refresh token). Plain fetch, like lib/tokenRefresh.ts.
//
// Facts checked against Supabase's docs on 2026-12-04 (guides: auth-email-passwordless, auth-email-templates, auth-smtp;
// errors list; JWT claims):
//   POST {url}/auth/v1/otp     {email, create_user: true}        -> 200 with an empty-ish body; the code is emailed. It is
//                                a six-digit code (not a link) only if the "Magic Link" email template contains {{ .Token }}.
//   POST {url}/auth/v1/verify  {type: "email", email, token}     -> 200 {access_token, refresh_token, expires_in, user}
//   Errors carry an `error_code`. Used here: over_email_send_rate_limit, over_request_rate_limit (429), email_address_invalid,
//   email_address_not_authorized (default mailer, only team members), otp_expired, validation_failed, otp_disabled,
//   email_provider_disabled, signup_disabled.
//   Supabase answers a WRONG code and an EXPIRED code with the same error (`otp_expired`, "Token has expired or is invalid"),
//   so the screen cannot honestly tell them apart and says "wrong or expired".
//
// Never log anything here: requests and answers hold the email address and tokens (tested: no console use in src/).
// The email address only ever goes in the JSON body, never in a URL.

import { SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from './config';

export const CODE_LENGTH = 6;
/** How long the "Send a new code" button stays disabled after a code was sent. Our choice, for the user; the server has its own limit. */
export const RESEND_COOLDOWN_SECONDS = 60;
const MAX_EMAIL_LENGTH = 254;

export type EmailFailure =
  | 'invalid_email' //   the address was refused (format, example/test domain)
  | 'rate_limited' //    too many codes or tries: wait
  | 'wrong_code' //      the code is wrong or has expired (Supabase does not say which)
  | 'unavailable' //     email sign-in is not available right now (not configured, disabled, default mailer, server error)
  | 'offline'; //        no connection, timeout, or an answer we could not read

export type EmailResult<T> = { ok: true; data: T } | { ok: false; kind: EmailFailure; message: string };

/** `refreshToken` is null only for the local fake (it has none); Supabase always gives one. */
export type EmailSession = { accessToken: string; refreshToken: string | null };

export type EmailAuthProvider = {
  /** Sends the code to `email` (already normalised). */
  requestCode: (email: string) => Promise<EmailResult<null>>;
  /** Checks the code and returns the sign-in. */
  verifyCode: (email: string, code: string) => Promise<EmailResult<EmailSession>>;
};

export const EMAIL_MESSAGES: Record<EmailFailure, string> = {
  invalid_email: "That email address can't be used. Check it, or try a different one.",
  rate_limited: 'Too many tries. Please wait a few minutes, then try again.',
  wrong_code: "That code didn't work. It may be wrong or expired. Check it, or send a new code.",
  unavailable: "Email sign-in isn't available right now. Please try again later.",
  offline: "Couldn't reach the sign-in service. Check your connection and try again.",
};

const fail = (kind: EmailFailure): { ok: false; kind: EmailFailure; message: string } => ({ ok: false, kind, message: EMAIL_MESSAGES[kind] });

/** What the person typed, tidied (trimmed, lower-case), or null if it cannot be an email address. A first filter only: the server decides. */
export function normalizeEmail(input: string): string | null {
  const email = input.trim().toLowerCase();
  if (!email || email.length > MAX_EMAIL_LENGTH) return null;
  const parts = email.split('@');
  if (parts.length !== 2) return null;
  const [local, domain] = parts;
  if (!local || local.length > 64 || !domain) return null;
  if (!domain.includes('.') || domain.startsWith('.') || domain.endsWith('.') || domain.includes('..')) return null;
  if (!/^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+$/.test(local)) return null;
  const labels = domain.split('.');
  if (!labels.every((l) => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(l))) return null; // each label: 1-63 chars, no edge hyphen
  if (!/^[a-z]{2,}$/.test(labels[labels.length - 1])) return null;
  return email;
}

/** "asha.rao@gmail.com" -> "a•••@gmail.com", for showing on screen (the full address is only ever sent to Supabase). */
export function maskEmail(email: string): string {
  const at = email.lastIndexOf('@');
  if (at < 1) return '•••';
  return `${email[0]}•••${email.slice(at)}`;
}

export const isCode = (code: string): boolean => code.length === CODE_LENGTH && /^[0-9]+$/.test(code);

/** Only digits, at most CODE_LENGTH of them: what the code box keeps from whatever was typed or pasted. */
export const cleanCode = (raw: string): string => raw.replace(/\D/g, '').slice(0, CODE_LENGTH);

/** Whole seconds still to wait before a new code may be asked for (0 = now). `sentAt` and `now` are epoch milliseconds. */
export function cooldownLeft(sentAt: number | null, now: number, seconds: number = RESEND_COOLDOWN_SECONDS): number {
  if (sentAt === null) return 0;
  const left = Math.ceil((sentAt + seconds * 1000 - now) / 1000);
  return Math.min(Math.max(left, 0), seconds);
}

// ─── the Supabase provider ─────────────────────────────────────────────────────────────────────────────────────────

export type SupabaseEmailConfig = { url: string; key: string; timeoutMs?: number };

/** The error_code in a Supabase error body, or null. (Older answers put a text in `error_code`; we only compare to known codes.) */
function errorCode(text: string): string | null {
  try {
    const body = JSON.parse(text) as { error_code?: unknown; code?: unknown };
    if (typeof body.error_code === 'string') return body.error_code;
    if (typeof body.code === 'string') return body.code;
  } catch {
    /* not JSON */
  }
  return null;
}

type Raw = { status: number; text: string } | 'offline';

async function post(cfg: SupabaseEmailConfig, path: string, body: unknown): Promise<Raw> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), cfg.timeoutMs ?? 20_000);
  try {
    const res = await fetch(`${cfg.url}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', apikey: cfg.key },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    return { status: res.status, text: await res.text() };
  } catch {
    return 'offline';
  } finally {
    clearTimeout(timer);
  }
}

const SEND_UNAVAILABLE = new Set(['otp_disabled', 'email_provider_disabled', 'signup_disabled', 'email_address_not_authorized', 'unexpected_failure', 'request_timeout', 'hook_timeout', 'hook_timeout_after_retry']);
const INVALID_EMAIL = new Set(['email_address_invalid', 'validation_failed']);
const RATE_LIMITED = new Set(['over_email_send_rate_limit', 'over_request_rate_limit', 'over_sms_send_rate_limit']);

export function createSupabaseEmailAuth(cfg: SupabaseEmailConfig = { url: SUPABASE_URL, key: SUPABASE_PUBLISHABLE_KEY }): EmailAuthProvider {
  const configured = () => Boolean(cfg.url && cfg.key);
  return {
    async requestCode(email) {
      if (!configured()) return fail('unavailable');
      const raw = await post(cfg, '/auth/v1/otp', { email, create_user: true });
      if (raw === 'offline') return fail('offline');
      if (raw.status >= 200 && raw.status < 300) return { ok: true, data: null };
      const code = errorCode(raw.text);
      if (raw.status === 429 || (code && RATE_LIMITED.has(code))) return fail('rate_limited');
      if (code && SEND_UNAVAILABLE.has(code)) return fail('unavailable');
      if (code && INVALID_EMAIL.has(code)) return fail('invalid_email');
      if (raw.status === 400 || raw.status === 422) return fail('invalid_email');
      return fail('unavailable'); // 5xx, 401/403 (a wrong key), anything unexpected
    },

    async verifyCode(email, code) {
      if (!configured()) return fail('unavailable');
      const raw = await post(cfg, '/auth/v1/verify', { type: 'email', email, token: code });
      if (raw === 'offline') return fail('offline');
      if (raw.status >= 200 && raw.status < 300) {
        try {
          const body = JSON.parse(raw.text) as { access_token?: unknown; refresh_token?: unknown };
          if (typeof body.access_token === 'string' && body.access_token && typeof body.refresh_token === 'string' && body.refresh_token) {
            return { ok: true, data: { accessToken: body.access_token, refreshToken: body.refresh_token } };
          }
        } catch {
          /* fall through */
        }
        return fail('offline'); // an answer we could not read: nothing is known to be wrong with the code, so try again
      }
      const errCode = errorCode(raw.text);
      if (raw.status === 429 || (errCode && RATE_LIMITED.has(errCode))) return fail('rate_limited');
      if (errCode && SEND_UNAVAILABLE.has(errCode)) return fail('unavailable');
      if (raw.status === 400 || raw.status === 401 || raw.status === 403 || raw.status === 422) return fail('wrong_code');
      return fail('unavailable');
    },
  };
}
