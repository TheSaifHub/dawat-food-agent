import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession, type Session } from '@/lib/session';
import { PendingProvider } from '@/lib/pending';
import { WALLET_LABEL } from '@/lib/wallet';
import { contrast } from '@/theme/contrast';
import { MIN_TARGET, colors } from '@/theme/tokens';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const fs = require('fs');
// eslint-disable-next-line @typescript-eslint/no-require-imports
const path = require('path');
declare const __dirname: string;

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
const mockRouter = { push: jest.fn(), replace: jest.fn(), navigate: jest.fn(), back: jest.fn(), canGoBack: () => true };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  router: mockRouter,
  useFocusEffect: (cb: () => void | (() => void)) => require('react').useEffect(cb, [cb]), // eslint-disable-line @typescript-eslint/no-require-imports
}));

jest.setTimeout(30_000);

const USERS: Record<string, { user_id: string; display_name: string; is_demo: boolean; name_confirmed: boolean; account_name: string }> = {
  tokA: { user_id: 'uA', display_name: 'Asha Rao', is_demo: false, name_confirmed: true, account_name: 'Asha Rao' },
  tokB: { user_id: 'uB', display_name: 'Bilal Khan', is_demo: false, name_confirmed: true, account_name: 'Bilal Khan' },
};
const TXN = (n: number, amount: number, kind: string, balance_after: number) => ({ txn_id: `t${n}`, amount, kind, balance_after, created_at: `2026-12-0${n}T05:30:00+00:00` });
// newest first, as the server sends it. The balance (777) is NOT the sum of the rows on purpose: the app must show the server's number.
const WALLET = {
  status: 'ok', balance: 777, label: WALLET_LABEL, min_topup: 100, max_topup: 5000, max_balance: 10000, topups_left_today: 5, topups_per_day: 5,
  transactions: [TXN(4, 408, 'refund', 777), TXN(3, -408, 'order_payment', 369), TXN(2, 200, 'topup', 777), TXN(1, 1000, 'demo_credit', 1000)],
};

type Req = { path: string; method: string; auth: string | null; body: unknown };
type Reply = { status: number; body?: unknown };
let reqs: Req[];
let routes: Record<string, (r: Req) => Reply | Promise<Reply>>;
let session: Session;
function Probe() {
  session = useSession();
  return null;
}

beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tokA');
  Object.values(mockRouter).forEach((f) => typeof f === 'function' && 'mockClear' in f && (f as jest.Mock).mockClear());
  reqs = [];
  routes = {
    'GET /me/preferences': () => ({ status: 200, body: { status: 'ok', preferences: {} } }),
    'GET /me/addresses': () => ({ status: 200, body: { status: 'empty', addresses: [] } }),
    'GET /wallet': () => ({ status: 200, body: WALLET }),
  };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init?: { method?: string; body?: string; headers?: Record<string, string> }) => {
    const p = url.replace('http://localhost:8000', '');
    const r: Req = { path: p, method: init?.method ?? 'GET', auth: init?.headers?.Authorization ?? null, body: init?.body ? JSON.parse(init.body) : undefined };
    reqs.push(r);
    let reply: Reply;
    if (p === '/me') {
      const u = r.auth ? USERS[r.auth.replace('Bearer ', '')] : undefined;
      reply = u ? { status: 200, body: u } : { status: 401, body: { detail: 'no' } };
    } else {
      const h = routes[`${r.method} ${p.split('?')[0]}`];
      reply = h ? await h(r) : { status: 404, body: { detail: 'unrouted' } };
    }
    return { ok: reply.status < 300, status: reply.status, text: async () => JSON.stringify(reply.body) };
  });
});

