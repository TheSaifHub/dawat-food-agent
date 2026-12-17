// Who is signed in. Ported in spirit from frontend_old/src/lib/session.tsx.
//
// The rules (identity, so they are tested hard in __tests__/session.test.tsx):
//  - The token is kept in the keystore (tokenStore.ts) and in memory. It is never logged and never put in a URL.
//  - ONLY a real HTTP 401 from the backend signs the user out. A network error, a timeout, a 5xx (including the
//    backend's 503 "sign-in keys unreachable") or an unreadable answer keeps the token and shows "can't reach Dawat"
//    with a retry button, because the sign-in itself was not shown to be bad.
//  - The user id is never sent by the app: the backend takes it from the token.
//  - A sign-out (or a new sign-in) while a request is in flight must not be undone by that request's late answer.
//  - Renewing a real sign-in (refresh token, lib/tokenRefresh.ts): only after a real 401, one refresh at a time (Supabase
//    rotates refresh tokens, so two at once break the session), the new pair saved before the retry, the call retried once.
//    A refresh Supabase REJECTS (or none to try) signs out; a refresh that merely could not be done (offline, 5xx) keeps
//    the user signed in. The local dev login has no refresh token, so a 401 signs out as before.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { api, isRejectedToken, DEFAULT_TIMEOUT_MS, MESSAGES, type ApiOptions, type ApiResult } from './api';
import { clearRefreshToken, clearToken, readRefreshToken, readToken, saveRefreshToken, saveToken } from './tokenStore';
import { refreshWithSupabase } from './tokenRefresh';

export type Me = {
  user_id: string;
  display_name: string;
  is_demo: boolean;
  name_confirmed: boolean;
  account_name: string | null;
  /** How this account signed in, from the server's verified token: absent or null means unknown, so say nothing. */
  sign_in?: 'google' | 'phone' | 'email' | null;
  /** '+91 ••••• 00001' for a phone sign-in. The full number is never sent to or shown by the app. */
  phone_masked?: string | null;
  /** 'a•••@gmail.com' for an email sign-in. The full address is never sent to or shown by the app. */
  email_masked?: string | null;
};

export type SessionState =
  | { status: 'loading'; slow: boolean }
  | { status: 'signedOut'; notice?: string }
  | { status: 'unreachable'; message: string }
  | { status: 'signedIn'; me: Me };

export type Outcome = { ok: true } | { ok: false; message: string };

export type Session = {
  state: SessionState;
  /** Retry "who am I?" after "can't reach Dawat". Keeps the token. */
  retry: () => void;
  /** Take a token from a sign-in route, keep it, and load the profile. */
  signInWithToken: (token: string, refreshToken?: string | null) => Promise<Outcome>;
  signOut: (notice?: string) => Promise<void>;
  /** null/undefined keeps the account name (the backend reads it from the token); a string is the changed name. */
  confirmName: (name?: string | null) => Promise<Outcome>;
  /** Any signed-in call. A real 401 signs the user out; nothing else does. */
  request: <T>(path: string, options?: Omit<ApiOptions, 'token'>) => Promise<ApiResult<T>>;
  /**
   * For calls `request` cannot make (the chat stream). The token is handed to `run` for the one call and not kept.
   * `rejected` says whether the result means "the backend rejected this sign-in" (a real 401); only then is the user
   * signed out. Returns null, and runs nothing, when nobody is signed in.
   * If the sign-in could not be renewed because the user is OFFLINE (not rejected), the user stays signed in and the result of
   * `offline()` is returned instead of the 401 result, so the caller can say "try again" rather than "sign in again".
   */
  withToken: <T>(run: (token: string) => Promise<T>, rejected: (result: T) => boolean, offline?: () => T) => Promise<T | null>;
};

const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const s = useContext(SessionContext);
  if (!s) throw new Error('useSession must be used inside <SessionProvider>');
  return s;
}

