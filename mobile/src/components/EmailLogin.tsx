import { useEffect, useRef, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { AppText } from './AppText';
import { Button } from './Button';
import { useSession } from '@/lib/session';
import {
  CODE_LENGTH,
  RESEND_COOLDOWN_SECONDS,
  cleanCode,
  cooldownLeft,
  isCode,
  normalizeEmail,
  type EmailAuthProvider,
} from '@/lib/emailAuth';
import { colors, fontFamilies, radii } from '@/theme/tokens';

const input = {
  minHeight: 52,
  borderRadius: radii.pill,
  borderWidth: 1.5,
  borderColor: colors.navy,
  backgroundColor: colors.card,
  paddingHorizontal: 20,
  color: colors.ink,
  fontFamily: fontFamilies.ui[500],
  fontSize: 16,
} as const;

/**
 * Sign in with an emailed code (R1). Two steps: the address, then the 6-digit code that was emailed. The provider decides
 * where the code is checked: Supabase Auth in a real build, a local fake in local dev mode (lib/devEmailAuth.ts, nothing
 * is emailed). The name is NOT asked here: an email account has no name, so the normal "Confirm your name" step (required)
 * follows the login, and a pending "Add" wish is carried out after that by the PendingRunner, exactly as for Google.
 *
 * Resend: "Send a new code" is disabled for RESEND_COOLDOWN_SECONDS after a code was sent (counting down on screen). If the
 * server answers "too many tries", the countdown starts again, so the button never invites hammering.
 */
export function EmailLogin({ provider, demo }: { provider: EmailAuthProvider; demo?: { badge: string; note: string } }) {
  const { signInWithToken } = useSession();
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<'email' | 'code'>('email');
  const [text, setText] = useState('');
  const [email, setEmail] = useState<string | null>(null); // normalised, once a code was sent
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const working = useRef(false); // taps in the same frame all see the old `busy`; this one changes at once
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [sentAt, setSentAt] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());

  const typed = normalizeEmail(text);
  const wait = cooldownLeft(sentAt, now);

  // Tick once a second while a countdown is showing; nothing runs when there is nothing to count.
  useEffect(() => {
    if (step !== 'code' || sentAt === null || cooldownLeft(sentAt, Date.now()) === 0) return;
    const id = setInterval(() => {
      const t = Date.now();
      setNow(t);
      if (cooldownLeft(sentAt, t) === 0) clearInterval(id);
    }, 1000);
    return () => clearInterval(id);
  }, [step, sentAt]);

  async function send(to: string, resend: boolean) {
    if (working.current) return;
    working.current = true;
    setBusy(true);
    setError(null);
    setInfo(null);
    try {
      const r = await provider.requestCode(to);
      if (!r.ok) {
        if (r.kind === 'rate_limited' && step === 'code') setSentAt(Date.now()); // asked too often: start the wait again
        return setError(r.message);
      }
      setEmail(to);
      setCode('');
      setSentAt(Date.now());
      setNow(Date.now());
      setStep('code');
      if (resend) setInfo('A new code is on its way.');
    } catch {
      setError("Couldn't send the code. Please try again."); // a provider answers with a result; this is only a safety net
    } finally {
      working.current = false;
      setBusy(false);
    }
  }

  /** Send (or Enter on the keyboard): only an address that can be one is ever sent. */
  function submitAddress() {
    if (typed) void send(typed, false);
  }

  async function verify() {
    if (!email || !isCode(code) || working.current) return;
    working.current = true;
    setBusy(true);
    setError(null);
    setInfo(null);
    try {
      const r = await provider.verifyCode(email, code);
      if (!r.ok) {
        setCode('');
        return setError(r.message);
      }
      const out = await signInWithToken(r.data.accessToken, r.data.refreshToken);
      if (!out.ok) setError(out.message);
    } catch {
      setCode('');
      setError("Couldn't check the code. Please try again.");
    } finally {
      working.current = false;
      setBusy(false);
    }
  }

  function changeEmail() {
    setStep('email');
    setError(null);
    setInfo(null);
  }

  if (!open) {
    return (
      <Button
        label="Continue with email"
        onPress={() => setOpen(true)}
        accessibilityLabel={demo ? `Continue with email. ${demo.badge}.` : 'Continue with email'}
      />
    );
  }

  return (
    <View style={{ gap: 10 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <AppText weight={700}>Email</AppText>
        {demo ? (
          <View style={{ backgroundColor: colors.butter, borderRadius: radii.pill, paddingHorizontal: 10, paddingVertical: 2 }}>
            <AppText variant="caption" weight={700} color={colors.ink}>
              {demo.badge}
            </AppText>
          </View>
        ) : null}
      </View>

      {demo ? (
        <AppText variant="caption" color={colors.muted}>
          {demo.note}
        </AppText>
      ) : null}

      {step === 'email' ? (
        <>
          <AppText variant="caption" color={colors.muted}>
            We email you a {CODE_LENGTH}-digit code. No password.
          </AppText>
          <TextInput
            value={text}
            onChangeText={(v) => {
              setText(v);
              setError(null);
            }}
            accessibilityLabel="Email address"
            placeholder="you@example.com"
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="email"
            textContentType="emailAddress"
            maxLength={254}
            editable={!busy}
            onSubmitEditing={submitAddress}
            style={input}
          />
          <Button label="Send code" onPress={submitAddress} disabled={!typed} loading={busy} />
        </>
      ) : (
        <>
          <AppText>
            Enter the {CODE_LENGTH}-digit code we emailed to {email}.
          </AppText>
          <TextInput
            value={code}
            onChangeText={(v) => {
              setCode(cleanCode(v));
              setError(null);
            }}
            accessibilityLabel="Code"
            placeholder={`${CODE_LENGTH}-digit code`}
            keyboardType="number-pad"
            autoComplete="one-time-code"
            textContentType="oneTimeCode"
            maxLength={CODE_LENGTH}
            editable={!busy}
            onSubmitEditing={verify}
            style={input}
          />
          <Button label="Verify and continue" onPress={verify} disabled={!isCode(code)} loading={busy} />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={wait > 0 ? `Send a new code. Available in ${wait} seconds.` : 'Send a new code'}
            accessibilityState={{ disabled: busy || wait > 0 }}
            disabled={busy || wait > 0}
            onPress={() => email && send(email, true)}
            style={{ minHeight: 44, alignItems: 'center', justifyContent: 'center', opacity: busy || wait > 0 ? 0.5 : 1 }}
          >
            <AppText weight={600} color={colors.navy} style={{ textDecorationLine: 'underline' }}>
              {wait > 0 ? `Send a new code in ${wait}s` : 'Send a new code'}
            </AppText>
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Use a different email"
            disabled={busy}
            onPress={changeEmail}
            style={{ minHeight: 44, alignItems: 'center', justifyContent: 'center' }}
          >
            <AppText weight={600} color={colors.muted} style={{ textDecorationLine: 'underline' }}>
              Use a different email
            </AppText>
          </Pressable>
        </>
      )}

      {info ? (
        <AppText variant="caption" accessibilityLiveRegion="polite" weight={600}>
          {info}
        </AppText>
      ) : null}
      {error ? (
        <AppText variant="caption" accessibilityLiveRegion="polite" weight={600}>
          {error}
        </AppText>
      ) : null}
      {step === 'code' ? (
        <AppText variant="caption" color={colors.muted}>
          Can&apos;t find it? Check your spam folder. A new code can be sent {RESEND_COOLDOWN_SECONDS} seconds after the last one.
        </AppText>
      ) : null}
    </View>
  );
}
