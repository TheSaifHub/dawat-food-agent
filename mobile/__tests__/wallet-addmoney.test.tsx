import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { PendingProvider } from '@/lib/pending';
import { WALLET_LABEL } from '@/lib/wallet';
import { TEST_NOTICE } from '@/lib/payments';
import { INSTRUMENTS } from '@/lib/cardPayments';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const fs = require('fs');
// eslint-disable-next-line @typescript-eslint/no-require-imports
const path = require('path');
declare const __dirname: string;

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  router: mockRouter,
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));

jest.setTimeout(30_000);

const USERS: Record<string, { user_id: string; display_name: string; is_demo: boolean; name_confirmed: boolean; account_name: string }> = {
  tokA: { user_id: 'uA', display_name: 'Asha Rao', is_demo: false, name_confirmed: true, account_name: 'Asha Rao' },
  tokB: { user_id: 'uB', display_name: 'Bilal Khan', is_demo: false, name_confirmed: true, account_name: 'Bilal Khan' },
};
const TXN = (n: number, amount: number, kind: string, balance_after: number) => ({ txn_id: `t${n}`, amount, kind, balance_after, created_at: `2026-12-0${n}T05:30:00+00:00` });
// newest first, as the server sends it. The balance (777) is NOT the sum of the rows on purpose: the app must show the server's number.
const WALLET = {
  status: 'ok', balance: 777, label: WALLET_LABEL, min_topup: 100, max_topup: 5000, max_balance: 10000, topups_left_today: 5, topups_per_day: 5,
  transactions: [TXN(4, 408, 'refund', 777), TXN(3, -408, 'order_payment', 369), TXN(2, 200, 'topup', 777), TXN(1, 1000, 'demo_credit', 1000)],
};

type Req = { path: string; method: string; auth: string | null; body: unknown };
type Reply = { status: number; body?: unknown };
let reqs: Req[];
let routes: Record<string, (r: Req) => Reply | Promise<Reply>>;
let session: Session;
function Probe() {
  session = useSession();
  return null;
}

beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tokA');
  Object.values(mockRouter).forEach((f) => typeof f === 'function' && 'mockClear' in f && (f as jest.Mock).mockClear());
  reqs = [];
  routes = {
    'GET /me/preferences': () => ({ status: 200, body: { status: 'ok', preferences: {} } }),
    'GET /me/addresses': () => ({ status: 200, body: { status: 'empty', addresses: [] } }),
    'GET /wallet': () => ({ status: 200, body: WALLET }),
  };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init?: { method?: string; body?: string; headers?: Record<string, string> }) => {
    const p = url.replace('http://localhost:8000', '');
    const r: Req = { path: p, method: init?.method ?? 'GET', auth: init?.headers?.Authorization ?? null, body: init?.body ? JSON.parse(init.body) : undefined };
    reqs.push(r);
    let reply: Reply;
    if (p === '/me') {
      const u = r.auth ? USERS[r.auth.replace('Bearer ', '')] : undefined;
      reply = u ? { status: 200, body: u } : { status: 401, body: { detail: 'no' } };
    } else {
      const h = routes[`${r.method} ${p.split('?')[0]}`];
      reply = h ? await h(r) : { status: 404, body: { detail: 'unrouted' } };
    }
    return { ok: reply.status < 300, status: reply.status, text: async () => JSON.stringify(reply.body) };
  });
});

