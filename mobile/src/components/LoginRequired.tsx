import type { ComponentType } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from './Screen';
import { AppText } from './AppText';
import { Button } from './Button';
import { isGuest } from '@/lib/access';
import { usePending, type AccountTab } from '@/lib/pending';
import { useSession } from '@/lib/session';
import { colors } from '@/theme/tokens';

/** What a guest sees on a tab that needs an account (Dawat AI, Cart, Orders, Profile). No account call is made behind it. */
export function LoginRequired({ what, tab }: { what: string; tab: AccountTab }) {
  const { setPending } = usePending();
  return (
    <Screen scroll={false}>
      <View style={{ flex: 1, justifyContent: 'center', gap: 16 }}>
        <Ionicons name="lock-closed-outline" size={32} color={colors.navy} accessibilityElementsHidden importantForAccessibility="no" />
        <AppText variant="title" weight={700} accessibilityRole="header">
          Log in to continue
        </AppText>
        <AppText>{what}</AppText>
        <Button
          label="Log in"
          onPress={() => {
            setPending({ kind: 'tab', tab }); // after login the app opens this tab
            router.push('/welcome');
          }}
        />
        <AppText variant="caption" color={colors.muted}>
          You can keep browsing restaurants and menus without logging in.
        </AppText>
      </View>
    </Screen>
  );
}

/** A tab that needs an account: a guest gets the log-in screen and the real screen (with its account calls) never mounts. */
export function forAccount(Content: ComponentType, tab: AccountTab, what: string): ComponentType {
  return function AccountOnly() {
    const { state } = useSession();
    if (isGuest(state)) return <LoginRequired what={what} tab={tab} />;
    // Only a signed-in user gets the real screen. While the session is loading (the Gate normally hides that) nothing
    // mounts, so no account call can start before we know who this is.
    return state.status === 'signedIn' ? <Content /> : null;
  };
}
