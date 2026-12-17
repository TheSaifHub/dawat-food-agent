// R1e (Session 38): the whole email-code login, end to end, in the real app shell: the REAL Gate, router stack, providers,
// Welcome sheet and EmailLogin; only the network is faked (a fake Supabase Auth and a fake Dawat API). It proves the login
// works with the guest flow: a guest taps Add -> the sheet -> email -> code -> name (an email account has none) -> back on
// the SAME menu with the dish added once. Also: a wrong code, closing the sheet, the tokens kept, and nothing sent early.
import { Text, Pressable } from 'react-native';
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import { renderRouter } from 'expo-router/testing-library';
import { Tabs, router } from 'expo-router';
import { Gate } from '@/components/Gate';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { AreaProvider } from '@/lib/area';
import { CartProvider, useCart } from '@/lib/cart';
import { PendingProvider, usePending } from '@/lib/pending';

jest.setTimeout(30_000);

jest.mock('@/lib/config', () => ({
  API_URL: 'http://localhost:8000',
  SUPABASE_URL: 'https://proj.supabase.co',
  SUPABASE_PUBLISHABLE_KEY: 'pk-public',
  EMAIL_LOGIN_CONFIGURED: true,
}));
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
const LINE = { item_id: 'i1', name: 'Idli', price: 70, qty: 1, line_total: 70, is_veg: true, spice_level: 0, serves: 1 };
const CART = {
  status: 'ok', cart_id: 'c1', cart_status: 'open', delivery: { area_id: 'madhapur', area: 'Madhapur', address_id: null, address_label: null },
  branches: [{ branch_id: 'b1', restaurant: 'Udupi Vihar', branch_label: 'Madhapur', branch_area: 'Madhapur', items: [LINE], items_total: 70 }],
  items_total: 70, grand_total: 100, can_confirm: true, quote_id: 'q1',
};
const EMPTY = { status: 'empty', cart_id: null, delivery: null, branches: [], grand_total: null };

type Call = { method: string; url: string; path: string; body: unknown; auth: string | null; apikey: string | null };
let calls: Call[];
let nameConfirmed: boolean;
let verifyAnswer: { status: number; body: unknown };
const supa = (p: string) => calls.filter((c) => c.url === `https://proj.supabase.co${p}`);
const api = (method: string, p: string) => calls.filter((c) => c.method === method && c.path.split('?')[0] === p);

beforeEach(() => {
  mockStore.clear();
  calls = [];
  nameConfirmed = false;
  verifyAnswer = { status: 200, body: { access_token: 'supa-access', refresh_token: 'supa-refresh', expires_in: 3600, user: { id: 'u' } } };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const h = (init.headers ?? {}) as Record<string, string>;
    const method = init.method ?? 'GET';
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    const path = url.replace('http://localhost:8000', '');
    calls.push({ method, url, path, body, auth: h.Authorization ?? null, apikey: h.apikey ?? null });
    let status = 200;
    let out: unknown = {};
    if (url === 'https://proj.supabase.co/auth/v1/otp') out = {};
    else if (url === 'https://proj.supabase.co/auth/v1/verify') ({ status, body: out } = body.token === '123456' ? verifyAnswer : { status: 403, body: { error_code: 'otp_expired', msg: 'Token has expired or is invalid' } });
    else if (`${method} ${path.split('?')[0]}` === 'GET /me') {
      out = { user_id: 'user-email', display_name: 'Dawat user', is_demo: false, name_confirmed: nameConfirmed, account_name: null, sign_in: 'email', email_masked: 'a•••@example.com' };
    } else if (`${method} ${path.split('?')[0]}` === 'POST /me/name') {
      nameConfirmed = true;
      out = { status: 'ok', display_name: body.name, name_confirmed: true };
    } else if (`${method} ${path.split('?')[0]}` === 'GET /cart') out = EMPTY;
    else if (`${method} ${path.split('?')[0]}` === 'PUT /cart/delivery') out = { status: 'ok', cart: { ...CART, branches: [], items_total: 0 } };
    else if (`${method} ${path.split('?')[0]}` === 'POST /cart/items') out = { status: 'ok', cart: CART };
    return { ok: status < 300, status, text: async () => JSON.stringify(out) };
  });
});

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

async function guestAddsADish() {
  const view = await renderRouter(screens, { initialUrl: '/' });
  await waitFor(() => expect(sess?.state.status).toBe('signedOut'));
  await act(async () => router.push('/restaurant/b1'));
  await fireEvent.press(screen.getByLabelText('Add Idli'));
  await waitFor(() => expect(view.getPathname()).toBe('/welcome'));
  return view;
}
const typeEmail = (v: string) => fireEvent.changeText(screen.getByLabelText('Email address'), v);
const typeCode = (v: string) => fireEvent.changeText(screen.getByLabelText('Code'), v);
async function sendCodeTo(addr: string) {
  await fireEvent.press(screen.getByRole('button', { name: 'Continue with email' }));
  await typeEmail(addr);
  await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
  await screen.findByLabelText('Code');
}

