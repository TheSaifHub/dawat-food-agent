import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider } from '@/lib/session';
import type { Track } from '@/lib/orders';
import { WALLET_LABEL } from '@/lib/wallet';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const fs = require('fs');
// eslint-disable-next-line @typescript-eslint/no-require-imports
const path = require('path');
declare const __dirname: string;

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async () => undefined),
  deleteItemAsync: jest.fn(async () => undefined),
}));
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useLocalSearchParams: () => ({ orderNo: 'DW1024' }),
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));
jest.mock('react-native-webview', () => ({ WebView: () => null }));

jest.setTimeout(30_000);
const ME = { user_id: 'u1', display_name: 'Tester', is_demo: false, name_confirmed: true, account_name: 'Tester' };
const T0 = '2026-12-10T12:00:00+00:00';
const ORDER = (over: Partial<Track> = {}): Track => ({
  status: 'ok', order_id: 'o1-uuid', order_number: 'DW1024', order_status: 'placed', payment_status: 'paid', restaurant: 'Udupi Vihar', branch_label: 'Madhapur',
  delivery_area: 'Madhapur', is_sample: false, items: [{ item_id: 'i1', dish_name: 'Sambar', unit_price: 60, qty: 6, is_veg: true }],
  items_total: 360, delivery_fee: 25, taxes: 23, total: 408, placed_at: T0, timeline: [{ status: 'placed', at: T0 }], simulated_tracking: true,
  route: { from: { lat: 17.4412, lon: 78.3913 }, to: { lat: 17.4409, lon: 78.3916 } }, rider: null, next_update_in_s: 58, cancellable_for_s: 100, ...over,
});
const CANCELLED = ORDER({ order_status: 'cancelled', payment_status: 'refunded', next_update_in_s: null, cancellable_for_s: null, timeline: [{ status: 'placed', at: T0 }, { status: 'cancelled', at: '2026-12-10T12:00:30+00:00' }] });

type Call = { method: string; path: string; body: unknown };
type Reply = { status: number; body?: unknown } | 'network';
let calls: Call[];
let reads: Array<() => Reply>;          // the answers to GET /orders/DW1024, one per read (the last repeats)
let cancelAnswer: () => Reply | Promise<Reply>;
beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tok');
  calls = [];
  Object.values(mockRouter).forEach((f) => typeof f === 'function' && 'mockClear' in f && (f as jest.Mock).mockClear());
  reads = [() => ({ status: 200, body: ORDER() })];
  cancelAnswer = () => ({ status: 200, body: { status: 'ok', repeat: false, refund: 408, balance: 1399 } });
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init?: { method?: string; body?: string }) => {
    const p = url.replace('http://localhost:8000', '');
    const c: Call = { method: init?.method ?? 'GET', path: p, body: init?.body ? JSON.parse(init.body) : undefined };
    calls.push(c);
    let r: Reply;
    if (p === '/me') r = { status: 200, body: ME };
    else if (c.method === 'GET' && p === '/orders/DW1024') {
      const n = calls.filter((x) => x.method === 'GET' && x.path === '/orders/DW1024').length;
      r = reads[Math.min(n, reads.length) - 1]();
    } else if (c.method === 'POST' && p === '/orders/o1-uuid/cancel') r = await cancelAnswer();
    else r = { status: 404, body: { detail: 'unrouted' } };
    if (r === 'network') throw new TypeError('Network request failed');
    return { ok: r.status < 300, status: r.status, text: async () => JSON.stringify(r.body) };
  });
});

const Order = () => require('@/app/orders/[orderNo]').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
beforeAll(() => {
  require('@/app/orders/[orderNo]'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);
const open = async () => {
  const S = Order();
  await render(
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <SessionProvider>
        <S />
      </SessionProvider>
    </SafeAreaProvider>,
  );
  await screen.findByText('Order DW1024');
};
const posts = () => calls.filter((c) => c.method === 'POST');
const reads_ = () => calls.filter((c) => c.method === 'GET' && c.path === '/orders/DW1024').length;
const press = async (name: string | RegExp) => fireEvent.press(await screen.findByRole('button', { name }));
const text = () => JSON.stringify(screen.toJSON());

describe('when the Cancel button is offered', () => {
  test.each([
    ['placed and paid', {}, true],
    ['confirmed and paid', { order_status: 'confirmed' as const }, true],
    ['an older server that sends no window', { cancellable_for_s: undefined }, true],
    ['preparing', { order_status: 'preparing' as const }, false],
    ['picked up', { order_status: 'picked_up' as const }, false],
    ['on the way', { order_status: 'on_the_way' as const }, false],
    ['delivered', { order_status: 'delivered' as const }, false],
    ['a sample order', { is_sample: true }, false],
    ['unpaid', { payment_status: 'unpaid' }, false],
    ['the window has closed (0 s)', { cancellable_for_s: 0 }, false],
    ['the server says it cannot be cancelled (null)', { cancellable_for_s: null }, false],
  ])('%s -> %s', async (_n, over, shown) => {
    reads = [() => ({ status: 200, body: ORDER(over as Partial<Track>) })];
    await open();
    expect(!!screen.queryByRole('button', { name: 'Cancel order DW1024' })).toBe(shown);
  });
  test('an already cancelled order shows the plain notice and the refund line (the server total), and no button', async () => {
    reads = [() => ({ status: 200, body: CANCELLED })];
    await open();
    expect(screen.getByText('This order was cancelled.')).toBeTruthy();
    expect(screen.getByText(`₹408 went back to your test wallet. ${WALLET_LABEL}`)).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Cancel/ })).toBeNull();
    expect(screen.queryByText('© OpenStreetMap contributors')).toBeNull(); // no delivery, so no map
  });
});

