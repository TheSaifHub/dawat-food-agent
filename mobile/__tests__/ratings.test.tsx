// Dish ratings (v1.1 feature 2B, D-117): the menu line, the "Rate your dishes" card, and a server without the feature.
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider } from '@/lib/session';
import { MenuItemRow, type MenuItem } from '@/components/MenuParts';
import { RateDishes } from '@/components/RatingParts';
import type { Track } from '@/lib/orders';
import { NO_RATINGS, RATINGS_LABEL, RATINGS_SCOPE, editUntil, ratingText, type MyRating } from '@/lib/ratings';

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async () => undefined),
  deleteItemAsync: jest.fn(async () => undefined),
}));
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useLocalSearchParams: () => ({ orderNo: 'DW1024', branchId: 'b1' }),
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));
jest.mock('react-native-webview', () => ({ WebView: () => null }));
jest.mock('@/lib/area', () => ({ useArea: () => ({ area: null, ready: true }) }));
jest.mock('@/lib/pending', () => ({ usePending: () => ({ setPending: jest.fn() }) }));
jest.mock('@/lib/cart', () => ({ ...jest.requireActual('@/lib/cart'), useCart: () => ({ cart: null, add: jest.fn(), remove: jest.fn(), refresh: jest.fn(async () => undefined) }) }));
jest.mock('@/components/CartBar', () => ({ CartBar: () => null }));

jest.setTimeout(30_000);
const T0 = '2026-12-23T12:00:00+00:00';
const MINE = (over: Partial<MyRating> = {}): MyRating => ({ stars: 4, can_edit: true, edit_until: '2026-12-24T12:30:00+00:00', ...over });
const LINE = (id: string, name: string, my_rating?: MyRating | null) => ({ item_id: id, dish_name: name, unit_price: 60, qty: 1, is_veg: true, ...(my_rating === undefined ? {} : { my_rating }) });
const ORDER = (over: Partial<Track> = {}): Track => ({
  status: 'ok', order_id: 'o1-uuid', order_number: 'DW1024', order_status: 'delivered', payment_status: 'paid', restaurant: 'Udupi Vihar', branch_label: 'Madhapur',
  delivery_area: 'Madhapur', is_sample: false, items: [LINE('i1', 'Sambar', null), LINE('i2', 'Idli', null)], items_total: 120, delivery_fee: 25, taxes: 7, total: 152,
  placed_at: T0, timeline: [{ status: 'placed', at: T0 }], simulated_tracking: true, route: { from: { lat: 17.44, lon: 78.39 }, to: { lat: 17.45, lon: 78.38 } }, rider: null,
  next_update_in_s: null, cancellable_for_s: null, can_rate: true, ...over,
});

