// The restaurant list: an 'empty' answer (nothing matches the filters) is a real answer, not an error.
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { isListAnswer } from '@/lib/browse';

const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useSegments: () => ['restaurant'], // CartBar reads where it is
  useLocalSearchParams: () => ({}),
  useFocusEffect: (cb: () => void) => require('react').useEffect(cb, []), // eslint-disable-line @typescript-eslint/no-require-imports
}));
const mockCart = { cart: null, itemCount: 0, add: jest.fn(), remove: jest.fn(), refresh: jest.fn(async () => {}) };
jest.mock('@/lib/cart', () => ({
  ...jest.requireActual('@/lib/cart'),
  useCart: () => mockCart,
}));
jest.mock('@/lib/area', () => {
  const value = { area: { area_id: 'madhapur', name: 'Madhapur' } }; // one object: a new one each render would re-run the screen's effect
  return { useArea: () => value };
});
const mockApi = jest.fn();
jest.mock('@/lib/api', () => ({ ...jest.requireActual('@/lib/api'), api: (...a: unknown[]) => mockApi(...a) }));

const FACETS = [{ cuisine: 'South Indian', restaurants: 3 }];
const BODY = (status: string, restaurants: unknown[] = [], extra: object = {}) => ({
  status,
  total: restaurants.length,
  restaurants,
  cuisine_facets: FACETS,
  free_delivery_from: 499,
  ...extra,
});
const CARD = {
  restaurant_id: 'r1', name: 'Udupi Vihar', cuisines: ['South Indian'], veg_only: true, is_chain: false,
  branch: { branch_id: 'b1', label: 'Madhapur', area: 'Madhapur', street: null, distance_km: 0.1 },
  more_branches_in_range: 0, delivery_fee: 25, price_for_one: 100, mild_mains: 12, mild_friendly: true,
};
const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>{ui}</SafeAreaProvider>
);

beforeAll(() => {
  require('@/app/restaurants'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);
beforeEach(() => mockApi.mockReset());

describe('what counts as a list answer', () => {
  test('ok and empty are answers; everything else is not', () => {
    expect(isListAnswer('ok')).toBe(true);
    expect(isListAnswer('empty')).toBe(true);
    for (const s of ['unknown_area', 'invalid', 'error', '', undefined]) expect(isListAnswer(s)).toBe(false);
  });
});

describe('the restaurants screen', () => {
  jest.setTimeout(30_000);
  test("an 'empty' answer shows 'Nothing matches these filters' with a way out, and no error", async () => {
    mockApi.mockResolvedValue({ ok: true, data: BODY('empty', [], { message: 'No restaurants match these filters in this area.' }) });
    const Screen_ = require('@/app/restaurants').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Screen_ />));
    expect(await screen.findByText('Nothing matches these filters')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Clear filters' })).toBeTruthy();
    expect(screen.queryByText(/didn't work|Try again/i)).toBeNull();
    expect(screen.getByText(/0 restaurants/)).toBeTruthy();
  });
  test("'Clear filters' on the empty state asks again without the filters", async () => {
    mockApi.mockResolvedValueOnce({ ok: true, data: BODY('empty') }).mockResolvedValue({ ok: true, data: BODY('empty') });
    const Screen_ = require('@/app/restaurants').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Screen_ />));
    await fireEvent.press(await screen.findByRole('button', { name: 'Veg only' }));
    await waitFor(() => expect(mockApi.mock.calls.some((c) => String(c[0]).includes('veg_only=true'))).toBe(true));
    await fireEvent.press(await screen.findByRole('button', { name: 'Clear filters' }));
    await waitFor(() => expect(String(mockApi.mock.calls.at(-1)![0])).not.toContain('veg_only'));
  });
  test("'Show more' answered with 'empty' (no more rows) is not a failure", async () => {
    mockApi.mockResolvedValueOnce({ ok: true, data: { ...BODY('ok', [CARD]), total: 2 } }).mockResolvedValue({ ok: true, data: BODY('empty') });
    const Screen_ = require('@/app/restaurants').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Screen_ />));
    await fireEvent.press(await screen.findByRole('button', { name: 'Show more' }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Show more' })).toBeTruthy());
    expect(screen.queryByText(/Couldn't load more/)).toBeNull();
  });
  test('a real error status (unknown_area) is still an error with Try again', async () => {
    mockApi.mockResolvedValue({ ok: true, data: { status: 'unknown_area', message: 'No such area.' } });
    const Screen_ = require('@/app/restaurants').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Screen_ />));
    expect(await screen.findByRole('button', { name: /Try again|Retry/i })).toBeTruthy();
    expect(screen.queryByText('Nothing matches these filters')).toBeNull();
  });
  test('a network failure is still an error', async () => {
    mockApi.mockResolvedValue({ ok: false, kind: 'network', message: "Can't reach Dawat." });
    const Screen_ = require('@/app/restaurants').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    await render(wrap(<Screen_ />));
    expect(await screen.findByText("Can't reach Dawat.")).toBeTruthy();
  });
});
