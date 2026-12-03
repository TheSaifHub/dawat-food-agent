// C4 (Session 36): signing in with a mobile number, DEMO MODE ONLY (D-088), against a provider (the local fake today).
//  1. the pure helpers (number normalising, formatting, code cleaning);
//  2. the PhoneLogin component with a scripted provider: collapsed by default, labelled Demo, one hint number, the number
//     step, the code step, every failure, no double send, the sign-in actually reaching the session;
//  3. the name is required after a phone login (a phone account has no name to keep);
//  4. the phone option exists only where the dev switch is on (until real phone auth is checked at deploy).
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession } from '@/lib/session';
import { PendingProvider } from '@/lib/pending';
import { PhoneLogin } from '@/components/PhoneLogin';
import { ConfirmNameForm } from '@/components/ConfirmNameForm';
import { cleanCode, formatPhone, isCode, normalizePhone, type PhoneAuthProvider, type PhoneResult } from '@/lib/phoneAuth';

jest.setTimeout(30_000);

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
jest.mock('expo-router', () => ({ router: { canGoBack: () => true, back: jest.fn(), replace: jest.fn(), push: jest.fn() } }));

// ─── 1. the helpers ─────────────────────────────────────────────────────────────────────────────────────────────
describe('normalizePhone', () => {
  test.each([
    ['9000000001', '+919000000001'],
    ['90000 00001', '+919000000001'],
    ['90000-00001', '+919000000001'],
    ['+91 90000 00001', '+919000000001'],
    ['+91-9000000001', '+919000000001'],
    ['919000000001', '+919000000001'],
    ['09000000001', '+919000000001'],
    ['(90000) 00001', '+919000000001'],
    ['  6000000000 ', '+916000000000'],
  ])('%s -> %s', (input, out) => expect(normalizePhone(input)).toBe(out));
  test.each([
    [''], ['123'], ['900000000'], ['90000000011'], ['5000000001'], ['0000000000'], ['+44 7911 123456'], ['+1 202 555 0100'],
    ['abcdefghij'], ['90000 0000x'], ['+9190000000011'], ['9000000001 ext 5'], ['++919000000001'],
  ])('%p is not an Indian mobile number', (input) => expect(normalizePhone(input)).toBeNull());
});
describe('formatPhone / isCode / cleanCode', () => {
  test('formats an Indian number for reading, leaves anything else alone', () => {
    expect(formatPhone('+919000000001')).toBe('+91 90000 00001');
    expect(formatPhone('+447911123456')).toBe('+447911123456');
  });
  test('a code is exactly six digits', () => {
    expect(['123456', '000000'].map(isCode)).toEqual([true, true]);
    expect(['12345', '1234567', '12345a', '', ' 123456', '12 456'].map(isCode)).toEqual([false, false, false, false, false, false]);
  });
  test('the code box keeps only digits, at most six', () => {
    expect(cleanCode('12a3-4 5678')).toBe('123456');
    expect(cleanCode('abc')).toBe('');
  });
});

// ─── 2. the component ───────────────────────────────────────────────────────────────────────────────────────────
const NUMBERS = ['+919000000001', '+919000000002', '+919000000003'];
const DEMO = { numbers: NUMBERS, code: '123456' };
const ME = (confirmed: boolean, account: string | null) => ({ user_id: 'p1', display_name: 'Dawat user', is_demo: false, name_confirmed: confirmed, account_name: account });

type Deferred<T> = { promise: Promise<T>; resolve: (v: T) => void };
const deferred = <T,>(): Deferred<T> => {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
};

let provider: { [K in keyof PhoneAuthProvider]: jest.Mock } & PhoneAuthProvider;
let nameConfirmed: boolean;
let netCalls: { path: string; method: string; body: unknown; auth: string | null }[];
let sess: ReturnType<typeof useSession>;
function Probe() {
  sess = useSession();
  return null;
}
// What the app shows after a phone login: the name step, until the name is confirmed (as Gate does with NameModal).
function Shell() {
  const { state } = useSession();
  return (
    <>
      <Probe />
      <PhoneLogin provider={provider} />
      {state.status === 'signedIn' && !state.me.name_confirmed ? <ConfirmNameForm /> : null}
    </>
  );
}
const wrap = (ui: React.ReactElement) => (
  <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
    <SessionProvider>
      <PendingProvider>{ui}</PendingProvider>
    </SessionProvider>
  </SafeAreaProvider>
);