const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
    <SessionProvider>
      <PendingProvider>
        <Probe />
        {ui}
      </PendingProvider>
    </SessionProvider>
  </SafeAreaProvider>
);
const ProfileScreen = () => require('@/app/(tabs)/profile').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
const text = () => JSON.stringify(screen.toJSON(), (k, v) => (k === 'refreshControl' ? undefined : v));
beforeAll(() => {
  require('@/app/(tabs)/profile'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);

describe('the wallet on Profile', () => {
  test('shows the SERVER balance (never a sum of the rows), the label, and the rows newest first', async () => {
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByText('₹777')).toBeTruthy();
    expect(screen.getAllByText(WALLET_LABEL).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByLabelText(`Test wallet balance: ₹777. ${WALLET_LABEL}`)).toBeTruthy();
    const t = text();
    const order = ['Refund for a cancelled order', 'Paid for an order', 'Added money', 'Starter test credit'].map((s) => t.indexOf(s));
    expect(order.every((i) => i > -1)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order); // the server's order is kept
  });

  test('each row says the sign in words and symbol, and what the balance was after it', async () => {
    const S = ProfileScreen();
    await render(wrap(<S />));
    await screen.findByText('₹777');
    expect(screen.getByText('+₹408')).toBeTruthy();
    expect(screen.getByText('-₹408')).toBeTruthy();
    expect(screen.getByText('+₹200')).toBeTruthy();
    expect(screen.getByLabelText(/^Paid for an order, minus ₹408, .*, balance after ₹369$/)).toBeTruthy();
    expect(screen.getByLabelText(/^Refund for a cancelled order, plus ₹408, .*, balance after ₹777$/)).toBeTruthy();
    expect(screen.getByText('Balance ₹369')).toBeTruthy();
  });

  test('reading the wallet is a GET with the token and changes nothing', async () => {
    const S = ProfileScreen();
    await render(wrap(<S />));
    await screen.findByText('₹777');
    const w = reqs.filter((r) => r.path.startsWith('/wallet'));
    expect(w).toEqual([{ path: '/wallet?limit=20', method: 'GET', auth: 'Bearer tokA', body: undefined }]);
    expect(reqs.filter((r) => r.method !== 'GET')).toEqual([]);
  });

  test('an empty ledger says so, and still shows the balance', async () => {
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, balance: 0, transactions: [] } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByText('No wallet activity yet.')).toBeTruthy();
    expect(screen.getByText('₹0')).toBeTruthy();
  });

  test('an unknown ledger kind shows plain words, never the code name', async () => {
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, transactions: [TXN(1, 50, 'brand_new_kind', 827)] } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByText('Wallet entry')).toBeTruthy();
    expect(text()).not.toContain('brand_new_kind');
  });

  test('a row whose time cannot be read shows no date at all (never a made-up one)', async () => {
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, transactions: [{ ...TXN(1, 50, 'topup', 827), created_at: 'garbage' }] } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByLabelText('Added money, plus ₹50, balance after ₹827')).toBeTruthy();
    expect(text()).not.toMatch(/Today|Invalid/);
  });

  test('a failed wallet shows its own error with Try again, the rest of Profile still works, and Try again asks again', async () => {
    let n = 0;
    routes['GET /wallet'] = () => (++n === 1 ? { status: 500, body: { message: 'boom' } } : { status: 200, body: WALLET });
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByText('Saved preferences')).toBeTruthy();
    fireEvent.press(await screen.findByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('₹777')).toBeTruthy();
    expect(n).toBe(2);
  });

  test('a malformed answer is an error, not a zero balance', async () => {
    routes['GET /wallet'] = () => ({ status: 200, body: { status: 'weird' } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeTruthy();
    expect(screen.queryByText('₹0')).toBeNull();
  });

  test.each([
    ['no balance and no history', { status: 'ok' }],
    ['a balance but no history list', { status: 'ok', balance: 5 }],
    ['a history but a text balance', { status: 'ok', balance: '5', transactions: [] }],
    ['nothing at all', null],
  ])('an answer with %s is an error with Try again, never a crash or a zero balance', async (_n, body) => {
    routes['GET /wallet'] = () => ({ status: 200, body });
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByText("The wallet didn't load. Please try again.")).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
    expect(screen.queryByText('₹0')).toBeNull();
    expect(screen.getByText('Saved preferences')).toBeTruthy(); // the rest of Profile is fine
  });

  test('the wallet is per user: signing in as someone else never shows the first user\'s wallet', async () => {
    routes['GET /wallet'] = (r) => ({ status: 200, body: r.auth === 'Bearer tokA' ? WALLET : { ...WALLET, balance: 55, transactions: [TXN(1, 55, 'demo_credit', 55)] } });
    const S = ProfileScreen();
    await render(wrap(<S />));
    expect(await screen.findByText('₹777')).toBeTruthy();
    await act(async () => {
      await session.signOut();
      await session.signInWithToken('tokB');
    });
    expect(await screen.findByText('₹55')).toBeTruthy();
    expect(text()).not.toContain('₹777');
    expect(text()).not.toContain('Refund for a cancelled order');
  });

  test('pulling to refresh reads the wallet again', async () => {
    const S = ProfileScreen();
    await render(wrap(<S />));
    await screen.findByText('₹777');
    const before = reqs.filter((r) => r.path.startsWith('/wallet')).length;
    routes['GET /wallet'] = () => ({ status: 200, body: { ...WALLET, balance: 900 } });
    await act(async () => {
      screen.getByTestId('screen-scroll').props.refreshControl.props.onRefresh();
    });
    expect(await screen.findByText('₹900')).toBeTruthy();
    expect(reqs.filter((r) => r.path.startsWith('/wallet')).length).toBe(before + 1);
  });

  test('a guest never loads a wallet', async () => {
    mockStore.clear();
    const S = ProfileScreen();
    await render(wrap(<S />));
    await waitFor(() => expect(session.state.status).toBe('signedOut'));
    expect(reqs.filter((r) => r.path.startsWith('/wallet'))).toEqual([]);
  });
});

