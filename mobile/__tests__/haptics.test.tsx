// Module 5 of M8.9: light haptics for add to cart, Yes/No on cards, payment success and failure.
import { Platform } from 'react-native';
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import * as ExpoHaptics from 'expo-haptics';
import { haptic, forgetHapticsForTests, MIN_GAP_MS } from '@/lib/haptics';
import { CardView } from '@/components/ChatParts';

jest.mock('expo-haptics', () => ({
  impactAsync: jest.fn(async () => {}),
  notificationAsync: jest.fn(async () => {}),
  selectionAsync: jest.fn(async () => {}),
  performAndroidHapticsAsync: jest.fn(async () => {}),
  ImpactFeedbackStyle: { Light: 'light', Medium: 'medium', Heavy: 'heavy' },
  NotificationFeedbackType: { Success: 'success', Warning: 'warning', Error: 'error' },
  AndroidHaptics: { Confirm: 'confirm', Reject: 'reject', Context_Click: 'context-click', Virtual_Key: 'virtual-key' },
}));
const H = ExpoHaptics as jest.Mocked<typeof ExpoHaptics>;
const allCalls = (): unknown[][] => [H.impactAsync, H.notificationAsync, H.selectionAsync, H.performAndroidHapticsAsync].flatMap((f) => f.mock.calls as unknown[][]);

const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useSegments: () => ['restaurant'], // CartBar reads where it is
  useLocalSearchParams: () => ({ branchId: 'b1' }),
  useFocusEffect: (cb: () => void) => require('react').useEffect(cb, []), // eslint-disable-line @typescript-eslint/no-require-imports
}));
const mockSetPending = jest.fn();
jest.mock('@/lib/pending', () => ({ usePending: () => ({ pending: null, setPending: (p: unknown) => mockSetPending(p), clearPending: jest.fn() }) }));
let mockCart: { cart: unknown; itemCount: number; loading: boolean; add: jest.Mock; remove: jest.Mock; refresh: jest.Mock };
jest.mock('@/lib/cart', () => ({ ...jest.requireActual('@/lib/cart'), useCart: () => mockCart }));
jest.mock('@/lib/area', () => ({ useArea: () => ({ area: { area_id: 'madhapur', name: 'Madhapur' } }) }));
jest.mock('@/lib/session', () => ({ ...jest.requireActual('@/lib/session'), useSession: () => ({ request: jest.fn(), state: { status: 'signedIn' } }) }));
const mockReload = jest.fn();
const ITEM = { item_id: 'i1', name: 'Idli', price: 70, is_veg: true, spice_level: 0, serves: 1, category: 'tiffin', course: 'main' };
jest.mock('@/lib/browse', () => ({
  useLoad: (path: string) => ({
    reload: mockReload,
    status: 'ok',
    data: path.endsWith('/menu')
      ? { status: 'ok', items: [ITEM] }
      : { status: 'ok', restaurant: { name: 'Udupi Vihar', cuisines: [], veg_only: true, is_chain: false }, branch: { branch_id: 'b1', label: 'Madhapur', area: 'Madhapur', street: null }, other_branches: [], free_delivery_from: 499, max_delivery_km: 8 },
  }),
}));
let mockPay: jest.Mock;
jest.mock('@/lib/payments', () => ({
  ...jest.requireActual('@/lib/payments'),
  startPayment: async () => ({ ok: true, start: { razorpay_order_id: 'o1', amount_rupees: 417, gateway: 'sim', cart_id: 'c1', quote_id: 'q1' } }),
}));
jest.mock('@/lib/cardPayments', () => ({
  ...jest.requireActual('@/lib/cardPayments'),
  payAndVerify: (...a: unknown[]) => mockPay(...a),
}));

const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>{ui}</SafeAreaProvider>
);
const setOS = (os: string) => Object.defineProperty(Platform, 'OS', { value: os, configurable: true });
const realOS = Platform.OS;

