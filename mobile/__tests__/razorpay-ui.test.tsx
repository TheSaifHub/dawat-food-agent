// v1.1 feature 6 (D-116): the Razorpay TEST checkout on the Pay screen and in Add money. Android only; the web twin renders
// nothing. The WebView is replaced by a stand-in that records its props, so the test can play Razorpay's page.
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Linking, Platform, Text } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession } from '@/lib/session';
import { CartProvider } from '@/lib/cart';
import { WALLET_LABEL } from '@/lib/wallet';
import { CHECKOUT_MESSAGES, RAZORPAY_NOTICE } from '@/lib/razorpay';

declare const __dirname: string;
const fs = require('fs'); // eslint-disable-line @typescript-eslint/no-require-imports
const path = require('path'); // eslint-disable-line @typescript-eslint/no-require-imports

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
type WebProps = {
  source: { html: string; baseUrl: string };
  originWhitelist: string[];
  onMessage: (e: { nativeEvent: { data: string } }) => void;
  onShouldStartLoadWithRequest: (r: { url: string }) => boolean;
  onOpenWindow: (e: { nativeEvent: { targetUrl: string } }) => void;
};
const mockWeb: { props: WebProps | null; mounts: number } = { props: null, mounts: 0 };
jest.mock('react-native-webview', () => {
  const React = require('react'); // eslint-disable-line @typescript-eslint/no-require-imports
  return {
    WebView: (props: WebProps) => {
      React.useEffect(() => {
        mockWeb.mounts += 1;
        return () => {
          mockWeb.props = null;
        };
      }, []);
      mockWeb.props = props;
      return null;
    },
  };
});

jest.setTimeout(30_000);
const KEY = 'rzp_' + 'test_AbCdEf123456';
const ME = { user_id: 'u1', display_name: 'Tester', is_demo: false, name_confirmed: true, account_name: 'Tester' };
const CONFIRMED = {
  status: 'ok', cart_id: 'c1', cart_status: 'confirmed', delivery: { area_id: 'madhapur', area: 'Madhapur', address_id: null, address_label: null },
  branches: [{ branch_id: 'b1', restaurant: 'Udupi Vihar', branch_label: 'Madhapur', branch_area: 'Madhapur', items: [], items_total: 360, total: 417 }],
  grand_total: 417, confirmed_total: 417, can_confirm: true, quote_id: 'q1',
};
const START = (over: Record<string, unknown> = {}) => ({ status: 'ok', gateway: 'simulated', razorpay_order_id: 'order_TEST1', amount_rupees: 417, cart_id: 'c1', quote_id: 'q1', razorpay: true, ...over });
const RZP_START = (over: Record<string, unknown> = {}) => ({ status: 'ok', gateway: 'razorpay', key_id: KEY, razorpay_order_id: 'order_Rz0001', amount: 41700, amount_rupees: 417, currency: 'INR', cart_id: 'c1', quote_id: 'q1', ...over });
const IDS = { razorpay_order_id: 'order_Rz0001', razorpay_payment_id: 'pay_Rz0001', razorpay_signature: 'b'.repeat(64) };
const PAID = { status: 'ok', payment_status: 'paid', grand_total: 417, orders: [{ order_id: 'o1', order_number: 'DW1024', restaurant: 'Udupi Vihar', branch_label: 'Madhapur', status: 'placed', total: 417 }] };
const walletBody = (over: Record<string, unknown> = {}) => ({
  status: 'ok', balance: 1000, label: WALLET_LABEL, min_topup: 100, max_topup: 5000, max_balance: 10000, topups_left_today: 5, topups_per_day: 5, transactions: [], ...over,
});

type Call = { method: string; path: string; body: Record<string, unknown> | undefined };
type Reply = { status: number; body?: unknown } | 'network';
let calls: Call[];
let routes: Record<string, (c: Call) => Reply | Promise<Reply>>;
const on = (key: string, r: Reply | ((c: Call) => Reply | Promise<Reply>)) => {
  routes[key] = typeof r === 'function' ? r : () => r;
};

