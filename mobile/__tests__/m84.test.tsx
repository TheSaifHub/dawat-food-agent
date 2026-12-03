// Module 4 of M8.9: the cart bar, the toast, and pull to refresh.
import { Text } from 'react-native';
import { act, fireEvent, render, screen, within } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { cartBarText, CartBar } from '@/components/CartBar';
import { Toast, useToast, TOAST_BAD_MS, TOAST_OK_MS } from '@/components/Toast';
import { Screen } from '@/components/Screen';
import { usePullRefresh } from '@/lib/pull';

const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true };
let mockSegments: string[] = ['(tabs)']; // where the bar is: inside the tabs, or on a screen above them
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useSegments: () => mockSegments,
  useLocalSearchParams: () => ({ branchId: 'b1' }),
  useFocusEffect: (cb: () => void) => require('react').useEffect(cb, []), // eslint-disable-line @typescript-eslint/no-require-imports
}));

let mockCart: { cart: unknown; itemCount: number; add: jest.Mock; remove: jest.Mock; refresh: jest.Mock };
jest.mock('@/lib/cart', () => ({
  ...jest.requireActual('@/lib/cart'),
  useCart: () => mockCart,
}));
jest.mock('@/lib/area', () => ({ useArea: () => ({ area: { area_id: 'madhapur', name: 'Madhapur' } }) }));
let mockLoads: Record<string, unknown>;
const mockReload = jest.fn();
jest.mock('@/lib/browse', () => ({
  useLoad: (path: string) => ({ ...(path.endsWith('/menu') ? (mockLoads.menu as object) : (mockLoads.info as object)), reload: mockReload }),
}));

const ITEM = { item_id: 'i1', name: 'Idli', price: 70, is_veg: true, spice_level: 0, serves: 1, category: 'tiffin', course: 'main' };
const CARTOK = (over: object = {}) => ({ status: 'ok', grand_total: 4242, branches: [], unavailable: [], ...over });
const freshCart = () => ({ cart: null, itemCount: 0, add: jest.fn(), remove: jest.fn(), refresh: jest.fn(async () => {}) });
jest.mock('@/lib/pending', () => ({ usePending: () => ({ pending: null, setPending: jest.fn(), clearPending: jest.fn() }) }));

const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>{ui}</SafeAreaProvider>
);