beforeAll(async () => {
  mockCart = { cart: null, itemCount: 0, loading: false, add: jest.fn(), remove: jest.fn(), refresh: jest.fn(async () => {}) };
  require('@/app/restaurant/[branchId]'); // eslint-disable-line @typescript-eslint/no-require-imports
  require('@/app/payment'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);
beforeEach(() => {
  jest.clearAllMocks();
  forgetHapticsForTests();
  setOS('ios');
  mockCart = { cart: { status: 'ok', cart_status: 'confirmed', cart_id: 'c1', grand_total: 417, branches: [], unavailable: [] }, itemCount: 0, loading: false, add: jest.fn(), remove: jest.fn(), refresh: jest.fn(async () => {}) };
});
afterAll(() => setOS(realOS));

describe('the haptics helper', () => {
  test('iOS: light impact for add and yes, selection for no, system success and error notifications', () => {
    haptic('add', 1000);
    expect(H.impactAsync).toHaveBeenLastCalledWith('light');
    haptic('yes', 2000);
    expect(H.impactAsync).toHaveBeenCalledTimes(2);
    haptic('no', 3000);
    expect(H.selectionAsync).toHaveBeenCalledTimes(1);
    haptic('success', 4000);
    expect(H.notificationAsync).toHaveBeenLastCalledWith('success');
    haptic('failure', 5000);
    expect(H.notificationAsync).toHaveBeenLastCalledWith('error');
  });
  test('Android: only the view-based haptics, which the phones touch-feedback setting controls; never the raw vibrator calls', () => {
    setOS('android');
    (['add', 'yes', 'no', 'success', 'failure'] as const).forEach((k, i) => haptic(k, 1000 * (i + 1)));
    expect(H.performAndroidHapticsAsync.mock.calls.map((c) => c[0])).toEqual(['context-click', 'confirm', 'virtual-key', 'confirm', 'reject']);
    expect(H.impactAsync).not.toHaveBeenCalled();
    expect(H.notificationAsync).not.toHaveBeenCalled();
    expect(H.selectionAsync).not.toHaveBeenCalled();
  });
  test('web does nothing', () => {
    setOS('web');
    haptic('success', 1000);
    expect(allCalls()).toHaveLength(0);
  });
  test('two haptics inside the minimum gap are one moment; one after the gap plays', () => {
    haptic('add', 1000);
    haptic('yes', 1000 + MIN_GAP_MS - 1);
    expect(allCalls()).toHaveLength(1);
    haptic('yes', 1000 + MIN_GAP_MS);
    expect(allCalls()).toHaveLength(2);
  });
  test('a failing haptics engine (throwing or rejecting) never breaks the caller', async () => {
    H.impactAsync.mockImplementationOnce(() => {
      throw new Error('no engine');
    });
    expect(() => haptic('add', 1000)).not.toThrow();
    H.impactAsync.mockImplementationOnce(() => Promise.reject(new Error('rejected')));
    expect(() => haptic('add', 2000)).not.toThrow();
    await act(async () => {});
  });
});

describe('the Yes and No buttons on a card', () => {
  const card = { kind: 'delivery', card_id: 'c', area: 'Madhapur' } as never;
  test('Yes gives one light haptic and still sends exactly "Yes"; No sends exactly "No"', async () => {
    const onAnswer = jest.fn();
    await render(<CardView card={card} cardText="t" active onAnswer={onAnswer} />);
    await fireEvent.press(screen.getByLabelText(/^Yes\./));
    expect(onAnswer).toHaveBeenLastCalledWith('Yes');
    expect(H.impactAsync).toHaveBeenCalledTimes(1);
    forgetHapticsForTests();
    await fireEvent.press(screen.getByLabelText(/^No\./));
    expect(onAnswer).toHaveBeenLastCalledWith('No');
    expect(H.selectionAsync).toHaveBeenCalledTimes(1);
  });
  test('a card that has passed has no buttons and so no haptics', async () => {
    await render(<CardView card={card} cardText="t" active={false} onAnswer={jest.fn()} />);
    expect(screen.queryByLabelText(/^Yes\./)).toBeNull();
    expect(allCalls()).toHaveLength(0);
  });
});

describe('add to cart on the menu', () => {
  const open = async () => {
    const Page = require('@/app/restaurant/[branchId]').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Page />));
    await screen.findByText('Udupi Vihar');
  };
  test('a dish that was added gives the light add haptic', async () => {
    mockCart.add.mockResolvedValue({ ok: true, message: 'Added Idli to your cart.' });
    await open();
    await fireEvent.press(screen.getByLabelText('Add Idli'));
    await act(async () => {});
    expect(H.impactAsync).toHaveBeenCalledTimes(1);
    expect(H.impactAsync).toHaveBeenCalledWith('light');
    expect(H.notificationAsync).not.toHaveBeenCalled();
  });
  test('a guest tapping Add is sent to log-in: no haptic, no message', async () => {
    mockCart.add.mockResolvedValue({ ok: false, message: 'Log in to add dishes to your cart.', needsLogin: true });
    await open();
    await fireEvent.press(screen.getByLabelText('Add Idli'));
    await act(async () => {});
    expect(mockRouter.push).toHaveBeenCalledWith('/welcome');
    // the dish is remembered, in the browsed area, to be added after login
    expect(mockSetPending).toHaveBeenCalledWith({ kind: 'add', itemId: 'i1', branchId: 'b1', name: 'Idli', area: { area_id: 'madhapur', name: 'Madhapur' } });
    expect(H.impactAsync).not.toHaveBeenCalled();
    expect(H.notificationAsync).not.toHaveBeenCalled();
  });
  test('a refused add gives the error haptic, not the add one', async () => {
    mockCart.add.mockResolvedValue({ ok: false, message: 'Too far.' });
    await open();
    await fireEvent.press(screen.getByLabelText('Add Idli'));
    await act(async () => {});
    expect(H.impactAsync).not.toHaveBeenCalled();
    expect(H.notificationAsync).toHaveBeenCalledWith('error');
  });
  test('removing a dish is silent', async () => {
    mockCart.itemCount = 1;
    mockCart.cart = { status: 'ok', grand_total: 70, unavailable: [], branches: [{ branch_id: 'b1', items: [{ item_id: 'i1', qty: 1, price: 70 }] }] };
    mockCart.remove.mockResolvedValue({ ok: true, message: 'Removed.' });
    await open();
    await fireEvent.press(screen.getByLabelText('Remove one Idli'));
    await act(async () => {});
    expect(mockCart.remove).toHaveBeenCalledTimes(1);
    expect(allCalls()).toHaveLength(0);
  });
});

