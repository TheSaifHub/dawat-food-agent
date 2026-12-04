// R1c (Session 38): the EmailLogin component, against a scripted provider. Real login: no demo wording unless `demo`.
//  1. collapsed by default; the address step (checked before sending, sends the tidied address, every failure shown);
//  2. the code step (digits only, six of them, no double send, wrong code, offline, the sign-in reaching the session with BOTH tokens);
//  3. resend with a 60 s countdown (disabled, ticking, enabled, restarts; a rate-limit restarts it);
//  4. changing the address; the name step after login (an email account has no name).
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { SessionProvider, useSession } from '@/lib/session';
import { PendingProvider, usePending } from '@/lib/pending';
import { EmailLogin } from '@/components/EmailLogin';
import { ConfirmNameForm } from '@/components/ConfirmNameForm';
import { EMAIL_MESSAGES, type EmailAuthProvider, type EmailResult, type EmailSession } from '@/lib/emailAuth';

jest.setTimeout(30_000);

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
jest.mock('expo-router', () => ({ router: { canGoBack: () => true, back: jest.fn(), replace: jest.fn(), push: jest.fn() } }));

const ME = (confirmed: boolean) => ({ user_id: 'e1', display_name: 'Dawat user', is_demo: false, name_confirmed: confirmed, account_name: null, sign_in: 'email', email_masked: 'a•••@example.com' });

type Deferred<T> = { promise: Promise<T>; resolve: (v: T) => void };
const deferred = <T,>(): Deferred<T> => {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
};

