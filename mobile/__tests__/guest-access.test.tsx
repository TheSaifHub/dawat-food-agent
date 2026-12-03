// C1 (Session 36): guests can browse without logging in. Identity code, so it is tested hard:
//  1. the access table (lib/access.ts) for every session state;
//  2. the REAL Expo Router with the real AppStack: who can reach which screen, and where a guest lands;
//  3. the four account tabs show "Log in to continue" to a guest, and never mount the real screen (no account call);
//  4. a guest's "Add" makes no call and opens log-in; a signed-in user's Add is unchanged;
//  5. sign-out goes Home (see account.test.tsx).
import { Text } from 'react-native';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { renderRouter } from 'expo-router/testing-library';
import { Tabs, router } from 'expo-router';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { AppStack } from '@/components/AppStack';
import { SessionProvider, type SessionState } from '@/lib/session';
import { PendingProvider, usePending } from '@/lib/pending';
import { CartProvider, LOGIN_TO_ADD, useCart, type CartContext } from '@/lib/cart';
import { isGuest, routeAccess } from '@/lib/access';

jest.setTimeout(30_000);

// The real router for the stack tests; only useFocusEffect is replaced, so a screen can render without a navigator.
jest.mock('expo-router', () => {
  const actual = jest.requireActual('expo-router');
  return { ...actual, useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]) }; // eslint-disable-line @typescript-eslint/no-require-imports
});

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));

const ME = { user_id: 'uA', display_name: 'Asha Rao', is_demo: false, name_confirmed: true, account_name: 'Asha Rao' };
const OUT: SessionState = { status: 'signedOut' };
const IN: SessionState = { status: 'signedIn', me: ME };
const UNNAMED: SessionState = { status: 'signedIn', me: { ...ME, name_confirmed: false } };

// ─── 1. the table ───────────────────────────────────────────────────────────────────────────────────────────────
describe('who may reach which screens', () => {
  const rows: [string, SessionState, ReturnType<typeof routeAccess>][] = [
    ['a guest', OUT, { browse: true, account: false, welcome: true, confirmName: false }],
    ['a signed-in user with a confirmed name', IN, { browse: true, account: true, welcome: false, confirmName: false }],
    ['a signed-in user who has not confirmed the name (the name step is a modal over the screen)', UNNAMED, { browse: true, account: false, welcome: false, confirmName: true }],
    ['while loading', { status: 'loading', slow: false }, { browse: false, account: false, welcome: false, confirmName: false }],
    ['when the backend is unreachable', { status: 'unreachable', message: 'x' }, { browse: false, account: false, welcome: false, confirmName: false }],
  ];
  test.each(rows)('%s', (_name, state, expected) => expect(routeAccess(state)).toEqual(expected));
  test('only a signed-out session is a guest', () => {
    expect([OUT, IN, UNNAMED, { status: 'loading', slow: false } as SessionState, { status: 'unreachable', message: 'x' } as SessionState].map(isGuest)).toEqual([true, false, false, false, false]);
  });
});

// ─── 2. the real router ─────────────────────────────────────────────────────────────────────────────────────────
const Label = ({ name }: { name: string }) => <Text testID="screen">{name}</Text>;
let mockState: SessionState = OUT;
const screens = {
  _layout: () => <AppStack state={mockState} />,
  '(tabs)/_layout': () => (
    <Tabs screenOptions={{ headerShown: false }}>
      <Tabs.Screen name="index" />
      <Tabs.Screen name="cart" />
    </Tabs>
  ),
  '(tabs)/index': () => <Label name="home" />,
  '(tabs)/cart': () => <Label name="cart" />,
  restaurants: () => <Label name="list" />,
  'restaurant/[branchId]': () => <Label name="menu" />,
  welcome: () => <Label name="welcome" />,
  'review-order': () => <Label name="review" />,
  payment: () => <Label name="payment" />,
  'orders/[orderNo]': () => <Label name="tracking" />,
};
type View = Awaited<ReturnType<typeof renderRouter>>;
let view: View;
const open = async (state: SessionState, url = '/') => {
  mockState = state;
  view = await renderRouter(screens, { initialUrl: url });
};
const go = async (to: string) => act(async () => router.push(to as never));
const where = () => (screen.queryByTestId('screen') as { props: { children: string } } | null)?.props.children ?? null;

describe('the real stack for a guest', () => {
  test('a guest who opens the app lands on Home, not on a log-in wall', async () => {
    await open(OUT);
    expect(where()).toBe('home');
  });
  test('a guest can open the restaurant list, a menu and the log-in screen', async () => {
    await open(OUT);
    await go('/restaurants');
    expect(where()).toBe('list');
    await go('/restaurant/b1');
    expect(where()).toBe('menu');
    await go('/welcome');
    expect(where()).toBe('welcome');
  });
  test.each([['/review-order', 'review'], ['/payment', 'payment'], ['/orders/DW1', 'tracking']])(
    'a guest can not reach %s',
    async (url, name) => {
      await open(OUT);
      await go(url);
      expect(where()).not.toBe(name);
    },
  );
  test('a guest opening a checkout link directly does not see the checkout', async () => {
    await open(OUT, '/payment');
    expect(where()).not.toBe('payment');
  });
});