describe('payment', () => {
  const open = async () => {
    const Page = require('@/app/payment').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Page />));
    return screen.findByRole('button', { name: 'Pay ₹417' });
  };
  test('a successful payment gives the success haptic', async () => {
    mockPay = jest.fn(async () => ({ kind: 'paid', orders: [{ order_id: 'x', order_number: 'DW1', restaurant: 'R', branch_label: 'B', status: 'confirmed', total: 417 }], grandTotal: 417 }));
    await fireEvent.press(await open());
    await screen.findByText(/Paid:/);
    expect(H.notificationAsync).toHaveBeenCalledTimes(1);
    expect(H.notificationAsync).toHaveBeenCalledWith('success');
  });
  test.each(['declined', 'retry', 'refund', 'error'])('a %s payment gives the error haptic and no success one', async (kind) => {
    mockPay = jest.fn(async () => ({ kind, message: 'Nothing was charged.' }));
    await fireEvent.press(await open());
    await screen.findByText('Nothing was charged.');
    expect(H.notificationAsync).toHaveBeenCalledTimes(1);
    expect(H.notificationAsync).toHaveBeenCalledWith('error');
  });
  test('opening the payment sheet and choosing a card or UPI gives no haptic', async () => {
    mockPay = jest.fn();
    await open();
    await fireEvent.press(screen.getByRole('button', { name: 'UPI' }));
    await fireEvent.press(screen.getAllByRole('radio')[0]);
    expect(screen.getAllByRole('radio').length).toBeGreaterThan(0);
    expect(allCalls()).toHaveLength(0);
  });
});
