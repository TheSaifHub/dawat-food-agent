import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { CartProvider } from '@/lib/cart';
import { TEST_NOTICE } from '@/lib/payments';
import { WALLET_LABEL } from '@/lib/wallet';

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
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useLocalSearchParams: () => ({}),
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));

jest.setTimeout(30_000);
const KEY = 'dawat.access_token';
const ME = { user_id: 'u1', display_name: 'Tester', is_demo: false, name_confirmed: true, account_name: 'Tester' };
const CONFIRMED = {
  status: 'ok',
  cart_id: 'c1',
  cart_status: 'confirmed',
  delivery: { area_id: 'madhapur', area: 'Madhapur', address_id: null, address_label: null },
  branches: [{ branch_id: 'b1', restaurant: 'Udupi Vihar', branch_label: 'Madhapur', branch_area: 'Madhapur', items: [], items_total: 360, total: 408 }],
  grand_total: 408,
  confirmed_total: 408,
  can_confirm: true,
  quote_id: 'q1',
};
const START = { status: 'ok', gateway: 'simulated', razorpay_order_id: 'order_TEST1', amount_rupees: 417, cart_id: 'c1', quote_id: 'q1' }; // 417 on purpose: not the cart's 408
const walletBody = (over: Record<string, unknown> = {}) => ({
  status: 'ok', balance: 1000, label: WALLET_LABEL, min_topup: 100, max_topup: 5000, max_balance: 10000, topups_left_today: 5, topups_per_day: 5, transactions: [], ...over,
});
const WALLET_PAID = {
  status: 'ok', payment_status: 'paid', payment_method: 'wallet', grand_total: 417, balance: 600,
  orders: [{ order_id: 'o1', order_number: 'DW1024', restaurant: 'Udupi Vihar', branch_label: 'Madhapur', status: 'placed', total: 417 }],
};
const SIM_OK = { status: 'ok', razorpay_order_id: 'order_TEST1', razorpay_payment_id: 'pay_TEST_abc', razorpay_signature: 'f'.repeat(64) };
const VERIFIED = {
  status: 'ok',
  payment_status: 'paid',
  grand_total: 417,
  orders: [{ order_id: 'o1', order_number: 'DW1024', restaurant: 'Udupi Vihar', branch_label: 'Madhapur', status: 'placed', total: 417 }],
};

type Call = { method: string; path: string; body: Record<string, unknown> | undefined };
type Reply = { status: number; body?: unknown } | 'network';
let calls: Call[];
let routes: Record<string, (c: Call) => Reply | Promise<Reply>>;
const on = (key: string, r: Reply | ((c: Call) => Reply | Promise<Reply>)) => {
  routes[key] = typeof r === 'function' ? r : () => r;
};

beforeEach(() => {
  mockStore.clear();
  mockStore.set(KEY, 'tok-A');
  calls = [];
  Object.values(mockRouter).forEach((f) => typeof f === 'function' && 'mockClear' in f && (f as jest.Mock).mockClear());
  routes = {};
  on('GET /me', { status: 200, body: ME });
  on('GET /cart', { status: 200, body: CONFIRMED });
  on('POST /payments/start', { status: 200, body: START });
  on('POST /payments/simulate', { status: 200, body: SIM_OK });
  on('POST /payments/verify', { status: 200, body: VERIFIED });
  on('GET /wallet', () => ({ status: 200, body: walletBody() }));
  on('POST /payments/wallet', { status: 200, body: WALLET_PAID });
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '');
    const c: Call = { method: init.method ?? 'GET', path: p, body: init.body ? JSON.parse(init.body as string) : undefined };
    calls.push(c);
    const h = routes[`${c.method} ${p.split('?')[0]}`];
    if (!h) throw new TypeError('Network request failed');
    const r = await h(c);
    if (r === 'network') throw new TypeError('Network request failed');
    return { ok: r.status < 300, status: r.status, text: async () => (r.body === undefined ? '' : JSON.stringify(r.body)) };
  });
});

let sessionApi: Session;
function Probe() {
  sessionApi = useSession();
  return <Text testID="s">{sessionApi.state.status}</Text>;
}
async function open() {
  const PaymentScreen = require('@/app/payment').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
  await render(
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <SessionProvider>
        <CartProvider>
          <Probe />
          <PaymentScreen />
        </CartProvider>
      </SessionProvider>
    </SafeAreaProvider>,
  );
}
const posts = (p: string) => calls.filter((c) => c.method === 'POST' && c.path === p);
const ready = async () => screen.findByRole('button', { name: 'Pay ₹417' });
const press = async (name: string | RegExp, role: 'button' | 'radio' = 'button') => fireEvent.press(await screen.findByRole(role, { name }));

