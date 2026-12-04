// Home goes back to the top when the user signs out (Session 37, Saif's decision).
// Why: the Home tab stays mounted after sign-out, and the shorter guest page kept the old scroll offset, so it showed a
// blank screen until pulled down (found in the C4 phone check). Only a real sign-out (signed in -> not signed in) scrolls;
// opening the app as a guest, signing in, or switching user does not.
import { act, render, screen, waitFor } from '@testing-library/react-native';
import { ScrollView } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { AreaProvider } from '@/lib/area';
import { CartProvider } from '@/lib/cart';
import { PendingProvider } from '@/lib/pending';
import { Screen } from '@/components/Screen';

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useSegments: () => ['(tabs)'],
  router: mockRouter,
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));

jest.setTimeout(30_000);

const ME = (id: string) => ({ user_id: id, display_name: id, is_demo: false, name_confirmed: true, account_name: id, sign_in: 'google' });
const metrics = { frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } };

let scrollTo: jest.SpyInstance;
let sess: Session;
function Probe() {
  sess = useSession();
  return null;
}

beforeAll(() => {
  require('@/app/(tabs)/index'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);

beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tok-A');
  Object.values(mockRouter).forEach((f) => typeof f === 'function' && 'mockClear' in f && (f as jest.Mock).mockClear());
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '').split('?')[0];
    const auth = ((init?.headers ?? {}) as Record<string, string>).Authorization;
    const body = p === '/me' ? ME(auth === 'Bearer tok-B' ? 'user-B' : 'user-A') : p === '/cart' ? { status: 'empty', cart_id: null, delivery: null, branches: [], grand_total: null } : {};
    return { ok: true, status: 200, text: async () => JSON.stringify(body) };
  });
  scrollTo = jest.spyOn(ScrollView.prototype as unknown as { scrollTo: () => void }, 'scrollTo');
});
afterEach(() => scrollTo.mockRestore());

const Home = () => require('@/app/(tabs)/index').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
const mountHome = async () => {
  const H = Home();
  await render(
    <SafeAreaProvider initialMetrics={metrics}>
      <SessionProvider>
        <AreaProvider>
          <CartProvider>
            <PendingProvider>
              <Probe />
              <H />
            </PendingProvider>
          </CartProvider>
        </AreaProvider>
      </SessionProvider>
    </SafeAreaProvider>,
  );
};
const toTopCalls = () => scrollTo.mock.calls.filter((c) => c[0] && (c[0] as { y?: number }).y === 0);

describe('the Home tab after sign-out', () => {
  test('sign-out scrolls Home back to the top', async () => {
    await mountHome();
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    scrollTo.mockClear();
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    await waitFor(() => expect(toTopCalls()).toHaveLength(1));
    expect(scrollTo.mock.calls[0][0]).toMatchObject({ y: 0, animated: false });
  });

  test('opening the app already signed in does not scroll anything', async () => {
    await mountHome();
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(scrollTo).not.toHaveBeenCalled();
  });

  test('opening the app as a guest does not scroll anything', async () => {
    mockStore.clear();
    await mountHome();
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    expect(scrollTo).not.toHaveBeenCalled();
  });

  test('signing IN does not scroll (a guest keeps their place while the log-in sheet comes and goes)', async () => {
    mockStore.clear();
    await mountHome();
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    await act(async () => {
      await sess.signInWithToken('tok-A');
    });
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(scrollTo).not.toHaveBeenCalled();
  });

  test('every sign-out scrolls again (a second user signs in and out)', async () => {
    await mountHome();
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(toTopCalls()).toHaveLength(1));
    await act(async () => {
      await sess.signInWithToken('tok-B');
    });
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(toTopCalls()).toHaveLength(1);
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(toTopCalls()).toHaveLength(2));
  });
});

describe('Screen: the scroll-to-top signal', () => {
  const show = (signal?: number) => (
    <SafeAreaProvider initialMetrics={metrics}>
      <Screen scrollTopSignal={signal}>{null}</Screen>
    </SafeAreaProvider>
  );

  test('0 and "no signal" do nothing; each new number scrolls to y 0 without animation', async () => {
    const r = await render(show());
    expect(scrollTo).not.toHaveBeenCalled();
    await r.rerender(show(0));
    expect(scrollTo).not.toHaveBeenCalled();
    await r.rerender(show(1));
    expect(scrollTo).toHaveBeenCalledTimes(1);
    expect(scrollTo.mock.calls[0][0]).toEqual({ y: 0, animated: false });
    await r.rerender(show(1));
    expect(scrollTo).toHaveBeenCalledTimes(1); // the same number again is not a new signal
    await r.rerender(show(2));
    expect(scrollTo).toHaveBeenCalledTimes(2);
  });

  test('a screen that does not scroll ignores the signal without crashing', async () => {
    await render(
      <SafeAreaProvider initialMetrics={metrics}>
        <Screen scroll={false} scrollTopSignal={3}>
          {null}
        </Screen>
      </SafeAreaProvider>,
    );
    expect(scrollTo).not.toHaveBeenCalled();
    expect(screen.toJSON()).toBeTruthy();
  });
});
