import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { CartProvider, useCart } from '@/lib/cart';
import { ChatProvider, useChat } from '@/lib/chat-context';
import { SseParser, chatBody, leftLine, quotaLeft, splitCartLink, stepLine, stepOutcome, waitSecondsFrom, type Card, type PlanOption, type Reply } from '@/lib/chat';
import { Notice } from '@/components/ChatParts';
import { AppState } from 'react-native';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const fs = require('fs');
// eslint-disable-next-line @typescript-eslint/no-require-imports
const path = require('path');
declare const __dirname: string;

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => {
    mockStore.set(k, v);
  }),
  deleteItemAsync: jest.fn(async (k: string) => {
    mockStore.delete(k);
  }),
}));
let mockParams: Record<string, string> = {};
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useLocalSearchParams: () => mockParams,
  // runs the callback when the screen mounts and its cleanup when it unmounts, like a screen gaining and losing focus
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));
const mockChat = jest.fn();
jest.mock('expo/fetch', () => ({ fetch: (...a: unknown[]) => mockChat(...a) }));

const KEY = 'dawat.access_token';
const TOKEN = 'tok-SECRET-AAA';
const ME = (id: string) => ({ user_id: id, display_name: 'Tester', is_demo: false, name_confirmed: true, account_name: 'Tester' });

type Call = { method: string; path: string; body: unknown; auth: string | null };
let calls: Call[];
let chatCalls: { body: Record<string, unknown>; auth: string | null; signal: AbortSignal; url: string; method: string }[];
let handlers: Record<string, (c: Call) => { status: number; body?: unknown }>;
let consoleCalls = 0;

beforeEach(() => {
  mockStore.clear();
  mockStore.set(KEY, TOKEN);
  calls = [];
  chatCalls = [];
  handlers = {
    'GET /me': (c) => ({ status: 200, body: ME(c.auth === 'Bearer tok-B' ? 'user-B' : 'user-A') }),
    'GET /cart': () => ({ status: 200, body: { status: 'empty', cart_id: null, delivery: null, branches: [], grand_total: 0 } }),
  };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '');
    const c: Call = { method: init.method ?? 'GET', path: p, body: init.body ? JSON.parse(init.body as string) : undefined, auth: ((init.headers ?? {}) as Record<string, string>).Authorization ?? null };
    calls.push(c);
    const h = handlers[`${c.method} ${p.split('?')[0]}`];
    if (!h) throw new TypeError('Network request failed');
    const r = h(c);
    return { ok: r.status < 300, status: r.status, text: async () => (r.body === undefined ? '' : JSON.stringify(r.body)) };
  });
  mockChat.mockReset();
  consoleCalls = 0;
  for (const m of ['log', 'info', 'warn', 'error', 'debug'] as const) jest.spyOn(console, m).mockImplementation(() => void consoleCalls++);
});
afterEach(() => jest.restoreAllMocks());