const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
    <SessionProvider>
      <PendingProvider>
        <Probe />
        {ui}
      </PendingProvider>
    </SessionProvider>
  </SafeAreaProvider>
);
const ProfileScreen = () => require('@/app/(tabs)/profile').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
const text = () => JSON.stringify(screen.toJSON(), (k, v) => (k === 'refreshControl' ? undefined : v));
beforeAll(() => {
  require('@/app/(tabs)/profile'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);


const START = { status: 'ok', razorpay_order_id: 'order_T1', amount_rupees: 500, gateway: 'simulated' };
const SIM = { status: 'ok', razorpay_order_id: 'order_T1', razorpay_payment_id: 'pay_T1', razorpay_signature: 'f'.repeat(64) };
const posts = (p: string) => reqs.filter((r) => r.method === 'POST' && r.path === p);
const press = async (name: string | RegExp, role: 'button' | 'radio' = 'button') => fireEvent.press(await screen.findByRole(role, { name }));
async function openSheet() {
  const S = ProfileScreen();
  await render(wrap(<S />));
  await screen.findByText('₹777');
  await press('Add money to the test wallet');
  await screen.findByText('Choose an amount');
}
let balanceAfter: number;
beforeEach(() => {
  balanceAfter = 1234; // not 777 + 500 on purpose: the sheet must show the server's number
  routes['POST /wallet/topup/start'] = () => ({ status: 200, body: START });
  routes['POST /wallet/topup/simulate'] = () => ({ status: 200, body: SIM });
  routes['POST /wallet/topup/verify'] = () => ({ status: 200, body: { status: 'ok', amount: 500, balance: balanceAfter } });
});

describe('opening the Add money sheet', () => {
  test('says it is test money twice, how many top-ups are left, and offers fixed amounts only (no text field)', async () => {
    await openSheet();
    // the label and the test-payment notice are in the notice at the top AND in the line at the foot (the Profile behind the sheet is hidden from queries)
    expect(screen.getByText(WALLET_LABEL)).toBeTruthy();
    expect(screen.getByText(TEST_NOTICE)).toBeTruthy();
    expect(screen.getByText(`${WALLET_LABEL} ${TEST_NOTICE}`)).toBeTruthy();
    expect(screen.getByText('Only these fixed test values work. No card details are typed, saved or sent.')).toBeTruthy();
    expect(screen.getByText(/5 of 5 top-ups left today/)).toBeTruthy();
    for (const a of ['₹100', '₹200', '₹500', '₹1000', '₹2000', '₹5000']) expect(screen.getByRole('button', { name: a })).toBeTruthy();
    expect(screen.queryByPlaceholderText(/amount/i)).toBeNull();
  });
  test('nothing is sent until the user taps Add, and Add is disabled until an amount is chosen', async () => {
    await openSheet();
    expect(screen.getByRole('button', { name: 'Add money' }).props.accessibilityState.disabled).toBe(true);
    await fireEvent.press(screen.getByRole('button', { name: 'Add money' }));
    expect(posts('/wallet/topup/start')).toHaveLength(0);
    await press('₹500');
    expect(screen.getByRole('button', { name: 'Add ₹500' }).props.accessibilityState.disabled).toBe(false);
    expect(reqs.filter((r) => r.method !== 'GET')).toEqual([]);
  });
  test('amounts that would overfill the wallet are not offered', async () => {
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, balance: 9500 } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    await screen.findByText('₹9500');
    await press('Add money to the test wallet');
    await screen.findByText('Choose an amount');
    expect(screen.queryByRole('button', { name: '₹1000' })).toBeNull();
    expect(screen.getByRole('button', { name: '₹500' })).toBeTruthy();
  });
  test('a full wallet says so and offers nothing', async () => {
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, balance: 10000 } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    await screen.findByText('₹10000');
    await press('Add money to the test wallet');
    expect(await screen.findByText(/test wallet is full/)).toBeTruthy();
    expect(screen.queryByText('Choose an amount')).toBeNull();
    expect(screen.getByRole('button', { name: 'Add money' }).props.accessibilityState.disabled).toBe(true);
  });
  test('no top-ups left says so and Add stays disabled', async () => {
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, topups_left_today: 0 } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    await screen.findByText('₹777');
    await press('Add money to the test wallet');
    expect(await screen.findByText(/used all 5 top-ups for today/)).toBeTruthy();
    await press('₹500');
    expect(screen.getByRole('button', { name: 'Add ₹500' }).props.accessibilityState.disabled).toBe(true);
  });
  test('Close closes it, and opening it again is fresh (no amount, no old message)', async () => {
    routes['POST /wallet/topup/simulate'] = () => ({ status: 402, body: { status: 'payment_failed' } });
    await openSheet();
    await press('₹500');
    await press('Add ₹500');
    expect(await screen.findByText(/didn't go through/)).toBeTruthy();
    await press('Close');
    expect(screen.queryByText('Choose an amount')).toBeNull();
    await press('Add money to the test wallet');
    await screen.findByText('Choose an amount');
    expect(screen.queryByText(/didn't go through/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Add money' }).props.accessibilityState.disabled).toBe(true);
  });
});