describe('the source files', () => {
  const read = (p: string) => fs.readFileSync(path.join(__dirname, '..', 'src', p), 'utf8') as string;
  test('the wallet components add nothing up and keep no balance of their own', () => {
    const code = (read('components/WalletParts.tsx') + read('lib/wallet.ts')).replace(/\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '');
    expect(code).not.toMatch(/\.reduce\(/);
    expect(code).not.toMatch(/console\./);
    expect(code).not.toMatch(/AsyncStorage|SecureStore/);
    expect(code).not.toMatch(/user_id|userId/);
  });
  test('the label is on the tile, and Profile shows the tile for signed-in users only through the account gate', () => {
    expect(read('components/WalletParts.tsx')).toMatch(/WALLET_LABEL/);
    expect(read('app/(tabs)/profile.tsx')).toMatch(/forAccount\(Profile/);
  });
});

describe('colours and sizes of the wallet components', () => {
  const read = (p: string) => fs.readFileSync(path.join(__dirname, '..', 'src', p), 'utf8') as string;
  const parts = read('components/WalletParts.tsx').replace(/\r\n/g, '\n');
  const body = (name: string) => {
    const start = parts.indexOf(`export function ${name}`);
    const next = parts.indexOf('\nexport function', start + 1);
    return parts.slice(start, next === -1 ? undefined : next);
  };

  test('the balance tile is navy with white text only (12.4:1), no muted, ink or coral text on it', () => {
    const tile = body('WalletTile');
    expect(tile).toMatch(/backgroundColor: colors\.navy/);
    expect(contrast(colors.white, colors.navy)).toBeGreaterThanOrEqual(4.5);
    const used = [...tile.matchAll(/color=\{colors\.(\w+)\}/g)].map((m) => m[1]);
    expect(used.length).toBeGreaterThanOrEqual(3);
    expect(new Set(used)).toEqual(new Set(['white']));
  });
  test('the history rows are on a white card: ink and muted text only (both pass 4.5:1), never coral or white text', () => {
    expect(contrast(colors.ink, colors.card)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(colors.muted, colors.card)).toBeGreaterThanOrEqual(4.5);
    const rows = body('TxnRow') + body('WalletHistory');
    const used = new Set([...rows.matchAll(/color=\{colors\.(\w+)\}/g)].map((m) => m[1]));
    expect([...used].every((c) => c === 'muted' || c === 'ink')).toBe(true);
    expect(rows).not.toMatch(/colors\.accent|colors\.white/);
  });
  test('the sign is never carried by colour alone: it is written (+/-) and spoken (plus/minus)', () => {
    const rows = body('TxnRow');
    expect(rows).toMatch(/signedRupees\(t\.amount\)/);
    expect(rows).toMatch(/spokenRupees\(t\.amount\)/);
  });
  test('the only touchable on the tile is the shared Button (52pt tall, above the 44pt minimum) and it says what it adds money to', () => {
    expect(MIN_TARGET).toBe(44);
    const tile = body('WalletTile');
    expect(tile).toMatch(/<Button label="Add money" accessibilityLabel="Add money to the test wallet"/);
    expect(tile).not.toMatch(/<Pressable/);
  });
  test('every figure comes through rupees() (one rupee format across the app)', () => {
    expect(parts).not.toMatch(/toLocaleString|toFixed/);
  });
});