describe('cancelling', () => {
  test('the offer says what happens to the money and sends nothing yet', async () => {
    await open();
    expect(screen.getByText('Changed your mind?')).toBeTruthy();
    expect(screen.getByText(`You can cancel until the restaurant starts preparing. The ₹408 you paid goes back to your test wallet. ${WALLET_LABEL}`)).toBeTruthy();
    expect(posts()).toEqual([]);
  });
  test('Cancel asks first (no request), and Keep my order goes back without cancelling', async () => {
    await open();
    await press('Cancel order DW1024');
    expect(screen.getByText('Cancel order DW1024?')).toBeTruthy();
    expect(screen.getByText(`₹408 will be added to your test wallet. This cannot be undone. ${WALLET_LABEL}`)).toBeTruthy();
    expect(posts()).toEqual([]);
    await press('Keep my order');
    expect(screen.getByText('Changed your mind?')).toBeTruthy();
    expect(posts()).toEqual([]);
  });
  test('Yes sends one POST with NO body, to the order id (not the order number), then reads the order again and shows the SERVER numbers', async () => {
    reads = [() => ({ status: 200, body: ORDER() }), () => ({ status: 200, body: CANCELLED })];
    await open();
    await press('Cancel order DW1024');
    await press('Yes, cancel order');
    expect(await screen.findByText('Order cancelled')).toBeTruthy();
    expect(screen.getByText('₹408 was added to your test wallet, which now has ₹1399. Test money: no real money moved.')).toBeTruthy(); // 1399, not an old balance + 408
    expect(posts()).toEqual([{ method: 'POST', path: '/orders/o1-uuid/cancel', body: undefined }]);
    expect(reads_()).toBe(2);
    expect(await screen.findByText('Cancelled')).toBeTruthy(); // the status tile is now the server's
    expect(screen.queryByRole('button', { name: /Cancel order|Yes, cancel/ })).toBeNull();
  });
  test('the refund shown is the answer\'s number, not the order total on screen', async () => {
    cancelAnswer = () => ({ status: 200, body: { status: 'ok', repeat: false, refund: 400, balance: 900 } });
    reads = [() => ({ status: 200, body: ORDER() }), () => ({ status: 200, body: CANCELLED })];
    await open();
    await press('Cancel order DW1024');
    await press('Yes, cancel order');
    expect(await screen.findByText(/₹400 was added to your test wallet, which now has ₹900/)).toBeTruthy();
  });
  test('a repeat answer does not claim a second refund', async () => {
    cancelAnswer = () => ({ status: 200, body: { status: 'ok', repeat: true, refund: 408, balance: 1399 } });
    reads = [() => ({ status: 200, body: ORDER() }), () => ({ status: 200, body: CANCELLED })];
    await open();
    await press('Cancel order DW1024');
    await press('Yes, cancel order');
    expect(await screen.findByText('This order was already cancelled. Nothing more was changed.')).toBeTruthy();
    expect(screen.queryByText(/was added to your test wallet/)).toBeNull();
  });
  test('too late: says so plainly, claims no refund, reads the order again, and the button goes when the order has moved on', async () => {
    cancelAnswer = () => ({ status: 409, body: { status: 'not_cancellable', message: 'internal wording' } });
    reads = [() => ({ status: 200, body: ORDER() }), () => ({ status: 200, body: ORDER({ order_status: 'preparing', cancellable_for_s: null }) })];
    await open();
    await press('Cancel order DW1024');
    await press('Yes, cancel order');
    expect(await screen.findByText('This order can no longer be cancelled. Nothing was changed.')).toBeTruthy();
    expect(text()).not.toContain('internal wording'); // the app's own words, never the tool's
    expect(screen.queryByText('Order cancelled')).toBeNull();
    await screen.findAllByText('Preparing'); // the status tile and the progress list
    expect(screen.queryByRole('button', { name: 'Cancel order DW1024' })).toBeNull();
  });
  test('no answer: a plain message to check the order, no refund claimed, and the order can be cancelled again', async () => {
    cancelAnswer = () => 'network';
    await open();
    await press('Cancel order DW1024');
    await press('Yes, cancel order');
    expect(await screen.findByText(/Check the order before trying again/)).toBeTruthy();
    expect(screen.queryByText('Order cancelled')).toBeNull();
    expect(await screen.findByRole('button', { name: 'Cancel order DW1024' })).toBeTruthy();
  });
  test('two taps on Yes in the same instant send one request', async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((res) => { release = res; });
    cancelAnswer = async () => { await gate; return { status: 200, body: { status: 'ok', repeat: false, refund: 408, balance: 1399 } }; };
    reads = [() => ({ status: 200, body: ORDER() }), () => ({ status: 200, body: CANCELLED })];
    await open();
    await press('Cancel order DW1024');
    const click = (await screen.findByRole('button', { name: 'Yes, cancel order' })).props.onClick as () => void;
    await act(async () => { click(); click(); });
    await act(async () => { release(); });
    await screen.findByText('Order cancelled');
    expect(posts()).toHaveLength(1);
  });
  test('while cancelling, Keep my order is disabled', async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((res) => { release = res; });
    cancelAnswer = async () => { await gate; return { status: 200, body: { status: 'ok', repeat: false, refund: 408, balance: 1399 } }; };
    reads = [() => ({ status: 200, body: ORDER() }), () => ({ status: 200, body: CANCELLED })];
    await open();
    await press('Cancel order DW1024');
    await press('Yes, cancel order');
    expect((await screen.findByRole('button', { name: 'Keep my order' })).props.accessibilityState.disabled).toBe(true);
    await act(async () => { release(); });
    await screen.findByText('Order cancelled');
  });
});

