// Session 36: renewing a real sign-in with its refresh token (lib/tokenRefresh.ts + lib/session.tsx). Identity code.
//   only a real 401 starts it; one refresh at a time (Supabase rotates refresh tokens); the new pair is saved before the
//   retry; the call is retried once; a refresh Supabase REJECTS signs out, one that merely could not be done does not;
//   a sign-out during a refresh is never undone; the dev login (no refresh token) still signs out on a 401.
import { act, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { refreshWithSupabase } from '@/lib/tokenRefresh';

jest.mock('@/lib/config', () => ({
  API_URL: 'http://localhost:8000',
  SUPABASE_URL: 'https://proj.supabase.co',
  SUPABASE_PUBLISHABLE_KEY: 'pk-public',
}));

const mockStore = new Map<string, string>();
const mockFail = { setRefresh: false };
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => {
    if (k === 'dawat.refresh_token' && mockFail.setRefresh) throw new Error('keystore full');
    mockStore.set(k, v);
  }),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));

const ACCESS = 'dawat.access_token';
const REFRESH = 'dawat.refresh_token';
const ME = { user_id: 'u1', display_name: 'Asha', is_demo: false, name_confirmed: true, account_name: 'Asha' };

type Sup = { status: number; body?: unknown } | 'network' | Promise<{ status: number; body?: unknown }>;
let valid: Set<string>; // access tokens the backend accepts
let supabase: Sup[]; // scripted answers, in order
let slowGate: Promise<void> | null;
let calls: { url: string; auth: string | null; body: unknown; apikey: string | null }[];
const supCalls = () => calls.filter((c) => c.url.startsWith('https://proj.supabase.co'));
const apiCalls = (path: string) => calls.filter((c) => c.url === `http://localhost:8000${path}`);
const pair = (n: number) => ({ status: 200, body: { access_token: `acc${n}`, refresh_token: `ref${n}` } });

beforeEach(() => {
  mockStore.clear();
  mockFail.setRefresh = false;
  valid = new Set();
  supabase = [];
  slowGate = null;
  calls = [];
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const h = (init.headers ?? {}) as Record<string, string>;
    calls.push({ url, auth: h.Authorization ?? null, apikey: h.apikey ?? null, body: init.body ? JSON.parse(init.body as string) : undefined });
    let status = 200;
    let body: unknown = {};
    if (url.startsWith('https://proj.supabase.co')) {
      const next = supabase.shift();
      if (next === undefined || next === 'network') throw new TypeError('Network request failed');
      ({ status, body } = await Promise.resolve(next));
    } else {
      const tok = (h.Authorization ?? '').replace('Bearer ', '');
      if (url.endsWith('/slow') && slowGate) await slowGate;
      if (!valid.has(tok)) status = 401;
      else body = url.endsWith('/me') ? ME : { ok: true };
    }
    return { ok: status < 300, status, text: async () => JSON.stringify(body ?? {}) };
  });
});

let session: Session;
function Probe() {
  session = useSession();
  return <Text testID="st">{session.state.status}</Text>;
}
const st = () => screen.getByTestId('st').props.children;
const boot = async (expected: string) => {
  await render(
    <SessionProvider>
      <Probe />
    </SessionProvider>,
  );
  await waitFor(() => expect(st()).toBe(expected));
};
const signedInWith = async (access: string, refresh: string | null, accepted: string[]) => {
  mockStore.set(ACCESS, access);
  if (refresh) mockStore.set(REFRESH, refresh);
  accepted.forEach((t) => valid.add(t));
  await boot('signedIn');
};
const deferred = () => {
  let resolve!: (v: { status: number; body?: unknown }) => void;
  const promise = new Promise<{ status: number; body?: unknown }>((r) => (resolve = r));
  return { promise, resolve };
};

