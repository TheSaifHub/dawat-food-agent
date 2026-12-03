// Renewing a real (Supabase) sign-in with its refresh token. Pure network + parsing; the session decides what to do.
//
// Supabase ROTATES refresh tokens: each one works once, and sending a spent one, or two at the same moment, is an error
// ("refresh_token_already_used", "conflict"). So the caller must send one refresh at a time (lib/session.tsx does) and
// must save the new pair before using it.
//
// The answer has exactly three meanings, because the session reacts to each differently:
//   ok          new access + refresh token
//   rejected    Supabase says this refresh token is not valid (400/401/403): the user must sign in again
//   unavailable not configured, offline, timed out, 429, 5xx, 409 or an unreadable answer: nothing is shown to be wrong
//               with the sign-in, so the user stays signed in and can retry
// Never log anything here: the request and the answer hold tokens (tested: no console use in src/).

import { SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from './config';

export type RefreshResult =
  | { kind: 'ok'; accessToken: string; refreshToken: string }
  | { kind: 'rejected' }
  | { kind: 'unavailable' };

export type RefreshConfig = { url: string; key: string; timeoutMs?: number };

export async function refreshWithSupabase(
  refreshToken: string,
  cfg: RefreshConfig = { url: SUPABASE_URL, key: SUPABASE_PUBLISHABLE_KEY },
): Promise<RefreshResult> {
  if (!cfg.url || !cfg.key || !refreshToken) return { kind: 'unavailable' };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), cfg.timeoutMs ?? 20_000);
  try {
    const res = await fetch(`${cfg.url}/auth/v1/token?grant_type=refresh_token`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', apikey: cfg.key },
      body: JSON.stringify({ refresh_token: refreshToken }),
      signal: controller.signal,
    });
    if ([400, 401, 403].includes(res.status)) return { kind: 'rejected' };
    if (!res.ok) return { kind: 'unavailable' };
    const body = JSON.parse(await res.text()) as { access_token?: unknown; refresh_token?: unknown };
    if (typeof body.access_token !== 'string' || !body.access_token || typeof body.refresh_token !== 'string' || !body.refresh_token) {
      return { kind: 'unavailable' };
    }
    return { kind: 'ok', accessToken: body.access_token, refreshToken: body.refresh_token };
  } catch {
    return { kind: 'unavailable' };
  } finally {
    clearTimeout(timer);
  }
}
