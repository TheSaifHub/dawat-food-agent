/** "New version ready" (D-121): Android only, only after Expo has downloaded a new version, only on Home and Orders, and it restarts only on a tap. */
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Platform } from 'react-native';
import { UPDATE_BAR_PATHS, UpdateBar } from '@/components/UpdateBar';


declare const __dirname: string;
/* eslint-disable @typescript-eslint/no-require-imports */
const { readFileSync, readdirSync, statSync } = require('fs');
const { join, relative } = require('path');
/* eslint-enable @typescript-eslint/no-require-imports */

let mockPending = true;
let mockPath = '/';
let mockSending = false;
let mockKeyboard = false;
const mockReload = jest.fn();
const mockCheck = jest.fn();
const mockFetch = jest.fn();
jest.mock('expo-updates', () => ({
  useUpdates: () => ({ isUpdatePending: mockPending, isUpdateAvailable: true, isDownloading: !mockPending }),
  reloadAsync: (...a: unknown[]) => mockReload(...a),
  checkForUpdateAsync: () => mockCheck(),
  fetchUpdateAsync: () => mockFetch(),
}));
jest.mock('expo-router', () => ({ usePathname: () => mockPath }));
jest.mock('@/lib/chat-context', () => ({ useChat: () => ({ sending: mockSending }) }));
jest.mock('@/lib/keyboard', () => ({ useKeyboardOpen: () => mockKeyboard }));

const platform = Platform.OS;
const setOS = (os: string) => Object.defineProperty(Platform, 'OS', { configurable: true, get: () => os });
const bar = () => screen.queryByTestId('update-bar');

beforeEach(() => {
  jest.clearAllMocks();
  mockReload.mockImplementation(() => new Promise(() => {})); // a real reload never comes back
  [mockPending, mockPath, mockSending, mockKeyboard] = [true, '/', false, false];
  setOS('android');
});
afterAll(() => setOS(platform));

it('says a new version is ready, with a Restart button, on Home and on Orders', async () => {
  for (const path of ['/', '/orders']) {
    mockPath = path;
    await render(<UpdateBar />);
    expect(bar()).toBeTruthy();
    expect(screen.getByText('New version ready')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Restart' })).toBeTruthy();
    await screen.unmount();
  }
});

it('is not there while nothing has been downloaded, also when one is only available or downloading', async () => {
  mockPending = false;
  await render(<UpdateBar />);
  expect(bar()).toBeNull();
});

it.each(['ios', 'web', 'windows'])('is Android only: nothing on %s', async (os) => {
  setOS(os);
  await render(<UpdateBar />);
  expect(bar()).toBeNull();
});

it('is never shown in checkout, payment, the chat or any screen that is not on its list', async () => {
  expect(UPDATE_BAR_PATHS).toEqual(['/', '/orders']);
  const root = join(__dirname, '..', 'src', 'app');
  const files = (d: string): string[] => readdirSync(d).flatMap((f: string) => (statSync(join(d, f)).isDirectory() ? files(join(d, f)) : [join(d, f)]));
  const paths = files(root).filter((f) => !f.includes('_layout'))
    .map((f) => '/' + relative(root, f).replace(/\\/g, '/').replace('(tabs)/', '').replace(/\.tsx$/, '').replace(/\[\w+\]/, 'x1').replace(/^index$/, ''));
  for (const p of ['/', '/orders', '/cart', '/review-order', '/payment', '/chat', '/profile', '/orders/x1', '/restaurant/x1']) expect(paths).toContain(p);
  for (const p of paths.filter((x) => !['/', '/orders'].includes(x))) {
    mockPath = p;
    await render(<UpdateBar />);
    expect([p, bar()]).toEqual([p, null]);
    await screen.unmount();
  }
});

it('waits while Dawat AI is answering and while the keyboard is open', async () => {
  mockSending = true;
  await render(<UpdateBar />);
  expect(bar()).toBeNull();
  [mockSending, mockKeyboard] = [false, true];
  await screen.rerender(<UpdateBar />);
  expect(bar()).toBeNull();
  mockKeyboard = false;
  await screen.rerender(<UpdateBar />);
  expect(bar()).toBeTruthy();
});

it('never restarts, checks or downloads by itself, however long it is shown', async () => {
  jest.useFakeTimers();
  try {
    await render(<UpdateBar />);
    await act(async () => jest.advanceTimersByTime(24 * 60 * 60 * 1000));
    for (const f of [mockReload, mockCheck, mockFetch]) expect(f).not.toHaveBeenCalled();
    await screen.unmount();
    expect(mockReload).not.toHaveBeenCalled();
  } finally {
    jest.useRealTimers();
  }
});

it('restarts once on a tap, even when tapped twice', async () => {
  await render(<UpdateBar />);
  const button = screen.getByRole('button', { name: 'Restart' });
  await act(async () => {
    fireEvent.press(button);
    fireEvent.press(button);
  });
  expect(mockReload).toHaveBeenCalledTimes(1);
  expect(screen.getByRole('button', { name: 'Restart' }).props.accessibilityState).toMatchObject({ busy: true, disabled: true });
});

it('says so when the restart fails, and can be tried again', async () => {
  mockReload.mockRejectedValueOnce(new Error('no'));
  await render(<UpdateBar />);
  await act(async () => { fireEvent.press(screen.getByRole('button', { name: 'Restart' })); });
  expect(screen.getByText("Couldn't restart. Close Dawat AI and open it again.")).toBeTruthy();
  await act(async () => { fireEvent.press(screen.getByRole('button', { name: 'Restart' })); });
  expect(mockReload).toHaveBeenCalledTimes(2);
});

it('is wired above the tab bar only, and the restart call exists in one place; the web file has none of it', () => {
  const src = join(__dirname, '..', 'src');
  const read = (f: string) => readFileSync(join(src, f), 'utf8');
  expect(read('app/(tabs)/_layout.tsx')).toMatch(/<UpdateBar \/>\s*<TabBar /);
  const files = (d: string): string[] => readdirSync(d).flatMap((f: string) => (statSync(join(d, f)).isDirectory() ? files(join(d, f)) : /\.tsx?$/.test(f) ? [join(d, f)] : []));
  const uses = files(src).filter((f) => /expo-updates/.test(readFileSync(f, 'utf8'))).map((f) => relative(src, f).replace(/\\/g, '/'));
  expect(uses).toEqual(['components/UpdateBar.tsx']);
  expect(read('components/UpdateBar.tsx').match(/reloadAsync/g)).toHaveLength(1);
  expect(read('components/UpdateBar.web.tsx')).not.toMatch(/import/);
});