describe('refreshWithSupabase (the network call)', () => {
  const cfg = { url: 'https://proj.supabase.co', key: 'pk-public' };
  test('sends the refresh token to the token route with the public key, and returns the new pair', async () => {
    supabase = [pair(2)];
    expect(await refreshWithSupabase('ref1', cfg)).toEqual({ kind: 'ok', accessToken: 'acc2', refreshToken: 'ref2' });
    expect(calls).toEqual([
      { url: 'https://proj.supabase.co/auth/v1/token?grant_type=refresh_token', auth: null, apikey: 'pk-public', body: { refresh_token: 'ref1' } },
    ]);
  });
  test.each([400, 401, 403])('a %i means the refresh token is not valid: rejected', async (status) => {
    supabase = [{ status, body: { error: 'invalid_grant' } }];
    expect(await refreshWithSupabase('ref1', cfg)).toEqual({ kind: 'rejected' });
  });
  test.each([409, 429, 500, 503])('a %i is not a verdict on the sign-in: unavailable', async (status) => {
    supabase = [{ status }];
    expect(await refreshWithSupabase('ref1', cfg)).toEqual({ kind: 'unavailable' });
  });
  test('offline, or an answer without both tokens: unavailable', async () => {
    supabase = ['network'];
    expect(await refreshWithSupabase('ref1', cfg)).toEqual({ kind: 'unavailable' });
    supabase = [{ status: 200, body: { access_token: 'a' } }];
    expect(await refreshWithSupabase('ref1', cfg)).toEqual({ kind: 'unavailable' });
    supabase = [{ status: 200, body: { access_token: '', refresh_token: 'r' } }];
    expect(await refreshWithSupabase('ref1', cfg)).toEqual({ kind: 'unavailable' });
  });
  test('without Supabase settings or a refresh token nothing is sent', async () => {
    expect(await refreshWithSupabase('ref1', { url: '', key: '' })).toEqual({ kind: 'unavailable' });
    expect(await refreshWithSupabase('', cfg)).toEqual({ kind: 'unavailable' });
    expect(calls).toEqual([]);
  });
});

describe('at launch', () => {
  test('an expired access token is renewed, /me is asked again with the new one, and the new pair is saved', async () => {
    supabase = [pair(2)];
    valid.add('acc2');
    mockStore.set(ACCESS, 'acc1');
    mockStore.set(REFRESH, 'ref1');
    await boot('signedIn');
    expect(supCalls()).toHaveLength(1);
    expect(supCalls()[0].body).toEqual({ refresh_token: 'ref1' });
    expect(apiCalls('/me').map((c) => c.auth)).toEqual(['Bearer acc1', 'Bearer acc2']);
    expect(mockStore.get(ACCESS)).toBe('acc2');
    expect(mockStore.get(REFRESH)).toBe('ref2');
  });
  test('a valid access token never starts a refresh', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    expect(supCalls()).toEqual([]);
  });
  test('a refresh Supabase rejects signs out and deletes BOTH saved tokens', async () => {
    supabase = [{ status: 400, body: { error: 'invalid_grant' } }];
    mockStore.set(ACCESS, 'acc1');
    mockStore.set(REFRESH, 'ref1');
    await boot('signedOut');
    expect(mockStore.has(ACCESS)).toBe(false);
    expect(mockStore.has(REFRESH)).toBe(false);
    expect((session.state as { notice?: string }).notice).toBe('Please sign in again.');
  });
  test('a refresh that could not be done (offline) shows "unreachable" and keeps both tokens; Retry then works', async () => {
    supabase = ['network', pair(2)];
    valid.add('acc2');
    mockStore.set(ACCESS, 'acc1');
    mockStore.set(REFRESH, 'ref1');
    await boot('unreachable');
    expect(mockStore.get(ACCESS)).toBe('acc1');
    expect(mockStore.get(REFRESH)).toBe('ref1');
    await act(async () => session.retry());
    await waitFor(() => expect(st()).toBe('signedIn'));
    expect(supCalls()[1].body).toEqual({ refresh_token: 'ref1' }); // the unspent one was still there
  });
  test.each([429, 500])('a %i from Supabase keeps the user (not signed out)', async (status) => {
    supabase = [{ status }];
    mockStore.set(ACCESS, 'acc1');
    mockStore.set(REFRESH, 'ref1');
    await boot('unreachable');
    expect(mockStore.get(REFRESH)).toBe('ref1');
  });
  test('the dev login has no refresh token: a 401 signs out as before and Supabase is never called', async () => {
    mockStore.set(ACCESS, 'acc1');
    await boot('signedOut');
    expect(supCalls()).toEqual([]);
  });
  test('a renewed token the backend STILL refuses signs out (no loop)', async () => {
    supabase = [pair(2), pair(3)];
    mockStore.set(ACCESS, 'acc1');
    mockStore.set(REFRESH, 'ref1'); // valid is empty: nothing is accepted
    await boot('signedOut');
    expect(supCalls()).toHaveLength(1);
    expect(apiCalls('/me')).toHaveLength(2);
  });
});