describe('the source files', () => {
  const read = (p: string) => (fs.readFileSync(path.join(__dirname, '..', 'src', p), 'utf8') as string).replace(/\r\n/g, '\n');
  const code = (p: string) => read(p).replace(/\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '');
  test('the order screen works out no money: the refund and balance are the server\'s', () => {
    expect(code('app/orders/[orderNo].tsx')).not.toMatch(/\.reduce\(|balance\s*[-+]|[-+]\s*balance|refund\s*[-+*]|total\s*[-*]/);
  });
  test('the cancel cards: ink and muted text on white, a sage result, a coral-tint failure with ink text; never coral or white text', () => {
    const { contrast } = require('@/theme/contrast'); // eslint-disable-line @typescript-eslint/no-require-imports
    const { colors } = require('@/theme/tokens'); // eslint-disable-line @typescript-eslint/no-require-imports
    for (const fill of ['card', 'sage', 'coralTint']) expect(contrast(colors.ink, colors[fill])).toBeGreaterThanOrEqual(4.5);
    expect(contrast(colors.muted, colors.card)).toBeGreaterThanOrEqual(4.5);
    const src = read('app/orders/[orderNo].tsx');
    const block = src.slice(src.indexOf("{result?.kind === 'cancelled' ? ("), src.indexOf('<AppText weight={800} variant="title">Progress'));
    expect(block.length).toBeGreaterThan(1500);
    expect(block).not.toMatch(/colors\.(accent|white)/);
    expect([...block.matchAll(/color=\{colors\.(\w+)\}/g)].every((m) => m[1] === 'muted')).toBe(true);
    expect(block).toMatch(/fill="sage"/);
    expect(block).toMatch(/backgroundColor: colors\.coralTint/);
  });
  test('the buttons are the shared Button (52pt, above the 44pt minimum) with names that say which order', () => {
    const src = read('app/orders/[orderNo].tsx');
    expect(src).toMatch(/<Button label="Cancel this order" accessibilityLabel=\{`Cancel order \$\{order\.order_number\}`\}/);
    expect(src).toMatch(/<Button label="Yes, cancel order"/);
    expect(src).toMatch(/<Button label="Keep my order"/);
  });
  test('cancelling is only ever a button press: no chat file mentions it', () => {
    for (const f of ['lib/chat-context.tsx', 'lib/chat.ts', 'components/ChatParts.tsx', 'app/(tabs)/chat.tsx']) expect(code(f)).not.toMatch(/cancelOrder|\/cancel/);
  });
});