describe('adding money', () => {
  test('start {amount}, then simulate, then verify with exactly the three values and NO amount; shows the server balance and refreshes Profile', async () => {
    await openSheet();
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, balance: balanceAfter } });
    await press('₹500');
    await press('Add ₹500');
    expect(await screen.findByText('Added ₹500')).toBeTruthy();
    expect(screen.getByText(/now has ₹1234/)).toBeTruthy();
    expect(posts('/wallet/topup/start').map((r) => r.body)).toEqual([{ amount: 500 }]);
    expect(posts('/wallet/topup/simulate').map((r) => r.body)).toEqual([{ razorpay_order_id: 'order_T1', outcome: 'success', method: 'card', card_number: INSTRUMENTS[0].value }]);
    expect(posts('/wallet/topup/verify').map((r) => r.body)).toEqual([{ razorpay_order_id: 'order_T1', razorpay_payment_id: 'pay_T1', razorpay_signature: 'f'.repeat(64) }]);
    expect(JSON.stringify(posts('/wallet/topup/verify'))).not.toMatch(/amount/);
    await fireEvent.press(screen.getByRole('button', { name: 'Done' }));
    expect(screen.queryByText('Added ₹500')).toBeNull();
    await waitFor(() => expect(screen.getAllByText('₹1234').length).toBeGreaterThan(0)); // the Profile tile reloaded from the server
  });
  test('the calls happen in order and verify only after the simulator approved', async () => {
    await openSheet();
    await press('₹500');
    await press('Add ₹500');
    await screen.findByText('Added ₹500');
    const order = reqs.filter((r) => r.method === 'POST').map((r) => r.path);
    expect(order).toEqual(['/wallet/topup/start', '/wallet/topup/simulate', '/wallet/topup/verify']);
  });
  test('UPI sends the UPI id and no card number', async () => {
    await openSheet();
    await press('UPI');
    await press('₹200');
    await press('Add ₹200');
    await screen.findByText(/Added/);
    const upi = INSTRUMENTS.find((i) => i.method === 'upi' && !i.alwaysFails)!;
    expect(posts('/wallet/topup/simulate')[0].body).toEqual({ razorpay_order_id: 'order_T1', outcome: 'success', method: 'upi', upi_id: upi.value });
  });
  test('a declined test card adds nothing, never calls verify, keeps the balance, and can be retried', async () => {
    routes['POST /wallet/topup/simulate'] = () => ({ status: 402, body: { status: 'payment_failed' } });
    await openSheet();
    await press(/^Test card that is always declined/, 'radio');
    await press('₹500');
    await press('Add ₹500');
    expect(await screen.findByText(/Nothing was charged and nothing was added/)).toBeTruthy();
    expect(posts('/wallet/topup/verify')).toHaveLength(0);
    expect(screen.queryByText(/^Added/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Add ₹500' }).props.accessibilityState.disabled).toBe(false);
    await press('Close');
    expect(screen.getAllByText('₹777').length).toBeGreaterThan(0); // the balance behind the sheet never moved
  });
  test('a network failure on verify never claims money was added; it says the payment may have gone through', async () => {
    routes['POST /wallet/topup/verify'] = () => { throw new TypeError('Network request failed'); };
    await openSheet();
    await press('₹500');
    await press('Add ₹500');
    expect(await screen.findByText(/may have gone through/)).toBeTruthy();
    expect(screen.queryByText(/^Added/)).toBeNull();
  });
  test.each([
    ['topup_limit', 429, { status: 'topup_limit', per_day: 5 }, /5 times a day/],
    ['wallet_limit', 409, { status: 'wallet_limit', max_balance: 10000 }, /does not fit/],
    ['payments off', 503, { status: 'payments_not_configured' }, /not available right now/],
  ])('%s at start shows the app\'s own words and never opens a checkout', async (_n, status, body, words) => {
    routes['POST /wallet/topup/start'] = () => ({ status, body });
    await openSheet();
    await press('₹500');
    await press('Add ₹500');
    expect(await screen.findByText(words)).toBeTruthy();
    expect(posts('/wallet/topup/simulate')).toHaveLength(0);
  });
  test('two taps in the same instant (before the screen can redraw) still make one top-up', async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((res) => { release = res; });
    routes['POST /wallet/topup/start'] = async () => { await gate; return { status: 200, body: START }; };
    await openSheet();
    await press('₹500');
    // Call the Pressable's own click handler twice inside ONE act: both run before the screen can redraw (before `busy` is visible).
    const host = screen.getByRole('button', { name: 'Add ₹500' });
    const press2 = host.props.onClick as () => void;
    await act(async () => { press2(); press2(); });
    await act(async () => { release(); });
    await screen.findByText('Added ₹500');
    expect(posts('/wallet/topup/start')).toHaveLength(1);
  });
  test('a double tap on Add makes one top-up, not two', async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((res) => { release = res; });
    routes['POST /wallet/topup/start'] = async () => { await gate; return { status: 200, body: START }; };
    await openSheet();
    await press('₹500');
    const btn = screen.getByRole('button', { name: 'Add ₹500' });
    await fireEvent.press(btn);
    await fireEvent.press(btn);
    await act(async () => { release(); });
    await screen.findByText('Added ₹500');
    expect(posts('/wallet/topup/start')).toHaveLength(1);
    expect(posts('/wallet/topup/verify')).toHaveLength(1);
  });
});

