// Session 36: the menu screen and the delivery area.
//  - a menu opened through the "Other branches" chip is fetched with the picked area, like any other menu;
//  - the line under the title says the TRUE thing for each answer: ok -> distance + fee, too_far -> "beyond range"
//    (it used to say "Pick a delivery area" even though one was picked), no area -> the pick-an-area hint.
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import { renderRouter } from 'expo-router/testing-library';
import { router } from 'expo-router';
import { SessionProvider } from '@/lib/session';
import { AreaProvider, useArea } from '@/lib/area';
import { CartProvider } from '@/lib/cart';
import { PendingProvider } from '@/lib/pending';

jest.setTimeout(30_000);
const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
jest.mock('expo-haptics', () => ({
  impactAsync: jest.fn(), notificationAsync: jest.fn(), performAndroidHapticsAsync: jest.fn(),
  ImpactFeedbackStyle: { Light: 'l' }, NotificationFeedbackType: { Success: 's', Error: 'e' },
  AndroidHaptics: { Confirm: 'confirm', Reject: 'reject', Context_Click: 'c', Virtual_Key: 'v' },
}));
jest.mock('expo-router', () => {
  const actual = jest.requireActual('expo-router');
  return { ...actual, useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]) }; // eslint-disable-line @typescript-eslint/no-require-imports
});

const MADHAPUR = { area_id: 'madhapur', name: 'Madhapur' };
const ME = { user_id: 'u1', display_name: 'Asha', is_demo: false, name_confirmed: true, account_name: 'Asha' };
const BRANCH = (id: string, delivery?: unknown) => ({
  status: 'ok',
  restaurant: { name: 'Kritunga', cuisines: ['Indian'], veg_only: false },
  branch: { branch_id: id, label: id === 'b1' ? 'Chaitanyapuri 1' : 'Chaitanyapuri 2', area: 'Mumbai Highway', street: null },
  other_branches: [{ branch_id: 'b2', label: 'Chaitanyapuri 2', area: 'Mumbai Highway' }],
  free_delivery_from: 399, max_delivery_km: 8,
  ...(delivery ? { delivery } : {}),
});
const OK = { status: 'ok', area: MADHAPUR, distance_km: 3.2, delivery_fee: 40 };
const FAR = { status: 'too_far', area: MADHAPUR, distance_km: 17.7, delivery_fee: null };

let urls: string[];
let deliveryFor: (path: string, hasArea: boolean) => unknown;
beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tok');
  mockStore.set('dawat.area', JSON.stringify(MADHAPUR));
  urls = [];
  deliveryFor = () => OK;
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string) => {
    const p = url.replace('http://localhost:8000', '');
    urls.push(p);
    const [path, q] = p.split('?');
    let body: unknown = {};
    if (path === '/me') body = ME;
    else if (path === '/cart') body = { status: 'empty', cart_id: null, delivery: null, branches: [], grand_total: null };
    else if (/^\/branches\/[^/]+\/menu$/.test(path)) body = { status: 'ok', items: [] };
    else if (/^\/branches\/[^/]+$/.test(path)) body = BRANCH(path.split('/')[2], deliveryFor(path, !!q));
    return { ok: true, status: 200, text: async () => JSON.stringify(body) };
  });
});

let areaApi: ReturnType<typeof useArea>;
function Probe() {
  areaApi = useArea();
  return null;
}
const screens = {
  _layout: () => (
    <SessionProvider><AreaProvider><CartProvider><PendingProvider>
      <Probe />
      <SlotOut />
    </PendingProvider></CartProvider></AreaProvider></SessionProvider>
  ),
  index: () => null,
  'restaurant/[branchId]': require('@/app/restaurant/[branchId]').default,
};
function SlotOut() {
  const { Slot } = require('expo-router'); // eslint-disable-line @typescript-eslint/no-require-imports
  return <Slot />;
}
const open = async () => {
  await renderRouter(screens, { initialUrl: '/' });
  await waitFor(() => expect(areaApi?.ready).toBe(true));
  await waitFor(() => expect(areaApi.area).toEqual(MADHAPUR));
  await act(async () => router.push('/restaurant/b1'));
  await screen.findByText('Kritunga');
};

describe('the Other branches chip', () => {
  test('opens the other branch fetched WITH the picked area, and shows its distance and fee', async () => {
    await open();
    expect(urls).toContain('/branches/b1?area=madhapur');
    await fireEvent.press(await screen.findByText('Chaitanyapuri 2'));
    await waitFor(() => expect(urls).toContain('/branches/b2?area=madhapur'));
    expect(await screen.findByText(/3\.2 km away · Delivery ₹40/)).toBeTruthy();
    expect(screen.queryByText(/Pick a delivery area/)).toBeNull();
  });
});

describe('the delivery line under the title', () => {
  test('too far: says so with the distance, and does NOT ask for an area', async () => {
    deliveryFor = () => FAR;
    await open();
    expect(await screen.findByText(/17\.7 km from Madhapur, beyond Dawat's 8 km delivery range\./)).toBeTruthy();
    expect(screen.queryByText(/Pick a delivery area/)).toBeNull();
  });
  test('a server message for an unknown area is shown, not the pick-an-area hint', async () => {
    deliveryFor = () => ({ status: 'unknown_area', message: 'We do not deliver there.' });
    await open();
    expect(await screen.findByText('We do not deliver there.')).toBeTruthy();
    expect(screen.queryByText(/Pick a delivery area/)).toBeNull();
  });
  test('no area picked: the hint, and the branch is fetched without an area', async () => {
    mockStore.delete('dawat.area');
    deliveryFor = () => undefined;
    await renderRouter(screens, { initialUrl: '/' });
    await waitFor(() => expect(areaApi?.ready).toBe(true));
    await act(async () => router.push('/restaurant/b1'));
    expect(await screen.findByText(/Pick a delivery area on Home/)).toBeTruthy();
    expect(urls).toContain('/branches/b1');
    expect(urls.some((u) => u.includes('?area='))).toBe(false);
  });
});
