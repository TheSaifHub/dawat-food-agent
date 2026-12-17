// C3 (Session 36): a guest taps Add -> the log-in sheet -> logs in -> (name modal) -> back on the SAME screen, and the
// dish is added. Uses the REAL Gate, the real router stack, the real providers and the real Welcome screen; only the
// network is faked. The menu screen is a small stand-in that does what the real one does on Add (tests of the real
// menu screen's own Add handler are in haptics.test.tsx).
import { Text, Pressable } from 'react-native';
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import { renderRouter } from 'expo-router/testing-library';
import { Tabs, router } from 'expo-router';
import { Gate } from '@/components/Gate';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { AreaProvider } from '@/lib/area';
import { CartProvider, useCart } from '@/lib/cart';
import { PendingProvider, usePending, type PendingIntent } from '@/lib/pending';

jest.setTimeout(30_000);

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
// These suites start from Home: the one-time welcome screen (__tests__/intro.test.tsx, intro-gate.test.tsx) is already seen.
jest.mock('@/lib/intro', () => ({ ...jest.requireActual('@/lib/intro'), readIntroSeen: async () => true }));
jest.mock('expo-haptics', () => ({
  impactAsync: jest.fn(async () => {}),
  notificationAsync: jest.fn(async () => {}),
  selectionAsync: jest.fn(async () => {}),
  performAndroidHapticsAsync: jest.fn(async () => {}),
  ImpactFeedbackStyle: { Light: 'light' },
  NotificationFeedbackType: { Success: 'success', Error: 'error' },
  AndroidHaptics: { Confirm: 'confirm', Reject: 'reject', Context_Click: 'c', Virtual_Key: 'v' },
}));
jest.mock('expo-router', () => {
  const actual = jest.requireActual('expo-router');
  return { ...actual, useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]) }; // eslint-disable-line @typescript-eslint/no-require-imports
});

const MADHAPUR = { area_id: 'madhapur', name: 'Madhapur' };
const ME = (id: string, confirmed: boolean) => ({ user_id: id, display_name: id, is_demo: false, name_confirmed: confirmed, account_name: 'Asha Rao' });
const LINE = { item_id: 'i1', name: 'Idli', price: 70, qty: 1, line_total: 70, is_veg: true, spice_level: 0, serves: 1 };
const CART_WITH = (area = 'madhapur', areaName = 'Madhapur') => ({
  status: 'ok', cart_id: 'c1', cart_status: 'open', delivery: { area_id: area, area: areaName, address_id: null, address_label: null },
  branches: [{ branch_id: 'b1', restaurant: 'Udupi Vihar', branch_label: 'Madhapur', branch_area: 'Madhapur', items: [LINE], items_total: 70 }],
  items_total: 70, grand_total: 100, can_confirm: true, quote_id: 'q1',
});
const EMPTY = { status: 'empty', cart_id: null, delivery: null, branches: [], grand_total: null };

type Call = { method: string; path: string; body: unknown };
let calls: Call[];
let named: Record<string, boolean>; // token -> name confirmed
let serverCart: unknown;
let postItems: () => { status: number; body: unknown };
let cartGate: Promise<void> | null;
let meGate: Promise<void> | null;
const posts = (p: string) => calls.filter((c) => c.method !== 'GET' && c.path.split('?')[0] === p);

beforeEach(() => {
  mockStore.clear();
  calls = [];
  named = { 'tok-named': true, 'tok-new': false };
  serverCart = EMPTY;
  cartGate = null;
  meGate = null;
  postItems = () => ({ status: 200, body: { status: 'ok', cart: CART_WITH() } });
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '');
    const method = init.method ?? 'GET';
    const tok = (((init.headers ?? {}) as Record<string, string>).Authorization ?? '').replace('Bearer ', '');
    calls.push({ method, path: p, body: init.body ? JSON.parse(init.body as string) : undefined });
    const key = `${method} ${p.split('?')[0]}`;
    let status = 200;
    let body: unknown = {};
    if (key === 'GET /me') {
      if (meGate) await meGate;
      body = ME(tok.replace('tok-', 'user-'), named[tok]);
    } else if (key === 'GET /cart') {
      if (cartGate) await cartGate;
      body = serverCart;
    } else if (key === 'PUT /cart/delivery') body = { status: 'ok', cart: { ...CART_WITH(), branches: [], items_total: 0 } };
    else if (key === 'POST /cart/items') ({ status, body } = postItems());
    else if (key === 'POST /me/name') {
      named[tok] = true;
      body = { status: 'ok', display_name: 'Asha Rao', name_confirmed: true };
    }
    return { ok: status < 300, status, text: async () => JSON.stringify(body) };
  });
});

