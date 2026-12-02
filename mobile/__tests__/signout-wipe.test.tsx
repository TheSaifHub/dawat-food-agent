// Identity: what user A left on the device is gone for user B. Every per-user thing the app keeps is checked here:
//  - the keystore (token + delivery area), - the in-memory delivery area, - the in-memory cart.
// (Preferences, orders and chat are held per user id by useUserLoad / ChatProvider, tested in account.test.tsx and chat.test.tsx.)
import { act, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { AreaProvider, useArea } from '@/lib/area';
import { CartProvider, useCart } from '@/lib/cart';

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

const ME = (id: string) => ({ user_id: id, display_name: id, is_demo: false, name_confirmed: true, account_name: id });
const CART_A = { status: 'ok', cart_id: 'cA', cart_status: 'open', delivery: null, branches: [], items_total: 1, grand_total: 111, can_confirm: true, quote_id: 'q' };
const EMPTY = { status: 'empty', cart_id: null, delivery: null, branches: [], grand_total: null };
const MADHAPUR = { area_id: 'madhapur', name: 'Madhapur' };

beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tok-A');
  mockStore.set('dawat.area', JSON.stringify(MADHAPUR));
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '').split('?')[0];
    const auth = ((init.headers ?? {}) as Record<string, string>).Authorization;
    const b = auth === 'Bearer tok-B';
    const body = p === '/me' ? ME(b ? 'user-B' : 'user-A') : p === '/cart' ? (b ? EMPTY : CART_A) : {};
    return { ok: true, status: 200, text: async () => JSON.stringify(body) };
  });
});

let sess: Session;
let areaApi: ReturnType<typeof useArea>;
let cartApi: ReturnType<typeof useCart>;
function Probe() {
  sess = useSession();
  areaApi = useArea();
  cartApi = useCart();
  return <Text testID="who">{sess.state.status === 'signedIn' ? sess.state.me.user_id : sess.state.status}</Text>;
}
const mount = async () => {
  await render(
    <SessionProvider>
      <AreaProvider>
        <CartProvider>
          <Probe />
        </CartProvider>
      </AreaProvider>
    </SessionProvider>,
  );
  await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('user-A'));
  await waitFor(() => expect(cartApi.loading).toBe(false));
};

describe('sign-out and a different user signing in', () => {
  test('a relaunch keeps the same user\'s area and cart (nothing is wiped on launch)', async () => {
    await mount();
    await waitFor(() => expect(areaApi.area).toEqual(MADHAPUR));
    expect(cartApi.cart?.grand_total).toBe(111);
    expect(mockStore.get('dawat.area')).toBe(JSON.stringify(MADHAPUR));
  });

  test('sign-out wipes the area from memory AND the keystore, and the cart from memory', async () => {
    await mount();
    await waitFor(() => expect(areaApi.area).toEqual(MADHAPUR));
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('signedOut'));
    expect(areaApi.area).toBeNull();
    expect(cartApi.cart).toBeNull();
    expect(mockStore.has('dawat.area')).toBe(false);
    expect(mockStore.has('dawat.access_token')).toBe(false);
    expect([...mockStore.keys()]).toEqual([]); // nothing of A is left in the keystore
  });

  test('user A signs out, user B signs in: B sees none of A\'s data', async () => {
    await mount();
    await waitFor(() => expect(areaApi.area).toEqual(MADHAPUR));
    await act(async () => {
      await sess.signOut();
    });
    await act(async () => {
      await sess.signInWithToken('tok-B');
    });
    await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('user-B'));
    await waitFor(() => expect(cartApi.loading).toBe(false));
    expect(areaApi.area).toBeNull(); // must pick their own
    expect(cartApi.cart?.grand_total).toBeNull(); // B's own (empty) cart, not A's 111
    expect(mockStore.has('dawat.area')).toBe(false);
  });

  test('a stale area left on the device by an older build is wiped when nobody is signed in', async () => {
    mockStore.delete('dawat.access_token'); // launched signed out, with A's old area still in the keystore
    await render(
      <SessionProvider>
        <AreaProvider>
          <CartProvider>
            <Probe />
          </CartProvider>
        </AreaProvider>
      </SessionProvider>,
    );
    await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('signedOut'));
    await waitFor(() => expect(mockStore.has('dawat.area')).toBe(false));
    expect(areaApi.area).toBeNull();
    await act(async () => {
      await sess.signInWithToken('tok-B');
    });
    await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('user-B'));
    expect(areaApi.area).toBeNull();
  });

  test('B signing in directly over A (no sign-out in between) also starts with no area', async () => {
    await mount();
    await waitFor(() => expect(areaApi.area).toEqual(MADHAPUR));
    await act(async () => {
      await sess.signInWithToken('tok-B');
    });
    await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('user-B'));
    await waitFor(() => expect(areaApi.area).toBeNull());
    expect(mockStore.has('dawat.area')).toBe(false);
  });

  test('a stored area read late cannot come back after the wipe', async () => {
    mockStore.delete('dawat.access_token');
    // the keystore is slow to answer for the area only: the wipe (signed out) happens first, the read lands after it
    const SecureStore = jest.requireMock('expo-secure-store') as { getItemAsync: jest.Mock };
    SecureStore.getItemAsync.mockImplementation(async (k: string) => {
      const value = mockStore.get(k) ?? null; // read at the start, answered late (a real slow keystore)
      if (k === 'dawat.area') await new Promise((r) => setTimeout(r, 80));
      return value;
    });
    mockStore.set('dawat.area', JSON.stringify(MADHAPUR)); // still there when the slow read starts
    await render(
      <SessionProvider>
        <AreaProvider>
          <CartProvider>
            <Probe />
          </CartProvider>
        </AreaProvider>
      </SessionProvider>,
    );
    await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('signedOut'));
    await act(async () => {
      await new Promise((r) => setTimeout(r, 200));
    });
    expect(areaApi.area).toBeNull();
  });
});