// ---- a controllable event stream, like expo/fetch's -------------------------------------------------------------
function makeStream(signal: AbortSignal) {
  const enc = new TextEncoder();
  const queue: { value?: Uint8Array; done?: boolean }[] = [];
  let waiter: { resolve: (v: unknown) => void; reject: (e: Error) => void } | null = null;
  let aborted = false;
  const deliver = (item: { value?: Uint8Array; done?: boolean }) => {
    if (waiter) {
      const w = waiter;
      waiter = null;
      w.resolve(item);
    } else queue.push(item);
  };
  signal.addEventListener('abort', () => {
    aborted = true;
    if (waiter) {
      waiter.reject(new Error('aborted'));
      waiter = null;
    }
  });
  const reader = {
    read: () =>
      aborted
        ? Promise.reject(new Error('aborted'))
        : queue.length
          ? Promise.resolve(queue.shift())
          : new Promise((resolve, reject) => {
              waiter = { resolve, reject };
            }),
  };
  return {
    res: { ok: true, status: 200, headers: { get: () => 'text/event-stream' }, body: { getReader: () => reader }, text: async () => '' },
    emit: (event: string, data: unknown) => deliver({ value: enc.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`) }),
    raw: (text: string) => deliver({ value: enc.encode(text) }),
    end: () => deliver({ done: true }),
  };
}

type Stream = ReturnType<typeof makeStream>;
/** The next /chat request streams; `script` runs when it arrives and can emit events at the test's pace. */
function nextTurn(script: (s: Stream, n: number) => void | Promise<void>) {
  mockChat.mockImplementationOnce(async (url: string, init: { method: string; headers: Record<string, string>; body: string; signal: AbortSignal }) => {
    chatCalls.push({ url, method: init.method, auth: init.headers.Authorization ?? null, body: JSON.parse(init.body), signal: init.signal });
    const s = makeStream(init.signal);
    void Promise.resolve(script(s, chatCalls.length));
    return s.res;
  });
}
const failing = (status: number, body?: unknown) =>
  mockChat.mockImplementationOnce(async (url: string, init: { method: string; headers: Record<string, string>; body: string; signal: AbortSignal }) => {
    chatCalls.push({ url, method: init.method, auth: init.headers.Authorization ?? null, body: JSON.parse(init.body), signal: init.signal });
    return { ok: false, status, headers: { get: () => 'application/json' }, body: null, text: async () => JSON.stringify(body ?? {}) };
  });

const REPLY = (over: Partial<Reply> = {}): Reply => ({ text: 'Here you go.', status: 'ok', message_id: 1, card: null, plans: null, payment: null, ...over });
const ORDER_CARD: Card = { kind: 'order', card_id: 'cd1', grand_total: 314, deliver_to: 'Madhapur', lines: [{ name: 'Idli (2 pcs)', qty: 2, line_total: 140, is_veg: true, restaurant: 'Udupi Vihar' }] };
const PLAN = (label: string): PlanOption => ({
  plan_id: `p-${label}`,
  label,
  grand_total: 471,
  items_total: 400,
  delivery_total: 25,
  taxes_total: 46,
  diet_note: null,
  budget_left: 29,
  restaurants: [{ restaurant: 'Udupi Vihar', branch_id: 'b1', branch_label: 'Madhapur', distance_km: 0.1, delivery_fee: 25, free_delivery: false, taxes: 46, total: 471, items: [{ name: 'Idli', qty: 2, line_total: 140, is_veg: true, spice_level: 0, role: 'main' }] }],
});
const happyTurn = (reply: Reply = REPLY(), steps: object[] = []) =>
  nextTurn((s) => {
    s.emit('start', { conversation_id: 'conv-1' });
    steps.forEach((st) => s.emit('step', st));
    s.emit('reply', reply);
    s.emit('done', {});
    s.end();
  });
const STEP = (tool: string, n = 1, ok = true) => ({ step: n, tool, arguments: {}, status: 'ok', ok, latency_ms: 5, counts: {} });

let chatApi: ReturnType<typeof useChat>;
let sessionApi: Session;
let cartApi: ReturnType<typeof useCart>;
function Probe() {
  chatApi = useChat();
  sessionApi = useSession();
  cartApi = useCart();
  return <Text testID="n">{String(chatApi.messages.length)}</Text>;
}
const Providers = ({ children }: { children: React.ReactNode }) => (
  <SessionProvider>
    <CartProvider>
      <ChatProvider>{children}</ChatProvider>
    </CartProvider>
  </SessionProvider>
);
async function mount() {
  await render(
    <Providers>
      <Probe />
    </Providers>,
  );
  await waitFor(() => expect(sessionApi.state.status).toBe('signedIn'));
  await waitFor(() => expect(cartApi.loading).toBe(false));
}
const cartGets = () => calls.filter((c) => c.method === 'GET' && c.path === '/cart').length;
const sendAndWait = async (text: string) => {
  await act(async () => {
    await chatApi.send(text);
  });
};

// Warm the screen's module tree here, with its own long timeout, so the compile cost never counts against the first
// test's limit on a busy machine (Session 34).
beforeAll(() => {
  require('@/app/(tabs)/chat'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);

describe('reading the event stream', () => {
  test('events survive being cut anywhere, CRLF, and several in one chunk', () => {
    const p = new SseParser();
    const whole = 'event: start\ndata: {"a":1}\n\nevent: step\ndata: {"b":2}\n\n';
    const got = [];
    for (const ch of whole) got.push(...p.push(ch)); // one character at a time
    expect(got).toEqual([
      { event: 'start', data: '{"a":1}' },
      { event: 'step', data: '{"b":2}' },
    ]);
    expect(new SseParser().push('event: reply\r\ndata: {"c":3}\r\n\r\nevent: done\ndata: {}\n\n')).toEqual([
      { event: 'reply', data: '{"c":3}' },
      { event: 'done', data: '{}' },
    ]);
  });
  test('the request body is the words and the conversation id, nothing else', () => {
    expect(chatBody('hi', null)).toEqual({ message: 'hi' });
    expect(chatBody('hi', 'c1')).toEqual({ message: 'hi', conversation_id: 'c1' });
  });
  test('step words use the tool name, search words and counts, never a price', () => {
    expect(stepLine({ ...STEP('search_dishes'), arguments: { query: 'biryani', area: 'Madhapur', max_price: 500 }, counts: { results_count: 12 } })).toBe('Searched dishes: “biryani”, Madhapur · 12 results');
    expect(stepOutcome({ ...STEP('x'), ok: false }).good).toBe(false);
    expect(stepOutcome({ ...STEP('x'), status: 'confirm_plan' }).text).toBe('asking you first');
  });
});

describe('sending and streaming', () => {
  test('the first message sends only its words with the bearer token; the next adds the conversation id', async () => {
    await mount();
    happyTurn();
    await sendAndWait('biryani for 2');
    happyTurn();
    await sendAndWait('and a dessert');
    expect(chatCalls.map((c) => [c.method, c.url, c.auth])).toEqual([
      ['POST', 'http://localhost:8000/chat', `Bearer ${TOKEN}`],
      ['POST', 'http://localhost:8000/chat', `Bearer ${TOKEN}`],
    ]);
    expect(chatCalls[0].body).toEqual({ message: 'biryani for 2' });
    expect(chatCalls[1].body).toEqual({ message: 'and a dessert', conversation_id: 'conv-1' });
    for (const c of chatCalls) expect(Object.keys(c.body).sort()).not.toContain('price');
    expect(JSON.stringify(chatCalls.map((c) => c.body))).not.toMatch(/price|total|user|source|amount|card_id|quote|cart_id|token/i);
  });
  test('steps show up as they arrive, before the reply', async () => {
    await mount();
    let s!: Stream;
    nextTurn((st) => {
      s = st;
      st.emit('start', { conversation_id: 'conv-1' });
    });
    let p!: Promise<void>;
    await act(async () => {
      p = chatApi.send('hello');
      await new Promise((r) => setTimeout(r, 10));
    });
    expect(chatApi.sending).toBe(true);
    expect(chatApi.liveSteps).toHaveLength(0);
    await act(async () => {
      s.emit('step', STEP('search_dishes', 1));
      await new Promise((r) => setTimeout(r, 10));
    });
    expect(chatApi.liveSteps.map((x) => x.tool)).toEqual(['search_dishes']);
    expect(chatApi.messages.filter((m) => m.role === 'assistant')).toHaveLength(0);
    await act(async () => {
      s.emit('reply', REPLY({ text: 'Found some.' }));
      s.emit('done', {});
      s.end();
      await p;
    });
    expect(chatApi.sending).toBe(false);
    const a = chatApi.messages.find((m) => m.role === 'assistant');
    expect(a && a.role === 'assistant' && a.steps.map((x) => x.tool)).toEqual(['search_dishes']);
  });
  test('only one turn at a time, and empty or over-long messages are not sent', async () => {
    await mount();
    let s!: Stream;
    nextTurn((st) => {
      s = st;
    });
    let p!: Promise<void>;
    nextTurn(() => undefined); // if the app wrongly sends a second request, this records it
    await act(async () => {
      p = chatApi.send('one');
      await new Promise((r) => setTimeout(r, 10));
      void chatApi.send('two');
      void chatApi.send('   ');
      await new Promise((r) => setTimeout(r, 10));
    });
    expect(chatCalls).toHaveLength(1);
    await act(async () => {
      s.emit('reply', REPLY());
      s.end();
      await p;
    });
    await sendAndWait('x'.repeat(2001));
    expect(chatCalls).toHaveLength(1);
  });
  test('the token is never in a message, a notice or the console', async () => {
    await mount();
    failing(500);
    await sendAndWait('hi');
    expect(JSON.stringify(chatApi.messages)).not.toContain(TOKEN);
    expect(consoleCalls).toBe(0);
  });
});

describe('the cart follows the chat', () => {
  test('a cart-changing step refreshes the cart at once; a search step does not; and the cart is read after the turn', async () => {
    await mount();
    const base = cartGets();
    let s!: Stream;
    nextTurn((st) => {
      s = st;
      st.emit('start', { conversation_id: 'c' });
    });
    let p!: Promise<void>;
    await act(async () => {
      p = chatApi.send('add idli');
      await new Promise((r) => setTimeout(r, 10));
      s.emit('step', STEP('search_dishes', 1));
      await new Promise((r) => setTimeout(r, 20));
    });
    expect(cartGets()).toBe(base);
    await act(async () => {
      s.emit('step', STEP('add_to_cart', 2));
      await new Promise((r) => setTimeout(r, 20));
    });
    expect(cartGets()).toBe(base + 1);
    await act(async () => {
      s.emit('reply', REPLY());
      s.emit('done', {});
      s.end();
      await p;
    });
    expect(cartGets()).toBe(base + 2);
  });
  test('a failed cart step does not trigger a refresh', async () => {
    await mount();
    const base = cartGets();
    nextTurn((st) => {
      st.emit('step', STEP('add_to_cart', 1, false));
      st.emit('reply', REPLY());
      st.end();
    });
    await sendAndWait('add');
    expect(cartGets()).toBe(base + 1); // only the one after the turn
  });
});

describe('how a turn can fail: only a real 401 signs the user out', () => {
  test('401 signs out, deletes the saved sign-in and shows the notice on Welcome', async () => {
    await mount();
    failing(401, { detail: 'expired' });
    await sendAndWait('hi');
    expect(sessionApi.state).toMatchObject({ status: 'signedOut', notice: 'Please sign in again.' });
    expect(mockStore.has(KEY)).toBe(false);
  });
  test.each([
    ['429 daily limit', 429, { status: 'daily_limit', message: 'Dawat AI has reached its daily limit.' }, /daily limit/],
    ['429 hourly limit', 429, { status: 'rate_limited', message: 'Too many messages this hour.' }, /Too many messages/],
    ['422', 422, {}, /can't be sent/],
    ['500', 500, {}, /went wrong/],
  ])('%s: a notice, still signed in, sign-in kept', async (_n, status, body, words) => {
    await mount();
    failing(status as number, body);
    await sendAndWait('hi');
    expect(sessionApi.state.status).toBe('signedIn');
    expect(mockStore.get(KEY)).toBe(TOKEN);
    const n = chatApi.messages.find((m) => m.role === 'notice');
    expect(n && n.text).toMatch(words);
    expect(chatApi.sending).toBe(false);
  });
  test('a network error keeps the user signed in and says so', async () => {
    await mount();
    mockChat.mockImplementationOnce(async () => {
      throw new TypeError('Network request failed');
    });
    await sendAndWait('hi');
    expect(sessionApi.state.status).toBe('signedIn');
    expect(mockStore.get(KEY)).toBe(TOKEN);
    expect(chatApi.messages.find((m) => m.role === 'notice')?.text).toMatch(/Can't reach Dawat/);
  });
  test('a 401 whose renewal could not be done (offline) says "try again", keeps the user signed in and both tokens; never "sign in again"', async () => {
    mockStore.set('dawat.refresh_token', 'ref-SECRET'); // a real sign-in; no Supabase settings here, so the renewal cannot be done
    await mount();
    failing(401, { detail: 'expired' });
    await sendAndWait('hi');
    expect(sessionApi.state.status).toBe('signedIn');
    expect(mockStore.get(KEY)).toBe(TOKEN);
    expect(mockStore.get('dawat.refresh_token')).toBe('ref-SECRET');
    const notices = chatApi.messages.filter((m) => m.role === 'notice').map((m) => m.text);
    expect(notices).toHaveLength(1);
    expect(notices[0]).toMatch(/Can't reach Dawat/);
    expect(notices[0]).not.toMatch(/sign in again/i);
    expect(chatApi.sending).toBe(false);
  });
  test('a stream that ends with an error event shows its message; still signed in', async () => {
    await mount();
    nextTurn((s) => {
      s.emit('error', { message: 'Something broke on our side.' });
      s.emit('done', {});
      s.end();
    });
    await sendAndWait('hi');
    expect(chatApi.messages.find((m) => m.role === 'notice')?.text).toBe('Something broke on our side.');
    expect(sessionApi.state.status).toBe('signedIn');
  });
  test('an unknown conversation (404) starts a new one on the next message', async () => {
    await mount();
    happyTurn();
    await sendAndWait('one');
    failing(404, { status: 'not_found' });
    await sendAndWait('two');
    happyTurn();
    await sendAndWait('three');
    expect(chatCalls[1].body).toEqual({ message: 'two', conversation_id: 'conv-1' });
    expect(chatCalls[2].body).toEqual({ message: 'three' });
  });
});

describe('stopping, and leaving the screen', () => {
  test('stop aborts the request, ignores whatever arrives later, and reads the cart now and again soon after', async () => {
    jest.useFakeTimers({ doNotFake: ['setImmediate', 'nextTick'] });
    try {
      await mount();
      let s!: Stream;
      nextTurn((st) => {
        s = st;
        st.emit('start', { conversation_id: 'c' });
      });
      await act(async () => {
        void chatApi.send('slow one');
        await jest.advanceTimersByTimeAsync(50);
      });
      const base = cartGets();
      await act(async () => {
        chatApi.stop();
        await jest.advanceTimersByTimeAsync(5);
      });
      expect(chatCalls[0].signal.aborted).toBe(true);
      expect(chatApi.sending).toBe(false);
      expect(cartGets()).toBe(base + 1);
      await act(async () => {
        s.emit('reply', REPLY({ text: 'LATE' })); // the backend finished anyway: the app must not show it
        await jest.advanceTimersByTimeAsync(30_000);
      });
      expect(chatApi.messages.some((m) => m.role === 'assistant')).toBe(false);
      expect(cartGets()).toBe(base + 3); // now, +10 s, +25 s
      expect(chatApi.messages.find((m) => m.role === 'notice')?.text).toMatch(/Stopped/);
    } finally {
      jest.useRealTimers();
    }
  });
  test('stop with no turn running does nothing', async () => {
    await mount();
    await act(async () => chatApi.stop());
    expect(chatApi.messages).toHaveLength(0);
  });
});

describe('whose chat it is', () => {
  const wrapScreen = (ui: React.ReactElement) => (
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <Providers>{ui}</Providers>
    </SafeAreaProvider>
  );
  test('signing out empties the chat and drops a running turn; the next user starts a new conversation', async () => {
    await mount();
    happyTurn(REPLY({ text: 'A-private' }));
    await sendAndWait('mine');
    expect(chatApi.messages.length).toBe(2);
    let s!: Stream;
    nextTurn((st) => {
      s = st;
    });
    await act(async () => {
      void chatApi.send('another');
      await new Promise((r) => setTimeout(r, 10));
      await sessionApi.signOut();
    });
    expect(chatApi.messages).toHaveLength(0);
    expect(chatCalls[1].signal.aborted).toBe(true);
    await act(async () => {
      s.emit('reply', REPLY({ text: 'LATE-FOR-A' }));
      await new Promise((r) => setTimeout(r, 10));
    });
    expect(chatApi.messages).toHaveLength(0);
    await act(async () => {
      await sessionApi.signInWithToken('tok-B');
    });
    await waitFor(() => expect(sessionApi.state.status).toBe('signedIn'));
    happyTurn();
    await sendAndWait('hello from B');
    expect(chatCalls[2].body).toEqual({ message: 'hello from B' }); // not A's conversation id
    expect(chatCalls[2].auth).toBe('Bearer tok-B');
    expect(JSON.stringify(chatApi.messages)).not.toContain('A-private');
  });
  test('a late 401 for the old user cannot sign the new user out', async () => {
    await mount();
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    mockChat.mockImplementationOnce(async (url: string, init: { method: string; headers: Record<string, string>; body: string; signal: AbortSignal }) => {
      chatCalls.push({ url, method: init.method, auth: init.headers.Authorization ?? null, body: JSON.parse(init.body), signal: init.signal });
      await gate; // the old user's request is still out when the user changes
      return { ok: false, status: 401, headers: { get: () => 'application/json' }, body: null, text: async () => '{}' };
    });
    await act(async () => {
      void chatApi.send('mine');
      await new Promise((r) => setTimeout(r, 10));
      await sessionApi.signOut();
      await sessionApi.signInWithToken('tok-B');
    });
    await waitFor(() => expect(sessionApi.state.status).toBe('signedIn'));
    await act(async () => {
      release();
      await new Promise((r) => setTimeout(r, 30));
    });
    expect(sessionApi.state.status).toBe('signedIn');
    expect(mockStore.get(KEY)).toBe('tok-B');
  });
  test('leaving the chat screen stops the stream (the providers stay mounted)', async () => {
    const ChatScreen = require('@/app/(tabs)/chat').default as React.ComponentType;
    let setShow!: (v: boolean) => void;
    function Host() {
      const [show, set] = require('react').useState(true) as [boolean, (v: boolean) => void];
      setShow = set;
      return show ? <ChatScreen /> : <Probe />;
    }
    await render(wrapScreen(<Host />));
    await screen.findByLabelText('Message Dawat AI');
    await waitFor(() => expect(calls.some((c) => c.path === '/me')).toBe(true));
    await act(async () => {
      await new Promise((r) => setTimeout(r, 30));
    });
    nextTurn(() => undefined);
    await fireEvent.press(await screen.findByRole('button', { name: 'Biryani for 2, less spicy' }));
    await waitFor(() => expect(chatCalls).toHaveLength(1));
    expect(chatCalls[0].signal.aborted).toBe(false);
    await act(async () => {
      setShow(false); // the user goes to another tab: only the screen goes away
    });
    expect(chatCalls[0].signal.aborted).toBe(true);
    expect(chatApi.sending).toBe(false);
  });
});

describe('example prompts tapped on other screens (?ask=...&n=...)', () => {
  jest.setTimeout(30_000);
  const wrapScreen = (ui: React.ReactElement) => (
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <Providers>{ui}</Providers>
    </SafeAreaProvider>
  );
  afterEach(() => {
    mockParams = {};
  });
  const ready = async () => {
    await screen.findByLabelText('Message Dawat AI');
    await waitFor(() => expect(calls.some((c) => c.path === '/me')).toBe(true));
    await act(async () => {
      await new Promise((r) => setTimeout(r, 30));
    });
  };

  test('the text is sent once, as the persons own message', async () => {
    const ChatScreen = require('@/app/(tabs)/chat').default as React.ComponentType;
    nextTurn(() => undefined);
    const { rerender } = await render(wrapScreen(<ChatScreen />));
    await ready(); // the person is signed in and the tab is open, as in the app
    mockParams = { ask: 'Biryani for 2, less spicy', n: '1' };
    await rerender(wrapScreen(<ChatScreen />));
    await waitFor(() => expect(chatCalls).toHaveLength(1));
    expect(chatCalls[0].body.message).toBe('Biryani for 2, less spicy');
    await act(async () => {
      await new Promise((r) => setTimeout(r, 50));
    });
    expect(chatCalls).toHaveLength(1); // a re-render with the same n does not send it again
  });

  test('with no ask, nothing is sent', async () => {
    const ChatScreen = require('@/app/(tabs)/chat').default as React.ComponentType;
    await render(wrapScreen(<ChatScreen />));
    await ready();
    expect(chatCalls).toHaveLength(0);
  });

  test('an ask without n is ignored (only our own links carry n)', async () => {
    const ChatScreen = require('@/app/(tabs)/chat').default as React.ComponentType;
    nextTurn(() => undefined);
    const { rerender } = await render(wrapScreen(<ChatScreen />));
    await ready();
    mockParams = { ask: 'hello' };
    await rerender(wrapScreen(<ChatScreen />));
    await act(async () => {
      await new Promise((r) => setTimeout(r, 50));
    });
    expect(chatCalls).toHaveLength(0);
  });
});

describe('cards: the answer is a plain "Yes" or "No" in the chat, nothing else', () => {
  jest.setTimeout(30_000);
  const wrapScreen = (ui: React.ReactElement) => (
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <Providers>{ui}</Providers>
    </SafeAreaProvider>
  );
  const open = async () => {
    const ChatScreen = require('@/app/(tabs)/chat').default as React.ComponentType;
    await render(wrapScreen(<ChatScreen />));
    await screen.findByLabelText('Message Dawat AI');
    // signed in: the screen shows before the session has answered /me, and sending needs a user
    await waitFor(() => expect(calls.some((c) => c.path === '/me')).toBe(true));
    await act(async () => {
      await new Promise((r) => setTimeout(r, 30));
    });
  };
  const typeAndSend = async (text: string) => {
    await fireEvent.changeText(screen.getByLabelText('Message Dawat AI'), text);
    await fireEvent.press(screen.getByRole('button', { name: 'Send' }));
  };

  test('a reply in a preview language says so once in the chat; other replies never do (v1.1 feature 3)', async () => {
    const note = /is a preview: a Tamil speaker has not checked it yet/;
    const tamil = REPLY({ text: 'வணக்கம்', language: { code: 'ta', name: 'Tamil', preview: true } });
    await open();
    happyTurn(REPLY({ text: 'Hello.' }));
    await typeAndSend('hi');
    await screen.findByText('Hello.');
    expect(screen.queryByText(note)).toBeNull();
    happyTurn(tamil);
    await typeAndSend('vanakkam');
    await waitFor(() => expect(screen.getAllByText(note)).toHaveLength(1));
    happyTurn(tamil);
    await typeAndSend('vanakkam');
    await waitFor(() => expect(screen.getAllByText('வணக்கம்')).toHaveLength(2));
    expect(screen.getAllByText(note)).toHaveLength(1);
  });

  test('Yes sends exactly "Yes" and No sends exactly "No"; no confirm, order or payment route is ever called', async () => {
    await open();
    happyTurn(REPLY({ text: 'Ready to order?', card: ORDER_CARD, cardText: 'Order 2 Idli for Rs 314' } as Partial<Reply>));
    await typeAndSend('order my idli');
    const yesButton = await screen.findByRole('button', { name: /^Yes/ });
    happyTurn(REPLY({ text: 'Okay.' }));
    await fireEvent.press(yesButton);
    await waitFor(() => expect(chatCalls).toHaveLength(2));
    expect(chatCalls[1].body.message).toBe('Yes');
    expect(Object.keys(chatCalls[1].body).sort()).toEqual(['conversation_id', 'message']);
    expect(calls.filter((c) => /\/cart\/confirm|\/orders|\/payments|\/cart\/plan/.test(c.path))).toHaveLength(0);
  });

  test('a multi-restaurant order card arrives over the stream with its bills, is drawn per restaurant, and Yes still sends exactly "Yes"', async () => {
    const bill = (restaurant: string, branch_id: string, label: string, items: number, fee: number, tax: number, free = false) =>
      ({ restaurant, branch_label: label, branch_id, items_total: items, delivery_fee: fee, taxes: tax, free_delivery: free, total: items + fee + tax });
    const MULTI: Card = {
      kind: 'order',
      card_id: 'cm1',
      grand_total: 891,
      deliver_to: 'Madhapur',
      lines: [
        { name: 'Chicken Biryani', qty: 1, line_total: 300, is_veg: false, restaurant: 'Mehfil', branch_id: 'b-mehfil' },
        { name: 'Veg Mandi', qty: 1, line_total: 520, is_veg: true, restaurant: 'Arabian Mandi', branch_id: 'b-mandi' },
      ],
      bills: [bill('Mehfil', 'b-mehfil', 'Madhapur', 300, 25, 20), bill('Arabian Mandi', 'b-mandi', 'Gachibowli', 520, 0, 26, true)],
    };
    await open();
    happyTurn(REPLY({ text: 'Ready to order?', card: MULTI }));
    await typeAndSend('one biryani from Mehfil and a mandi');
    expect(await screen.findByText('Mehfil · Madhapur')).toBeTruthy();
    expect(screen.getByText('Arabian Mandi · Gachibowli')).toBeTruthy();
    expect(screen.getByText('Grand total ₹891')).toBeTruthy();
    expect(screen.getByLabelText('Restaurant total: ₹546')).toBeTruthy();
    const yes = await screen.findByRole('button', { name: /^Yes/ });
    happyTurn(REPLY({ text: 'Okay.' }));
    await fireEvent.press(yes);
    await waitFor(() => expect(chatCalls).toHaveLength(2));
    expect(chatCalls[1].body.message).toBe('Yes');
    expect(calls.filter((c) => /\/cart\/confirm|\/orders|\/payments|\/cart\/plan/.test(c.path))).toHaveLength(0);
  });

  test('"No" is sent as exactly "No"', async () => {
    await open();
    happyTurn(REPLY({ text: 'Ready to order?', card: ORDER_CARD }));
    await typeAndSend('order');
    const noButton = await screen.findByRole('button', { name: /^No/ });
    happyTurn(REPLY({ text: 'Okay, not ordering.' }));
    await fireEvent.press(noButton);
    await waitFor(() => expect(chatCalls).toHaveLength(2));
    expect(chatCalls[1].body.message).toBe('No');
    expect(calls.filter((c) => /\/cart\/confirm|\/orders|\/payments|\/cart\/plan/.test(c.path))).toHaveLength(0);
  });

  test('a card can be answered only under the latest reply: not while a turn runs, not after a newer message', async () => {
    await open();
    happyTurn(REPLY({ text: 'Ready to order?', card: ORDER_CARD }));
    await typeAndSend('order');
    const yes = await screen.findByRole('button', { name: /^Yes/ });
    expect(yes).toBeTruthy();
    // a newer message goes out: the old card loses its buttons at once, while the turn runs
    nextTurn(() => undefined); // never answers
    await typeAndSend('actually, show me the cart');
    await waitFor(() => expect(chatCalls).toHaveLength(2));
    expect(screen.queryByRole('button', { name: /^Yes/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /^No/ })).toBeNull();
    expect(screen.getByText(/This question has passed/)).toBeTruthy();
  });

  test('if the answer fails to send, the old card is not offered again', async () => {
    await open();
    happyTurn(REPLY({ text: 'Ready to order?', card: ORDER_CARD }));
    await typeAndSend('order');
    const yesButton = await screen.findByRole('button', { name: /^Yes/ });
    failing(500);
    await fireEvent.press(yesButton);
    await waitFor(() => expect(chatCalls).toHaveLength(2));
    await screen.findByText(/went wrong/);
    expect(screen.queryByRole('button', { name: /^Yes/ })).toBeNull();
  });

  test('plan options send a message naming the label, and are offered only under the latest reply', async () => {
    await open();
    happyTurn(REPLY({ text: 'Here are three.', plans: [PLAN('Best match'), PLAN('Best value')] }));
    await typeAndSend('budget 500');
    const choose = await screen.findByRole('button', { name: 'Choose Best value' });
    happyTurn(REPLY({ text: 'Added.' }));
    await fireEvent.press(choose);
    await waitFor(() => expect(chatCalls).toHaveLength(2));
    expect(chatCalls[1].body.message).toBe('Go with Best value');
    expect(screen.queryByRole('button', { name: 'Choose Best match' })).toBeNull();
  });

  test('a numbered list is shown, a tap sends only its number as an ordinary message, and only the latest list can be tapped (v1.1)', async () => {
    await open();
    const LIST = { kind: 'dishes' as const, total: 2, items: [
      { n: 1, name: 'Veg Biryani', price: 220, is_veg: true, restaurant: 'Mehfil', branch_label: 'Madhapur' },
      { n: 2, name: 'Paneer Biryani', price: 260, is_veg: true, restaurant: 'Mehfil', branch_label: 'Madhapur' },
    ] };
    happyTurn(REPLY({ text: 'Here are two.', choices: LIST }));
    await typeAndSend('veg biryani');
    const second = await screen.findByRole('button', { name: /^Option 2: Paneer Biryani/ });
    happyTurn(REPLY({ text: 'Added.' }));
    await fireEvent.press(second);
    await waitFor(() => expect(chatCalls).toHaveLength(2));
    expect(chatCalls[1].body).toEqual(chatBody('2', 'conv-1'));
    expect(screen.getByText('Earlier options')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: /^Option 1: Veg Biryani/ }));
    expect(chatCalls).toHaveLength(2);
  });

  test('the plan card says when it replaces the cart; money shown is the server figure', async () => {
    await open();
    const plan: Card = { kind: 'plan', card_id: 'p1', label: 'Best value', grand_total: 4242, deliver_to: 'Madhapur', lines: ORDER_CARD.kind === 'order' ? ORDER_CARD.lines : [], replace: true, nonveg: ['Chicken Biryani'], saved_diet: 'vegetarian' };
    happyTurn(REPLY({ text: 'Add this?', card: plan }));
    await typeAndSend('plan');
    expect(await screen.findByText('This replaces everything now in your cart.')).toBeTruthy();
    expect(screen.getByText('Total ₹4242')).toBeTruthy();
    expect(screen.getByText(/Includes non-veg: Chicken Biryani \(you saved vegetarian\)/)).toBeTruthy();
  });

  test('a reply that needs payment shows a Pay button that only opens the payment screen: the chat pays nothing', async () => {
    await open();
    happyTurn(REPLY({ text: 'Confirmed.', payment: { cart_id: 'c1', quote_id: 'q1', grand_total: 314 } }));
    await typeAndSend('yes');
    expect(await screen.findByText(/Confirmed: ₹314/)).toBeTruthy();
    const before = calls.length;
    await fireEvent.press(screen.getByRole('button', { name: 'Pay ₹314' }));
    expect(mockRouter.push).toHaveBeenCalledWith('/payment');
    expect(calls.slice(before).filter((c) => /\/payments|\/orders|\/cart\/confirm/.test(c.path))).toHaveLength(0);
    expect(chatCalls).toHaveLength(1); // and it sent no chat message either
  });

  test('a payment reply with the server\'s wallet numbers shows them in the note; the chat still pays nothing and calls no wallet route', async () => {
    await open();
    happyTurn(REPLY({ text: 'Confirmed.', payment: { cart_id: 'c1', quote_id: 'q1', grand_total: 314, wallet: { balance: 200, covers: false, shortfall: 130 } } }));
    await typeAndSend('yes');
    expect(await screen.findByText(/Your test wallet has ₹200, which is ₹130 short\./)).toBeTruthy();
    expect(screen.getByText(/Test wallet\. No real money\./)).toBeTruthy();
    const before = calls.length;
    await fireEvent.press(screen.getByRole('button', { name: 'Pay ₹314' }));
    expect(mockRouter.push).toHaveBeenCalledWith('/payment');
    expect(calls.slice(before).filter((c) => /\/payments|\/wallet|\/orders|\/cart\/confirm/.test(c.path))).toHaveLength(0);
  });

  test('the thinking panel shows while a turn runs, says Waking up on a cold start, and folds into a summary after', async () => {
    await open();
    let s!: Stream;
    nextTurn((st) => {
      s = st;
      st.emit('start', { conversation_id: 'c' });
      st.emit('step', { ...STEP('search_dishes'), counts: { results_count: 3 } });
    });
    await typeAndSend('biryani');
    expect(await screen.findByText('Dawat AI is thinking…')).toBeTruthy();
    expect(await screen.findByText(/Searched dishes · 3 results · done/)).toBeTruthy();
    await act(async () => {
      s.emit('reply', REPLY({ text: 'Done.' }));
      s.emit('done', {});
      s.end();
    });
    expect(await screen.findByRole('button', { name: /How Dawat AI got this, 1 step/ })).toBeTruthy();
    expect(screen.queryByText('Dawat AI is thinking…')).toBeNull();
  });
});

describe('source rules for the chat code', () => {
  const dir = path.join(__dirname, '..', 'src');
  const files = ['lib/chat.ts', 'lib/chat-context.tsx', 'components/ChatParts.tsx', 'app/(tabs)/chat.tsx'];
  const src = (f: string) => fs.readFileSync(path.join(dir, f), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
  test('the chat never calls confirm, order, payment or plan routes itself', () => {
    for (const f of files) expect(src(f)).not.toMatch(/['"`]\/(orders|payments|cart\/confirm|cart\/plan|cart\/items)/);
  });
  test('only the chat library talks to /chat, and the token is used only in the Authorization header', () => {
    const s = src('lib/chat.ts');
    expect(s.match(/\$\{token\}/g)).toHaveLength(1);
    expect(s).toContain('Authorization: `Bearer ${token}`');
    const handedOver = 'sendChat(text, conversation.current, token, handlers, ctl.signal)';
    expect(src('lib/chat-context.tsx')).toContain(handedOver);
    for (const f of files.filter((x) => x !== 'lib/chat.ts')) expect(src(f).replace(handedOver, '').replace('(token) =>', '')).not.toMatch(/Bearer|\btoken\b/);
  });
  test('the only words a card button sends are Yes and No', () => {
    const s = src('components/ChatParts.tsx');
    expect(s).toContain("export const YES = 'Yes';");
    expect(s).toContain("export const NO = 'No';");
    expect(s.match(/onAnswer\(([^)]*)\)/g)?.sort()).toEqual(['onAnswer(NO)', 'onAnswer(YES)']);
  });
  test('no price arithmetic in chat screens', () => {
    const money = '(price|line_total|items_total|grand_total|delivery_fee|delivery_total|taxes|total)';
    for (const f of files) {
      expect(src(f)).not.toMatch(new RegExp(`\\b${money}\\b\\s*[*+\\-/]\\s*[\\w(]`));
      expect(src(f)).not.toMatch(new RegExp(`reduce\\([^)]*${money}`));
    }
  });
});