// ─── the app under test ─────────────────────────────────────────────────────────────────────────────────────────
let sess: Session;
let cartApi: ReturnType<typeof useCart>;
let pendingApi: ReturnType<typeof usePending>;
function Probe() {
  sess = useSession();
  cartApi = useCart();
  pendingApi = usePending();
  return null;
}
function MenuStandIn() {
  const { add } = useCart();
  const { setPending } = usePending();
  return (
    <>
      <Text testID="screen">menu</Text>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Add Idli"
        onPress={async () => {
          const r = await add('i1', 'b1', 'Idli', MADHAPUR);
          if (!r.ok && r.needsLogin) {
            setPending({ kind: 'add', itemId: 'i1', branchId: 'b1', name: 'Idli', area: MADHAPUR });
            router.push('/welcome');
          }
        }}
      >
        <Text>Add Idli</Text>
      </Pressable>
    </>
  );
}
const Label = ({ name }: { name: string }) => <Text testID="screen">{name}</Text>;
const screens = {
  _layout: () => (
    <SessionProvider>
      <AreaProvider>
        <CartProvider>
          <PendingProvider>
            <Probe />
            <Gate />
          </PendingProvider>
        </CartProvider>
      </AreaProvider>
    </SessionProvider>
  ),
  '(tabs)/_layout': () => (
    <Tabs screenOptions={{ headerShown: false }}>
      <Tabs.Screen name="index" />
      <Tabs.Screen name="orders" />
    </Tabs>
  ),
  '(tabs)/index': () => <Label name="home" />,
  '(tabs)/orders': () => <Label name="orders" />,
  restaurants: () => <Label name="list" />,
  'restaurant/[branchId]': MenuStandIn,
  welcome: require('@/app/welcome').default, // the REAL sheet
  'review-order': () => <Label name="review" />,
  payment: () => <Label name="payment" />,
  'orders/[orderNo]': () => <Label name="tracking" />,
};
const where = () => (screen.queryByTestId('screen') as { props: { children: string } } | null)?.props.children ?? null;

async function openGuestOnMenu() {
  const view = await renderRouter(screens, { initialUrl: '/' });
  await waitFor(() => expect(sess?.state.status).toBe('signedOut'));
  await act(async () => router.push('/restaurant/b1'));
  expect(where()).toBe('menu');
  return view;
}
const tapAdd = async () => {
  await fireEvent.press(screen.getByLabelText('Add Idli'));
  await waitFor(() => expect(pendingApi.pending).not.toBeNull());
};
const login = (token: string) =>
  act(async () => {
    await sess.signInWithToken(token);
  });