describe('a later call gets a 401', () => {
  test('it is renewed and retried once with the new token, and the caller just gets the answer', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    valid.clear(); // the access token expires
    valid.add('acc2');
    supabase = [pair(2)];
    let r: Awaited<ReturnType<Session['request']>> | undefined;
    await act(async () => {
      r = await session.request('/cart');
    });
    expect(r?.ok).toBe(true);
    expect(apiCalls('/cart').map((c) => c.auth)).toEqual(['Bearer acc1', 'Bearer acc2']);
    expect(st()).toBe('signedIn');
    expect(mockStore.get(REFRESH)).toBe('ref2');
  });
  test('three calls that all get a 401 at once cause ONE refresh, and all three succeed', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    valid.clear();
    valid.add('acc2');
    const gate = deferred();
    supabase = [gate.promise];
    const out: boolean[] = [];
    await act(async () => {
      const all = Promise.all(['/a', '/b', '/c'].map((p) => session.request(p).then((r) => out.push(r.ok))));
      await new Promise<void>((r) => setImmediate(() => r()));
      gate.resolve(pair(2));
      await all;
    });
    expect(out).toEqual([true, true, true]);
    expect(supCalls()).toHaveLength(1);
  });
  test('a 401 for a token that was already replaced retries with the new one and does NOT refresh again', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    let release!: () => void;
    slowGate = new Promise<void>((r) => (release = r));
    supabase = [pair(2), pair(3)];
    let slow: Awaited<ReturnType<Session['request']>> | undefined;
    await act(async () => {
      const slowCall = session.request('/slow').then((r) => (slow = r)); // sent with acc1, answer held back
      await new Promise<void>((r) => setImmediate(() => r()));
      valid.clear(); // acc1 expires now
      valid.add('acc2');
      await session.request('/first'); // 401 -> refresh -> acc2
      release(); // the slow call now comes back 401 (it used acc1)
      await slowCall;
    });
    expect(slow?.ok).toBe(true);
    expect(supCalls()).toHaveLength(1); // not a second refresh with the already-spent token
    expect(apiCalls('/slow').map((c) => c.auth)).toEqual(['Bearer acc1', 'Bearer acc2']);
  });
  test('the second renewal uses the NEW refresh token, never the spent one (rotation)', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    supabase = [pair(2), pair(3)];
    valid.clear();
    valid.add('acc2');
    await act(async () => void (await session.request('/x')));
    valid.clear();
    valid.add('acc3');
    await act(async () => void (await session.request('/y')));
    expect(supCalls().map((c) => (c.body as { refresh_token: string }).refresh_token)).toEqual(['ref1', 'ref2']);
    expect(mockStore.get(ACCESS)).toBe('acc3');
  });
  test('offline during the renewal: the call fails as a network error, the user stays signed in, tokens kept', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    valid.clear();
    supabase = ['network'];
    let r: Awaited<ReturnType<Session['request']>> | undefined;
    await act(async () => {
      r = await session.request('/cart');
    });
    expect(r?.ok).toBe(false);
    expect(r && !r.ok && r.kind).toBe('network');
    expect(st()).toBe('signedIn');
    expect(mockStore.get(ACCESS)).toBe('acc1');
    expect(mockStore.get(REFRESH)).toBe('ref1');
  });
  test('a refresh that Supabase rejects signs out (and wipes both tokens)', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    valid.clear();
    supabase = [{ status: 400, body: { error: 'invalid_grant' } }];
    await act(async () => void (await session.request('/cart')));
    await waitFor(() => expect(st()).toBe('signedOut'));
    expect([...mockStore.keys()]).toEqual([]);
  });
  test('a failure to save the new refresh token does not break the session', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    valid.clear();
    valid.add('acc2');
    supabase = [pair(2)];
    mockFail.setRefresh = true;
    let r: Awaited<ReturnType<Session['request']>> | undefined;
    await act(async () => {
      r = await session.request('/cart');
    });
    expect(r?.ok).toBe(true);
    expect(st()).toBe('signedIn');
  });
});

