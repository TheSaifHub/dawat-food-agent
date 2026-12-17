import { render, screen, fireEvent, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { IntroScreen } from '@/components/IntroScreen';
import { INTRO_POINTS, markIntroSeen, readIntroSeen } from '@/lib/intro';

const store: Record<string, string> = {};
jest.mock('expo-secure-store', () => ({
  getItemAsync: async (k: string) => store[k] ?? null,
  setItemAsync: async (k: string, v: string) => {
    store[k] = v;
  },
  deleteItemAsync: async (k: string) => {
    delete store[k];
  },
}));
const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>{ui}</SafeAreaProvider>
);

describe('welcome screen (release v1)', () => {
  test('says plainly what is real and what is simulated, and no food or money moves', async () => {
    await render(wrap(<IntroScreen onDone={() => {}} />));
    expect(screen.getByText('Welcome to Dawat')).toBeTruthy();
    for (const p of INTRO_POINTS) expect(screen.getByText(p)).toBeTruthy();
    expect(INTRO_POINTS.join(' ')).toMatch(/real, from OpenStreetMap/);
    expect(INTRO_POINTS.join(' ')).toMatch(/simulated/);
    expect(INTRO_POINTS.join(' ')).toMatch(/No food is delivered and no real money is charged/);
    expect(INTRO_POINTS.join(' ')).toMatch(/not affiliated/i);
    expect(screen.getByText('© OpenStreetMap contributors')).toBeTruthy();
  });
  test('the button calls onDone', async () => {
    const done = jest.fn();
    await render(wrap(<IntroScreen onDone={done} />));
    await fireEvent.press(screen.getByLabelText("Got it, let's explore"));
    expect(done).toHaveBeenCalledTimes(1);
  });
  test('the seen flag is remembered, is false at first, and does not depend on any user', async () => {
    expect(await readIntroSeen()).toBe(false);
    await markIntroSeen();
    await waitFor(async () => expect(await readIntroSeen()).toBe(true));
    expect(Object.keys(store)).toEqual(['dawat.intro_seen']);
  });
});
