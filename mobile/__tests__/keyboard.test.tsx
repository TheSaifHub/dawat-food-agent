// The keyboard must never hide the text box (Session 41). Cause of the bug: Expo apps on Android are edge-to-edge, so
// the window no longer shrinks for the keyboard, and the chat's KeyboardAvoidingView had no behavior on Android.
// These tests check (1) the real behaviour of Screen with a simulated keyboard, (2) the shared pieces, and (3) by scanning
// the source, that no screen with a text box can lose the protection again.
declare const __dirname: string;
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Keyboard, Platform, Text, TextInput, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { Screen } from '@/components/Screen';
import { KEYBOARD_BEHAVIOR, useKeyboardOpen } from '@/lib/keyboard';

const fs = require('fs');
const path = require('path');

const metrics = { frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 24 } };
const wrap = (ui: React.ReactElement) => <SafeAreaProvider initialMetrics={metrics}>{ui}</SafeAreaProvider>;
const flat = (style: unknown): Record<string, unknown> => Object.assign({}, ...[style].flat(Infinity).filter(Boolean));

// Keyboard.addListener is replaced by a registry, so the test can "type": every listener (React Native's own
// KeyboardAvoidingView and ours) is called exactly as the system would call it.
const registry = new Map<string, Set<(e: unknown) => void>>();
function emit(name: string, e: unknown) {
  [...(registry.get(name) ?? [])].forEach((cb) => cb(e));
}
async function openKeyboard(height = 300, screenY = 500) {
  await act(async () => {
    const e = { endCoordinates: { height, screenY, width: 360, screenX: 0 }, duration: 0, easing: 'keyboard' };
    emit('keyboardDidShow', e); // Android (and our own listener)
    emit('keyboardWillShow', e); // iOS
  });
}
async function closeKeyboard() {
  await act(async () => {
    const e = { endCoordinates: { height: 0, screenY: 800, width: 360, screenX: 0 }, duration: 0, easing: 'keyboard' };
    emit('keyboardDidHide', e);
    emit('keyboardWillHide', e);
  });
}
beforeEach(() => {
  registry.clear();
  jest.spyOn(Keyboard, 'addListener').mockImplementation(((name: string, cb: (e: unknown) => void) => {
    if (!registry.has(name)) registry.set(name, new Set());
    registry.get(name)!.add(cb);
    return { remove: () => registry.get(name)?.delete(cb) };
  }) as never);
});
const layoutScreen = () =>
  fireEvent(screen.getByTestId('screen-keyboard'), 'layout', { persist: () => {}, nativeEvent: { layout: { x: 0, y: 0, width: 360, height: 800 } } });

beforeAll(async () => {
  // warm-up: the first render in a file compiles modules (see M8.1)
  await render(wrap(<Screen><Text>x</Text></Screen>));
});
afterEach(() => jest.restoreAllMocks());

describe('Screen keeps content above the keyboard', () => {
  test('the shared behavior is "padding" (works on both Android edge-to-edge and iOS)', () => {
    expect(KEYBOARD_BEHAVIOR).toBe('padding');
  });

  test.each(['android', 'ios'] as const)('on %s, opening the keyboard pads the bottom by the part it covers', async (os) => {
    const original = Platform.OS;
    Platform.OS = os;
    try {
      await render(wrap(<Screen scroll={false}><TextInput accessibilityLabel="box" /></Screen>));
      const kav = screen.getByTestId('screen-keyboard');
      expect(kav.props.behavior ?? undefined).toBeUndefined(); // host view: behavior is consumed by the component
      await layoutScreen();
      await openKeyboard(300, 500);
      // the screen is 800 high and the keyboard starts at 500: 300 is covered, so 300 of padding
      expect(flat(screen.getByTestId('screen-keyboard').props.style).paddingBottom).toBe(300);
      await closeKeyboard();
      expect(flat(screen.getByTestId('screen-keyboard').props.style).paddingBottom ?? 0).toBe(0);
    } finally {
      Platform.OS = original;
    }
  });

  test('a scrolling screen and a pinned footer are both inside it', async () => {
    await render(wrap(<Screen footer={<Text>footer</Text>}><Text>body</Text></Screen>));
    const kav = screen.getByTestId('screen-keyboard');
    expect(kav).toContainElement(screen.getByTestId('screen-scroll'));
    expect(kav).toContainElement(screen.getByText('footer'));
  });

  test('taps on buttons work while the keyboard is open (first tap is not swallowed)', async () => {
    await render(wrap(<Screen><Text>body</Text></Screen>));
    expect(screen.getByTestId('screen-scroll').props.keyboardShouldPersistTaps).toBe('handled');
  });

  test('with the keyboard open the large bottom space is dropped, so the box sits on the keyboard', async () => {
    await render(wrap(<Screen scroll={false}><View testID="inner" /></Screen>));
    const spaceOf = () => flat(screen.getByTestId('inner').parent?.props.style).paddingBottom;
    const closed = spaceOf();
    await layoutScreen();
    await openKeyboard();
    expect(spaceOf()).toBe(12);
    expect(closed).toBeGreaterThan(12);
  });
});

describe('useKeyboardOpen', () => {
  function Probe() {
    return <Text>{useKeyboardOpen() ? 'open' : 'closed'}</Text>;
  }
  test('follows the keyboard and removes its listeners on unmount', async () => {
    const { unmount } = await render(<Probe />);
    expect(screen.getByText('closed')).toBeTruthy();
    expect(registry.get('keyboardDidShow')?.size).toBe(1);
    await openKeyboard();
    expect(screen.getByText('open')).toBeTruthy();
    await closeKeyboard();
    expect(screen.getByText('closed')).toBeTruthy();
    await unmount();
    expect(registry.get('keyboardDidShow')?.size).toBe(0);
    expect(registry.get('keyboardDidHide')?.size).toBe(0);
  });
});