beforeAll(async () => {
  mockCart = freshCart();
  await render(wrap(<CartBar />)); // module warm-up (M8.1)
  require('@/app/restaurant/[branchId]'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);
beforeEach(() => {
  jest.clearAllMocks();
  mockSegments = ['(tabs)'];
  mockCart = freshCart();
  mockLoads = {
    info: {
      status: 'ok',
      data: {
        status: 'ok',
        restaurant: { name: 'Udupi Vihar', cuisines: ['South Indian'], veg_only: true, is_chain: false },
        branch: { branch_id: 'b1', label: 'Madhapur', area: 'Madhapur', street: null },
        other_branches: [],
        free_delivery_from: 499,
        max_delivery_km: 8,
      },
    },
    menu: { status: 'ok', data: { status: 'ok', items: [ITEM] } },
  };
});

describe('the cart bar text', () => {
  test('shows the item count and the server total, as it came', () => {
    expect(cartBarText(2, 4242)).toBe('View cart · 2 items · ₹4242');
    expect(cartBarText(1, 70)).toBe('View cart · 1 item · ₹70');
  });
  test('with no usable server total there is no price at all', () => {
    expect(cartBarText(2, null)).toBe('View cart · 2 items');
    expect(cartBarText(2, undefined)).toBe('View cart · 2 items');
    expect(cartBarText(2, 0)).toBe('View cart · 2 items');
  });
});

describe('CartBar', () => {
  test('is not there for an empty cart', async () => {
    await render(wrap(<CartBar />));
    expect(screen.queryByText(/View cart/)).toBeNull();
  });
  test('shows the server total (not one the app adds up) and opens the cart', async () => {
    mockCart.itemCount = 2;
    mockCart.cart = CARTOK({ branches: [{ items_total: 1, items: [{ price: 1, qty: 1 }] }] });
    await render(wrap(<CartBar />));
    await fireEvent.press(screen.getByText('View cart · 2 items · ₹4242'));
    expect(mockRouter.navigate).toHaveBeenCalledWith('/cart'); // on a tab screen: switch tab
    expect(mockRouter.dismissTo).not.toHaveBeenCalled();
  });
  test('on a screen above the tabs (menu, list) it pops down to the tabs and shows the Cart tab; it never pushes a second tabs screen', async () => {
    mockSegments = ['restaurant', '[branchId]'];
    mockCart.itemCount = 2;
    mockCart.cart = CARTOK();
    await render(wrap(<CartBar />));
    await fireEvent.press(screen.getByText('View cart · 2 items · ₹4242'));
    expect(mockRouter.dismissTo).toHaveBeenCalledWith('/(tabs)/cart');
    expect(mockRouter.navigate).not.toHaveBeenCalled();
    expect(mockRouter.push).not.toHaveBeenCalled();
  });
  test('says no price when some dishes cannot be ordered (the server total leaves them out)', async () => {
    mockCart.itemCount = 3;
    mockCart.cart = CARTOK({ unavailable: [{ item_id: 'x', qty: 1 }] });
    await render(wrap(<CartBar />));
    expect(screen.getByText('View cart · 3 items')).toBeTruthy();
  });
  test('says no price when the cart is not in a priced state', async () => {
    mockCart.itemCount = 1;
    mockCart.cart = CARTOK({ status: 'needs_delivery_area', grand_total: 500 });
    await render(wrap(<CartBar />));
    expect(screen.getByText('View cart · 1 item')).toBeTruthy();
  });
  test('reads out rupees, not a symbol', async () => {
    mockCart.itemCount = 2;
    mockCart.cart = CARTOK();
    await render(wrap(<CartBar />));
    expect(screen.getByLabelText('View cart, 2 items, rupees 4242')).toBeTruthy();
  });
});

describe('Toast', () => {
  function Host({ text, bad }: { text: string; bad?: boolean }) {
    const t = useToast();
    return (
      <>
        <Text onPress={() => t.show(text, bad)}>go</Text>
        <Text onPress={() => t.show('second')}>go2</Text>
        <Toast toast={t.toast} onHide={t.hide} />
      </>
    );
  }
  beforeEach(() => jest.useFakeTimers());
  afterEach(() => {
    jest.restoreAllMocks();
    jest.useRealTimers();
  });

  test('good news goes away by itself after 2.5 s, not before', async () => {
    await render(<Host text="Added Idli to your cart." />);
    await fireEvent.press(screen.getByText('go'));
    expect(screen.getByText('Added Idli to your cart.')).toBeTruthy();
    await act(async () => jest.advanceTimersByTime(TOAST_OK_MS - 1));
    expect(screen.getByText('Added Idli to your cart.')).toBeTruthy();
    await act(async () => jest.advanceTimersByTime(2));
    expect(screen.queryByText('Added Idli to your cart.')).toBeNull();
  });
  test('a problem stays longer, for 6 s', async () => {
    await render(<Host text="Too far." bad />);
    await fireEvent.press(screen.getByText('go'));
    await act(async () => jest.advanceTimersByTime(TOAST_OK_MS + 100));
    expect(screen.getByText('Too far.')).toBeTruthy();
    await act(async () => jest.advanceTimersByTime(TOAST_BAD_MS));
    expect(screen.queryByText('Too far.')).toBeNull();
  });
  test('a new toast replaces the old one and restarts the clock', async () => {
    await render(<Host text="first" />);
    await fireEvent.press(screen.getByText('go'));
    await act(async () => jest.advanceTimersByTime(2000));
    await fireEvent.press(screen.getByText('go2'));
    expect(screen.queryByText('first')).toBeNull();
    await act(async () => jest.advanceTimersByTime(2000)); // 4 s since the first, 2 s since the second
    expect(screen.getByText('second')).toBeTruthy();
  });
  test('tapping it dismisses it', async () => {
    await render(<Host text="Added." />);
    await fireEvent.press(screen.getByText('go'));
    await fireEvent.press(screen.getByRole('alert'));
    expect(screen.queryByText('Added.')).toBeNull();
  });
  test('it is announced to screen readers', async () => {
    await render(<Host text="Added." />);
    await fireEvent.press(screen.getByText('go'));
    expect(screen.getByRole('alert').props.accessibilityLiveRegion).toBe('polite');
  });
  test('leaving the screen cancels the timer (nothing runs after unmount)', async () => {
    const set = jest.spyOn(globalThis, 'setTimeout');
    const clear = jest.spyOn(globalThis, 'clearTimeout');
    const r = await render(<Host text="Added." />);
    await fireEvent.press(screen.getByText('go'));
    const i = set.mock.calls.findIndex((c) => c[1] === TOAST_OK_MS);
    expect(i).toBeGreaterThanOrEqual(0); // the 2.5 s timer was started
    const handle = set.mock.results[i].value;
    expect(clear.mock.calls.some((c) => c[0] === handle)).toBe(false); // still running
    await r.unmount();
    expect(clear.mock.calls.some((c) => c[0] === handle)).toBe(true); // cancelled on leaving
  });
});

describe('usePullRefresh', () => {
  function Probe({ fn }: { fn: () => void | Promise<void> }) {
    const p = usePullRefresh(fn);
    return (
      <>
        <Text onPress={p.onRefresh}>pull</Text>
        <Text testID="state">{p.refreshing ? 'spinning' : 'idle'}</Text>
      </>
    );
  }
  beforeEach(() => jest.useFakeTimers());
  afterEach(() => jest.useRealTimers());

  test('spins for at least 600 ms even when the work is instant', async () => {
    const fn = jest.fn();
    await render(<Probe fn={fn} />);
    await fireEvent.press(screen.getByText('pull'));
    expect(fn).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('state').props.children).toBe('spinning');
    await act(async () => jest.advanceTimersByTime(599));
    expect(screen.getByTestId('state').props.children).toBe('spinning');
    await act(async () => jest.advanceTimersByTime(2));
    expect(screen.getByTestId('state').props.children).toBe('idle');
  });
  test('keeps spinning until slow work is done', async () => {
    let done!: () => void;
    const fn = jest.fn(() => new Promise<void>((r) => (done = r)));
    await render(<Probe fn={fn} />);
    await fireEvent.press(screen.getByText('pull'));
    await act(async () => jest.advanceTimersByTime(5000));
    expect(screen.getByTestId('state').props.children).toBe('spinning');
    await act(async () => done());
    await act(async () => {});
    expect(screen.getByTestId('state').props.children).toBe('idle');
  });
  test('a second pull while one is running is ignored', async () => {
    const fn = jest.fn();
    await render(<Probe fn={fn} />);
    await fireEvent.press(screen.getByText('pull'));
    await fireEvent.press(screen.getByText('pull'));
    expect(fn).toHaveBeenCalledTimes(1);
  });
  test('a refresh that fails still stops the spinner', async () => {
    const fn = jest.fn(async () => {
      throw new Error('offline');
    });
    await render(<Probe fn={fn} />);
    await fireEvent.press(screen.getByText('pull'));
    await act(async () => jest.advanceTimersByTime(700));
    expect(screen.getByTestId('state').props.children).toBe('idle');
  });
  test('after it finishes, a new pull works again', async () => {
    const fn = jest.fn();
    await render(<Probe fn={fn} />);
    await fireEvent.press(screen.getByText('pull'));
    await act(async () => jest.advanceTimersByTime(700));
    await fireEvent.press(screen.getByText('pull'));
    expect(fn).toHaveBeenCalledTimes(2);
  });
});

describe('Screen', () => {
  test('pulling down calls onRefresh; a screen without onRefresh has no pull control', async () => {
    const fn = jest.fn();
    const r = await render(
      wrap(
        <Screen onRefresh={fn}>
          <Text>hi</Text>
        </Screen>,
      ),
    );
    const sv = screen.getByTestId('screen-scroll');
    await act(async () => sv.props.refreshControl.props.onRefresh());
    expect(fn).toHaveBeenCalledTimes(1);
    await r.unmount();
    await render(
      wrap(
        <Screen>
          <Text>hi</Text>
        </Screen>,
      ),
    );
    expect(screen.getByTestId('screen-scroll').props.refreshControl).toBeUndefined();
  });
  test('the footer is outside the scrolling content', async () => {
    await render(
      wrap(
        <Screen footer={<Text>pinned</Text>}>
          <Text>body</Text>
        </Screen>,
      ),
    );
    expect(within(screen.getByTestId('screen-scroll')).queryByText('pinned')).toBeNull();
    expect(within(screen.getByTestId('screen-scroll')).getByText('body')).toBeTruthy();
    expect(screen.getByText('pinned')).toBeTruthy();
  });
});

describe('the menu screen', () => {
  const open = async () => {
    const Page = require('@/app/restaurant/[branchId]').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Page />));
    await screen.findByText('Udupi Vihar');
  };

  test('one note at the top says the photos are illustrative, once, not on every row', async () => {
    mockLoads.menu = { status: 'ok', data: { status: 'ok', items: [ITEM, { ...ITEM, item_id: 'i2', name: 'Masala Dosa', price: 90 }, { ...ITEM, item_id: 'i3', name: 'Medu Vada', price: 60 }] } };
    await open();
    expect(screen.getAllByText('Photos are illustrative')).toHaveLength(1);
    expect(screen.queryByText('Illustrative photo')).toBeNull();
    expect(screen.getAllByTestId('food-photo').length).toBeGreaterThanOrEqual(2);
  });
  test('no note when the menu has no dishes', async () => {
    mockLoads.menu = { status: 'ok', data: { status: 'ok', items: [] } };
    await open();
    expect(screen.queryByText('Photos are illustrative')).toBeNull();
  });
  test('adding a dish shows the apps own words in a toast that goes away', async () => {
    jest.useFakeTimers();
    mockCart.add.mockResolvedValue({ ok: true, message: 'Added Idli to your cart.' });
    await open();
    await fireEvent.press(screen.getByLabelText('Add Idli'));
    await act(async () => {});
    expect(screen.getByText('Added Idli to your cart.')).toBeTruthy();
    await act(async () => jest.advanceTimersByTime(TOAST_OK_MS + 50));
    expect(screen.queryByText('Added Idli to your cart.')).toBeNull();
    jest.useRealTimers();
  });
  test('a refused add shows the reason as a longer-lived toast', async () => {
    jest.useFakeTimers();
    mockCart.add.mockResolvedValue({ ok: false, message: 'That restaurant is too far.' });
    await open();
    await fireEvent.press(screen.getByLabelText('Add Idli'));
    await act(async () => {});
    await act(async () => jest.advanceTimersByTime(TOAST_OK_MS + 50));
    expect(screen.getByText('That restaurant is too far.')).toBeTruthy();
    jest.useRealTimers();
  });
  test('the sticky bar uses the server total and is there once the cart has dishes', async () => {
    mockCart.itemCount = 2;
    mockCart.cart = CARTOK();
    await open();
    expect(screen.getByText('View cart · 2 items · ₹4242')).toBeTruthy();
  });
  test('no bar while the cart is empty', async () => {
    await open();
    expect(screen.queryByText(/View cart/)).toBeNull();
  });
  test('pulling down re-reads the restaurant, the menu and the cart', async () => {
    await open();
    mockCart.refresh.mockClear(); // opening the screen reads the cart once already
    mockReload.mockClear();
    const sv = screen.getByTestId('menu-scroll');
    await act(async () => sv.props.refreshControl.props.onRefresh());
    expect(mockReload).toHaveBeenCalledTimes(2); // branch info + menu
    expect(mockCart.refresh).toHaveBeenCalledTimes(1);
  });
});
