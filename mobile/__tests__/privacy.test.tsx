// R3 privacy notice (Session 39, D-100). The text must say what the app really stores, say the demo is simulated, say how to
// delete the account (and match the delete screen), promise nothing the app cannot keep, and be reachable by a guest.
import { fireEvent, render, screen } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import Privacy from '@/app/privacy';
import { PRIVACY_SECTIONS, PRIVACY_TITLE } from '@/lib/privacy';
import { CONFIRM_WORD, DELETED_LIST } from '@/lib/delete-account';

declare const __dirname: string;
const mockBack = jest.fn();
jest.mock('expo-router', () => ({ router: { back: () => mockBack(), canGoBack: () => true, replace: jest.fn(), push: jest.fn(), navigate: jest.fn() } }));

const read = (rel: string) => require('fs').readFileSync(require('path').join(__dirname, '..', 'src', rel), 'utf8').replace(/\r\n/g, '\n') as string;
const all = PRIVACY_SECTIONS.map((s) => `${s.title}\n${s.lines.join('\n')}`).join('\n\n');
const section = (title: string) => PRIVACY_SECTIONS.find((s) => s.title === title)!.lines.join(' ');

describe('what it says', () => {
  test('it names what is stored: name, email or phone, orders, chat, cart, preferences, addresses', () => {
    const s = section('What Dawat stores about you').toLowerCase();
    for (const w of ['name', 'email', 'phone', 'orders', 'chats', 'cart', 'preferences', 'addresses']) expect(s).toContain(w);
  });
  test('it names the test wallet: its balance and history of top-ups, payments and refunds', () => {
    const s = section('What Dawat stores about you').toLowerCase();
    for (const w of ['test wallet', 'balance', 'history', 'top-ups', 'payments', 'refunds']) expect(s).toContain(w);
  });
  test('it names the stars, what others can see of them, and that deleting takes them out of the averages (feature 2B)', () => {
    expect(section('What Dawat stores about you')).toContain("the stars you give dishes. Others see only a dish's average and count");
    expect(section('Deleting your data')).toMatch(/dish ratings/);
    expect(section('Deleting your data')).toMatch(/stars leave the averages/);
    expect(DELETED_LIST.join(' ')).toMatch(/stars you gave dishes/);
  });
  test('it says why, and that chat text goes to an AI service', () => {
    const s = section('Why');
    expect(s).toMatch(/only to run the app/i);
    expect(s).toMatch(/Gemini/);
    expect(s).toMatch(/Groq/);
    expect(s).toMatch(/text of your chat/);
  });
  test('it says the demo is simulated: menus, prices, orders, payments, tracking; and no real money', () => {
    const s = section('This is a demo').toLowerCase();
    for (const w of ['menus', 'prices', 'orders', 'payments', 'tracking', 'simulated', 'no real money']) expect(s).toContain(w);
    expect(s).toContain('openstreetmap');
  });
  test('it says the wallet is test money only and cannot be paid out or turned into real money', () => {
    const s = section('This is a demo');
    expect(s).toMatch(/test wallet holds test money only/i);
    expect(s).toMatch(/cannot be paid out or turned into real money/i);
  });
  test('it tells people not to type real card details into the chat', () => {
    expect(section('This is a demo')).toMatch(/do not type real card details/i);
  });
  test('it says how to delete, matches the delete screen, and covers everything that screen lists', () => {
    const s = section('Deleting your data');
    expect(s).toContain('Profile');
    expect(s).toContain('Delete my account');
    expect(s).toContain(CONFIRM_WORD);
    for (const w of ['profile', 'cart', 'orders', 'payment records', 'test wallet', 'chats', 'preferences', 'addresses', 'sign-in']) expect(s.toLowerCase()).toContain(w);
    expect(DELETED_LIST.length).toBeGreaterThanOrEqual(7);
  });
  test('it promises nothing the app cannot keep: no "encrypted", "secure", "anonymous", "never shared", "GDPR"', () => {
    for (const w of [/encrypt/i, /\bsecure\b/i, /anonym/i, /never (be )?shared/i, /gdpr/i, /guarantee/i]) expect(all).not.toMatch(w);
  });
  test('it is short: four sections, no section over five lines, under 1,500 characters', () => {
    expect(PRIVACY_SECTIONS).toHaveLength(4);
    for (const s of PRIVACY_SECTIONS) expect(s.lines.length).toBeLessThanOrEqual(5);
    expect(all.length).toBeLessThan(1500);
  });
});

describe('the app really has no analytics or ads (the notice says so)', () => {
  test('no analytics, crash-reporting or ad package is installed', () => {
    const pkg = JSON.parse(require('fs').readFileSync(require('path').join(__dirname, '..', 'package.json'), 'utf8'));
    const names = Object.keys({ ...pkg.dependencies, ...pkg.devDependencies }).join(' ');
    expect(names).not.toMatch(/analytics|sentry|firebase|amplitude|mixpanel|crashlytics|segment|admob|facebook|posthog|bugsnag/i);
  });
});

describe('the screen', () => {
  const mount = async () =>
    render(
      <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
        <Privacy />
      </SafeAreaProvider>,
    );
  test('shows the title and every line, with no login and no network call', async () => {
    const fetchSpy = jest.fn();
    (globalThis as unknown as { fetch: unknown }).fetch = fetchSpy;
    await mount();
    expect(screen.getByRole('header', { name: PRIVACY_TITLE })).toBeTruthy();
    for (const s of PRIVACY_SECTIONS) {
      expect(screen.getByRole('header', { name: s.title })).toBeTruthy();
      for (const l of s.lines) expect(screen.getByText(`• ${l}`)).toBeTruthy();
    }
    expect(fetchSpy).not.toHaveBeenCalled();
  });
  test('shows the OpenStreetMap credit', async () => {
    await mount();
    expect(screen.getByText('© OpenStreetMap contributors')).toBeTruthy();
  });
  test('Back goes back', async () => {
    await mount();
    await fireEvent.press(screen.getByRole('button', { name: 'Back' }));
    expect(mockBack).toHaveBeenCalled();
  });
});

describe('where it can be reached from', () => {
  test('the log-in screen links to it', () => {
    expect(read('app/welcome.tsx')).toMatch(/label="Privacy"[^\n]*router\.push\('\/privacy'\)/);
  });
  test('Profile (About Dawat) links to it, below the About heading', () => {
    const p = read('app/(tabs)/profile.tsx');
    expect(p).toMatch(/label="Privacy"[^\n]*router\.push\('\/privacy'\)/);
    expect(p.indexOf('About Dawat')).toBeLessThan(p.indexOf('label="Privacy"'));
  });
  test('the route is declared outside every guard, so guests can read it', () => {
    const stack = read('components/AppStack.tsx');
    const idx = stack.indexOf('name="privacy"');
    expect(idx).toBeGreaterThan(-1);
    const before = stack.slice(0, idx);
    expect(before.split('<Stack.Protected').length - 1).toBe(before.split('</Stack.Protected>').length - 1); // every guard is closed before it
  });
});