describe('the sheet as a component', () => {
  const Sheet = () => require('@/components/AddMoneySheet').AddMoneySheet as React.ComponentType<Record<string, unknown>>; // eslint-disable-line @typescript-eslint/no-require-imports
  const open = async (props: Record<string, unknown>) => {
    const S = Sheet();
    await render(wrap(<S visible wallet={WALLET} onClose={() => {}} onAdded={() => {}} {...props} />));
    await screen.findByText('Choose an amount');
  };
  test('a suggested amount that is one of the choices is pre-selected', async () => {
    await open({ initialAmount: 200 });
    expect(screen.getByRole('button', { name: '₹200' }).props.accessibilityState.selected).toBe(true);
    expect(screen.getByRole('button', { name: 'Add ₹200' })).toBeTruthy();
  });
  test('a suggested amount that is not offered selects nothing (never an arbitrary figure)', async () => {
    await open({ initialAmount: 150 });
    expect(screen.getByRole('button', { name: 'Add money' }).props.accessibilityState.disabled).toBe(true);
    expect(screen.queryAllByRole('button', { selected: true, name: /^₹\d+$/ })).toHaveLength(0);
  });
});

describe('the source files', () => {
  const read = (p: string) => fs.readFileSync(path.join(__dirname, '..', 'src', p), 'utf8') as string;
  const sheet = read('components/AddMoneySheet.tsx');
  test('no text input, a Screen inside the Modal, translucent bars, and a Close button of at least 44pt', () => {
    expect(sheet).not.toMatch(/<TextInput/);
    expect(sheet).toMatch(/<Modal [^>]*statusBarTranslucent[^>]*navigationBarTranslucent/);
    expect(sheet).toMatch(/<Screen>/);
    expect(sheet).toMatch(/accessibilityLabel="Close"[\s\S]{0,200}minHeight: MIN_TARGET/);
  });
  test('the sheet sends no amount except the chosen one, keeps no balance of its own, and never logs', () => {
    const code = sheet.replace(/\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '');
    expect(code).not.toMatch(/console\.|AsyncStorage|SecureStore|user_id|userId/);
    expect(code).not.toMatch(/balance\s*\+|\+\s*amount|amount\s*\+/);
  });
  test('the colours: notice on butter and result on sage use ink text; the message box is coral tint with ink text (all 4.5:1 or better)', () => {
    const { contrast } = require('@/theme/contrast'); // eslint-disable-line @typescript-eslint/no-require-imports
    const { colors } = require('@/theme/tokens'); // eslint-disable-line @typescript-eslint/no-require-imports
    for (const fill of ['butter', 'sage', 'coralTint']) expect(contrast(colors.ink, colors[fill])).toBeGreaterThanOrEqual(4.5);
    expect(sheet).toMatch(/backgroundColor: colors\.butter/);
    expect(sheet).toMatch(/backgroundColor: colors\.coralTint/);
    expect(sheet).toMatch(/fill="sage"/);
    expect(sheet).not.toMatch(/colors\.accent|colors\.white/);
  });
});