type Reply = { status: number; body?: unknown } | 'network';
let calls: { method: string; path: string; body: unknown }[];
let order: Track;
let rate: () => Reply | Promise<Reply>;
let menu: unknown;
beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tok');
  calls = [];
  order = ORDER();
  rate = () => ({ status: 200, body: { status: 'ok', repeat: false, item_id: 'i1', rating: MINE() } });
  menu = { status: 'ok', items: [] };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init?: { method?: string; body?: string }) => {
    const path = url.replace('http://localhost:8000', '');
    const method = init?.method ?? 'GET';
    calls.push({ method, path, body: init?.body ? JSON.parse(init.body) : undefined });
    let r: Reply = { status: 404, body: { detail: 'Not Found' } };
    if (path === '/me') r = { status: 200, body: { user_id: 'u1', display_name: 'Tester', is_demo: false, name_confirmed: true, account_name: 'Tester' } };
    else if (path === '/orders/DW1024') r = { status: 200, body: order };
    else if (path === '/orders/o1-uuid/ratings') r = await rate();
    else if (path === '/branches/b1/menu') r = { status: 200, body: menu };
    else if (path === '/branches/b1')
      r = { status: 200, body: { status: 'ok', restaurant: { name: 'Udupi Vihar', cuisines: ['Indian'], veg_only: false }, branch: { branch_id: 'b1', label: 'Madhapur', area: 'Madhapur', street: null }, other_branches: [], free_delivery_from: 399, max_delivery_km: 8 } };
    if (r === 'network') throw new TypeError('Network request failed');
    return { ok: r.status < 300, status: r.status, text: async () => JSON.stringify((r as { body?: unknown }).body) };
  });
});
beforeAll(() => {
  require('@/app/orders/[orderNo]'); // eslint-disable-line @typescript-eslint/no-require-imports
  require('@/app/restaurant/[branchId]'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);
const mount = async (S: React.ComponentType) =>
  render(
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <SessionProvider>
        <S />
      </SessionProvider>
    </SafeAreaProvider>,
  );
const openOrder = async () => {
  await mount(require('@/app/orders/[orderNo]').default); // eslint-disable-line @typescript-eslint/no-require-imports
  await screen.findByText('Order DW1024');
};
const openMenu = async () => {
  await mount(require('@/app/restaurant/[branchId]').default); // eslint-disable-line @typescript-eslint/no-require-imports
  await screen.findByText('Udupi Vihar');
  await screen.findByText('Photos are illustrative');
};
const star = (n: number, dish = 'Sambar') => screen.getByRole('radio', { name: `${n} ${n === 1 ? 'star' : 'stars'} for ${dish}` });
const writes = () => calls.filter((c) => c.method !== 'GET');
const press = async (name: string) => fireEvent.press(screen.getByRole('button', { name }));

describe('the score text', () => {
  test.each([
    [{ average: 4.3, count: 12 }, '4.3 (12)', 'Rated 4.3 out of 5 from 12 people'],
    [{ average: 5, count: 1 }, '5.0 (1)', 'Rated 5.0 out of 5 from 1 person'],
    [{ average: null, count: 0 }, NO_RATINGS, NO_RATINGS],
  ])('%j', (r, text, spoken) => expect(ratingText(r)).toMatchObject({ text, spoken }));
  test.each([[undefined], [null], [{ average: null, count: 3 }], [{ average: 9, count: 3 }], [{ average: 0, count: 3 }], [{ average: NaN, count: 3 }], [{ average: 4, count: -1 }], [{ average: 4, count: 1.5 }]])(
    'nothing is drawn for %j, never a made-up number', (r) => expect(ratingText(r as never)).toBeNull());
  test('the label is exactly the approved one', () => expect(RATINGS_LABEL).toBe('Rated by Dawat testers; dishes and deliveries are simulated'));
  test('the line that says whose score it is: exactly the approved one', () => expect(RATINGS_SCOPE).toBe('Scores are for the dish across Dawat, not this restaurant.'));
  test('an unreadable date gives null', () => expect(editUntil(MINE({ edit_until: 'soon' }))).toBeNull());
});

describe('the menu', () => {
  const item = (over: Partial<MenuItem> = {}): MenuItem => ({ item_id: 'r__sambar', name: 'Sambar', price: 60, is_veg: true, spice_level: 1, serves: 1, category: 'curry', course: 'main', ...over });
  test('a dish shows its score with a spoken label; an unrated dish says so', async () => {
    menu = { status: 'ok', ratings_on: true, items: [item({ rating: { average: 4.3, count: 12 } }), item({ item_id: 'r__idli', name: 'Idli', rating: { average: null, count: 0 } })] };
    await openMenu();
    expect(screen.getByText('4.3 (12)')).toBeTruthy();
    expect(screen.getByLabelText('Rated 4.3 out of 5 from 12 people')).toBeTruthy();
    expect(screen.getByText(NO_RATINGS)).toBeTruthy();
    expect(screen.getAllByText(RATINGS_LABEL)).toHaveLength(1);
    expect(screen.getByText(RATINGS_SCOPE)).toBeTruthy();
  });
  test('a server without ratings: no score, no label', async () => {
    menu = { status: 'ok', items: [item()] };
    await openMenu();
    expect(screen.getByText('Sambar')).toBeTruthy();
    expect(screen.queryByText(/rating|rated|across Dawat/i)).toBeNull();
    expect(screen.queryByLabelText(/rating|rated/i)).toBeNull();
  });
  test('a row without a rating field looks as before', async () => {
    await render(<MenuItemRow item={item()} qty={0} onAdd={() => undefined} onMinus={() => undefined} />);
    expect(screen.queryByText(NO_RATINGS)).toBeNull();
  });
});

describe('when the card is offered', () => {
  test('on a delivered order the server lets me rate, with the label', async () => {
    await openOrder();
    expect(screen.getByText('Rate your dishes')).toBeTruthy();
    expect(screen.getByText(RATINGS_LABEL)).toBeTruthy();
    expect(screen.getAllByRole('radio')).toHaveLength(10);
  });
  test.each([
    ['an older server or the switch off', { can_rate: undefined }],
    ['the server says no', { can_rate: false }],
    ['not delivered', { order_status: 'on_the_way' as const }],
    ['cancelled', { order_status: 'cancelled' as const, payment_status: 'refunded' }],
  ])('not for: %s', async (_n, over) => {
    order = ORDER(over);
    await openOrder();
    expect(screen.queryByText('Rate your dishes')).toBeNull();
    expect(screen.queryAllByRole('radio')).toHaveLength(0);
  });
});

describe('rating', () => {
  test('tapping a star sends nothing; Save sends the dish line and the stars only, once', async () => {
    await openOrder();
    await fireEvent.press(star(2));
    await fireEvent.press(star(4));
    expect(writes()).toHaveLength(0);
    expect(star(4).props.accessibilityState.checked).toBe(true);
    expect(star(2).props.accessibilityState.checked).toBe(false);
    await press('Save 4 stars for Sambar');
    expect(writes()).toEqual([{ method: 'POST', path: '/orders/o1-uuid/ratings', body: { item_id: 'i1', stars: 4 } }]);
    expect(await screen.findByLabelText('You gave Sambar 4 stars')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Change my rating for Sambar' })).toBeTruthy();
    expect(star(1, 'Idli')).toBeTruthy(); // the other dish is still open
  });
  test('a double tap on Save is one request', async () => {
    let answer: (r: Reply) => void = () => undefined;
    rate = () => new Promise<Reply>((res) => (answer = res));
    await openOrder();
    await fireEvent.press(star(4));
    const save = screen.getByRole('button', { name: 'Save 4 stars for Sambar' });
    await act(async () => {
      save.props.onClick?.({ stopPropagation: () => undefined });
      save.props.onClick?.({ stopPropagation: () => undefined });
    });
    await fireEvent.press(save);
    expect(writes()).toHaveLength(1);
    expect(star(1).props.accessibilityState.disabled).toBe(true);
    await fireEvent.press(star(1)); // the stars being saved can't be changed under the request
    expect(star(4).props.accessibilityState.checked).toBe(true);
    await act(async () => answer({ status: 200, body: { status: 'ok', rating: MINE() } }));
  });
  test('what is shown after saving is the server answer, not the tap', async () => {
    rate = () => ({ status: 200, body: { status: 'ok', rating: MINE({ stars: 3 }) } });
    await openOrder();
    await fireEvent.press(star(5));
    await press('Save 5 stars for Sambar');
    expect(await screen.findByLabelText('You gave Sambar 3 stars')).toBeTruthy();
  });
  test('no connection: says so, keeps the stars, and Save works again', async () => {
    rate = () => 'network';
    await openOrder();
    await fireEvent.press(star(4));
    await press('Save 4 stars for Sambar');
    expect(await screen.findByText(/You can safely press Save again/)).toBeTruthy();
    rate = () => ({ status: 200, body: { status: 'ok', repeat: true, rating: MINE() } });
    await press('Save 4 stars for Sambar');
    expect(await screen.findByLabelText('You gave Sambar 4 stars')).toBeTruthy();
    expect(screen.queryByText(/safely press Save/)).toBeNull();
  });
  test.each([[404], [503]])('the feature was switched off meanwhile (%i): nothing saved, said plainly', async (status) => {
    rate = () => ({ status, body: { detail: 'Not Found' } });
    await openOrder();
    await fireEvent.press(star(4));
    await press('Save 4 stars for Sambar');
    expect(await screen.findByText("Ratings aren't available right now. Nothing was saved.")).toBeTruthy();
  });
  test('an answer that makes no sense is not shown as saved', async () => {
    rate = () => ({ status: 200, body: { status: 'ok', rating: { stars: 11, can_edit: true } } });
    await openOrder();
    await fireEvent.press(star(4));
    await press('Save 4 stars for Sambar');
    expect(await screen.findByText("That didn't work. Please try again.")).toBeTruthy();
    expect(screen.queryByLabelText(/You gave Sambar/)).toBeNull();
  });
  test('rated on another phone already: the earlier stars are shown', async () => {
    rate = () => ({ status: 409, body: { status: 'already_rated', rating: MINE({ stars: 1 }) } });
    await openOrder();
    await fireEvent.press(star(5));
    await press('Save 5 stars for Sambar');
    expect(await screen.findByLabelText('You gave Sambar 1 star')).toBeTruthy();
    expect(screen.getByText(/already rated this dish/)).toBeTruthy();
  });
});

describe('changing it once', () => {
  beforeEach(() => {
    order = ORDER({ items: [LINE('i1', 'Sambar', MINE())] });
  });
  test('Change, pick, Save sends a PUT; then it is locked', async () => {
    rate = () => ({ status: 200, body: { status: 'ok', rating: MINE({ stars: 2, can_edit: false }) } });
    await openOrder();
    expect(screen.getByText(/You can change it once, until /)).toBeTruthy();
    expect(screen.queryAllByRole('radio')).toHaveLength(0);
    await press('Change my rating for Sambar');
    expect(star(4).props.accessibilityState.checked).toBe(true);
    await fireEvent.press(star(4)); // the same stars: nothing to save
    expect(screen.queryByRole('button', { name: /^Save/ })).toBeNull();
    await fireEvent.press(star(2));
    await press('Save 2 stars for Sambar');
    expect(writes()).toEqual([{ method: 'PUT', path: '/orders/o1-uuid/ratings', body: { item_id: 'i1', stars: 2 } }]);
    expect(await screen.findByText('Thank you. This rating can no longer be changed.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Change my rating/ })).toBeNull();
  });
  test('Keep my rating changes nothing', async () => {
    await openOrder();
    await press('Change my rating for Sambar');
    await fireEvent.press(star(1));
    await press('Keep my rating for Sambar');
    expect(screen.getByLabelText('You gave Sambar 4 stars')).toBeTruthy();
    expect(writes()).toHaveLength(0);
  });
  test('a locked rating has no buttons', async () => {
    order = ORDER({ items: [LINE('i1', 'Sambar', MINE({ can_edit: false }))] });
    await openOrder();
    expect(screen.queryAllByRole('radio')).toHaveLength(0);
    expect(screen.queryByRole('button', { name: /rating|Save/i })).toBeNull();
  });
  test('it locks when the order is read again as locked, even in the middle of a change', async () => {
    const card = (r: MyRating) => <RateDishes items={[LINE('i1', 'Sambar', r)]} send={jest.fn()} onRated={jest.fn()} />;
    await render(card(MINE()));
    await press('Change my rating for Sambar');
    expect(screen.getAllByRole('radio')).toHaveLength(5);
    await screen.rerender(card(MINE({ can_edit: false })));
    expect(screen.queryAllByRole('radio')).toHaveLength(0);
    expect(screen.getByText('Thank you. This rating can no longer be changed.')).toBeTruthy();
  });
  test('the 24 hours ran out while the page was open: the server wins', async () => {
    rate = () => ({ status: 409, body: { status: 'rating_locked', rating: MINE({ can_edit: false }) } });
    await openOrder();
    await press('Change my rating for Sambar');
    await fireEvent.press(star(1));
    await press('Save 1 star for Sambar');
    expect(await screen.findByText(/This rating is locked/)).toBeTruthy();
    expect(screen.getByLabelText('You gave Sambar 4 stars')).toBeTruthy();
    expect(screen.queryAllByRole('radio')).toHaveLength(0);
  });
});
