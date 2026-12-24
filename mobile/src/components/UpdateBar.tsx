import { useRef, useState } from 'react';
import { Platform, StyleSheet, View } from 'react-native';
import { usePathname } from 'expo-router';
import * as Updates from 'expo-updates';
import { AppText } from './AppText';
import { Button } from './Button';
import { useChat } from '@/lib/chat-context';
import { useKeyboardOpen } from '@/lib/keyboard';
import { colors, radii } from '@/theme/tokens';

/** The only places the bar may appear. A list of allowed screens, so a new screen never shows it by accident: Cart, Dawat AI (an order
 *  can be confirmed there), Profile (Add money), Review order and Payment are all outside it. */
export const UPDATE_BAR_PATHS = ['/', '/orders'];

/**
 * "New version ready" (Android app only). Expo downloads a new version by itself when the app opens and uses it at the next start;
 * this bar only says so and offers the restart. Nothing here checks, downloads or restarts on its own.
 */
export function UpdateBar() {
  const { isUpdatePending } = Updates.useUpdates();
  const path = usePathname();
  const { sending } = useChat(); // an answer is on its way: a restart would lose it
  const keyboardOpen = useKeyboardOpen();
  const [state, setState] = useState<'ready' | 'restarting' | 'failed'>('ready');
  const busy = useRef(false);
  if (Platform.OS !== 'android' || !isUpdatePending || sending || keyboardOpen || !UPDATE_BAR_PATHS.includes(path)) return null;

  const restart = async () => {
    if (busy.current) return;
    busy.current = true;
    setState('restarting');
    try {
      await Updates.reloadAsync();
    } catch {
      busy.current = false;
      setState('failed');
    }
  };
  return (
    <View style={styles.bar} accessibilityLiveRegion="polite" testID="update-bar">
      <AppText weight={600} color={colors.ink} style={styles.text}>
        {state === 'failed' ? "Couldn't restart. Close Dawat AI and open it again." : 'New version ready'}
      </AppText>
      <Button label="Restart" loading={state === 'restarting'} onPress={() => void restart()} />
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 12,
    marginHorizontal: 12,
    marginBottom: 8,
    paddingVertical: 8,
    paddingLeft: 16,
    paddingRight: 8,
    borderRadius: radii.lg,
    backgroundColor: colors.sky,
  },
  text: { flexGrow: 1, flexShrink: 1, flexBasis: 140 },
});
