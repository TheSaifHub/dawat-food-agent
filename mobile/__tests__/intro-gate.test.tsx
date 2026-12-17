// The Gate shows the one-time welcome before Home, once per install, whoever is (or is not) signed in.
import { render, screen, fireEvent, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { Gate } from '@/components/Gate';

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
const mockValue = { state: { status: 'signedOut' }, retry: jest.fn() }; // one stable object, like the real provider's
jest.mock('@/lib/session', () => ({ useSession: () => mockValue }));
jest.mock('@/components/AppStack', () => ({ AppStack: () => { const { Text } = require('react-native'); return <Text>HOME-STACK</Text>; } }));
jest.mock('@/components/PendingRunner', () => ({ PendingRunner: () => null }));
jest.mock('@/components/NameModal', () => ({ NameModal: () => null }));

const wrap = () => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
    <Gate />
  </SafeAreaProvider>
);

beforeEach(() => mockStore.clear());

test('first launch: the welcome comes first, Home is not reachable until "Got it", and the flag is saved', async () => {
  await render(wrap());
  expect(await screen.findByText('Welcome to Dawat')).toBeTruthy();
  expect(screen.queryByText('HOME-STACK')).toBeNull();
  await fireEvent.press(screen.getByLabelText("Got it, let's explore"));
  expect(await screen.findByText('HOME-STACK')).toBeTruthy();
  await waitFor(() => expect(mockStore.get('dawat.intro_seen')).toBe('1'));
});

test('second launch: straight to the app', async () => {
  mockStore.set('dawat.intro_seen', '1');
  await render(wrap());
  expect(await screen.findByText('HOME-STACK')).toBeTruthy();
  expect(screen.queryByText('Welcome to Dawat')).toBeNull();
});
