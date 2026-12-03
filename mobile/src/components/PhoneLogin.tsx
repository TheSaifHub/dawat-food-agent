import { useEffect, useRef, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { AppText } from './AppText';
import { Button } from './Button';
import { useSession } from '@/lib/session';
import { CODE_LENGTH, cleanCode, formatPhone, isCode, normalizePhone, type DemoPhones, type PhoneAuthProvider } from '@/lib/phoneAuth';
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
 * Sign in with a mobile number: the number, then the code. DEMO MODE ONLY (D-088): nothing is ever sent to a phone, a
 * small pool of demo numbers works, and the screen says so and shows one of them. The provider decides where the
 * code is checked (the local fake today, Supabase's test numbers at deploy). The name is NOT asked here: a phone
 * account has no name, so the normal "Confirm your name" step (required, nothing to keep) follows the login.
 */
export function PhoneLogin({ provider }: { provider: PhoneAuthProvider }) {
  const { signInWithToken } = useSession();
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<'number' | 'code'>('number');
  const [text, setText] = useState('');
  const [phone, setPhone] = useState<string | null>(null); // E.164, once the code was "sent"
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const working = useRef(false); // taps in the same frame all see the old `busy`; this one changes at once
  const [error, setError] = useState<string | null>(null);
  const [demo, setDemo] = useState<DemoPhones | null>(null);

  useEffect(() => {
    if (!open || demo) return;
    let live = true;
    void provider.demo().then((d) => live && setDemo(d));
    return () => {
      live = false;
    };
  }, [open, demo, provider]);

  const hint = demo ? demo.numbers[0] : null; // one number of the pool is shown; the rest still work
  const typed = normalizePhone(text);

  async function send() {
    if (!typed || working.current) return;
    working.current = true;
    setBusy(true);
    setError(null);
    try {
      const r = await provider.requestCode(typed);
      if (!r.ok) return setError(r.message);
      setPhone(typed);
      setCode('');
      setStep('code');
    } catch {
      setError("Couldn't send the code. Please try again."); // a provider answers with a result; this is only a safety net
    } finally {
      working.current = false;
      setBusy(false);
    }
  }

  async function verify() {
    if (!phone || !isCode(code) || working.current) return;
    working.current = true;
    setBusy(true);
    setError(null);
    try {
      const r = await provider.verifyCode(phone, code);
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

  function changeNumber() {
    setStep('number');
    setCode('');
    setError(null);
  }

  if (!open) {
    return (
      <Button
        label="Continue with mobile number (Demo)"
        variant="secondary"
        onPress={() => setOpen(true)}
        accessibilityLabel="Continue with mobile number. Demo mode."
      />
    );
  }

  return (
    <View style={{ gap: 10 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <AppText weight={700}>Mobile number</AppText>
        <View style={{ backgroundColor: colors.butter, borderRadius: radii.pill, paddingHorizontal: 10, paddingVertical: 2 }}>
          <AppText variant="caption" weight={700} color={colors.ink}>
            Demo
          </AppText>
        </View>
      </View>

      <AppText variant="caption" color={colors.muted}>
        Demo mode: no SMS is sent. Only the demo numbers work.
      </AppText>
      {hint && demo ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Use demo number ${formatPhone(hint)}. The code is ${demo.code}.`}
          disabled={busy || step === 'code'}
          onPress={() => setText(hint)}
          style={{ minHeight: 44, justifyContent: 'center', backgroundColor: colors.butter, borderRadius: radii.md, paddingHorizontal: 14, paddingVertical: 8 }}
        >
          <AppText color={colors.ink} weight={600}>
            Try {formatPhone(hint)} with code {demo.code}
          </AppText>
        </Pressable>
      ) : null}

      {step === 'number' ? (
        <>
          <TextInput
            value={text}
            onChangeText={(v) => {
              setText(v);
              setError(null);
            }}
            accessibilityLabel="Mobile number"
            placeholder="10-digit mobile number"
            keyboardType="phone-pad"
            autoComplete="tel"
            textContentType="telephoneNumber"
            maxLength={20}
            editable={!busy}
            onSubmitEditing={send}
            style={input}
          />
          <Button label="Send code" onPress={send} disabled={!typed} loading={busy} />
        </>
      ) : (
        <>
          <AppText>
            Enter the {CODE_LENGTH}-digit code for {phone ? formatPhone(phone) : ''}.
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
            autoComplete="sms-otp"
            textContentType="oneTimeCode"
            maxLength={CODE_LENGTH}
            editable={!busy}
            onSubmitEditing={verify}
            style={input}
          />
          <Button label="Verify and continue" onPress={verify} disabled={!isCode(code)} loading={busy} />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Change number"
            disabled={busy}
            onPress={changeNumber}
            style={{ minHeight: 44, alignItems: 'center', justifyContent: 'center' }}
          >
            <AppText weight={600} color={colors.muted} style={{ textDecorationLine: 'underline' }}>
              Change number
            </AppText>
          </Pressable>
        </>
      )}
      {error ? (
        <AppText variant="caption" accessibilityLiveRegion="polite" weight={600}>
          {error}
        </AppText>
      ) : null}
    </View>
  );
}
