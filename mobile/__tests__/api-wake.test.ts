// Render's free server sleeps. A read is retried while it wakes; a write is NEVER retried (an order or payment must not happen twice).
import { api, WAKE_RETRIES, WAKE_RETRY_DELAY_MS, wakePolicy } from '@/lib/api';

const ok = (data: unknown) => ({ ok: true, status: 200, text: async () => JSON.stringify(data) }) as unknown as Response;
const status = (s: number) => ({ ok: false, status: s, text: async () => '<html>waking</html>' }) as unknown as Response;
let calls: string[];
const script = (...answers: Array<Response | Error>) => {
  calls = [];
  const queue = [...answers];
  globalThis.fetch = jest.fn(async (_u: unknown, init?: RequestInit) => {
    calls.push(String(init?.method));
    const a = queue.shift();
    if (a instanceof Error) throw a;
    return a ?? ok({ status: 'ok' });
  }) as unknown as typeof fetch;
};
const fast = { retryDelayMs: 1 };
beforeEach(() => {
  wakePolicy.retries = WAKE_RETRIES;
});
afterEach(() => {
  wakePolicy.retries = 0;
});

describe('cold start', () => {
  test('the defaults are on in the app (2 extra tries for a read) and only a test turns them off', () => {
    expect(WAKE_RETRIES).toBe(2);
    expect(WAKE_RETRY_DELAY_MS).toBe(5000);
  });
  test('a GET that finds the server asleep is tried again and then succeeds', async () => {
    script(new Error('net'), status(503), ok({ status: 'ok', v: 1 }));
    const r = await api('/me', fast);
    expect(r.ok && (r.data as { v: number }).v).toBe(1);
    expect(calls).toHaveLength(3);
  });
  test('it gives up after WAKE_RETRIES extra tries and answers with a message, never a throw', async () => {
    script(new Error('a'), new Error('b'), new Error('c'), new Error('d'));
    const r = await api('/me', fast);
    expect(r.ok).toBe(false);
    expect(calls).toHaveLength(1 + WAKE_RETRIES);
  });
  test('a real error answer (401, 404, 422) is not retried', async () => {
    for (const s of [401, 404, 422, 500]) {
      script(status(s));
      await api('/me', fast);
      expect(calls).toHaveLength(1);
    }
  });
  test('a POST is never retried, even on a network failure or a 503', async () => {
    script(new Error('net'));
    await api('/orders', { ...fast, method: 'POST', body: {} });
    expect(calls).toHaveLength(1);
    script(status(503));
    await api('/payments/wallet', { ...fast, method: 'POST', body: {} });
    expect(calls).toHaveLength(1);
  });
  test('retries: 0 turns it off, and a caller that aborted is not retried', async () => {
    script(new Error('net'));
    await api('/me', { ...fast, retries: 0 });
    expect(calls).toHaveLength(1);
    const c = new AbortController();
    c.abort();
    script(new Error('net'));
    const r = await api('/me', { ...fast, signal: c.signal });
    expect(!r.ok && r.kind).toBe('aborted');
    expect(calls).toHaveLength(1);
  });
});