// ---- Session 39: which limit was hit, and the "N messages left" line (shown only when 3 or fewer) ----------------------
describe('messages left today (the server\'s number, shown only when low)', () => {
  const USER_LIMIT =
    "You've used all 12 Dawat AI messages for today. They reset at 1:30 pm IST tomorrow. You can still edit your cart and check out from the Cart tab.";
  const EVERYONE = "Dawat AI is busy for everyone today. It's back at 1:30 pm IST tomorrow. Meanwhile, you can still browse and use the Cart tab as usual.";
  const HOURLY = "You've sent 30 Dawat AI messages in the last hour, which is the limit. Please try again in about 10 minutes. You can still edit your cart and check out from the Cart tab.";

  test('leftLine: nothing above 3, exact words from 3 down, "No ..." at 0, nothing for odd values', () => {
    expect([12, 11, 5, 4].map(leftLine)).toEqual([null, null, null, null]);
    expect(leftLine(3)).toBe('3 Dawat AI messages left today');
    expect(leftLine(2)).toBe('2 Dawat AI messages left today');
    expect(leftLine(1)).toBe('1 Dawat AI message left today');
    expect(leftLine(0)).toBe('No Dawat AI messages left today');
    expect([null, -1, 1.5, Number.NaN, Infinity].map((v) => leftLine(v as number | null))).toEqual([null, null, null, null, null]);
  });
  test('quotaLeft takes only a whole number from 0 up', () => {
    expect([0, 1, 12].map(quotaLeft)).toEqual([0, 1, 12]);
    for (const bad of ['5', -1, 2.5, null, undefined, Number.NaN, {}, [3]]) expect(quotaLeft(bad)).toBeNull();
  });

  test('the number comes from the start and reply events, and the reply is the last word', async () => {
    await mount();
    expect(chatApi.left).toBeNull();
    nextTurn((s) => {
      s.emit('start', { conversation_id: 'c1', remaining: 3, allowed: 12 });
      s.emit('reply', REPLY({ remaining: 2, allowed: 12 }));
      s.emit('done', {});
      s.end();
    });
    await sendAndWait('hi');
    expect(chatApi.left).toBe(2);
  });
  test('if the turn dies after start, the start number still counts', async () => {
    await mount();
    nextTurn((s) => {
      s.emit('start', { conversation_id: 'c1', remaining: 1, allowed: 12 });
      s.emit('error', { message: 'Something went wrong on our side. Please try again.' });
      s.emit('done', {});
      s.end();
    });
    await sendAndWait('hi');
    expect(chatApi.left).toBe(1);
  });
  test('a server that sends no number (an older backend) leaves it unknown, never invented', async () => {
    await mount();
    happyTurn();
    await sendAndWait('hi');
    expect(chatApi.left).toBeNull();
  });
  test('a bad number is ignored', async () => {
    await mount();
    nextTurn((s) => {
      s.emit('start', { conversation_id: 'c1', remaining: -4 });
      s.emit('reply', REPLY({ remaining: '2' as unknown as number }));
      s.emit('done', {});
      s.end();
    });
    await sendAndWait('hi');
    expect(chatApi.left).toBeNull();
  });

  test('your own daily limit: the server\'s words shown exactly, as an info notice, and the counter says none left', async () => {
    await mount();
    failing(429, { status: 'user_daily_limit', message: USER_LIMIT, allowed: 12, used: 12, remaining: 0, resets_in_s: 68940 });
    await sendAndWait('hi');
    const n = chatApi.messages.find((m) => m.role === 'notice');
    expect(n).toMatchObject({ text: USER_LIMIT, tone: 'info' });
    expect(chatApi.left).toBe(0);
    expect(sessionApi.state.status).toBe('signedIn');
  });
  test('"busy for everyone": its own words, and it does NOT claim this user has none left', async () => {
    await mount();
    failing(429, { status: 'daily_limit', message: EVERYONE, resets_in_s: 68940 });
    await sendAndWait('hi');
    expect(chatApi.messages.find((m) => m.role === 'notice')).toMatchObject({ text: EVERYONE, tone: 'info' });
    expect(chatApi.left).toBeNull();
  });
  test('"busy for everyone" keeps the number the user already had', async () => {
    await mount();
    nextTurn((s) => {
      s.emit('start', { conversation_id: 'c1', remaining: 7 });
      s.emit('reply', REPLY({ remaining: 7, allowed: 12 }));
      s.emit('done', {});
      s.end();
    });
    await sendAndWait('hi');
    failing(429, { status: 'daily_limit', message: EVERYONE });
    await sendAndWait('again');
    expect(chatApi.left).toBe(7);
  });
  test('the hourly limit: its own words, and the day counter is untouched', async () => {
    await mount();
    failing(429, { status: 'rate_limited', message: HOURLY, allowed: 30, retry_in_s: 600 });
    await sendAndWait('hi');
    expect(chatApi.messages.find((m) => m.role === 'notice')).toMatchObject({ text: HOURLY, tone: 'info' });
    expect(chatApi.left).toBeNull();
  });
  test('a 429 with no message still gets a plain fallback', async () => {
    await mount();
    failing(429, {});
    await sendAndWait('hi');
    expect(chatApi.messages.find((m) => m.role === 'notice')?.text).toMatch(/demo limit/);
  });
  test('a different user starts with nothing known', async () => {
    await mount();
    nextTurn((s) => {
      s.emit('start', { conversation_id: 'c1', remaining: 1 });
      s.emit('reply', REPLY({ remaining: 1 }));
      s.emit('done', {});
      s.end();
    });
    await sendAndWait('hi');
    expect(chatApi.left).toBe(1);
    await act(async () => {
      await sessionApi.signOut();
      await sessionApi.signInWithToken('tok-B');
    });
    await waitFor(() => expect(sessionApi.state.status).toBe('signedIn'));
    expect(chatApi.left).toBeNull();
  });

  describe('on the screen', () => {
    const wrap = (ui: React.ReactElement) => (
      <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
        <Providers>
          <Probe />
          {ui}
        </Providers>
      </SafeAreaProvider>
    );
    const open = async () => {
      const ChatScreen = require('@/app/(tabs)/chat').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
      await render(wrap(<ChatScreen />));
      await screen.findByLabelText('Message Dawat AI');
      await waitFor(() => expect(sessionApi.state.status).toBe('signedIn'));
    };
    const turnWith = async (remaining: number) => {
      nextTurn((s) => {
        s.emit('start', { conversation_id: 'c1', remaining, allowed: 12 });
        s.emit('reply', REPLY({ remaining, allowed: 12 }));
        s.emit('done', {});
        s.end();
      });
      await act(async () => {
        await chatApi.send('hi');
      });
    };
    test.each([[12], [5], [4]])('with %i left nothing is shown', async (n) => {
      await open();
      await turnWith(n);
      expect(screen.queryByText(/Dawat AI messages? left today/)).toBeNull();
    });
    test.each([
      [3, '3 Dawat AI messages left today'],
      [1, '1 Dawat AI message left today'],
      [0, 'No Dawat AI messages left today'],
    ])('with %i left the line reads "%s"', async (n, words) => {
      await open();
      await turnWith(n);
      expect(await screen.findByText(words)).toBeTruthy();
    });
  });
});