describe('the sheet a guest sees', () => {
  test('offers the real email login (no demo wording), keeps the Google button, and the server has heard nothing', async () => {
    await guestAddsADish();
    expect(screen.getByRole('button', { name: 'Continue with email' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Keep browsing' })).toBeTruthy();
    expect(screen.queryByText(/Local demo|dev only|no email is sent/i)).toBeNull(); // (the app-wide "Demo project" banner is separate)
    expect(calls).toEqual([]);
  });
});

describe('logging in by email code, from a guest\'s Add', () => {
  test('sends the code to Supabase (the public key only, the tidied address in the body), then nothing else until the code is typed', async () => {
    await guestAddsADish();
    await sendCodeTo('  Asha@Example.com ');
    expect(supa('/auth/v1/otp')).toHaveLength(1);
    expect(supa('/auth/v1/otp')[0].body).toEqual({ email: 'asha@example.com', create_user: true });
    expect(supa('/auth/v1/otp')[0].apikey).toBe('pk-public');
    expect(supa('/auth/v1/otp')[0].auth).toBeNull();
    expect(calls).toHaveLength(1); // no /me, no /cart yet
    expect(sess.state.status).toBe('signedOut');
  });

  test('the whole way: code, name, back on the SAME menu, the dish added once; both tokens kept', async () => {
    const view = await guestAddsADish();
    await sendCodeTo('asha@example.com');
    await typeCode('123456');
    await fireEvent.press(screen.getByRole('button', { name: 'Verify and continue' }));

    expect(supa('/auth/v1/verify')).toHaveLength(1);
    expect(supa('/auth/v1/verify')[0].body).toEqual({ type: 'email', email: 'asha@example.com', token: '123456' });
    expect(await screen.findByText('Confirm your name')).toBeTruthy(); // an email account has no name: required
    expect(screen.getByRole('button', { name: 'Looks right' }).props.accessibilityState.disabled).toBe(true); // nothing to keep: a name must be typed
    expect(view.getPathname()).toBe('/restaurant/b1'); // the sheet closed; the menu is underneath
    expect(mockStore.get('dawat.access_token')).toBe('supa-access');
    expect(mockStore.get('dawat.refresh_token')).toBe('supa-refresh');
    expect(api('GET', '/me')[0].auth).toBe('Bearer supa-access');
    await act(async () => {});
    expect(api('POST', '/cart/items')).toHaveLength(0); // not added before the name is confirmed
    expect(pendingApi.pending).not.toBeNull();

    await fireEvent.changeText(screen.getByLabelText('Your name'), 'Asha Rao');
    await fireEvent.press(screen.getByRole('button', { name: 'Use this name' }));
    await waitFor(() => expect(api('POST', '/cart/items')).toHaveLength(1));
    expect(api('POST', '/me/name')[0].body).toEqual({ name: 'Asha Rao' });
    expect(api('POST', '/cart/items')[0].body).toEqual({ item_id: 'i1', branch_id: 'b1', qty: 1 });
    expect(await screen.findByText('Added Idli to your cart.')).toBeTruthy();
    expect(view.getPathname()).toBe('/restaurant/b1');
    expect(pendingApi.pending).toBeNull();
    await act(async () => {});
    expect(api('POST', '/cart/items')).toHaveLength(1); // once, never twice
    await waitFor(() => expect(cartApi.itemCount).toBe(1));
  });

  test('a wrong or expired code: the message, still a guest, still on the sheet, the dish still waiting, nothing stored', async () => {
    const view = await guestAddsADish();
    await sendCodeTo('asha@example.com');
    await typeCode('000000');
    await fireEvent.press(screen.getByRole('button', { name: 'Verify and continue' }));
    expect(await screen.findByText(/wrong or expired/)).toBeTruthy();
    expect(sess.state.status).toBe('signedOut');
    expect(view.getPathname()).toBe('/welcome');
    expect(pendingApi.pending).not.toBeNull();
    expect(mockStore.size).toBe(0);
    expect(calls.some((c) => c.path === '/me')).toBe(false);
    // the right code still works afterwards
    await typeCode('123456');
    await fireEvent.press(screen.getByRole('button', { name: 'Verify and continue' }));
    expect(await screen.findByText('Confirm your name')).toBeTruthy();
  });

  test('a returning user (name already confirmed) goes straight back to the menu and the dish is added', async () => {
    nameConfirmed = true;
    const view = await guestAddsADish();
    await sendCodeTo('asha@example.com');
    await typeCode('123456');
    await fireEvent.press(screen.getByRole('button', { name: 'Verify and continue' }));
    await waitFor(() => expect(view.getPathname()).toBe('/restaurant/b1'));
    await waitFor(() => expect(api('POST', '/cart/items')).toHaveLength(1));
    expect(screen.queryByText('Confirm your name')).toBeNull();
  });

  test('closing the sheet half-way ("Keep browsing") drops the waiting dish and stores nothing', async () => {
    const view = await guestAddsADish();
    await sendCodeTo('asha@example.com');
    await fireEvent.press(screen.getByRole('button', { name: 'Keep browsing' }));
    await waitFor(() => expect(view.getPathname()).toBe('/restaurant/b1'));
    expect(pendingApi.pending).toBeNull();
    expect(sess.state.status).toBe('signedOut');
    expect(mockStore.size).toBe(0);
    expect(api('POST', '/cart/items')).toHaveLength(0);
  });

  test('a rate-limited send shows a message and the guest can still browse', async () => {
    await guestAddsADish();
    const real = (globalThis as unknown as { fetch: jest.Mock }).fetch;
    (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) =>
      url.endsWith('/auth/v1/otp')
        ? { ok: false, status: 429, text: async () => JSON.stringify({ error_code: 'over_email_send_rate_limit' }) }
        : real(url, init),
    );
    await fireEvent.press(screen.getByRole('button', { name: 'Continue with email' }));
    await typeEmail('asha@example.com');
    await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
    expect(await screen.findByText(/Too many tries/)).toBeTruthy();
    expect(screen.queryByLabelText('Code')).toBeNull();
    expect(sess.state.status).toBe('signedOut');
  });
});
