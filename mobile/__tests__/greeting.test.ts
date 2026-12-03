import { greeting } from '@/lib/greeting';
import type { SessionState } from '@/lib/session';
// No @types/node in this project: the Node modules are loaded with require, and the global is declared.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const fs = require('fs');
// eslint-disable-next-line @typescript-eslint/no-require-imports
const path = require('path');
declare const __dirname: string;

const me = (display_name: string): SessionState => ({
  status: 'signedIn',
  me: { user_id: 'u1', display_name, is_demo: false, name_confirmed: true, account_name: display_name },
});

describe('the Home greeting', () => {
  test('a guest gets "Hi there"', () => expect(greeting({ status: 'signedOut' })).toBe('Hi there'));
  test('a guest who was just signed out (with a notice) still gets "Hi there"', () =>
    expect(greeting({ status: 'signedOut', notice: 'Please sign in again.' })).toBe('Hi there'));
  test('a signed-in user gets "Hi, <first name>"', () => expect(greeting(me('Asha Rao'))).toBe('Hi, Asha'));
  test('extra whitespace, even a tab, does not leak into the name', () => {
    expect(greeting(me('  Asha   Rao '))).toBe('Hi, Asha');
    expect(greeting(me('Asha	Rao'))).toBe('Hi, Asha');
  });
  test('a signed-in user with no name is "Hi", never "Hi there"', () => expect(greeting(me(''))).toBe('Hi'));
  test('while loading or unreachable it is "Hi", never "Hi there" (they may still be signed in)', () => {
    expect(greeting({ status: 'loading', slow: false })).toBe('Hi');
    expect(greeting({ status: 'unreachable', message: 'x' })).toBe('Hi');
  });
  test('Home uses it', () => {
    const src = fs.readFileSync(path.join(__dirname, '..', 'src', 'app', '(tabs)', 'index.tsx'), 'utf8') as string;
    expect(src).toContain('{greeting(state)}');
  });
});