// ---- Session 39: the box is off while a limit is active, and "Cart tab" in the notice is a link -----------------------
describe('a limit pauses the message box until the server\'s reset', () => {
  const USER_LIMIT = "You've used all 12 Dawat AI messages for today. They reset at 1:30 pm IST tomorrow. You can still edit your cart and check out from the Cart tab.";
  const LIMIT_BODY = { status: 'user_daily_limit', message: USER_LIMIT, allowed: 12, used: 12, remaining: 0, resets_in_s: 68940 };
  let appStateListeners: ((s: string) => void)[];
  let realNow: () => number;
  let offset: number;

  beforeEach(() => {
    appStateListeners = [];
    offset = 0;
    realNow = Date.now;
    jest.spyOn(Date, 'now').mockImplementation(() => realNow() + offset);
    jest.spyOn(AppState, 'addEventListener').mockImplementation(((_t: string, cb: (s: string) => void) => {
      appStateListeners.push(cb);
      return { remove: () => void (appStateListeners = appStateListeners.filter((x) => x !== cb)) };
    }) as never);
  });
  const comeBackToTheApp = async (secondsLater: number) => {
    offset += secondsLater * 1000;
    await act(async () => {
      appStateListeners.forEach((cb) => cb('active'));
    });
  };

  test('waitSecondsFrom takes a whole number of seconds from 1 up to about a day, from resets_in_s or retry_in_s', () => {
    expect(waitSecondsFrom({ resets_in_s: 68940 })).toBe(68940);
    expect(waitSecondsFrom({ retry_in_s: 600 })).toBe(600);
    expect(waitSecondsFrom({ resets_in_s: 1 })).toBe(1);
    for (const bad of [{ resets_in_s: 0 }, { resets_in_s: -5 }, { resets_in_s: 1.5 }, { resets_in_s: '60' }, { resets_in_s: 10 ** 9 }, { resets_in_s: Number.NaN }, {}, null, undefined, 'x'])
      expect(waitSecondsFrom(bad)).toBeNull();
  });
  test('splitCartLink cuts at the words "Cart tab" and says nothing when they are absent', () => {
    expect(splitCartLink('Use the Cart tab now.')).toEqual({ before: 'Use the ', after: ' now.' });
    expect(splitCartLink('Nothing to link here.')).toBeNull();
  });

  test('your own daily limit blocks sending; nothing reaches the server while it lasts', async () => {
    await mount();
    expect(chatApi.blocked).toBe(false);
    failing(429, LIMIT_BODY);
    await sendAndWait('hi');
    expect(chatApi.blocked).toBe(true);
    const sent = chatCalls.length;
    await sendAndWait('please');
    expect(chatCalls).toHaveLength(sent);
    expect(chatApi.messages.filter((m) => m.role === 'user')).toHaveLength(1);
  });
  test('"busy for everyone" and the hourly limit block too, for their own waits', async () => {
    await mount();
    failing(429, { status: 'daily_limit', message: 'Dawat AI is busy for everyone today.', resets_in_s: 5000 });
    await sendAndWait('hi');
    expect(chatApi.blocked).toBe(true);
    await comeBackToTheApp(5001);
    expect(chatApi.blocked).toBe(false);
    failing(429, { status: 'rate_limited', message: 'hourly', allowed: 30, retry_in_s: 600 });
    await sendAndWait('hi');
    expect(chatApi.blocked).toBe(true);
    await comeBackToTheApp(599);
    expect(chatApi.blocked).toBe(true);
    await comeBackToTheApp(2);
    expect(chatApi.blocked).toBe(false);
  });
  describe('the last message of the day pauses the box at once (no wait for the next 429)', () => {
    const last = (extra: object = { resets_in_s: 3600 }, remaining = 0) =>
      nextTurn((st) => {
        st.emit('start', { conversation_id: 'conv-1', remaining, allowed: 12, ...extra });
        st.emit('reply', REPLY({ text: 'Done.', remaining, allowed: 12, ...extra }));
        st.emit('done', {});
        st.end();
      });
    test('a reply with remaining 0 and a reset time blocks the box, shows the counter line, and the box returns at the reset', async () => {
      await mount();
      last();
      await sendAndWait('the twelfth');
      expect(chatApi.blocked).toBe(true);
      expect(chatApi.left).toBe(0);
      expect(chatApi.messages.at(-1)).toMatchObject({ role: 'assistant', text: 'Done.' }); // the answer itself still arrives
      const sent = chatCalls.length;
      await sendAndWait('a thirteenth');
      expect(chatCalls).toHaveLength(sent);
      await comeBackToTheApp(3599);
      expect(chatApi.blocked).toBe(true);
      await comeBackToTheApp(2);
      expect(chatApi.blocked).toBe(false);
      expect(chatApi.left).toBeNull();
    });
    test('remaining above 0 never pauses, even if a reset time is present', async () => {
      await mount();
      last({ resets_in_s: 3600 }, 1);
      await sendAndWait('hi');
      expect(chatApi.blocked).toBe(false);
      expect(chatApi.left).toBe(1);
    });
    test('remaining 0 with no usable reset time (an older backend) pauses nothing', async () => {
      await mount();
      last({});
      await sendAndWait('hi');
      expect(chatApi.blocked).toBe(false);
      last({ resets_in_s: 10 ** 9 });
      await sendAndWait('hi again');
      expect(chatApi.blocked).toBe(false);
    });
    test('the pause is the seconds the server gave, not minutes or milliseconds', async () => {
      await mount();
      last({ resets_in_s: 90 });
      await sendAndWait('hi');
      await comeBackToTheApp(89);
      expect(chatApi.blocked).toBe(true);
      await comeBackToTheApp(2);
      expect(chatApi.blocked).toBe(false);
    });
  });
  test('a 429 with no usable wait (an older backend, or a bad number) blocks nothing', async () => {
    await mount();
    failing(429, { status: 'user_daily_limit', message: 'resting' });
    await sendAndWait('hi');
    expect(chatApi.blocked).toBe(false);
    failing(429, { status: 'user_daily_limit', message: 'resting', resets_in_s: 10 ** 9 });
    await sendAndWait('hi');
    expect(chatApi.blocked).toBe(false);
  });
  test('at the reset time the box is back, the old count is forgotten, and sending works again', async () => {
    await mount();
    failing(429, LIMIT_BODY);
    await sendAndWait('hi');
    expect(chatApi.left).toBe(0);
    await comeBackToTheApp(68939);
    expect(chatApi.blocked).toBe(true);
    await comeBackToTheApp(2);
    expect(chatApi.blocked).toBe(false);
    expect(chatApi.left).toBeNull();
    const before = chatCalls.length;
    happyTurn();
    await sendAndWait('hello again');
    expect(chatCalls).toHaveLength(before + 1);
  });
  test('the timer alone ends a short pause (the app did not have to be reopened)', async () => {
    await mount();
    failing(429, { status: 'rate_limited', message: 'hourly', allowed: 30, retry_in_s: 1 });
    await sendAndWait('hi');
    expect(chatApi.blocked).toBe(true);
    offset += 2000;
    await waitFor(() => expect(chatApi.blocked).toBe(false), { timeout: 3000 });
  });
  test('another account starts with the box on', async () => {
    await mount();
    failing(429, LIMIT_BODY);
    await sendAndWait('hi');
    expect(chatApi.blocked).toBe(true);
    await act(async () => {
      await sessionApi.signOut();
      await sessionApi.signInWithToken('tok-B');
    });
    await waitFor(() => expect(sessionApi.state.status).toBe('signedIn'));
    expect(chatApi.blocked).toBe(false);
  });

  describe('on the screen', () => {
    const wrap = (ui: React.ReactElement) => (
      <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
        <Providers>
          <Probe />
          {ui}
        </Providers>
      </SafeAreaProvider>
    );
    const open = async () => {
      const ChatScreen = require('@/app/(tabs)/chat').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
      await render(wrap(<ChatScreen />));
      await screen.findByLabelText('Message Dawat AI');
      await waitFor(() => expect(sessionApi.state.status).toBe('signedIn'));
    };
    const hitTheLimit = async () => {
      failing(429, LIMIT_BODY);
      await act(async () => {
        await chatApi.send('hi');
      });
    };

    test('while paused the box cannot be typed in and Send is off; after the reset both work', async () => {
      await open();
      expect(screen.getByLabelText('Message Dawat AI').props.editable).toBe(true);
      await hitTheLimit();
      const box = screen.getByLabelText('Message Dawat AI');
      expect(box.props.editable).toBe(false);
      expect(box.props.placeholder).toBe('Chat is paused for now');
      expect(screen.getByRole('button', { name: 'Send' }).props.accessibilityState?.disabled ?? screen.getByRole('button', { name: 'Send' }).props.disabled).toBeTruthy();
      await comeBackToTheApp(68941);
      expect(screen.getByLabelText('Message Dawat AI').props.editable).toBe(true);
      expect(screen.getByLabelText('Message Dawat AI').props.placeholder).toBe('Message Dawat AI');
    });
    test('text typed BEFORE the pause cannot be sent while paused: Send is off even with words in the box', async () => {
      await open();
      await fireEvent.changeText(screen.getByLabelText('Message Dawat AI'), 'one more thing');
      expect(screen.getByRole('button', { name: 'Send' }).props.accessibilityState?.disabled).toBe(false);
      await hitTheLimit();
      const send = screen.getByRole('button', { name: 'Send' });
      expect(send.props.accessibilityState?.disabled).toBe(true);
      const sent = chatCalls.length;
      await fireEvent.press(send);
      expect(chatCalls).toHaveLength(sent);
    });
    test('an ordinary error that happens to say "Cart tab" is still plain text, not a link', async () => {
      await open();
      nextTurn((s) => {
        s.emit('start', { conversation_id: 'c1' });
        s.emit('error', { message: 'Something went wrong. Check the Cart tab and try again.' });
        s.emit('done', {});
        s.end();
      });
      await act(async () => {
        await chatApi.send('hi');
      });
      expect(await screen.findByText(/Check the Cart tab/)).toBeTruthy();
      expect(screen.queryByRole('link')).toBeNull();
    });
    test('a card button or example prompt cannot send while paused', async () => {
      await open();
      await hitTheLimit();
      const sent = chatCalls.length;
      await act(async () => {
        await chatApi.send('Yes');
      });
      expect(chatCalls).toHaveLength(sent);
    });
    test('"Cart tab" in the limit notice is a link to the Cart tab; the rest of the sentence is plain text', async () => {
      await open();
      await hitTheLimit();
      const link = await screen.findByRole('link', { name: 'Open the Cart tab' });
      expect(link).toBeTruthy();
      await fireEvent.press(link);
      expect(mockRouter.navigate).toHaveBeenCalledWith('/cart');
      expect(mockRouter.navigate).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/You've used all 12 Dawat AI messages for today/)).toBeTruthy();
    });
    test('an ordinary error notice never gets a link, even if it said "Cart tab"', async () => {
      await open();
      failing(500, {});
      await act(async () => {
        await chatApi.send('hi');
      });
      expect(screen.queryByRole('link')).toBeNull();
      expect(chatApi.messages.find((m) => m.role === 'notice')).not.toHaveProperty('cartLink');
    });
  });

  describe('the Notice itself', () => {
    const wrapN = (ui: React.ReactElement) => (
      <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>{ui}</SafeAreaProvider>
    );
    test('no link without a place to go, or without the words', async () => {
      await render(wrapN(<Notice text="Edit your cart on the Cart tab." tone="info" />));
      expect(screen.queryByRole('link')).toBeNull();
      await screen.unmount();
      await render(wrapN(<Notice text="Nothing here." tone="info" onCart={jest.fn()} />));
      expect(screen.queryByRole('link')).toBeNull();
    });
    test('with both, one link, and it calls onCart once per press', async () => {
      const onCart = jest.fn();
      await render(wrapN(<Notice text="Edit your cart on the Cart tab. Thanks." tone="info" onCart={onCart} />));
      await fireEvent.press(screen.getByRole('link'));
      expect(onCart).toHaveBeenCalledTimes(1);
      expect(screen.getAllByRole('link')).toHaveLength(1);
    });
  });
});
