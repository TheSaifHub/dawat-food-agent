// The Profile "Signed in with" line (Session 37, Saif's wording): a phone account reads "Signed in with mobile number"
// and shows the MASKED number the server sent ("+91 ••••• 00001"). Google reads "Signed in with Google". If the server
// says nothing about how the user signed in, the line is left out: never a wrong guess (it used to say Google for everyone).
import { render, screen } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider } from '@/lib/session';
import { PendingProvider } from '@/lib/pending';
import { signInLine, spokenEmail } from '@/lib/account';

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

const MASKED = '+91 ••••• 00001';
const EMASKED = 'a•••@gmail.com';
const BASE = { user_id: 'u1', display_name: 'Saif Test', is_demo: false, name_confirmed: true, account_name: null };
let me: Record<string, unknown>;

beforeAll(() => {
  require('@/app/(tabs)/profile'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);

beforeEach(() => {
  mockStore.clear();
  mockStore.set('dawat.access_token', 'tok');
  me = { ...BASE };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string) => {
    const p = url.replace('http://localhost:8000', '').split('?')[0];
    const body = p === '/me' ? me : p === '/me/preferences' ? { status: 'ok', preferences: {} } : p === '/me/addresses' ? { status: 'ok', addresses: [] } : {};
    return { ok: true, status: 200, text: async () => JSON.stringify(body) };
  });
});

const Profile = () => require('@/app/(tabs)/profile').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
const show = async () => {
  const P = Profile();
  await render(
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <SessionProvider>
        <PendingProvider>
          <P />
        </PendingProvider>
      </SessionProvider>
    </SafeAreaProvider>,
  );
  expect(await screen.findByText('Saif Test')).toBeTruthy();
};
const text = () => JSON.stringify(screen.toJSON(), (k, v) => (k === 'refreshControl' ? undefined : v));

describe('signInLine (pure)', () => {
  const m = (over: Record<string, unknown>) => ({ ...BASE, ...over }) as Parameters<typeof signInLine>[0];
  test('phone: the wording and the server\'s masked number', () => {
    expect(signInLine(m({ sign_in: 'phone', phone_masked: MASKED }))).toEqual({ text: 'Signed in with mobile number', masked: MASKED, spoken: 'Mobile number ending 00001' });
  });
  test('phone without a masked number still says how, and shows no number', () => {
    expect(signInLine(m({ sign_in: 'phone', phone_masked: null }))).toEqual({ text: 'Signed in with mobile number', masked: null, spoken: null });
    expect(signInLine(m({ sign_in: 'phone' }))).toEqual({ text: 'Signed in with mobile number', masked: null, spoken: null });
    expect(signInLine(m({ sign_in: 'phone', phone_masked: '' }))).toEqual({ text: 'Signed in with mobile number', masked: null, spoken: null });
  });
  test('google never shows a number, even if one were sent', () => {
    expect(signInLine(m({ sign_in: 'google', phone_masked: MASKED, email_masked: EMASKED }))).toEqual({ text: 'Signed in with Google', masked: null, spoken: null });
  });
  test('email: the wording and the server\'s masked address, read aloud without the bullets', () => {
    expect(signInLine(m({ sign_in: 'email', email_masked: EMASKED }))).toEqual({
      text: 'Signed in with email',
      masked: EMASKED,
      spoken: 'Email address starting with a, at gmail.com',
    });
  });
  test('email without a masked address still says how, and shows no address', () => {
    for (const v of [null, undefined, '']) {
      expect(signInLine(m({ sign_in: 'email', email_masked: v }))).toEqual({ text: 'Signed in with email', masked: null, spoken: null });
    }
  });
  test('an email account never shows a phone line, and a phone account never an email line', () => {
    expect(signInLine(m({ sign_in: 'email', email_masked: EMASKED, phone_masked: MASKED }))?.masked).toBe(EMASKED);
    expect(signInLine(m({ sign_in: 'phone', phone_masked: MASKED, email_masked: EMASKED }))?.masked).toBe(MASKED);
  });
  test('spokenEmail', () => {
    expect(spokenEmail('a•••@gmail.com')).toBe('Email address starting with a, at gmail.com');
    expect(spokenEmail('•••')).toBe('Email address hidden');
    expect(spokenEmail('')).toBe('Email address hidden');
  });
  test.each([[undefined], [null], ['sms'], ['github'], ['']])('%p says nothing', (v) => {
    expect(signInLine(m({ sign_in: v as never }))).toBeNull();
  });
});