describe('a guest taps Add', () => {
  test('the dish is remembered, the log-in sheet opens over the menu, and the server hears nothing', async () => {
    const view = await openGuestOnMenu();
    await tapAdd();
    expect(pendingApi.pending).toEqual({ kind: 'add', itemId: 'i1', branchId: 'b1', name: 'Idli', area: MADHAPUR });
    await waitFor(() => expect(view.getPathname()).toBe('/welcome'));
    expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeTruthy(); // the real Welcome
    expect(calls).toEqual([]); // no /cart, no /me: nothing at all
  });

  test('after login the user is back on the SAME menu, and the dish is added once, in the browsed area', async () => {
    const view = await openGuestOnMenu();
    await tapAdd();
    await waitFor(() => expect(view.getPathname()).toBe('/welcome'));
    await login('tok-named');
    await waitFor(() => expect(view.getPathname()).toBe('/restaurant/b1'));
    expect(where()).toBe('menu');
    await waitFor(() => expect(cartApi.itemCount).toBe(1));
    expect(posts('/cart/items')).toHaveLength(1);
    expect(posts('/cart/items')[0].body).toEqual({ item_id: 'i1', branch_id: 'b1', qty: 1 });
    expect(posts('/cart/delivery')[0].body).toEqual({ area: 'Madhapur' }); // the area the guest was browsing
    expect(await screen.findByText('Added Idli to your cart.')).toBeTruthy();
    expect(pendingApi.pending).toBeNull(); // taken out once; never run twice
    await act(async () => {});
    expect(posts('/cart/items')).toHaveLength(1);
  });

  test('it waits for the real cart: a user whose cart already has dishes keeps that delivery point', async () => {
    serverCart = CART_WITH('kondapur', 'Kondapur');
    let release!: () => void;
    cartGate = new Promise<void>((r) => (release = r));
    const view = await openGuestOnMenu();
    await tapAdd();
    await login('tok-named');
    await waitFor(() => expect(view.getPathname()).toBe('/restaurant/b1'));
    await act(async () => {});
    expect(posts('/cart/items')).toHaveLength(0); // the cart has not loaded yet: nothing runs
    await act(async () => release());
    await waitFor(() => expect(posts('/cart/items')).toHaveLength(1));
    expect(posts('/cart/delivery')).toHaveLength(0); // an existing cart keeps its delivery point
  });
});

describe('while logging in', () => {
  test('the sheet stays up (no "Loading…" screen replaces the app) until the profile has loaded', async () => {
    let release!: () => void;
    meGate = new Promise<void>((r) => (release = r));
    const view = await openGuestOnMenu();
    await tapAdd();
    await waitFor(() => expect(view.getPathname()).toBe('/welcome'));
    let signing!: Promise<unknown>;
    await act(async () => {
      signing = sess.signInWithToken('tok-named');
    });
    expect(sess.state.status).toBe('loading');
    expect(screen.queryByText('Loading…')).toBeNull();
    expect(screen.getByRole('button', { name: 'Keep browsing' })).toBeTruthy(); // Welcome is still on screen
    await act(async () => {
      release();
      await signing;
    });
    await waitFor(() => expect(view.getPathname()).toBe('/restaurant/b1'));
  });
});

describe('the "Confirm your name" modal', () => {
  test('a new user sees it OVER the menu; the dish waits; after confirming it is added on the same screen', async () => {
    const view = await openGuestOnMenu();
    await tapAdd();
    await login('tok-new');
    expect(await screen.findByText('Confirm your name')).toBeTruthy();
    expect(view.getPathname()).toBe('/restaurant/b1'); // still the menu underneath
    await act(async () => {});
    expect(posts('/cart/items')).toHaveLength(0); // not added before the name is confirmed
    expect(pendingApi.pending).not.toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Looks right' }));
    await waitFor(() => expect(screen.queryByText('Confirm your name')).toBeNull());
    await waitFor(() => expect(posts('/cart/items')).toHaveLength(1));
    expect(view.getPathname()).toBe('/restaurant/b1');
    expect(await screen.findByText('Added Idli to your cart.')).toBeTruthy();
  });

  test('"Sign out" on the modal leaves as a guest on Home, and the waiting dish is dropped for the next person', async () => {
    const view = await openGuestOnMenu();
    await tapAdd();
    await login('tok-new');
    await screen.findByText('Confirm your name');
    await fireEvent.press(screen.getByRole('button', { name: 'Sign out' }));
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    await waitFor(() => expect(screen.queryByText('Confirm your name')).toBeNull());
    expect(pendingApi.pending).toBeNull();
    expect(mockStore.has('dawat.access_token')).toBe(false);
    // the next person logs in and confirms: nothing is added for them
    await login('tok-new');
    await screen.findByText('Confirm your name');
    await fireEvent.press(screen.getByRole('button', { name: 'Looks right' }));
    await waitFor(() => expect(screen.queryByText('Confirm your name')).toBeNull());
    await act(async () => {});
    expect(posts('/cart/items')).toHaveLength(0);
    expect(view.getPathname()).not.toBe('/welcome');
  });
});