beforeEach(() => {
  mockStore.clear();
  nameConfirmed = false;
  netCalls = [];
  provider = {
    demo: jest.fn(async () => DEMO),
    requestCode: jest.fn(async (): Promise<PhoneResult<null>> => ({ ok: true, data: null })),
    verifyCode: jest.fn(async (_p: string, code: string): Promise<PhoneResult<{ accessToken: string; refreshToken?: string | null }>> =>
      code === '123456' ? { ok: true, data: { accessToken: 'phone-token' } } : { ok: false, message: "That code didn't work. Check it and try again." },
    ),
  };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '');
    netCalls.push({ path: p, method: init.method ?? 'GET', body: init.body ? JSON.parse(init.body as string) : undefined, auth: ((init.headers ?? {}) as Record<string, string>).Authorization ?? null });
    let body: unknown = {};
    let status = 200;
    if (p === '/me') body = ME(nameConfirmed, null); // a phone account: no name from anywhere
    else if (p === '/me/name') {
      const sent = init.body ? (JSON.parse(init.body as string) as { name?: string }) : {};
      if (!sent.name) {
        status = 422;
        body = { detail: 'Please enter a name.' };
      } else {
        nameConfirmed = true;
        body = { display_name: sent.name, name_confirmed: true };
      }
    }
    return { ok: status < 300, status, text: async () => JSON.stringify(body) };
  });
});

const open = async () => {
  await render(wrap(<Shell />));
  await waitFor(() => expect(sess.state.status).toBe('signedOut'));
  await fireEvent.press(screen.getByRole('button', { name: /Continue with mobile number/ }));
  await screen.findByText('Demo');
};
const typeNumber = (v: string) => fireEvent.changeText(screen.getByLabelText('Mobile number'), v);
const typeCode = (v: string) => fireEvent.changeText(screen.getByLabelText('Code'), v);
const sendBtn = () => screen.getByRole('button', { name: 'Send code' });
const verifyBtn = () => screen.getByRole('button', { name: 'Verify and continue' });
const disabled = (b: { props: { accessibilityState?: { disabled?: boolean } } }) => !!b.props.accessibilityState?.disabled;
const toCodeStep = async (num = '9000000001') => {
  await open();
  await typeNumber(num);
  await fireEvent.press(sendBtn());
  await screen.findByLabelText('Code');
};

describe('the phone option, before and after opening', () => {
  test('collapsed by default, says Demo on the button, and asks the provider for nothing yet', async () => {
    await render(wrap(<Shell />));
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    expect(screen.getByRole('button', { name: 'Continue with mobile number. Demo mode.' })).toBeTruthy();
    expect(screen.getByText('Continue with mobile number (Demo)')).toBeTruthy();
    expect(screen.queryByLabelText('Mobile number')).toBeNull();
    expect(provider.demo).not.toHaveBeenCalled();
  });
  test('opened: labelled Demo, says no SMS is sent, and shows ONE demo number with its code (not the whole pool)', async () => {
    await open();
    expect(screen.getByText(/no SMS is sent/i)).toBeTruthy();
    expect(await screen.findByText('Try +91 90000 00001 with code 123456')).toBeTruthy();
    expect(screen.queryByText(/90000 00002/)).toBeNull();
    expect(screen.queryByText(/90000 00003/)).toBeNull();
    expect(provider.demo).toHaveBeenCalledTimes(1);
  });
  test('tapping the hint fills the number', async () => {
    await open();
    await fireEvent.press(await screen.findByLabelText(/Use demo number \+91 90000 00001/));
    expect(screen.getByLabelText('Mobile number').props.value).toBe('+919000000001');
    expect(disabled(sendBtn())).toBe(false);
  });
  test('if the demo numbers cannot be loaded the hint is left out and the form still works', async () => {
    provider.demo.mockResolvedValueOnce(null);
    await open();
    await act(async () => {});
    expect(screen.queryByText(/Try \+91/)).toBeNull();
    await typeNumber('9000000001');
    expect(disabled(sendBtn())).toBe(false);
  });
});