export function SessionProvider({ children, timeoutMs = DEFAULT_TIMEOUT_MS }: { children: ReactNode; timeoutMs?: number }) {
  const [state, setState] = useState<SessionState>({ status: 'loading', slow: false });
  const tokenRef = useRef<string | null>(null);
  const refreshRef = useRef<string | null>(null);
  const inflight = useRef<Promise<'ok' | 'rejected' | 'unavailable'> | null>(null); // the one refresh in progress
  const gen = useRef(0); // bumped by every sign-in and sign-out; an older answer is ignored

  const dropSession = useCallback(async (notice?: string) => {
    gen.current += 1;
    tokenRef.current = null;
    refreshRef.current = null;
    setState({ status: 'signedOut', notice });
    await clearToken();
  }, []);

  /**
   * After a 401 made with `used`: get a token to retry with.
   *  token       retry with this one (someone already renewed it, or we just did)
   *  unavailable the renewal could not be done; nothing is wrong with the sign-in, so keep it
   *  out        nothing to renew with, or Supabase rejected it: the caller signs out
   *  stale      the session changed meanwhile; leave it alone
   */
  const renew = useCallback(
    async (used: string | null, mine: number): Promise<{ kind: 'token'; token: string } | { kind: 'unavailable' | 'out' | 'stale' }> => {
      if (mine !== gen.current) return { kind: 'stale' };
      if (tokenRef.current && tokenRef.current !== used) return { kind: 'token', token: tokenRef.current };
      const spent = refreshRef.current;
      if (!spent) return { kind: 'out' };
      let p = inflight.current;
      if (!p) {
        p = (async () => {
          const out = await refreshWithSupabase(spent);
          if (out.kind !== 'ok') return out.kind;
          if (mine !== gen.current) return 'ok'; // signed out or in again meanwhile: use nothing, save nothing
          tokenRef.current = out.accessToken;
          refreshRef.current = out.refreshToken;
          await saveToken(out.accessToken);
          await saveRefreshToken(out.refreshToken); // a failure here only means signing in again after a restart
          return 'ok';
        })().finally(() => {
          inflight.current = null;
        });
        inflight.current = p;
      }
      const out = await p;
      if (mine !== gen.current) return { kind: 'stale' };
      if (out === 'ok' && tokenRef.current) return { kind: 'token', token: tokenRef.current };
      return { kind: out === 'rejected' ? 'out' : 'unavailable' };
    },
    [],
  );

  /** Run a signed-in call; on a real 401 renew the sign-in and run it once more. */
  const callRenewing = useCallback(
    async <T,>(run: (token: string | null) => Promise<ApiResult<T>>): Promise<ApiResult<T>> => {
      const mine = gen.current;
      const used = tokenRef.current;
      let r = await run(used);
      if (!isRejectedToken(r) || mine !== gen.current) return r;
      const n = await renew(used, mine);
      if (n.kind === 'stale') return r;
      if (n.kind === 'unavailable') return { ok: false, kind: 'network', status: 0, data: null, message: MESSAGES.network };
      if (n.kind === 'token') r = await run(n.token);
      if (isRejectedToken(r) && mine === gen.current) await dropSession(MESSAGES.signIn);
      return r;
    },
    [renew, dropSession],
  );

  const loadMe = useCallback(
    async (token: string) => {
      const mine = gen.current;
      setState({ status: 'loading', slow: false });
      const r = await callRenewing((t) =>
        api<Me>('/me', {
          retries: 0, // the Gate retries by itself while it shows "Waking up the Dawat server" (one place, one count)
          token: t ?? token,
          timeoutMs,
          onSlow: () => mine === gen.current && setState((s) => (s.status === 'loading' ? { status: 'loading', slow: true } : s)),
        }),
      );
      if (mine !== gen.current) return;
      if (r.ok) setState({ status: 'signedIn', me: r.data });
      else if (isRejectedToken(r)) await dropSession('Please sign in again.');
      else setState({ status: 'unreachable', message: r.message });
    },
    [callRenewing, dropSession, timeoutMs],
  );

  useEffect(() => {
    let live = true;
    (async () => {
      const token = await readToken();
      if (!live) return;
      if (!token) return setState({ status: 'signedOut' });
      tokenRef.current = token;
      refreshRef.current = await readRefreshToken();
      await loadMe(token);
    })();
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs once, at launch
  }, []);

  const retry = useCallback(() => {
    if (tokenRef.current) void loadMe(tokenRef.current);
    else setState({ status: 'signedOut' });
  }, [loadMe]);

  const signInWithToken = useCallback(
    async (token: string, refreshToken?: string | null): Promise<Outcome> => {
      if (!(await saveToken(token))) return { ok: false, message: "Couldn't save your sign-in on this device." };
      gen.current += 1;
      tokenRef.current = token;
      refreshRef.current = refreshToken || null;
      if (refreshToken) await saveRefreshToken(refreshToken);
      else await clearRefreshToken(); // a sign-in without one must not inherit an older user's
      await loadMe(token);
      return { ok: true };
    },
    [loadMe],
  );

  const signOut = useCallback((notice?: string) => dropSession(notice), [dropSession]);

  const request = useCallback(
    async <T,>(path: string, options: Omit<ApiOptions, 'token'> = {}): Promise<ApiResult<T>> => {
      return callRenewing((t) => api<T>(path, { ...options, token: t }));
    },
    [callRenewing],
  );

  const withToken = useCallback(
    async <T,>(run: (token: string) => Promise<T>, rejected: (result: T) => boolean, offline?: () => T): Promise<T | null> => {
      const token = tokenRef.current;
      if (!token) return null;
      const mine = gen.current;
      let result = await run(token);
      if (!rejected(result) || mine !== gen.current) return result;
      const n = await renew(token, mine);
      if (n.kind === 'stale') return result;
      if (n.kind === 'unavailable') return offline ? offline() : result; // not signed out: nothing shown to be wrong
      if (n.kind === 'token') result = await run(n.token);
      if (rejected(result) && mine === gen.current) await dropSession(MESSAGES.signIn);
      return result;
    },
    [renew, dropSession],
  );

  const confirmName = useCallback(
    async (name?: string | null): Promise<Outcome> => {
      const r = await request<{ display_name: string; name_confirmed: boolean }>('/me/name', {
        method: 'POST',
        body: name ? { name } : {},
      });
      if (!r.ok) return { ok: false, message: r.message };
      setState((s) =>
        s.status === 'signedIn'
          ? { status: 'signedIn', me: { ...s.me, display_name: r.data.display_name, name_confirmed: r.data.name_confirmed } }
          : s,
      );
      return { ok: true };
    },
    [request],
  );

  const value = useMemo(
    () => ({ state, retry, signInWithToken, signOut, confirmName, request, withToken }),
    [state, retry, signInWithToken, signOut, confirmName, request, withToken],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
