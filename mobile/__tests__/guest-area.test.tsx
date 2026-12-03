// D-090 (Session 36): whose delivery area it is.
//   a guest's pick is memory only (never in the keystore); it carries over to the account that logs in (and is saved
//   then); sign-out wipes it; a different user signing in never inherits a previous user's area.
import { act, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { AreaProvider, useArea } from '@/lib/area';

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));

const ME = (id: string) => ({ user_id: id, display_name: id, is_demo: false, name_confirmed: true, account_name: id });
const MADHAPUR = { area_id: 'madhapur', name: 'Madhapur' };
const KONDAPUR = { area_id: 'kondapur', name: 'Kondapur' };

beforeEach(() => {
  mockStore.clear();
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '').split('?')[0];
    const auth = ((init.headers ?? {}) as Record<string, string>).Authorization;
    const body = p === '/me' ? ME(auth === 'Bearer tok-B' ? 'user-B' : 'user-A') : {};
    return { ok: true, status: 200, text: async () => JSON.stringify(body) };
  });
});

let sess: Session;
let areaApi: ReturnType<typeof useArea>;
function Probe() {
  sess = useSession();
  areaApi = useArea();
  return <Text testID="who">{sess.state.status === 'signedIn' ? sess.state.me.user_id : sess.state.status}</Text>;
}
const who = () => screen.getByTestId('who').props.children;
const mountAs = async (expected: string) => {
  await render(
    <SessionProvider>
      <AreaProvider>
        <Probe />
      </AreaProvider>
    </SessionProvider>,
  );
  await waitFor(() => expect(who()).toBe(expected));
  await waitFor(() => expect(areaApi.ready).toBe(true));
};
const pick = (a: typeof MADHAPUR) => act(async () => areaApi.setArea(a));
const login = async (token: string, id: string) => {
  await act(async () => {
    await sess.signInWithToken(token);
  });
  await waitFor(() => expect(who()).toBe(id));
};

describe('a guest picks an area', () => {
  test('it is used in memory, and nothing is written to the keystore', async () => {
    await mountAs('signedOut');
    await pick(MADHAPUR);
    expect(areaApi.area).toEqual(MADHAPUR);
    expect(mockStore.has('dawat.area')).toBe(false);
  });

  test('it carries over when they log in, and is saved for them then', async () => {
    await mountAs('signedOut');
    await pick(MADHAPUR);
    await login('tok-B', 'user-B');
    expect(areaApi.area).toEqual(MADHAPUR);
    await waitFor(() => expect(mockStore.get('dawat.area')).toBe(JSON.stringify(MADHAPUR)));
  });

  test('picking again after the login changes it and saves the new one', async () => {
    await mountAs('signedOut');
    await pick(MADHAPUR);
    await login('tok-B', 'user-B');
    await pick(KONDAPUR);
    expect(areaApi.area).toEqual(KONDAPUR);
    expect(mockStore.get('dawat.area')).toBe(JSON.stringify(KONDAPUR));
  });

  test('a guest who never logs in leaves nothing on the device', async () => {
    await mountAs('signedOut');
    await pick(MADHAPUR);
    await pick(KONDAPUR);
    expect([...mockStore.keys()]).toEqual([]);
  });

  test('a guest who picked nothing logs in with no area (and nothing is saved)', async () => {
    await mountAs('signedOut');
    await login('tok-B', 'user-B');
    expect(areaApi.area).toBeNull();
    expect(mockStore.has('dawat.area')).toBe(false);
  });
});

describe('sign-out and the next person', () => {
  test('sign-out wipes the area from memory and the keystore, even one that carried over from a guest', async () => {
    await mountAs('signedOut');
    await pick(MADHAPUR);
    await login('tok-B', 'user-B');
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(who()).toBe('signedOut'));
    expect(areaApi.area).toBeNull();
    expect(mockStore.has('dawat.area')).toBe(false);
  });

  test('after sign-out the guest picks again, and that is memory only again', async () => {
    await mountAs('signedOut');
    await login('tok-B', 'user-B');
    await pick(MADHAPUR);
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(who()).toBe('signedOut'));
    await pick(KONDAPUR);
    expect(areaApi.area).toEqual(KONDAPUR);
    expect(mockStore.has('dawat.area')).toBe(false);
  });

  test('a guest\'s area after a sign-out is not handed to the next user who signs in (they carry only their own guest pick)', async () => {
    await mountAs('signedOut');
    await login('tok-B', 'user-B');
    await pick(MADHAPUR);
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(who()).toBe('signedOut'));
    await login('tok-A', 'user-A'); // nothing was picked as a guest this time
    expect(areaApi.area).toBeNull();
    expect(mockStore.has('dawat.area')).toBe(false);
  });

  test('user A signs out, the guest picks an area, user B logs in: B gets the guest pick, not A', async () => {
    mockStore.set('dawat.access_token', 'tok-A');
    mockStore.set('dawat.area', JSON.stringify(MADHAPUR));
    await mountAs('user-A');
    await act(async () => {
      await sess.signOut();
    });
    await waitFor(() => expect(who()).toBe('signedOut'));
    await pick(KONDAPUR);
    await login('tok-B', 'user-B');
    expect(areaApi.area).toEqual(KONDAPUR);
    await waitFor(() => expect(mockStore.get('dawat.area')).toBe(JSON.stringify(KONDAPUR)));
  });

  test('a signed-in user\'s area survives a relaunch', async () => {
    mockStore.set('dawat.access_token', 'tok-B');
    mockStore.set('dawat.area', JSON.stringify(MADHAPUR));
    await mountAs('user-B');
    await waitFor(() => expect(areaApi.area).toEqual(MADHAPUR));
    expect(mockStore.get('dawat.area')).toBe(JSON.stringify(MADHAPUR));
  });

  test('an area an older build left behind is not shown to a guest, and is deleted', async () => {
    mockStore.set('dawat.area', JSON.stringify(MADHAPUR)); // no token: a guest
    await mountAs('signedOut');
    await waitFor(() => expect(mockStore.has('dawat.area')).toBe(false));
    expect(areaApi.area).toBeNull();
  });
});