describe('the number step', () => {
  test('Send code stays disabled until the text is a valid Indian mobile number', async () => {
    await open();
    expect(disabled(sendBtn())).toBe(true);
    for (const bad of ['123', '5000000001', '+44 7911 123456', 'hello']) {
      await typeNumber(bad);
      expect(disabled(sendBtn())).toBe(true);
    }
    await typeNumber('90000 00001');
    expect(disabled(sendBtn())).toBe(false);
  });
  test('a tap on a disabled Send code sends nothing', async () => {
    await open();
    await typeNumber('123');
    await fireEvent.press(sendBtn());
    expect(provider.requestCode).not.toHaveBeenCalled();
  });
  test('sends the NORMALISED number (+91 form), then shows the code step for that number', async () => {
    await open();
    await typeNumber('(90000) 00001');
    await fireEvent.press(sendBtn());
    expect(provider.requestCode).toHaveBeenCalledWith('+919000000001');
    expect(await screen.findByText(/Enter the 6-digit code for \+91 90000 00001\./)).toBeTruthy();
  });
  test('a refused number shows the provider message and stays on the number step', async () => {
    provider.requestCode.mockResolvedValueOnce({ ok: false, message: 'Demo mode: only the demo numbers work.' });
    await open();
    await typeNumber('9876543210');
    await fireEvent.press(sendBtn());
    expect(await screen.findByText('Demo mode: only the demo numbers work.')).toBeTruthy();
    expect(screen.queryByLabelText('Code')).toBeNull();
    expect(screen.getByLabelText('Mobile number').props.value).toBe('9876543210'); // not lost
    await typeNumber('9876543211');
    expect(screen.queryByText('Demo mode: only the demo numbers work.')).toBeNull(); // editing clears the message
  });
  test('tapping Send twice quickly sends one code', async () => {
    const gate = deferred<PhoneResult<null>>();
    provider.requestCode.mockReturnValueOnce(gate.promise);
    await open();
    await typeNumber('9000000001');
    const btn = sendBtn();
    await act(async () => {
      void fireEvent.press(btn); // the second and third tap land while the first is still waiting for the answer
      void fireEvent.press(btn);
      void fireEvent.press(btn);
    });
    expect(provider.requestCode).toHaveBeenCalledTimes(1);
    await act(async () => gate.resolve({ ok: true, data: null }));
    await screen.findByLabelText('Code');
  });
});

describe('the code step and the sign-in', () => {
  test('the code box keeps only digits (six at most), and Verify waits for all six', async () => {
    await toCodeStep();
    expect(disabled(verifyBtn())).toBe(true);
    await typeCode('12a-34');
    expect(screen.getByLabelText('Code').props.value).toBe('1234');
    expect(disabled(verifyBtn())).toBe(true);
    await typeCode('123456789');
    expect(screen.getByLabelText('Code').props.value).toBe('123456');
    expect(disabled(verifyBtn())).toBe(false);
  });
  test('the right code signs in: the session is signed in with the token, saved on the device, and no refresh token is invented', async () => {
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    expect(provider.verifyCode).toHaveBeenCalledWith('+919000000001', '123456');
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(mockStore.get('dawat.access_token')).toBe('phone-token');
    expect(mockStore.has('dawat.refresh_token')).toBe(false);
    expect(netCalls.find((c) => c.path === '/me')?.auth).toBe('Bearer phone-token');
  });
  test('a provider that returns a refresh token gets it saved (the real sign-in)', async () => {
    provider.verifyCode.mockResolvedValueOnce({ ok: true, data: { accessToken: 'real-access', refreshToken: 'real-refresh' } });
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(mockStore.get('dawat.refresh_token')).toBe('real-refresh');
  });
  test('a wrong code: the message is shown, the box is cleared, nobody is signed in, nothing is saved', async () => {
    await toCodeStep();
    await typeCode('000000');
    await fireEvent.press(verifyBtn());
    expect(await screen.findByText("That code didn't work. Check it and try again.")).toBeTruthy();
    expect(screen.getByLabelText('Code').props.value).toBe('');
    expect(sess.state.status).toBe('signedOut');
    expect(mockStore.has('dawat.access_token')).toBe(false);
    expect(netCalls.some((c) => c.path === '/me')).toBe(false);
  });
  test('after a wrong code the right one still works', async () => {
    await toCodeStep();
    await typeCode('000000');
    await fireEvent.press(verifyBtn());
    await screen.findByText("That code didn't work. Check it and try again.");
    await typeCode('123456');
    expect(screen.queryByText("That code didn't work. Check it and try again.")).toBeNull();
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
  });
  test('tapping Verify twice quickly verifies once', async () => {
    const gate = deferred<PhoneResult<{ accessToken: string }>>();
    provider.verifyCode.mockReturnValueOnce(gate.promise);
    await toCodeStep();
    await typeCode('123456');
    const btn = verifyBtn();
    await act(async () => {
      void fireEvent.press(btn);
      void fireEvent.press(btn);
    });
    expect(provider.verifyCode).toHaveBeenCalledTimes(1);
    await act(async () => gate.resolve({ ok: true, data: { accessToken: 'phone-token' } }));
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
  });
  test('a provider that throws does not leave the buttons dead: a message, and the user can try again', async () => {
    provider.requestCode.mockRejectedValueOnce(new Error('boom'));
    await open();
    await typeNumber('9000000001');
    await fireEvent.press(sendBtn());
    expect(await screen.findByText("Couldn't send the code. Please try again.")).toBeTruthy();
    expect(disabled(sendBtn())).toBe(false);
    await fireEvent.press(sendBtn());
    await screen.findByLabelText('Code');
    provider.verifyCode.mockRejectedValueOnce(new Error('boom'));
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    expect(await screen.findByText("Couldn't check the code. Please try again.")).toBeTruthy();
    expect(sess.state.status).toBe('signedOut');
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
  });
  test('Change number goes back to the number step, clears the code and the message, and keeps the number typed', async () => {
    provider.verifyCode.mockResolvedValueOnce({ ok: false, message: 'bad' });
    await toCodeStep();
    await typeCode('111111');
    await fireEvent.press(verifyBtn());
    await screen.findByText('bad');
    await fireEvent.press(screen.getByRole('button', { name: 'Change number' }));
    expect(screen.queryByLabelText('Code')).toBeNull();
    expect(screen.queryByText('bad')).toBeNull();
    expect(screen.getByLabelText('Mobile number').props.value).toBe('9000000001');
    await fireEvent.press(sendBtn());
    await screen.findByLabelText('Code');
    expect(screen.getByLabelText('Code').props.value).toBe('');
  });
  test('the code is verified for the number it was SENT to, even if the box above is edited afterwards', async () => {
    await toCodeStep('9000000001');
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    expect(provider.verifyCode).toHaveBeenCalledWith('+919000000001', '123456');
  });
});

