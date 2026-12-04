// R1e (Session 38): which email option the Welcome sheet shows in which build.
//   NOT configured (no public Supabase values, dev switch off): no email option at all (nothing that cannot work).
//   Local dev mode (dev switch on): ONLY the clearly labelled fake, which talks to the local /dev/auth/email routes,
//     keeps no refresh token, and never calls Supabase.
// The real option (configured, dev switch off) is covered end to end in email-flow.test.tsx.
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession } from '@/lib/session';
import { PendingProvider } from '@/lib/pending';

jest.setTimeout(60_000);

const mockCfg = { configured: false };
jest.mock('@/lib/config', () => ({
  API_URL: 'http://localhost:8000',
  SUPABASE_URL: 'https://proj.supabase.co',
  SUPABASE_PUBLISHABLE_KEY: 'pk-public',
  get EMAIL_LOGIN_CONFIGURED() {
    return mockCfg.configured;
  },
}));
const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
jest.mock('expo-router', () => ({ router: { canGoBack: () => true, back: jest.fn(), replace: jest.fn(), push: jest.fn() } }));

type Call = { url: string; body: unknown };
let calls: Call[];
let sess: ReturnType<typeof useSession>;
function Probe() {
  sess = useSession();
  return null;
}
const Welcome = () => require('@/app/welcome').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
const show = async () => {
  const W = Welcome();
  await render(
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <SessionProvider>
        <PendingProvider>
          <Probe />
          <W />
        </PendingProvider>
      </SessionProvider>
    </SafeAreaProvider>,
  );
  await waitFor(() => expect(sess.state.status).toBe('signedOut'));
};

beforeAll(() => {
  require('@/app/welcome'); // eslint-disable-line @typescript-eslint/no-require-imports
}, 180_000);
beforeEach(() => {
  mockStore.clear();
  calls = [];
  mockCfg.configured = false;
  delete process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN;
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const body = init?.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ url, body });
    let out: unknown = {};
    let status = 200;
    if (url.endsWith('/dev/auth/email/verify')) out = body.code === '123456' ? { access_token: 'dev-token', expires_at: 1, user_id: 'u' } : ((status = 400), { detail: "That code didn't work. It may be wrong or expired. Check it, or send a new code." });
    else if (url.endsWith('/dev/auth/email/start')) out = { status: 'sent' };
    else if (url.endsWith('/me')) out = { user_id: 'u', display_name: 'Dawat user', is_demo: false, name_confirmed: true, account_name: null, sign_in: 'email', email_masked: 'a•••@example.com' };
    return { ok: status < 300, status, text: async () => JSON.stringify(out) };
  });
});
afterAll(() => {
  delete process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN;
});

describe('not configured', () => {
  test('no email option at all, and nothing is requested; Google and Keep browsing remain', async () => {
    await show();
    expect(screen.queryByRole('button', { name: /Continue with email/ })).toBeNull();
    expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Keep browsing' })).toBeTruthy();
    expect(calls).toEqual([]);
  });
});

describe('configured, dev switch off (a real build)', () => {
  test('the real option, with no local-demo wording and no dev buttons', async () => {
    mockCfg.configured = true;
    await show();
    expect(screen.getByRole('button', { name: 'Continue with email' })).toBeTruthy();
    expect(screen.queryByText(/Local sign-in|New fake user|Seed user|Local demo|mobile number/i)).toBeNull();
  });
});

describe('local dev mode', () => {
  test('only the labelled fake (and the dev buttons), never the real option, even if Supabase values are set', async () => {
    mockCfg.configured = true; // worst case: both would be possible
    process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN = '1';
    await show();
    expect(screen.getAllByRole('button', { name: /^Continue with email/ })).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Continue with email. Local demo.' })).toBeTruthy();
    expect(screen.getByText('Local sign-in (dev only)')).toBeTruthy();
  });

  test('the fake: says Local demo, uses the local routes, keeps no refresh token, never calls Supabase', async () => {
    process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN = '1';
    await show();
    await fireEvent.press(screen.getByRole('button', { name: 'Continue with email. Local demo.' }));
    expect(await screen.findByText(/no email is sent/i)).toBeTruthy();
    expect(screen.getByText('Local demo')).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText('Email address'), 'Asha@Example.com');
    await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
    await screen.findByLabelText('Code');
    await fireEvent.changeText(screen.getByLabelText('Code'), '123456');
    await fireEvent.press(screen.getByRole('button', { name: 'Verify and continue' }));
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(calls.filter((c) => c.url.includes('/dev/auth/email/'))).toEqual([
      { url: 'http://localhost:8000/dev/auth/email/start', body: { email: 'asha@example.com' } },
      { url: 'http://localhost:8000/dev/auth/email/verify', body: { email: 'asha@example.com', code: '123456' } },
    ]);
    expect(calls.some((c) => c.url.includes('supabase.co'))).toBe(false);
    expect(mockStore.get('dawat.access_token')).toBe('dev-token');
    expect(mockStore.has('dawat.refresh_token')).toBe(false);
  });

  test('the fake: a wrong code shows the backend\'s message and signs nobody in', async () => {
    process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN = '1';
    await show();
    await fireEvent.press(screen.getByRole('button', { name: 'Continue with email. Local demo.' }));
    await fireEvent.changeText(await screen.findByLabelText('Email address'), 'asha@example.com');
    await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
    await fireEvent.changeText(await screen.findByLabelText('Code'), '000000');
    await fireEvent.press(screen.getByRole('button', { name: 'Verify and continue' }));
    expect(await screen.findByText(/wrong or expired/)).toBeTruthy();
    expect(sess.state.status).toBe('signedOut');
    expect(mockStore.size).toBe(0);
  });

  test('the fake: when the backend cannot be reached, it says so (offline), not "wrong code"', async () => {
    process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN = '1';
    await show();
    (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async () => {
      throw new TypeError('Network request failed');
    });
    await fireEvent.press(screen.getByRole('button', { name: 'Continue with email. Local demo.' }));
    await fireEvent.changeText(await screen.findByLabelText('Email address'), 'asha@example.com');
    await fireEvent.press(screen.getByRole('button', { name: 'Send code' }));
    expect(await screen.findByText(/Couldn't reach|connection|Can't reach|reach/i)).toBeTruthy();
    expect(screen.queryByLabelText('Code')).toBeNull();
  });
});