describe('sign-out and sign-in around a refresh', () => {
  test('signing out while a refresh is in flight is not undone: nothing is saved, the user stays signed out', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    valid.clear();
    valid.add('acc2');
    const gate = deferred();
    supabase = [gate.promise];
    let pending!: Promise<unknown>;
    await act(async () => {
      pending = session.request('/cart');
      await new Promise<void>((r) => setImmediate(() => r()));
      await session.signOut();
      gate.resolve(pair(2));
      await pending;
    });
    expect(st()).toBe('signedOut');
    expect([...mockStore.keys()]).toEqual([]);
  });
  test('signInWithToken(access, refresh) saves both; a later sign-in without a refresh token removes the old one', async () => {
    await boot('signedOut');
    valid.add('acc1');
    valid.add('devtok');
    await act(async () => void (await session.signInWithToken('acc1', 'ref1')));
    expect(mockStore.get(ACCESS)).toBe('acc1');
    expect(mockStore.get(REFRESH)).toBe('ref1');
    await act(async () => void (await session.signInWithToken('devtok')));
    expect(mockStore.get(ACCESS)).toBe('devtok');
    expect(mockStore.has(REFRESH)).toBe(false);
  });
  test('a call made AFTER sign-out (it gets a 401) never uses the old refresh token to sign the user back in', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    await act(async () => session.signOut());
    valid.clear();
    supabase = [pair(2)];
    await act(async () => void (await session.request('/cart')));
    expect(supCalls()).toEqual([]);
    expect(st()).toBe('signedOut');
    expect([...mockStore.keys()]).toEqual([]);
  });
  test('sign out deletes both tokens', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    await act(async () => session.signOut());
    expect([...mockStore.keys()]).toEqual([]);
  });
});

describe('the chat stream (withToken)', () => {
  test('a 401 is renewed and the stream is started once more with the new token', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    supabase = [pair(2)];
    const seen: string[] = [];
    let out: number | null = null;
    await act(async () => {
      out = await session.withToken(
        async (t) => {
          seen.push(t);
          return t === 'acc2' ? 200 : 401;
        },
        (s) => s === 401,
      );
    });
    expect(seen).toEqual(['acc1', 'acc2']);
    expect(out).toBe(200);
    expect(st()).toBe('signedIn');
  });
  test('rejected again after the renewal: signed out', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    supabase = [pair(2)];
    await act(async () => void (await session.withToken(async () => 401, (s) => s === 401)));
    await waitFor(() => expect(st()).toBe('signedOut'));
  });
  test('the renewal could not be done: not signed out', async () => {
    await signedInWith('acc1', 'ref1', ['acc1']);
    supabase = ['network'];
    await act(async () => void (await session.withToken(async () => 401, (s) => s === 401)));
    expect(st()).toBe('signedIn');
  });
});