beforeEach(() => {
  jest.replaceProperty(Platform, 'OS', 'android');
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tok-A');
  mockWeb.props = null;
  mockWeb.mounts = 0;
  calls = [];
  routes = {};
  on('GET /me', { status: 200, body: ME });
  on('GET /cart', { status: 200, body: CONFIRMED });
  on('POST /payments/start', { status: 200, body: START() });
  on('GET /wallet', () => ({ status: 200, body: walletBody() }));
  on('POST /payments/razorpay/start', { status: 200, body: RZP_START() });
  on('POST /payments/razorpay/verify', { status: 200, body: PAID });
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
afterEach(() => jest.restoreAllMocks());

function Probe() {
  const s = useSession();
  return <Text testID="s">{s.state.status}</Text>;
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
beforeAll(() => {
  require('@/app/payment'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);

const posts = (p: string) => calls.filter((c) => c.method === 'POST' && c.path === p);
const rzpBtn = () => screen.findByRole('button', { name: 'Pay ₹417 with Razorpay' });
const page = (m: Record<string, unknown>) => act(async () => mockWeb.props!.onMessage({ nativeEvent: { data: JSON.stringify(m) } }));
async function openCheckout() {
  await open();
  fireEvent.press(await rzpBtn());
  await waitFor(() => expect(mockWeb.props).not.toBeNull());
}

describe('who sees "Pay with Razorpay"', () => {
  test('Android, with the server flag: the button beside the wallet, and "Test payment, no real money"', async () => {
    await open();
    await rzpBtn();
    expect(screen.getByRole('button', { name: 'Pay ₹417 from test wallet' })).toBeTruthy();
    expect(screen.getByText('Razorpay test checkout')).toBeTruthy();
    expect(screen.getByText(new RegExp(`^${RAZORPAY_NOTICE}\\.`))).toBeTruthy();
  });
  test('no flag from the server (a server with the switch off): no button, nothing new is called', async () => {
    on('POST /payments/start', { status: 200, body: START({ razorpay: undefined }) });
    await open();
    await screen.findByRole('button', { name: 'Pay ₹417 from test wallet' });
    expect(screen.queryByText(/with Razorpay/)).toBeNull();
    expect(calls.filter((c) => c.path.includes('razorpay'))).toEqual([]);
  });
  test('iOS (Expo Go) never shows it, even with the flag', async () => {
    jest.replaceProperty(Platform, 'OS', 'ios');
    await open();
    await screen.findByRole('button', { name: 'Pay ₹417 from test wallet' });
    expect(screen.queryByText(/with Razorpay/)).toBeNull();
  });
  test('the web twin renders nothing and imports none of the checkout', async () => {
    const web = require('@/components/RazorpayPay.web'); // eslint-disable-line @typescript-eslint/no-require-imports
    const { toJSON } = await render(
      <>
        <web.RazorpayCartPay offered cartId="c1" amountRupees={417} disabled={false} onBusy={() => {}} onPaid={() => {}} onRefund={() => {}} />
        <web.RazorpayAddMoney wallet={walletBody({ razorpay_topup: true })} onAdded={() => {}} />
      </>,
    );
    expect(toJSON()).toBeNull();
    const src = fs.readFileSync(path.join(__dirname, '..', 'src', 'components', 'RazorpayPay.web.tsx'), 'utf8') as string;
    expect(src).not.toMatch(/^import (?!type)/m);
    expect(src).not.toMatch(/webview|lib\/razorpay|checkout\.razorpay/i);
  });
});

describe('paying for the cart', () => {
  test('opens Razorpay for the server order: the start sends {cart_id} only, the checkout shows the notice', async () => {
    await openCheckout();
    expect(posts('/payments/razorpay/start').map((c) => c.body)).toEqual([{ cart_id: 'c1' }]);
    expect(mockWeb.props!.source.html).toContain('"order_id":"order_Rz0001"');
    expect(mockWeb.props!.source.html).toContain('"amount":41700');
    expect(mockWeb.props!.originWhitelist).toEqual(['*']);
    expect(screen.getAllByText(RAZORPAY_NOTICE).length).toBeGreaterThanOrEqual(1);
  });
  test('a paid message → verify with exactly the three values → "Paid"', async () => {
    await openCheckout();
    await page({ type: 'paid', ...IDS });
    expect(await screen.findByText('Paid: ₹417')).toBeTruthy();
    expect(posts('/payments/razorpay/verify').map((c) => c.body)).toEqual([IDS]);
    expect(screen.getByText(/Paid with Razorpay in test mode. Test payment, no real money moved./)).toBeTruthy();
    expect(posts('/payments/wallet')).toEqual([]);
  });
  test.each([
    ['closed', { type: 'closed' }, CHECKOUT_MESSAGES.closed],
    ['failed', { type: 'failed', razorpay_order_id: 'order_Rz0001' }, CHECKOUT_MESSAGES.failed],
    ['not loaded', { type: 'load_failed' }, CHECKOUT_MESSAGES.load_failed],
    ['another order', { type: 'paid', ...IDS, razorpay_order_id: 'order_Other1' }, CHECKOUT_MESSAGES.error],
    ['a bad signature shape', { type: 'paid', ...IDS, razorpay_signature: 'x' }, CHECKOUT_MESSAGES.error],
  ])('%s: a clear message, nothing is verified, nothing is paid', async (_n, m, words) => {
    await openCheckout();
    await page(m);
    expect(await screen.findByText(words)).toBeTruthy();
    expect(posts('/payments/razorpay/verify')).toEqual([]);
    expect(screen.queryByText('Paid: ₹417')).toBeNull();
    expect(mockWeb.props).toBeNull(); // the checkout closed
  });
  test('Close in the checkout = cancelled, nothing charged', async () => {
    await openCheckout();
    fireEvent.press(screen.getByRole('button', { name: 'Close the checkout' }));
    expect(await screen.findByText(CHECKOUT_MESSAGES.closed)).toBeTruthy();
    expect(posts('/payments/razorpay/verify')).toEqual([]);
  });
  test('a second message after the first is ignored (one outcome per checkout)', async () => {
    await openCheckout();
    const props = mockWeb.props!;
    await act(async () => {
      props.onMessage({ nativeEvent: { data: JSON.stringify({ type: 'closed' }) } });
      props.onMessage({ nativeEvent: { data: JSON.stringify({ type: 'paid', ...IDS }) } });
    });
    expect(await screen.findByText(CHECKOUT_MESSAGES.closed)).toBeTruthy();
    expect(posts('/payments/razorpay/verify')).toEqual([]);
  });
  test('the server says the payment did not match: nothing is paid, the server’s status in the app’s words', async () => {
    on('POST /payments/razorpay/verify', { status: 422, body: { status: 'payment_mismatch', message: 'TOOL TEXT' } });
    await openCheckout();
    await page({ type: 'paid', ...IDS });
    expect(await screen.findByText(/didn't match, so nothing was marked paid/)).toBeTruthy();
    expect(screen.queryByText('Paid: ₹417')).toBeNull();
    expect(screen.queryByText(/TOOL TEXT/)).toBeNull();
  });
  test('still being confirmed: "Check again" sends the same three values, then Paid', async () => {
    let n = 0;
    on('POST /payments/razorpay/verify', () => (++n === 1 ? { status: 409, body: { status: 'payment_pending' } } : { status: 200, body: PAID }));
    await openCheckout();
    await page({ type: 'paid', ...IDS });
    fireEvent.press(await screen.findByRole('button', { name: 'Check again' }));
    expect(await screen.findByText('Paid: ₹417')).toBeTruthy();
    expect(posts('/payments/razorpay/verify').map((c) => c.body)).toEqual([IDS, IDS]);
    expect(posts('/payments/razorpay/start')).toHaveLength(1); // no second payment was opened
  });
  test('two taps in the same instant (before the screen can redraw) open one Razorpay order', async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((res) => {
      release = res;
    });
    on('POST /payments/razorpay/start', async () => {
      await gate;
      return { status: 200, body: RZP_START() };
    });
    await open();
    // The Pressable's own click handler twice inside ONE act: both run before the screen can redraw (as in wallet-pay.test).
    const click = (await rzpBtn()).props.onClick as () => void;
    await act(async () => {
      click();
      click();
    });
    await act(async () => {
      release();
    });
    await waitFor(() => expect(mockWeb.props).not.toBeNull());
    expect(posts('/payments/razorpay/start')).toHaveLength(1);
  });
  test('the Razorpay order is for another amount than shown: the checkout never opens', async () => {
    on('POST /payments/razorpay/start', { status: 200, body: RZP_START({ amount: 41800, amount_rupees: 418 }) });
    await open();
    fireEvent.press(await rzpBtn());
    expect(await screen.findByText(/The amount to pay changed/)).toBeTruthy();
    expect(mockWeb.mounts).toBe(0);
    expect(screen.getByRole('button', { name: 'Back to cart' })).toBeTruthy();
  });
  test('a live key from a server never opens the checkout', async () => {
    on('POST /payments/razorpay/start', { status: 200, body: RZP_START({ key_id: 'rzp_' + 'live_AbCdEf123456' }) });
    await open();
    fireEvent.press(await rzpBtn());
    expect(await screen.findByText(/not available right now. Nothing was charged/)).toBeTruthy();
    expect(mockWeb.mounts).toBe(0);
  });
  test('the cart changed while paying: no order, the refund message and "Back to cart"', async () => {
    on('POST /payments/razorpay/verify', { status: 409, body: { status: 'needs_refund', amount: 417, refunded_to_wallet: true, balance: 1417 } });
    await openCheckout();
    await page({ type: 'paid', ...IDS });
    expect(await screen.findByText(/no order was placed. The ₹417 was added to your test wallet \(now ₹1417\)/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Back to cart' })).toBeTruthy();
  });
});

describe('where the checkout may go', () => {
  test('Razorpay loads, anything else is blocked, a UPI link goes to the UPI app', async () => {
    const openURL = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
    await openCheckout();
    const go = mockWeb.props!.onShouldStartLoadWithRequest;
    expect(go({ url: 'https://api.razorpay.com/v1/x' })).toBe(true);
    expect(go({ url: 'https://evil.test/' })).toBe(false);
    expect(go({ url: 'tel:123' })).toBe(false);
    expect(openURL).not.toHaveBeenCalled();
    expect(go({ url: 'upi://pay?pa=x@y' })).toBe(false);
    expect(go({ url: 'intent://pay?pa=x#Intent;scheme=upi;package=com.x;end' })).toBe(false);
    expect(openURL.mock.calls.map((c) => c[0])).toEqual(['upi://pay?pa=x@y', 'upi://pay?pa=x']);
    mockWeb.props!.onOpenWindow({ nativeEvent: { targetUrl: 'https://evil.test/popup' } });
    expect(openURL).toHaveBeenCalledTimes(2);
  });
  test('no UPI app: a clear message, the checkout stays open', async () => {
    jest.spyOn(Linking, 'openURL').mockRejectedValue(new Error('no app'));
    await openCheckout();
    await act(async () => {
      void mockWeb.props!.onShouldStartLoadWithRequest({ url: 'upi://pay?pa=x@y' });
    });
    expect(await screen.findByText(CHECKOUT_MESSAGES.no_app)).toBeTruthy();
    expect(mockWeb.props).not.toBeNull();
  });
});

describe('Add money with Razorpay (wallet short on the Pay screen)', () => {
  beforeEach(() => {
    on('GET /wallet', () => ({ status: 200, body: walletBody({ balance: 100, razorpay_topup: true }) }));
    on('POST /wallet/razorpay/start', (c) => ({ status: 200, body: RZP_START({ razorpay_order_id: 'order_Top01', amount: (c.body!.amount as number) * 100, amount_rupees: c.body!.amount }) }));
    on('POST /wallet/razorpay/verify', { status: 200, body: { status: 'ok', amount: 500, balance: 600 } });
  });
  test('a fixed amount, {amount} only to start, the three values only to verify, the server’s balance shown', async () => {
    await open();
    fireEvent.press(await screen.findByRole('button', { name: 'Add money with Razorpay' }));
    fireEvent.press(await screen.findByRole('button', { name: '₹500' }));
    fireEvent.press(await screen.findByRole('button', { name: 'Pay ₹500 with Razorpay' }));
    await waitFor(() => expect(mockWeb.props).not.toBeNull());
    expect(posts('/wallet/razorpay/start').map((c) => c.body)).toEqual([{ amount: 500 }]);
    await page({ type: 'paid', ...IDS, razorpay_order_id: 'order_Top01' });
    expect(await screen.findByText('Added ₹500')).toBeTruthy();
    expect(screen.getByText('The test wallet now has ₹600. Test payment, no real money moved.')).toBeTruthy();
    expect(posts('/wallet/razorpay/verify').map((c) => c.body)).toEqual([{ ...IDS, razorpay_order_id: 'order_Top01' }]);
    expect(posts('/wallet/topup/start')).toEqual([]);
  });
  test('the result shows the SERVER’s amount and balance, never the picked figure', async () => {
    on('POST /wallet/razorpay/verify', { status: 200, body: { status: 'already_paid', amount: 200, balance: 300 } });
    await open();
    fireEvent.press(await screen.findByRole('button', { name: 'Add money with Razorpay' }));
    fireEvent.press(await screen.findByRole('button', { name: '₹500' }));
    fireEvent.press(await screen.findByRole('button', { name: 'Pay ₹500 with Razorpay' }));
    await waitFor(() => expect(mockWeb.props).not.toBeNull());
    await page({ type: 'paid', ...IDS, razorpay_order_id: 'order_Top01' });
    expect(await screen.findByText('Added ₹200')).toBeTruthy();
    expect(screen.getByText('The test wallet now has ₹300. Test payment, no real money moved.')).toBeTruthy();
  });
  test('a top-up checkout closed: nothing added', async () => {
    await open();
    fireEvent.press(await screen.findByRole('button', { name: 'Add money with Razorpay' }));
    fireEvent.press(await screen.findByRole('button', { name: '₹500' }));
    fireEvent.press(await screen.findByRole('button', { name: 'Pay ₹500 with Razorpay' }));
    await waitFor(() => expect(mockWeb.props).not.toBeNull());
    await page({ type: 'closed' });
    expect(await screen.findByText(CHECKOUT_MESSAGES.closed)).toBeTruthy();
    expect(posts('/wallet/razorpay/verify')).toEqual([]);
    expect(screen.queryByText(/^Added/)).toBeNull();
  });
  test('without the server flag there is no Razorpay Add money', async () => {
    on('GET /wallet', () => ({ status: 200, body: walletBody({ balance: 100 }) }));
    await open();
    await screen.findByText(/which is less than ₹417/);
    expect(screen.queryByRole('button', { name: 'Add money with Razorpay' })).toBeNull();
  });
});

describe('wiring (source)', () => {
  const read = (rel: string) => fs.readFileSync(path.join(__dirname, '..', 'src', rel), 'utf8') as string;
  test('Profile offers Add money with Razorpay beside the wallet tile', () => {
    expect(read('app/(tabs)/profile.tsx')).toMatch(/<RazorpayAddMoney wallet=\{wallet\.data\} onAdded=\{\(\) => wallet\.reload\(\)\} \/>/);
  });
  test('only the checkout component uses the WebView for Razorpay; nothing calls verify except lib/razorpay.ts', () => {
    const walk = (d: string): string[] => fs.readdirSync(d, { withFileTypes: true }).flatMap((e: { isDirectory: () => boolean; name: string }) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));
    const users = walk(path.join(__dirname, '..', 'src')).filter((f) => /razorpay\/verify/.test(fs.readFileSync(f, 'utf8'))).map((f) => path.basename(f));
    expect(users).toEqual(['razorpay.ts']);
  });
});
