// Session 39: "Continue with Google" does not work yet (R4 is only a plan), so a release build must not show it.
// The build-time side is proven by `npm run check:release` (the label is a forbidden marker there).
// This file proves the render-time side: with __DEV__ off the button is absent, with it on it is present, and the
// rest of the sheet (real email login, Keep browsing) is unaffected.
import { render, screen, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession } from '@/lib/session';
import { PendingProvider } from '@/lib/pending';

jest.setTimeout(60_000);

jest.mock('@/lib/config', () => ({
  API_URL: 'http://localhost:8000',
  SUPABASE_URL: 'https://proj.supabase.co',
  SUPABASE_PUBLISHABLE_KEY: 'pk-public',
  EMAIL_LOGIN_CONFIGURED: true,
}));
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async () => null),
  setItemAsync: jest.fn(async () => undefined),
  deleteItemAsync: jest.fn(async () => undefined),
}));
jest.mock('expo-router', () => ({ router: { canGoBack: () => true, back: jest.fn(), replace: jest.fn(), push: jest.fn() } }));

const g = globalThis as unknown as { __DEV__: boolean };
const originalDev = g.__DEV__;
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
  delete process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN;
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async () => ({ ok: true, status: 200, text: async () => '{}' }));
});
afterEach(() => {
  g.__DEV__ = originalDev;
});

test('release (__DEV__ off): no Google button, no "not set up" message, the real email login and Keep browsing remain', async () => {
  g.__DEV__ = false;
  await show();
  expect(screen.queryByRole('button', { name: 'Continue with Google' })).toBeNull();
  expect(screen.queryByText(/Google/i)).toBeNull();
  expect(screen.getByRole('button', { name: 'Continue with email' })).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Keep browsing' })).toBeTruthy();
});

test('development (__DEV__ on): the placeholder button is still there (control, so the test above can fail)', async () => {
  g.__DEV__ = true;
  await show();
  expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeTruthy();
});