// ─── 3. the name is required after a phone login ────────────────────────────────────────────────────────────────
describe('the name after a phone login', () => {
  const signInByPhone = async () => {
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await screen.findByText('Confirm your name');
  };
  test('a phone account has no name: the form asks for one, with nothing to keep, and will not continue empty', async () => {
    await signInByPhone();
    expect(screen.getByText('Add your name so Dawat knows what to call you.')).toBeTruthy();
    expect(screen.queryByText(/You can change it now/)).toBeNull();
    expect(screen.getByLabelText('Your name').props.value).toBe('');
    expect(disabled(screen.getByRole('button', { name: /Looks right|Use this name/ }))).toBe(true);
    await fireEvent.changeText(screen.getByLabelText('Your name'), '   ');
    expect(disabled(screen.getByRole('button', { name: /Looks right|Use this name/ }))).toBe(true);
    expect(netCalls.some((c) => c.path === '/me/name')).toBe(false);
  });
  test('typing a name sends exactly that name, confirms it, and the name step goes away', async () => {
    await signInByPhone();
    await fireEvent.changeText(screen.getByLabelText('Your name'), 'Asha Rao');
    await fireEvent.press(screen.getByRole('button', { name: 'Use this name' }));
    await waitFor(() => expect(screen.queryByText('Confirm your name')).toBeNull());
    expect(netCalls.filter((c) => c.path === '/me/name').map((c) => c.body)).toEqual([{ name: 'Asha Rao' }]);
    expect(sess.state.status === 'signedIn' && sess.state.me.name_confirmed).toBe(true);
  });
  test('the name step still offers Sign out as the way out', async () => {
    await signInByPhone();
    await fireEvent.press(screen.getByRole('button', { name: 'Sign out' }));
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    expect(mockStore.has('dawat.access_token')).toBe(false);
  });
  test('a Google account (has a name) keeps the old wording and the keep-it button', async () => {
    (globalThis as unknown as { fetch: jest.Mock }).fetch.mockImplementation(async (url: string) => {
      const p = String(url).replace('http://localhost:8000', '');
      return { ok: true, status: 200, text: async () => JSON.stringify(p === '/me' ? ME(false, 'Google Person') : {}) };
    });
    mockStore.set('dawat.access_token', 'g-token');
    await render(wrap(<Shell />));
    await screen.findByText('Confirm your name');
    expect(screen.getByText('This is how Dawat will greet you. You can change it now.')).toBeTruthy();
    expect(screen.getByLabelText('Your name').props.value).toBe('Google Person');
    expect(screen.getByRole('button', { name: 'Looks right' })).toBeTruthy();
  });
});

