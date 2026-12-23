// Restaurant search on Home (v1.1 feature 8, D-118): the pause while typing, late replies, results, and every message.
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { BackHandler, Keyboard } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider } from '@/lib/session';
import { MAX_LETTERS, SEARCH_DELAY_MS, placeLine, searchPath, searchable, whyLine, type SearchHit } from '@/lib/search';

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));
const mockArea: { area: { area_id: string; name: string } | null } = { area: null };
jest.mock('@/lib/area', () => ({ useArea: () => ({ area: mockArea.area, ready: true, setArea: jest.fn() }) }));
jest.mock('@/lib/cart', () => ({ useCart: () => ({ refresh: jest.fn(async () => undefined) }) }));
jest.mock('@/components/CartBar', () => ({ CartBar: () => null }));

jest.setTimeout(30_000);
const HIT = (name: string, over: Partial<SearchHit> = {}): SearchHit => ({
  restaurant_id: `r-${name}`, name, cuisines: ['Indian'], veg_only: false, branch: { branch_id: `b-${name}`, label: 'Madhapur 1', area: 'Madhapur', distance_km: 0.7 },
  more_branches: 0, delivers: true, matched_on: 'name', matched: [], ...over,
});
const OK = (...hits: SearchHit[]) => ({ status: 200, body: { status: hits.length ? 'ok' : 'empty', total: hits.length, results: hits } });