// ---- source scan: a screen with a text box cannot be left unprotected ----------------------------------------------
const root = path.join(__dirname, '..', 'src');
const files: string[] = [];
const walk = (d: string) =>
  fs.readdirSync(d, { withFileTypes: true }).forEach((e: { isDirectory: () => boolean; name: string }) => (e.isDirectory() ? walk(path.join(d, e.name)) : /\.tsx$/.test(e.name) && files.push(path.join(d, e.name))));
walk(root);
const read = (f: string) => fs.readFileSync(f, 'utf8') as string;
const rel = (f: string) => path.relative(root, f).split(path.sep).join('/');
const withTextBox = files.filter((f) => /<TextInput[\s>]/.test(read(f)));
// Components that sit inside a screen rather than being one. Each file that renders one must itself be a Screen
// (or the dev login, which is only ever rendered by the Welcome screen).
/** The opening tag of the first <Name ...> in a file, up to the `>` that closes it (a `=>` or a `>` inside braces does not count). */
function openingTag(src: string, name: string): [string] | null {
  // `[ \t\r\n>]`, not `\s`: inside a template string `\s` silently becomes a plain "s" and the pattern would match nothing.
  const m = new RegExp(`<${name}(?=[ \\t\\r\\n>])`).exec(src);
  if (!m) return null;
  let depth = 0;
  for (let i = m.index + name.length + 1; i < src.length; i++) {
    const c = src[i];
    if (c === '{') depth++;
    else if (c === '}') depth--;
    else if (c === '>' && depth === 0 && src[i - 1] !== '=') return [src.slice(m.index, i + 1)];
  }
  return null;
}
const inner = ['components/EmailLogin.tsx', 'components/PhoneLogin.tsx', 'components/SearchParts.tsx'];

describe('keyboard protection (source scan)', () => {
  test('the scan finds the text boxes (so the checks below are not empty)', () => {
    expect(withTextBox.length).toBeGreaterThanOrEqual(6);
  });

  test('the scan finds the Modals and avoiding views it checks (a pattern that matches nothing would pass silently)', () => {
    const tagsFound = (name: string) => files.filter((f) => openingTag(read(f), name)).length;
    expect(tagsFound('Modal')).toBeGreaterThanOrEqual(2);
    expect(tagsFound('KeyboardAvoidingView')).toBeGreaterThanOrEqual(2);
  });

  test('every file with a text box is a Screen, has its own KeyboardAvoidingView, or is a known inner component', () => {
    const bad = withTextBox.filter((f) => !inner.includes(rel(f)) && !/<Screen[\s>]|<KeyboardAvoidingView[\s>]/.test(read(f)) && !/<ConfirmNameForm|<Screen/.test(read(f))).map(rel);
    expect(bad).toEqual([]);
  });

  test('every file that renders an inner text-box component is a Screen or the dev login panel', () => {
    const bad = files
      .filter((f) => /<(EmailLogin|PhoneLogin|SearchBar)[\s>]/.test(read(f)) && !inner.includes(rel(f)))
      .filter((f) => !/<Screen[\s>]/.test(read(f)) && rel(f) !== 'components/DevLoginPanel.tsx')
      .map(rel);
    expect(bad).toEqual([]);
    expect(read(path.join(root, 'app', 'welcome.tsx'))).toMatch(/<Screen[\s>]/);
    expect(read(path.join(root, 'app', 'welcome.tsx'))).toMatch(/DevLoginPanel/);
  });

  test('every KeyboardAvoidingView uses the shared behavior, never an iOS-only or missing one', () => {
    const bad: string[] = [];
    for (const f of files) {
      const src = read(f);
      const tag = openingTag(src, 'KeyboardAvoidingView');
      if (tag && !/behavior=\{KEYBOARD_BEHAVIOR\}/.test(tag[0])) bad.push(`${rel(f)}: ${tag[0].replace(/\s+/g, ' ').slice(0, 80)}`);
      if (/Platform\.OS\s*===\s*'ios'\s*\?\s*'padding'/.test(src)) bad.push(`${rel(f)}: iOS-only padding`);
    }
    expect(bad).toEqual([]);
  });

  test('the chat screen does not nest a second KeyboardAvoidingView (it would pad twice)', () => {
    expect(read(path.join(root, 'app', '(tabs)', 'chat.tsx'))).not.toMatch(/<KeyboardAvoidingView|import[^;]*KeyboardAvoidingView/);
  });

  test('every Modal sets the keyboard up itself (its own window): own KeyboardAvoidingView or a Screen inside, and translucent bars', () => {
    const bad: string[] = [];
    for (const f of files) {
      const src = read(f);
      const tag = openingTag(src, 'Modal');
      if (!tag) continue;
      if (!/statusBarTranslucent/.test(tag[0]) || !/navigationBarTranslucent/.test(tag[0])) bad.push(`${rel(f)}: bars not translucent`);
      // the Modal's content must be protected: its own KAV, or a Screen/ConfirmNameForm (which contains a Screen)
      if (!/<KeyboardAvoidingView[\s>]|<ConfirmNameForm|<Screen[\s>]/.test(src)) bad.push(`${rel(f)}: no keyboard protection inside the Modal`);
    }
    expect(bad).toEqual([]);
  });

  test('app.json does not set softwareKeyboardLayoutMode to "pan" (with padding the input would move twice)', () => {
    const app = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'app.json'), 'utf8'));
    expect(app.expo.android?.softwareKeyboardLayoutMode).not.toBe('pan');
  });
});