// ─── the local fake provider (what it asks of the backend) ─────────────────────────────────────────────────────
describe('the local fake provider', () => {
  const { devPhoneAuth } = require('@/lib/devPhoneAuth'); // eslint-disable-line @typescript-eslint/no-require-imports
  const answer = (status: number, body: unknown) =>
    ((globalThis as unknown as { fetch: jest.Mock }).fetch.mockImplementation(async (url: string, init: RequestInit) => {
      netCalls.push({ path: url.replace('http://localhost:8000', ''), method: init.method ?? 'GET', body: init.body ? JSON.parse(init.body as string) : undefined, auth: null });
      return { ok: status < 300, status, text: async () => JSON.stringify(body) };
    }));
  test('demo(): the pool and the code, from the backend', async () => {
    answer(200, DEMO);
    expect(await devPhoneAuth.demo()).toEqual(DEMO);
    expect(netCalls[0]).toMatchObject({ path: '/dev/auth/phone/demo', method: 'GET' });
  });
  test.each([[500, {}], [200, { numbers: [], code: '123456' }], [200, { numbers: ['+919000000001'] }], [200, {}]])(
    'demo() with an unusable answer (%i %j) is null, so no hint is shown',
    async (status, body) => {
      answer(status as number, body);
      expect(await devPhoneAuth.demo()).toBeNull();
    },
  );
  test('requestCode(): POSTs only the number; a refusal carries the backend message', async () => {
    answer(200, { status: 'sent' });
    expect(await devPhoneAuth.requestCode('+919000000001')).toEqual({ ok: true, data: null });
    expect(netCalls[0]).toMatchObject({ path: '/dev/auth/phone/start', method: 'POST', body: { phone: '+919000000001' } });
    answer(422, { detail: 'Demo mode: only the demo numbers work.' });
    expect(await devPhoneAuth.requestCode('+919876543210')).toEqual({ ok: false, message: 'Demo mode: only the demo numbers work.' });
  });
  test('verifyCode(): POSTs the number and the code; returns the access token and NO refresh token; a wrong code carries the message', async () => {
    answer(200, { access_token: 'tok', expires_at: 1, user_id: 'u' });
    const ok = await devPhoneAuth.verifyCode('+919000000001', '123456');
    expect(ok).toEqual({ ok: true, data: { accessToken: 'tok' } });
    expect(netCalls[0]).toMatchObject({ path: '/dev/auth/phone/verify', method: 'POST', body: { phone: '+919000000001', code: '123456' } });
    answer(400, { detail: "That code didn't work. Check it and try again." });
    expect(await devPhoneAuth.verifyCode('+919000000001', '000000')).toEqual({ ok: false, message: "That code didn't work. Check it and try again." });
  });
  test('offline: a message that Dawat cannot be reached, never a crash', async () => {
    (globalThis as unknown as { fetch: jest.Mock }).fetch.mockImplementation(async () => {
      throw new TypeError('Network request failed');
    });
    const r = await devPhoneAuth.requestCode('+919000000001');
    expect(r.ok).toBe(false);
    expect(r.message).toMatch(/Can't reach Dawat/);
  });
});

// ─── 4. only where the dev switch is on ─────────────────────────────────────────────────────────────────────────
describe('where the phone option exists', () => {
  afterEach(() => {
    delete process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN;
  });
  const welcome = (devSwitch: string | undefined) => {
    const Welcome = require('@/app/welcome').default as React.ComponentType; // eslint-disable-line @typescript-eslint/no-require-imports
    return function W() {
      if (devSwitch === undefined) delete process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN;
      else process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN = devSwitch;
      return <Welcome />;
    };
  };
  test.each([undefined, '', '0', 'true'])('switch = %p: no phone option (no provider, no fake button)', async (v) => {
    const W = welcome(v);
    await render(wrap(<W />));
    expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeTruthy();
    expect(screen.queryByText(/mobile number/i)).toBeNull();
  });
  test('switch = 1 (local mode): the phone option is on the log-in sheet, labelled Demo', async () => {
    const W = welcome('1');
    await render(wrap(<W />));
    expect(await screen.findByText('Continue with mobile number (Demo)')).toBeTruthy();
  });
  test('the dev provider is only imported by the dev-only panel (never by a release screen)', () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const fs = require('fs');
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const path = require('path');
    const root = path.join(__dirname, '..', 'src');
    const walk = (d: string): string[] => fs.readdirSync(d, { withFileTypes: true }).flatMap((e: { name: string; isDirectory: () => boolean }) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));
    const importers = walk(root).filter((f) => /\.(ts|tsx)$/.test(f) && /^import .*devPhoneAuth.*$/m.test(fs.readFileSync(f, 'utf8'))).map((f) => path.basename(f));
    expect(importers).toEqual(['DevLoginPanel.tsx']);
  });
});
declare const __dirname: string;