type Reply = { status: number; body?: unknown };
type Pending = { q: string; area: string | null; answer: (r: Reply | 'network') => Promise<void> };
let asked: Pending[];
beforeEach(() => {
  jest.useFakeTimers();
  mockStore.clear();
  mockArea.area = null;
  asked = [];
  Object.values(mockRouter).forEach((f) => 'mockClear' in f && (f as jest.Mock).mockClear());
  // A server that IGNORES cancelling: every reply arrives in the end, in the order the test chooses.
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn((url: string) => {
    const u = new URL(url);
    if (u.pathname !== '/search/restaurants') return Promise.resolve({ ok: false, status: 500, text: async () => '{}' });
    return new Promise((resolve, reject) => {
      asked.push({
        q: u.searchParams.get('q')!, area: u.searchParams.get('area'),
        answer: (r) => act(async () => {
          if (r === 'network') reject(new TypeError('Network request failed'));
          else resolve({ ok: r.status < 300, status: r.status, text: async () => JSON.stringify(r.body) });
          await Promise.resolve();
        }),
      });
    });
  });
});
afterEach(() => jest.useRealTimers());
beforeAll(() => {
  require('@/app/(tabs)/index'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);

const Tree = () => {
  const Home = require('@/app/(tabs)/index').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
  return (
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <SessionProvider><Home /></SessionProvider>
    </SafeAreaProvider>
  );
};
const mount = async () => render(<Tree />);
const box = () => screen.getByLabelText('Search restaurants or dishes');
const wait = async (ms: number) => act(async () => void (await jest.advanceTimersByTimeAsync(ms)));
const type = async (t: string) => fireEvent.changeText(box(), t);
const typeAndWait = async (t: string) => {
  await type(t);
  await wait(SEARCH_DELAY_MS);
};

describe('the pure rules', () => {
  test.each([['', false], [' ', false], ['a', false], [' a ', false], ['ab', true], ['🍗', false], ['బి', true]])('%j searchable: %s', (t, yes) => expect(searchable(t)).toBe(yes));
  test('the text is escaped, tidied and cut to the limit', () => {
    expect(searchPath(' 50% &  x=1 ', 'a/b')).toBe('/search/restaurants?q=50%25%20%26%20x%3D1&area=a%2Fb');
    expect(searchPath('x'.repeat(500), null)).toBe(`/search/restaurants?q=${'x'.repeat(MAX_LETTERS)}`);
    expect(() => searchPath('🍗'.repeat(80), null)).not.toThrow(); // never cut in the middle of a character
  });
  test('the lines on a result', () => {
    expect(placeLine(HIT('A'))).toBe('Madhapur · 0.7 km');
    expect(placeLine(HIT('A', { more_branches: 1, branch: { branch_id: 'b', label: 'x', area: 'Kondapur', distance_km: null } }))).toBe('Kondapur · 1 more branch');
    expect(whyLine(HIT('A', { matched_on: 'dish', matched: ['Veg Dum Biryani', 'Egg Biryani'] }))).toBe('Serves Veg Dum Biryani, Egg Biryani');
    expect(whyLine(HIT('A', { matched_on: 'veg_only' }))).toBe('Vegetarian restaurant');
  });
});

describe('when the server is asked', () => {
  test('one letter asks nothing and says so; typing fast asks once, after the pause', async () => {
    await mount();
    await typeAndWait('b');
    expect(asked).toHaveLength(0);
    expect(screen.getByText('Type at least 2 letters.')).toBeTruthy();
    for (const t of ['bi', 'bir', 'biry']) {
      await type(t);
      await wait(SEARCH_DELAY_MS - 50);
    }
    expect(asked).toHaveLength(0);
    await wait(50);
    expect(asked.map((a) => [a.q, a.area])).toEqual([['biry', null]]);
  });
  test('the chosen area is sent; a space at the end asks nothing new', async () => {
    mockArea.area = { area_id: 'madhapur', name: 'Madhapur' };
    await mount();
    await typeAndWait('kfc');
    await typeAndWait('kfc ');
    expect(asked.map((a) => [a.q, a.area])).toEqual([['kfc', 'madhapur']]);
  });
});

describe('late replies', () => {
  test('an old reply that arrives after the new one changes nothing', async () => {
    await mount();
    await typeAndWait('bir');
    await typeAndWait('mehfil');
    await asked[1].answer(OK(HIT('Mehfil')));
    expect(screen.getByText('Mehfil')).toBeTruthy();
    await asked[0].answer(OK(HIT('Old Biryani')));
    expect(screen.queryByText('Old Biryani')).toBeNull();
    expect(screen.getByText('Mehfil')).toBeTruthy();
  });
  test('an old reply that arrives BEFORE the new one is not shown either', async () => {
    await mount();
    await typeAndWait('bir');
    await typeAndWait('mehfil');
    await asked[0].answer(OK(HIT('Old Biryani')));
    expect(screen.queryByText('Old Biryani')).toBeNull();
  });
  test('an old FAILURE does not replace new results, nor a reply after clearing bring the list back', async () => {
    await mount();
    await typeAndWait('bir');
    await typeAndWait('mehfil');
    await asked[1].answer(OK(HIT('Mehfil')));
    await asked[0].answer({ status: 500, body: {} });
    expect(screen.getByText('Mehfil')).toBeTruthy();
    await typeAndWait('mehfi');
    await fireEvent.press(screen.getByRole('button', { name: 'Clear search' }));
    await asked[2].answer(OK(HIT('Ghost')));
    expect(screen.queryByText('Ghost')).toBeNull();
    expect(screen.getByText('Ask Dawat AI')).toBeTruthy();
  });
  test('after clearing, the next first letter does not bring the old results back', async () => {
    await mount();
    await typeAndWait('mehfil');
    await asked[0].answer(OK(HIT('Mehfil')));
    await fireEvent.press(screen.getByRole('button', { name: 'Clear search' }));
    await type('k');
    expect(screen.queryByText('Mehfil')).toBeNull();
    expect(screen.getByText('Type at least 2 letters.')).toBeTruthy();
  });
  test('the area changed meanwhile: the old area\'s reply is dropped', async () => {
    mockArea.area = { area_id: 'madhapur', name: 'Madhapur' };
    await mount();
    await typeAndWait('kfc');
    mockArea.area = { area_id: 'kukatpally', name: 'Kukatpally' };
    await screen.rerender(<Tree />);
    await wait(SEARCH_DELAY_MS);
    expect(asked.map((a) => a.area)).toEqual(['madhapur', 'kukatpally']);
    await asked[0].answer(OK(HIT('KFC Madhapur')));
    expect(screen.queryByText('KFC Madhapur')).toBeNull();
  });
});

describe('what is shown', () => {
  test('results in the server\'s order, with area, reason and an honest "too far"; a tap opens the menu and closes the keyboard', async () => {
    const dismiss = jest.spyOn(Keyboard, 'dismiss');
    await mount();
    await typeAndWait('biryani');
    await asked[0].answer({ status: 200, body: { status: 'ok', total: 579, results: [
      HIT('Zed Biryani'), HIT('Alpha', { matched_on: 'dish', matched: ['Veg Dum Biryani'] }), HIT('Far Place', { delivers: false, branch: { branch_id: 'b-far', label: 'x', area: 'Uppal', distance_km: 18.7 } })] } });
    const rows = screen.getAllByRole('button', { name: /Open menu$/ }).map((r) => r.props.accessibilityLabel);
    expect(rows[0]).toMatch(/^Zed Biryani\. Madhapur/);
    expect(rows[1]).toMatch(/^Alpha\..*Serves Veg Dum Biryani/);
    expect(rows[2]).toMatch(/Uppal · 18\.7 km.*Too far to deliver to your area/);
    expect(screen.getAllByText('Too far to deliver to your area')).toHaveLength(1);
    expect(screen.getByText('Showing the best 3 of 579 places')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: /^Alpha/ }));
    expect(mockRouter.push).toHaveBeenCalledWith({ pathname: '/restaurant/[branchId]', params: { branchId: 'b-Alpha' } });
    expect(dismiss).toHaveBeenCalled();
  });
  test('while searching, the rest of Home makes room; Clear brings it back', async () => {
    await mount();
    expect(screen.getByText('Ask Dawat AI')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Clear search' })).toBeNull();
    await typeAndWait('mehfil');
    await asked[0].answer(OK(HIT('Mehfil')));
    expect(screen.queryByText('Ask Dawat AI')).toBeNull();
    expect(screen.queryByText('Where should we deliver?')).toBeNull();
    expect(screen.getByText('© OpenStreetMap contributors')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Clear search' }));
    expect(box().props.value).toBe('');
    expect(screen.queryByText('Mehfil')).toBeNull();
    expect(screen.getByText('Where should we deliver?')).toBeTruthy();
  });
  test('old results stay, marked "Searching…", until the new ones come', async () => {
    await mount();
    await typeAndWait('mehf');
    await asked[0].answer(OK(HIT('Mehfil')));
    expect(screen.getByText('1 place')).toBeTruthy();
    await typeAndWait('mehfil');
    expect(screen.getByText('Mehfil')).toBeTruthy();
    expect(screen.getByText('Searching…')).toBeTruthy();
    await asked[1].answer(OK(HIT('Mehfil'), HIT('Mehfil Mandi House')));
    expect(screen.getByText('2 places')).toBeTruthy();
  });
  test('nothing found names what was typed, and is not said while the next letters load', async () => {
    await mount();
    await typeAndWait('xyzzy');
    await asked[0].answer(OK());
    expect(screen.getByText('Nothing found')).toBeTruthy();
    expect(screen.getByText(/matches "xyzzy"/)).toBeTruthy();
    await type('xyz');
    expect(screen.queryByText('Nothing found')).toBeNull();
  });
  test('a sleeping server: the waking message, then the results', async () => {
    await mount();
    await typeAndWait('mehfil');
    await wait(4_500);
    expect(screen.getAllByText(/Waking up the Dawat server/).length).toBeGreaterThan(0);
    await asked[0].answer(OK(HIT('Mehfil')));
    expect(screen.getByText('Mehfil')).toBeTruthy();
    expect(screen.queryByText(/Waking up/)).toBeNull();
  });
  test.each([
    ['too many searches', { status: 429, body: { detail: 'Too many searches in a short time. Please wait a moment and try again.' } }, /Too many searches/],
    ['an older server without search', { status: 404, body: { detail: 'Not Found' } }, /Search isn't available right now/],
    ['an answer without results', { status: 200, body: { status: 'unknown_area' } }, /Search isn't available right now/],
    ['no connection', 'network', /.+/],
  ] as [string, Reply | 'network', RegExp][])('%s: a message, and Try again asks again', async (_n, reply, words) => {
    await mount();
    await typeAndWait('mehfil');
    await asked[0].answer(reply);
    expect(screen.getByText("Couldn't load this")).toBeTruthy();
    expect(screen.getAllByText(words).length).toBeGreaterThan(0);
    await fireEvent.press(screen.getByRole('button', { name: 'Try again' }));
    await wait(SEARCH_DELAY_MS);
    await asked[1].answer(OK(HIT('Mehfil')));
    expect(screen.getByText('Mehfil')).toBeTruthy();
  });
  test('Android back clears the search first; with no search it is left alone', async () => {
    let back: (() => boolean | null | undefined) | null = null;
    const spy = jest.spyOn(BackHandler, 'addEventListener').mockImplementation((_e, cb) => {
      back = cb as () => boolean;
      return { remove: () => { back = null; } };
    });
    await mount();
    expect(back).toBeNull();
    await type('mehfil');
    let handled: unknown;
    await act(async () => void (handled = back!()));
    expect(handled).toBe(true);
    expect(box().props.value).toBe('');
    expect(back).toBeNull();
    spy.mockRestore();
  });
  test('the box takes at most the server\'s limit', async () => {
    await mount();
    expect(box().props.maxLength).toBe(MAX_LETTERS);
  });
});