describe('a refused Add after login', () => {
  test.each([
    ['too far', { status: 409, body: { status: 'too_far', distance_km: 12.5, max_km: 8, message: 'TOOL-TEXT' } }, "This restaurant is 12.5 km from your delivery point, beyond Dawat's 8 km range."],
    ['branch closed', { status: 409, body: { status: 'branch_unavailable', message: 'TOOL-TEXT' } }, "This branch isn't taking orders right now."],
    ['unavailable dish', { status: 409, body: { status: 'item_unavailable', message: 'TOOL-TEXT' } }, "Idli isn't available right now."],
  ])('%s: the normal message, on the same menu, nothing added', async (_n, reply, text) => {
    postItems = () => reply;
    const view = await openGuestOnMenu();
    await tapAdd();
    await login('tok-named');
    expect(await screen.findByText(text)).toBeTruthy();
    expect(screen.queryByText(/TOOL-TEXT/)).toBeNull();
    expect(view.getPathname()).toBe('/restaurant/b1');
    expect(cartApi.itemCount).toBe(0);
  });

  test('the 3-restaurant limit says so in plain words', async () => {
    postItems = () => ({ status: 409, body: { status: 'too_many_restaurants', max_restaurants: 3, in_cart: ['a', 'b', 'c'], message: 'TOOL-TEXT' } });
    await openGuestOnMenu();
    await tapAdd();
    await login('tok-named');
    expect(await screen.findByText('One order can include dishes from at most 3 restaurants.')).toBeTruthy();
    expect(screen.queryByText(/TOOL-TEXT/)).toBeNull();
    expect(cartApi.itemCount).toBe(0);
  });
});

describe('closing the sheet without logging in', () => {
  test('"Keep browsing" drops the dish: a login later does not add it', async () => {
    const view = await openGuestOnMenu();
    await tapAdd();
    await waitFor(() => expect(view.getPathname()).toBe('/welcome'));
    await fireEvent.press(screen.getByRole('button', { name: 'Keep browsing' }));
    await waitFor(() => expect(view.getPathname()).toBe('/restaurant/b1'));
    await waitFor(() => expect(pendingApi.pending).toBeNull());
    await login('tok-named');
    await act(async () => {});
    expect(posts('/cart/items')).toHaveLength(0);
  });

  test('going Back (not the button) drops it too', async () => {
    const view = await openGuestOnMenu();
    await tapAdd();
    await waitFor(() => expect(view.getPathname()).toBe('/welcome'));
    await act(async () => router.back());
    await waitFor(() => expect(view.getPathname()).toBe('/restaurant/b1'));
    await waitFor(() => expect(pendingApi.pending).toBeNull());
  });
});

describe('the log-in sheet when someone is already signed in', () => {
  test('it closes itself and returns to the screen underneath', async () => {
    mockStore.set('dawat.access_token', 'tok-named');
    const view = await renderRouter(screens, { initialUrl: '/' });
    await waitFor(() => expect(sess?.state.status).toBe('signedIn'));
    await act(async () => router.push('/restaurants'));
    await act(async () => router.push('/welcome'));
    await waitFor(() => expect(view.getPathname()).toBe('/restaurants'));
  });
});

describe('an "open this tab" wish', () => {
  test('after login the app opens that tab, once', async () => {
    await renderRouter(screens, { initialUrl: '/' });
    await waitFor(() => expect(sess?.state.status).toBe('signedOut'));
    const spy = jest.spyOn(router, 'navigate'); // after the router is up: renderRouter resets the router's methods
    try {
      const wish: PendingIntent = { kind: 'tab', tab: 'orders' };
      await act(async () => pendingApi.setPending(wish));
      await login('tok-named');
      await waitFor(() => expect(spy).toHaveBeenCalledWith('/orders'));
      expect(spy.mock.calls.filter((c) => c[0] === '/orders')).toHaveLength(1);
      expect(pendingApi.pending).toBeNull();
    } finally {
      spy.mockRestore();
    }
  });
});