describe('the Profile card', () => {
  test('a phone account: "Signed in with mobile number" and the masked number, not Google', async () => {
    me = { ...BASE, sign_in: 'phone', phone_masked: MASKED };
    await show();
    expect(screen.getByText('Signed in with mobile number')).toBeTruthy();
    expect(screen.getByText(MASKED)).toBeTruthy();
    expect(screen.queryByText(/Google/)).toBeNull();
  });
  test('the masked number reads aloud as its ending, not as a row of bullets', async () => {
    me = { ...BASE, sign_in: 'phone', phone_masked: MASKED };
    await show();
    expect(screen.getByLabelText('Mobile number ending 00001')).toBeTruthy();
  });
  test('only what the server sent is shown: no full number appears anywhere', async () => {
    me = { ...BASE, sign_in: 'phone', phone_masked: MASKED };
    await show();
    expect(text()).not.toMatch(/9000000001|9\d{9}/);
  });
  test('an email account: "Signed in with email" and the masked address, not Google, not a number', async () => {
    me = { ...BASE, sign_in: 'email', email_masked: EMASKED, phone_masked: null };
    await show();
    expect(screen.getByText('Signed in with email')).toBeTruthy();
    expect(screen.getByText(EMASKED)).toBeTruthy();
    expect(screen.getByLabelText('Email address starting with a, at gmail.com')).toBeTruthy();
    expect(screen.queryByText(/Google/)).toBeNull();
    expect(screen.queryByText(/mobile number/i)).toBeNull();
  });
  test('only what the server sent is shown: no full email address appears anywhere', async () => {
    me = { ...BASE, sign_in: 'email', email_masked: EMASKED };
    await show();
    expect(text()).not.toMatch(/asha|@gmail\.com.*@/i);
    expect(text().match(/@/g)?.length).toBe(1); // only the one masked line carries an @ (the spoken label says "at")
  });
  test('a Google account: "Signed in with Google", no number line', async () => {
    me = { ...BASE, sign_in: 'google', phone_masked: null };
    await show();
    expect(screen.getByText('Signed in with Google')).toBeTruthy();
    expect(screen.queryByText(/mobile number/i)).toBeNull();
    expect(text()).not.toContain('•');
  });
  test('an account the server does not describe shows no "Signed in with" line at all', async () => {
    await show();
    expect(screen.queryByText(/Signed in with/)).toBeNull();
    expect(screen.queryByText(/Google/)).toBeNull();
  });
  test('an older server that sends neither field behaves the same (nothing wrong is said)', async () => {
    me = { ...BASE };
    await show();
    expect(screen.queryByText(/Signed in with/)).toBeNull();
  });
});

// eslint-disable-next-line @typescript-eslint/no-require-imports
const fs = require('fs');
// eslint-disable-next-line @typescript-eslint/no-require-imports
const path = require('path');
declare const __dirname: string;

describe('source rule', () => {
  test('the Profile no longer has a fixed "Signed in with Google" line (it comes from signInLine)', () => {
    const src = fs.readFileSync(path.join(__dirname, '..', 'src', 'app', '(tabs)', 'profile.tsx'), 'utf8') as string;
    expect(src).not.toContain('Signed in with Google');
    expect(src).toContain('signInLine(');
  });
});
