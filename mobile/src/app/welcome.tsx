import { useEffect, useRef, useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { Wordmark } from '@/components/Wordmark';
import { AppText } from '@/components/AppText';
import { Tile } from '@/components/Tile';
import { Button } from '@/components/Button';
import { EmailLogin } from '@/components/EmailLogin';
import { EMAIL_LOGIN_CONFIGURED } from '@/lib/config';
import { createSupabaseEmailAuth } from '@/lib/emailAuth';
import { usePending } from '@/lib/pending';
import { useSession } from '@/lib/session';
import { colors } from '@/theme/tokens';

// The real email-code login (Supabase Auth): one provider, made once. It is only shown where the public Supabase values exist.
const realEmailAuth = createSupabaseEmailAuth();

export default function Welcome() {
  const { state } = useSession();
  const { clearPending } = usePending();
  const signedOutNow = useRef(true);
  const isOut = state.status === 'signedOut';
  useEffect(() => {
    signedOutNow.current = isOut;
  }, [isOut]);
  // Closing the sheet without logging in (Keep browsing, Back, a swipe) drops the wish. Closing because the login
  // worked (the session is signed in by then) keeps it: the PendingRunner carries it out.
  useEffect(
    () => () => {
      if (signedOutNow.current) clearPending();
    },
    [clearPending],
  );
  const [message, setMessage] = useState<string | null>(null);
  // Logged in (from this sheet, or arrived here already signed in): close it. back() returns to the exact screen under it.
  const signedIn = state.status === 'signedIn';
  useEffect(() => {
    if (!signedIn) return;
    if (router.canGoBack()) router.back();
    else router.replace('/');
  }, [signedIn]);
  const notice = state.status === 'signedOut' ? state.notice : undefined;
  // The local dev login: one inline build-time condition, so Metro removes this branch (and the module it requires)
  // from every release build. Do not move the condition into a helper: the release scan relies on it being inline.
  const DevLogin: (() => React.ReactElement) | null =
    __DEV__ && process.env.EXPO_PUBLIC_DAWAT_DEV_LOGIN === '1'
      ? // eslint-disable-next-line @typescript-eslint/no-require-imports -- on purpose: the dev login panel is left out of any build where the switch is off
        require('@/components/DevLoginPanel').DevLoginPanel
      : null;

  return (
    <Screen>
      <Wordmark />
      <Tile
        fill="sky"
        title="Order by talking. Done when you say yes."
        subtitle="Tell Dawat what you're craving. Review your choices before ordering."
      />
      <Tile fill="sage" title="Nothing is ordered until you say yes.">
        <AppText>మీరు చెప్పే వరకు ఏది ఆర్డర్ కాదు.</AppText>
      </Tile>
      {notice ? (
        <AppText accessibilityLiveRegion="polite" weight={600}>
          {notice}
        </AppText>
      ) : null}
      {DevLogin ? (
        <DevLogin />
      ) : (
        <View style={{ gap: 8 }}>
          {EMAIL_LOGIN_CONFIGURED ? <EmailLogin provider={realEmailAuth} /> : null}
          {/* Google sign-in is not built yet (R4). One inline build-time condition keeps the button out of every release
              build; `npm run check:release` fails if its label is found there. Do not move the condition into a helper. */}
          {__DEV__ ? (
            <Button
              label="Continue with Google"
              onPress={() => setMessage("Google sign-in isn't set up yet. It arrives with the deployed app.")}
            />
          ) : null}
          {message ? (
            <AppText variant="caption" accessibilityLiveRegion="polite">
              {message}
            </AppText>
          ) : null}
        </View>
      )}
      <Button label="Privacy" accessibilityLabel="Read the privacy notice" variant="secondary" onPress={() => router.push('/privacy')} />
      <Button label="Keep browsing" variant="secondary" onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} />
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name="information-circle-outline" size={16} color={colors.muted} />
        <AppText variant="caption" color={colors.muted} style={{ flex: 1 }}>
          Menus, prices and orders are simulated.
        </AppText>
      </View>
    </Screen>
  );
}