// Warm the screen's module tree here, with its own long timeout, so the compile cost never counts against the first
// test's limit on a busy machine (Session 34).
beforeAll(() => {
  require('@/app/payment'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);


const walletBtn = () => screen.findByRole('button', { name: 'Pay ₹417 from test wallet' });
const gets = (p: string) => calls.filter((c) => c.method === 'GET' && c.path.split('?')[0] === p);

describe('the wallet beside the card', () => {
  test('shows the server balance, the test-money label, a wallet Pay button, and the card path still there', async () => {
    await open();
    await walletBtn();
    expect(screen.getByText('Balance ₹1000')).toBeTruthy();
    expect(screen.getAllByText(WALLET_LABEL).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole('button', { name: 'Pay ₹417' })).toBeTruthy(); // the card Pay button is unchanged
    expect(screen.getByText('Pay by card or UPI')).toBeTruthy();
    expect(screen.getAllByText(TEST_NOTICE).length).toBeGreaterThanOrEqual(2);
  });
  test('reads GET /wallet only; nothing is sent until a Pay button is tapped', async () => {
    await open();
    await walletBtn();
    expect(calls.filter((c) => c.method !== 'GET' && !c.path.startsWith('/payments/start'))).toEqual([]);
  });
  test('tapping Pay from test wallet sends {cart_id, quote_id} and NOTHING else, and never the card route', async () => {
    await open();
    await press('Pay ₹417 from test wallet');
    expect(await screen.findByText('Paid: ₹417')).toBeTruthy();
    expect(posts('/payments/wallet').map((c) => c.body)).toEqual([{ cart_id: 'c1', quote_id: 'q1' }]);
    expect(posts('/payments/simulate')).toHaveLength(0);
    expect(posts('/payments/verify')).toHaveLength(0);
  });
  test('the paid screen shows the SERVER total and balance (never old balance minus total), and a Track button', async () => {
    await open();
    await press('Pay ₹417 from test wallet');
    expect(await screen.findByText('Paid: ₹417')).toBeTruthy();
    expect(screen.getByText(/Paid from the test wallet, which now has ₹600\. Test money: no real money moved\./)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Track DW1024' })).toBeTruthy();
    expect(screen.queryByText(/₹1000/)).toBeNull();
    expect(gets('/cart').length).toBeGreaterThanOrEqual(2); // the cart is read again: the server emptied it
  });
  test('a repeat (already_placed) is shown as paid with the same order', async () => {
    on('POST /payments/wallet', { status: 200, body: { ...WALLET_PAID, status: 'already_placed' } });
    await open();
    await press('Pay ₹417 from test wallet');
    expect(await screen.findByText('Paid: ₹417')).toBeTruthy();
  });
  test('when the wallet shows less than the total there is no wallet Pay button: it says so and offers Add money; the card path stays', async () => {
    on('GET /wallet', () => ({ status: 200, body: walletBody({ balance: 300 }) }));
    await open();
    await ready();
    expect(await screen.findByText('The test wallet has ₹300, which is less than ₹417.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /from test wallet/ })).toBeNull();
    expect(screen.getByRole('button', { name: 'Add money' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Pay ₹417' })).toBeTruthy();
    expect(posts('/payments/wallet')).toHaveLength(0);
  });
  test('a balance exactly equal to the total is enough (the button is there)', async () => {
    on('GET /wallet', () => ({ status: 200, body: walletBody({ balance: 417 }) }));
    await open();
    await walletBtn();
    expect(screen.queryByText(/is less than/)).toBeNull();
  });
  test('a balance one rupee short is not enough', async () => {
    on('GET /wallet', () => ({ status: 200, body: walletBody({ balance: 416 }) }));
    await open();
    expect(await screen.findByText('The test wallet has ₹416, which is less than ₹417.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /from test wallet/ })).toBeNull();
  });
  test('add money from the payment screen, then the wallet Pay button appears and pays', async () => {
    let balance = 300;
    on('GET /wallet', () => ({ status: 200, body: walletBody({ balance }) }));
    on('POST /wallet/topup/start', { status: 200, body: { status: 'ok', razorpay_order_id: 'order_T1', amount_rupees: 200, gateway: 'simulated' } });
    on('POST /wallet/topup/simulate', { status: 200, body: { status: 'ok', razorpay_order_id: 'order_T1', razorpay_payment_id: 'pay_T1', razorpay_signature: 'f'.repeat(64) } });
    on('POST /wallet/topup/verify', () => { balance = 500; return { status: 200, body: { status: 'ok', amount: 200, balance: 500 } }; });
    await open();
    await press('Add money');
    await press('₹200');
    await press('Add ₹200');
    await screen.findByText('Added ₹200');
    await press('Done');
    await press('Pay ₹417 from test wallet');
    expect(await screen.findByText('Paid: ₹417')).toBeTruthy();
  });
  test('the server can still say "short" (a race): its numbers are shown, nothing is claimed as paid, and the suggested top-up is pre-selected', async () => {
    let short = false;
    on('GET /wallet', () => ({ status: 200, body: walletBody({ balance: short ? 300 : 1000 }) }));
    on('POST /payments/wallet', () => { short = true; return { status: 409, body: { status: 'insufficient_balance', balance: 300, total: 417, shortfall: 117, suggested_topup: 200 } }; });
    await open();
    await press('Pay ₹417 from test wallet');
    expect(await screen.findByText('The test wallet has ₹300, which is ₹117 short. Nothing was charged and nothing was ordered.')).toBeTruthy();
    expect(screen.queryByText(/^Paid/)).toBeNull();
    await press('Add ₹200 to the test wallet');
    await screen.findByText('Choose an amount');
    expect(screen.getByRole('button', { name: '₹200' }).props.accessibilityState.selected).toBe(true);
  });
  test('a changed cart sends the user back to the cart and charges nothing', async () => {
    on('POST /payments/wallet', { status: 409, body: { status: 'stale_quote' } });
    await open();
    await press('Pay ₹417 from test wallet');
    expect(await screen.findByText(/Your cart changed/)).toBeTruthy();
    await press('Back to cart');
    expect(mockRouter.replace).toHaveBeenCalledWith('/cart');
    expect(screen.queryByText(/^Paid/)).toBeNull();
  });
  test('no answer: it says to check Orders and never shows the paid screen', async () => {
    on('POST /payments/wallet', 'network');
    await open();
    await press('Pay ₹417 from test wallet');
    expect(await screen.findByText(/Check Orders before trying again/)).toBeTruthy();
    expect(screen.queryByText(/^Paid/)).toBeNull();
  });
  test('an unreachable wallet never blocks the card: a note, and the card Pay button works', async () => {
    on('GET /wallet', 'network');
    await open();
    await ready();
    expect(await screen.findByText(/test wallet is not available right now/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: /from test wallet/ })).toBeNull();
    await press('Pay ₹417');
    expect(await screen.findByText('Paid: ₹417')).toBeTruthy();
  });
  test('a malformed wallet answer is "not available", never a zero balance', async () => {
    on('GET /wallet', { status: 200, body: { status: 'ok', balance: 'lots' } });
    await open();
    await ready();
    expect(await screen.findByText(/test wallet is not available right now/)).toBeTruthy();
    expect(screen.queryByText(/Balance/)).toBeNull();
  });
  test('while one payment is running every Pay button is disabled, and two taps in the same instant make one payment', async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((res) => { release = res; });
    on('POST /payments/wallet', async () => { await gate; return { status: 200, body: WALLET_PAID }; });
    await open();
    const btn = await walletBtn();
    const click = btn.props.onClick as () => void;
    await act(async () => { click(); click(); });
    expect(screen.getByRole('button', { name: 'Pay ₹417' }).props.accessibilityState.disabled).toBe(true);
    expect(screen.getByRole('button', { name: 'Simulate failed payment' }).props.accessibilityState.disabled).toBe(true);
    await act(async () => { release(); });
    await screen.findByText('Paid: ₹417');
    expect(posts('/payments/wallet')).toHaveLength(1);
  });
  test('a failed card payment leaves the wallet untouched (no wallet call at all)', async () => {
    on('POST /payments/simulate', { status: 402, body: { status: 'payment_failed' } });
    await open();
    await press('Simulate failed payment');
    expect(await screen.findByText(/didn't go through/)).toBeTruthy();
    expect(posts('/payments/wallet')).toHaveLength(0);
  });
});

describe('the chat payment note', () => {
  const Note = () => require('@/components/ChatParts').PaymentNote as React.ComponentType<Record<string, unknown>>; // eslint-disable-line @typescript-eslint/no-require-imports
  const show = async (wallet: unknown, onPay = jest.fn()) => {
    const N = Note();
    await render(<N total={408} onPay={onPay} wallet={wallet} />);
    return onPay;
  };
  test('says the server numbers when the wallet covers it; the button still only opens the payment screen', async () => {
    const onPay = await show({ balance: 1000, covers: true, shortfall: 0 });
    expect(screen.getByText(/Your test wallet has ₹1000, enough for this order\./)).toBeTruthy();
    expect(screen.getByText(new RegExp(WALLET_LABEL.replace(/\./g, '\\.')))).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Pay ₹408' }));
    expect(onPay).toHaveBeenCalledTimes(1);
    expect(calls).toEqual([]); // the note itself makes no request
  });
  test('says how short it is, from the server, when the wallet does not cover it', async () => {
    await show({ balance: 300, covers: false, shortfall: 120 });
    expect(screen.getByText(/Your test wallet has ₹300, which is ₹120 short\./)).toBeTruthy();
  });
  test('no wallet in the reply (older server, or none): the note is exactly as before', async () => {
    await show(null);
    expect(screen.queryByText(/test wallet/i)).toBeNull();
    expect(screen.getByRole('button', { name: 'Pay ₹408' })).toBeTruthy();
  });
});

describe('the source files', () => {
  const read = (p: string) => fs.readFileSync(path.join(__dirname, '..', 'src', p), 'utf8') as string;
  const code = (p: string) => read(p).replace(/\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '');
  test('no money is worked out in the payment screen or the wallet code: no subtracting, adding or summing', () => {
    const pay = code('app/payment.tsx');
    expect(pay).not.toMatch(/balance\s*[-+]|[-+]\s*balance|amount_rupees\s*[-+]|[-+]\s*amount_rupees|shortfall\s*=|\.reduce\(/);
    // the ONLY arithmetic in lib/wallet.ts is the room check that decides which fixed top-up chips to show (the server checks it again)
    const sums = code('lib/wallet.ts').split('\n').filter((l) => /balance\s*[-+]\s|[-+]\s*balance|\.reduce\(/.test(l));
    expect(sums).toHaveLength(1);
    expect(sums[0]).toMatch(/w\.balance \+ a <= w\.max_balance/);
  });
  test('the chat files still never touch a payment route (the note only opens the payment screen)', () => {
    for (const f of ['lib/chat-context.tsx', 'lib/chat.ts', 'components/ChatParts.tsx', 'app/(tabs)/chat.tsx']) expect(code(f)).not.toMatch(/['"`]\/(orders|payments|wallet|cart\/confirm)/);
    expect(code('components/ChatParts.tsx')).not.toMatch(/payFromWallet|useSession/);
  });
  test('the wallet card is on a white card: ink and muted text only', () => {
    const { contrast } = require('@/theme/contrast'); // eslint-disable-line @typescript-eslint/no-require-imports
    const { colors } = require('@/theme/tokens'); // eslint-disable-line @typescript-eslint/no-require-imports
    expect(contrast(colors.ink, colors.card)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(colors.muted, colors.card)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(colors.ink, colors.sage)).toBeGreaterThanOrEqual(4.5);
    const pay = read('app/payment.tsx').replace(/\r\n/g, '\n');
    const wallet = pay.slice(pay.indexOf("{wallet.s === 'ok' ? (\n        <Card>"), pay.indexOf("{wallet.s === 'unavailable'"));
    expect(wallet.length).toBeGreaterThan(300); // the slice really found the wallet card (an empty slice would pass silently)
    const used = [...wallet.matchAll(/color=\{colors\.(\w+)\}/g)].map((m) => m[1]);
    expect(used.length).toBeGreaterThanOrEqual(1);
    expect(used.every((c) => c === 'muted')).toBe(true);
    const note = read('components/ChatParts.tsx').replace(/\r\n/g, '\n');
    const pn = note.slice(note.indexOf('export function PaymentNote'));
    const pnBody = pn.slice(0, pn.indexOf('\n}\n'));
    expect(pnBody.length).toBeGreaterThan(300);
    expect(pnBody).not.toMatch(/colors\.(muted|accent|white)/); // ink text on sage; muted is never used on sage
  });
});