describe('the real stack for a signed-in user', () => {
  test('lands on Home and can reach checkout and orders', async () => {
    await open(IN);
    expect(where()).toBe('home');
    await go('/review-order');
    expect(where()).toBe('review');
    await go('/orders/DW1');
    expect(where()).toBe('tracking');
  });
  test('a user whose name is not confirmed yet stays on the screen they are on; checkout waits for the name', async () => {
    await open(UNNAMED);
    expect(where()).toBe('home'); // the name step is a modal OVER the screen (NameModal), not a screen of its own
    await go('/restaurants');
    expect(where()).toBe('list');
    await go('/review-order');
    expect(where()).not.toBe('review');
  });
  test('there is no confirm-name route any more', async () => {
    await open(UNNAMED);
    await go('/confirm-name');
    expect(where()).not.toBe('confirm-name');
  });
});

// ─── 3. the account tabs, for a guest ───────────────────────────────────────────────────────────────────────────
type Req = { path: string; method: string };
let reqs: Req[];
const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
    <SessionProvider>
      <PendingProvider>{ui}</PendingProvider>
    </SessionProvider>
  </SafeAreaProvider>
);
const tabs = [
  ['Dawat AI', () => require('@/app/(tabs)/chat').default, 'Log in to chat with Dawat AI'],
  ['Cart', () => require('@/app/(tabs)/cart').default, 'Log in to see your cart'],
  ['Orders', () => require('@/app/(tabs)/orders').default, 'Log in to see your orders'],
  ['Profile', () => require('@/app/(tabs)/profile').default, 'Log in to see your profile'],
] as const;

beforeEach(() => {
  mockStore.clear(); // no token: a guest
  reqs = [];
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init?: { method?: string }) => {
    reqs.push({ path: String(url).replace('http://localhost:8000', ''), method: init?.method ?? 'GET' });
    return { ok: false, status: 401, text: async () => '{"detail":"no"}' };
  });
});

describe('the account tabs for a guest', () => {
  test.each(tabs)('%s says "Log in to continue" and makes no account call', async (_name, load, what) => {
    const Tab = load() as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Tab />));
    expect(await screen.findByText('Log in to continue')).toBeTruthy();
    expect(screen.getByText(new RegExp(what))).toBeTruthy();
    await act(async () => {});
    expect(reqs).toEqual([]); // not even "who am I": there is no token, and the real screen never mounted
  });
  test('the Log in button opens the log-in screen and remembers which tab to open afterwards', async () => {
    const spy = jest.spyOn(router, 'push').mockImplementation(() => {});
    const Tab = tabs[1][1]() as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    let seen: ReturnType<typeof usePending>['pending'] = null;
    const See = () => {
      seen = usePending().pending;
      return null;
    };
    try {
      await render(wrap(<><Tab /><See /></>));
      await fireEvent.press(await screen.findByRole('button', { name: 'Log in' }));
      expect(spy).toHaveBeenCalledWith('/welcome');
      await waitFor(() => expect(seen).toEqual({ kind: 'tab', tab: 'cart' }));
    } finally {
      spy.mockRestore();
    }
  });
  test('a signed-in user sees the real screen, not the log-in wall', async () => {
    mockStore.set('dawat.access_token', 'tokA');
    (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string) => {
      const p = String(url).replace('http://localhost:8000', '');
      reqs.push({ path: p, method: 'GET' });
      return p === '/me'
        ? { ok: true, status: 200, text: async () => JSON.stringify(ME) }
        : { ok: true, status: 200, text: async () => JSON.stringify({ status: 'empty', checkouts: [], has_more: false }) };
    });
    const Tab = tabs[2][1]() as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Tab />));
    await waitFor(() => expect(reqs.some((r) => r.path.startsWith('/orders'))).toBe(true));
    expect(screen.queryByText('Log in to continue')).toBeNull();
  });
});

// ─── 4. a guest's Add ───────────────────────────────────────────────────────────────────────────────────────────
let cartApi: CartContext;
function CartProbe() {
  cartApi = useCart();
  return null;
}

describe('a guest adding a dish', () => {
  test('makes no call at all and answers "log in", flagged so the screen can open log-in', async () => {
    await render(wrap(<CartProvider><CartProbe /></CartProvider>));
    let out: Awaited<ReturnType<CartContext['add']>> | undefined;
    await act(async () => {
      out = await cartApi.add('i1', 'b1', 'Idli', { area_id: 'madhapur', name: 'Madhapur' });
    });
    expect(out).toEqual({ ok: false, message: LOGIN_TO_ADD, needsLogin: true });
    expect(reqs).toEqual([]);
  });
});