const GOOD: EmailSession = { accessToken: 'email-access', refreshToken: 'email-refresh' };
let provider: { [K in keyof EmailAuthProvider]: jest.Mock } & EmailAuthProvider;
let nameConfirmed: boolean;
let netCalls: { path: string; auth: string | null }[];
let sess: ReturnType<typeof useSession>;
let pendingApi: ReturnType<typeof usePending>;
function Probe() {
  sess = useSession();
  pendingApi = usePending();
  return null;
}
const DEMO = { badge: 'Local demo', note: 'Local demo: no email is sent. Any address works, and the code is 123456.' };
function Shell({ demo = false }: { demo?: boolean }) {
  const { state } = useSession();
  return (
    <>
      <Probe />
      {state.status !== 'signedIn' ? <EmailLogin provider={provider} demo={demo ? DEMO : undefined} /> : null /* the sheet closes once logged in */}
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
  jest.useFakeTimers({ now: new Date('2026-12-04T10:00:00Z') });
  mockStore.clear();
  nameConfirmed = false;
  netCalls = [];
  provider = {
    requestCode: jest.fn(async (): Promise<EmailResult<null>> => ({ ok: true, data: null })),
    verifyCode: jest.fn(async (_e: string, code: string): Promise<EmailResult<EmailSession>> =>
      code === '123456' ? { ok: true, data: GOOD } : { ok: false, kind: 'wrong_code', message: EMAIL_MESSAGES.wrong_code },
    ),
  };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(async (url: string, init: RequestInit) => {
    const p = url.replace('http://localhost:8000', '');
    netCalls.push({ path: p, auth: ((init.headers ?? {}) as Record<string, string>).Authorization ?? null });
    let body: unknown = {};
    let status = 200;
    if (p === '/me') body = ME(nameConfirmed);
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
afterEach(() => {
  jest.useRealTimers();
});

const open = async (demo = false) => {
  await render(wrap(<Shell demo={demo} />));
  await waitFor(() => expect(sess.state.status).toBe('signedOut'));
  await fireEvent.press(screen.getByRole('button', { name: /^Continue with email/ }));
  await screen.findByLabelText('Email address');
};
const typeEmail = (v: string) => fireEvent.changeText(screen.getByLabelText('Email address'), v);
const typeCode = (v: string) => fireEvent.changeText(screen.getByLabelText('Code'), v);
const sendBtn = () => screen.getByRole('button', { name: 'Send code' });
const verifyBtn = () => screen.getByRole('button', { name: 'Verify and continue' });
const resendBtn = () => screen.getByRole('button', { name: /^Send a new code/ });
const disabled = (b: { props: { accessibilityState?: { disabled?: boolean } } }) => !!b.props.accessibilityState?.disabled;
const toCodeStep = async (addr = 'asha@example.com') => {
  await open();
  await typeEmail(addr);
  await fireEvent.press(sendBtn());
  await screen.findByLabelText('Code');
};
const tick = (ms: number) => act(async () => void jest.advanceTimersByTime(ms));

describe('before and after opening', () => {
  test('collapsed by default, asks the provider for nothing, and is not labelled demo', async () => {
    await render(wrap(<Shell />));
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    expect(screen.getByText('Continue with email')).toBeTruthy();
    expect(screen.queryByLabelText('Email address')).toBeNull();
    expect(provider.requestCode).not.toHaveBeenCalled();
    expect(screen.queryByText(/demo/i)).toBeNull();
  });
  test('opened: says a code is emailed and no password; no demo wording for a real provider', async () => {
    await open();
    expect(screen.getByText(/We email you a 6-digit code. No password./)).toBeTruthy();
    expect(screen.queryByText(/demo/i)).toBeNull();
  });
  test('the local fake is labelled: "Local demo", no email sent, code 123456', async () => {
    await open(true);
    expect(screen.getByText('Local demo')).toBeTruthy();
    expect(screen.getByText(/no email is sent/i)).toBeTruthy();
  });
});

describe('the address step', () => {
  test('Send code stays disabled until the text can be an email address', async () => {
    await open();
    expect(disabled(sendBtn())).toBe(true);
    for (const bad of ['asha', 'asha@', 'asha@gmail', '@gmail.com', 'as ha@gmail.com']) {
      await typeEmail(bad);
      expect(disabled(sendBtn())).toBe(true);
    }
    await typeEmail('asha@example.com');
    expect(disabled(sendBtn())).toBe(false);
  });
  test('a tap on a disabled Send code sends nothing', async () => {
    await open();
    await typeEmail('nope');
    await fireEvent.press(sendBtn());
    expect(provider.requestCode).not.toHaveBeenCalled();
  });
  test('sends the TIDIED address (trimmed, lower-case), then shows the code step for it', async () => {
    await open();
    await typeEmail('  Asha.Rao@Example.COM ');
    await fireEvent.press(sendBtn());
    await screen.findByLabelText('Code');
    expect(provider.requestCode).toHaveBeenCalledTimes(1);
    expect(provider.requestCode).toHaveBeenCalledWith('asha.rao@example.com');
    expect(screen.getByText(/we emailed to asha.rao@example.com/)).toBeTruthy();
  });
  test('the keyboard is an email keyboard, never auto-capitalised or auto-corrected', async () => {
    await open();
    const f = screen.getByLabelText('Email address');
    expect(f.props.keyboardType).toBe('email-address');
    expect(f.props.autoCapitalize).toBe('none');
    expect(f.props.autoCorrect).toBe(false);
    expect(f.props.textContentType).toBe('emailAddress');
  });
  test.each(['invalid_email', 'rate_limited', 'unavailable', 'offline'] as const)('a %s failure shows its message and stays on the address step', async (kind) => {
    provider.requestCode.mockResolvedValueOnce({ ok: false, kind, message: EMAIL_MESSAGES[kind] });
    await open();
    await typeEmail('asha@example.com');
    await fireEvent.press(sendBtn());
    expect(await screen.findByText(EMAIL_MESSAGES[kind])).toBeTruthy();
    expect(screen.queryByLabelText('Code')).toBeNull();
    expect(screen.getByLabelText('Email address').props.value).toBe('asha@example.com'); // what they typed is kept
  });
  test('a provider that throws still gives a message, never a crash', async () => {
    provider.requestCode.mockRejectedValueOnce(new Error('boom'));
    await open();
    await typeEmail('asha@example.com');
    await fireEvent.press(sendBtn());
    expect(await screen.findByText("Couldn't send the code. Please try again.")).toBeTruthy();
  });
  test('typing again clears the old error', async () => {
    provider.requestCode.mockResolvedValueOnce({ ok: false, kind: 'invalid_email', message: EMAIL_MESSAGES.invalid_email });
    await open();
    await typeEmail('asha@example.com');
    await fireEvent.press(sendBtn());
    await screen.findByText(EMAIL_MESSAGES.invalid_email);
    await typeEmail('asha@example.co');
    expect(screen.queryByText(EMAIL_MESSAGES.invalid_email)).toBeNull();
  });
  test('pressing Enter on the keyboard sends only a valid address', async () => {
    await open();
    await typeEmail('nope');
    await fireEvent(screen.getByLabelText('Email address'), 'submitEditing');
    expect(provider.requestCode).not.toHaveBeenCalled();
    await typeEmail('Asha@Example.com');
    await fireEvent(screen.getByLabelText('Email address'), 'submitEditing');
    await screen.findByLabelText('Code');
    expect(provider.requestCode).toHaveBeenCalledWith('asha@example.com');
  });
  test('two taps in the same moment send one code', async () => {
    const d = deferred<EmailResult<null>>();
    provider.requestCode.mockReturnValueOnce(d.promise);
    await open();
    await typeEmail('asha@example.com');
    const btn = sendBtn();
    await act(async () => {
      void fireEvent.press(btn); // the 2nd and 3rd tap land while the first is still waiting for the answer
      void fireEvent.press(btn);
      void fireEvent.press(btn);
    });
    expect(provider.requestCode).toHaveBeenCalledTimes(1);
    await act(async () => d.resolve({ ok: true, data: null }));
    await screen.findByLabelText('Code');
    expect(provider.requestCode).toHaveBeenCalledTimes(1);
  });
});

describe('the code step', () => {
  test('keeps only digits, at most six; Verify is disabled until there are six', async () => {
    await toCodeStep();
    expect(disabled(verifyBtn())).toBe(true);
    await typeCode('12a3');
    expect(screen.getByLabelText('Code').props.value).toBe('123');
    expect(disabled(verifyBtn())).toBe(true);
    await typeCode('123 456 789');
    expect(screen.getByLabelText('Code').props.value).toBe('123456');
    expect(disabled(verifyBtn())).toBe(false);
  });
  test('the code box asks the phone for a one-time code', async () => {
    await toCodeStep();
    expect(screen.getByLabelText('Code').props.textContentType).toBe('oneTimeCode');
    expect(screen.getByLabelText('Code').props.keyboardType).toBe('number-pad');
  });
  test('pressing Enter on the keyboard checks only a complete code', async () => {
    await toCodeStep();
    await typeCode('123');
    await fireEvent(screen.getByLabelText('Code'), 'submitEditing');
    expect(provider.verifyCode).not.toHaveBeenCalled();
    await typeCode('123456');
    await fireEvent(screen.getByLabelText('Code'), 'submitEditing');
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(provider.verifyCode).toHaveBeenCalledTimes(1);
  });
  test('a tap on a disabled Verify checks nothing', async () => {
    await toCodeStep();
    await typeCode('123');
    await fireEvent.press(verifyBtn());
    expect(provider.verifyCode).not.toHaveBeenCalled();
  });
  test('the right code signs in: the provider gets the same tidied address, and the session gets BOTH tokens', async () => {
    await toCodeStep('Asha@Example.com');
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(provider.verifyCode).toHaveBeenCalledWith('asha@example.com', '123456');
    expect(mockStore.get('dawat.access_token')).toBe('email-access');
    expect(mockStore.get('dawat.refresh_token')).toBe('email-refresh');
    expect(netCalls.find((c) => c.path === '/me')?.auth).toBe('Bearer email-access');
  });
  test('a first login has no name: the name step follows, and nothing is asked for it here', async () => {
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(sess.state.status === 'signedIn' && sess.state.me.name_confirmed).toBe(false);
    expect(await screen.findByText('Confirm your name')).toBeTruthy();
    expect(screen.getByText('Add your name so Dawat knows what to call you.')).toBeTruthy(); // required: nothing to keep
    expect(netCalls.some((c) => c.path === '/me/name')).toBe(false);
  });
  test('a wrong or expired code: the message, the code box is emptied, still on the code step, not signed in', async () => {
    await toCodeStep();
    await typeCode('000000');
    await fireEvent.press(verifyBtn());
    const msg = await screen.findByText(EMAIL_MESSAGES.wrong_code);
    expect(msg.props.accessibilityLiveRegion).toBe('polite'); // read out by a screen reader
    expect(screen.getByLabelText('Code').props.value).toBe('');
    expect(sess.state.status).toBe('signedOut');
    expect(mockStore.size).toBe(0);
  });
  test('after a wrong code the right one still works', async () => {
    await toCodeStep();
    await typeCode('000000');
    await fireEvent.press(verifyBtn());
    await screen.findByText(EMAIL_MESSAGES.wrong_code);
    await typeCode('123456');
    expect(screen.queryByText(EMAIL_MESSAGES.wrong_code)).toBeNull();
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
  });
  test.each(['rate_limited', 'unavailable', 'offline'] as const)('a %s failure on verify shows its message and keeps the code step', async (kind) => {
    provider.verifyCode.mockResolvedValueOnce({ ok: false, kind, message: EMAIL_MESSAGES[kind] });
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    expect(await screen.findByText(EMAIL_MESSAGES[kind])).toBeTruthy();
    expect(sess.state.status).toBe('signedOut');
  });
  test('a provider that throws on verify gives a message and no sign-in', async () => {
    provider.verifyCode.mockRejectedValueOnce(new Error('boom'));
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    expect(await screen.findByText("Couldn't check the code. Please try again.")).toBeTruthy();
    expect(sess.state.status).toBe('signedOut');
  });
  test('two taps in the same moment check the code once', async () => {
    const d = deferred<EmailResult<EmailSession>>();
    provider.verifyCode.mockReturnValueOnce(d.promise);
    await toCodeStep();
    await typeCode('123456');
    const btn = verifyBtn();
    await act(async () => {
      void fireEvent.press(btn);
      void fireEvent.press(btn);
      void fireEvent.press(btn);
    });
    expect(provider.verifyCode).toHaveBeenCalledTimes(1);
    await act(async () => d.resolve({ ok: true, data: GOOD }));
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(provider.verifyCode).toHaveBeenCalledTimes(1);
  });
  test('a sign-in the device cannot save is reported, not silently lost', async () => {
    const store = jest.requireMock('expo-secure-store') as { setItemAsync: jest.Mock };
    store.setItemAsync.mockRejectedValueOnce(new Error('keystore full'));
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    expect(await screen.findByText("Couldn't save your sign-in on this device.")).toBeTruthy();
    expect(sess.state.status).toBe('signedOut');
  });
  test("a guest's pending wish is not touched by logging in (the PendingRunner carries it out after the name step)", async () => {
    await render(wrap(<Shell />));
    await waitFor(() => expect(sess.state.status).toBe('signedOut'));
    await act(async () => pendingApi.setPending({ kind: 'tab', tab: 'orders' }));
    await fireEvent.press(screen.getByRole('button', { name: /^Continue with email/ }));
    await typeEmail('asha@example.com');
    await fireEvent.press(sendBtn());
    await screen.findByLabelText('Code');
    expect(pendingApi.pending).toEqual({ kind: 'tab', tab: 'orders' });
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(pendingApi.pending).toEqual({ kind: 'tab', tab: 'orders' });
  });
});

describe('resend', () => {
  test('right after sending: disabled, with the seconds left', async () => {
    await toCodeStep();
    expect(disabled(resendBtn())).toBe(true);
    expect(screen.getByText('Send a new code in 60s')).toBeTruthy();
  });
  test('a tap while it counts down sends nothing', async () => {
    await toCodeStep();
    await fireEvent.press(resendBtn());
    expect(provider.requestCode).toHaveBeenCalledTimes(1);
  });
  test('counts down every second, is still disabled at 1 s, and is enabled at 60 s', async () => {
    await toCodeStep();
    await tick(1000);
    expect(screen.getByText('Send a new code in 59s')).toBeTruthy();
    await tick(58_000);
    expect(screen.getByText('Send a new code in 1s')).toBeTruthy();
    expect(disabled(resendBtn())).toBe(true);
    await tick(1000);
    expect(screen.getByText('Send a new code')).toBeTruthy();
    expect(disabled(resendBtn())).toBe(false);
  });
  test('Send a new code asks for a code for the SAME address, says so, empties the code box and restarts the countdown', async () => {
    await toCodeStep('asha@example.com');
    await typeCode('1234');
    await tick(60_000);
    await fireEvent.press(resendBtn());
    await screen.findByText('A new code is on its way.');
    expect(provider.requestCode).toHaveBeenCalledTimes(2);
    expect(provider.requestCode).toHaveBeenLastCalledWith('asha@example.com');
    expect(screen.getByLabelText('Code').props.value).toBe('');
    expect(screen.getByText('Send a new code in 60s')).toBeTruthy();
    expect(disabled(resendBtn())).toBe(true);
  });
  test('a rate-limited resend shows the message and the wait starts again (no hammering)', async () => {
    await toCodeStep();
    await tick(60_000);
    provider.requestCode.mockResolvedValueOnce({ ok: false, kind: 'rate_limited', message: EMAIL_MESSAGES.rate_limited });
    await fireEvent.press(resendBtn());
    expect(await screen.findByText(EMAIL_MESSAGES.rate_limited)).toBeTruthy();
    expect(screen.getByText('Send a new code in 60s')).toBeTruthy();
    expect(screen.getByLabelText('Code')).toBeTruthy(); // still on the code step: the first code may still work
  });
  test('a failed resend (offline) keeps the old code usable and lets them try again at once', async () => {
    await toCodeStep();
    await tick(60_000);
    provider.requestCode.mockResolvedValueOnce({ ok: false, kind: 'offline', message: EMAIL_MESSAGES.offline });
    await fireEvent.press(resendBtn());
    expect(await screen.findByText(EMAIL_MESSAGES.offline)).toBeTruthy();
    expect(disabled(resendBtn())).toBe(false);
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
  });
  test('two taps on Send a new code send one', async () => {
    await toCodeStep();
    await tick(60_000);
    const d = deferred<EmailResult<null>>();
    provider.requestCode.mockReturnValueOnce(d.promise);
    const btn = resendBtn();
    await act(async () => {
      void fireEvent.press(btn);
      void fireEvent.press(btn);
      void fireEvent.press(btn);
    });
    expect(provider.requestCode).toHaveBeenCalledTimes(2); // the first send, and ONE resend
    await act(async () => d.resolve({ ok: true, data: null }));
    expect(provider.requestCode).toHaveBeenCalledTimes(2);
  });
  test('every countdown timer that is started is stopped (nothing keeps ticking after zero or after leaving the screen)', async () => {
    const started = jest.spyOn(globalThis, 'setInterval');
    const stopped = jest.spyOn(globalThis, 'clearInterval');
    await toCodeStep();
    expect(started.mock.calls.filter((c) => c[1] === 1000).length).toBe(1);
    await tick(60_000);
    await tick(5_000);
    expect(stopped).toHaveBeenCalled();
    started.mockRestore();
    stopped.mockRestore();
  });
  test('leaving the code step stops the countdown too', async () => {
    const stopped = jest.spyOn(globalThis, 'clearInterval');
    await toCodeStep();
    await fireEvent.press(screen.getByRole('button', { name: 'Use a different email' }));
    expect(stopped).toHaveBeenCalled();
    stopped.mockRestore();
  });
});

describe('changing the address', () => {
  test('"Use a different email" returns to the address step, keeps the text, empties the code and the messages', async () => {
    await toCodeStep('wrong@example.com');
    await typeCode('000000');
    await fireEvent.press(verifyBtn());
    await screen.findByText(EMAIL_MESSAGES.wrong_code);
    await fireEvent.press(screen.getByRole('button', { name: 'Use a different email' }));
    expect(screen.getByLabelText('Email address').props.value).toBe('wrong@example.com');
    expect(screen.queryByText(EMAIL_MESSAGES.wrong_code)).toBeNull();
    expect(screen.queryByLabelText('Code')).toBeNull();
  });
  test('a code for the new address is asked for, and the old address is never used again', async () => {
    await toCodeStep('wrong@example.com');
    await fireEvent.press(screen.getByRole('button', { name: 'Use a different email' }));
    await typeEmail('right@example.com');
    await fireEvent.press(sendBtn());
    await screen.findByLabelText('Code');
    expect(provider.requestCode).toHaveBeenLastCalledWith('right@example.com');
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    expect(provider.verifyCode).toHaveBeenCalledWith('right@example.com', '123456');
    expect(provider.verifyCode).not.toHaveBeenCalledWith('wrong@example.com', expect.anything());
  });
});

describe('what the screen never shows or stores', () => {
  test('no console output, and no token or code in anything shown', async () => {
    const spies = (['log', 'info', 'warn', 'error', 'debug'] as const).map((m) => jest.spyOn(console, m).mockImplementation(() => {}));
    await toCodeStep();
    await typeCode('123456');
    await fireEvent.press(verifyBtn());
    await waitFor(() => expect(sess.state.status).toBe('signedIn'));
    for (const s of spies) expect(s).not.toHaveBeenCalled();
    spies.forEach((s) => s.mockRestore());
    expect(JSON.stringify(screen.toJSON())).not.toContain('email-access');
    expect(JSON.stringify(screen.toJSON())).not.toContain('email-refresh');
  });
});
