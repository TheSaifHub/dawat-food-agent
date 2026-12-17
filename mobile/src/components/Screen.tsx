import { useEffect, useRef, type ReactNode } from 'react';
import { KeyboardAvoidingView, RefreshControl, ScrollView, StyleSheet, View, type ScrollViewInstance } from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { ShowcaseNote } from './ShowcaseNote';
import { AppText } from './AppText';
import { usePullRefresh } from '@/lib/pull';
import { KEYBOARD_BEHAVIOR, useKeyboardOpen } from '@/lib/keyboard';
import { colors } from '@/theme/tokens';

type Props = {
  children: ReactNode;
  scroll?: boolean;
  /** Pull down to refresh. Return a promise to keep the spinner up until the work is done. */
  onRefresh?: () => void | Promise<void>;
  /** Pinned under the content, outside the scrolling (for the cart bar). `clearBottom` keeps it above the gesture bar on screens without a tab bar. */
  footer?: ReactNode;
  clearBottom?: boolean;
  /** Scroll back to the top each time this number changes (it starts at 0 and 0 does nothing). */
  scrollTopSignal?: number;
};

/** Every screen sits in this: safe areas, the small showcase note, a "Local data" badge in dev. */
export function Screen({ children, scroll = true, onRefresh, footer, clearBottom = false, scrollTopSignal = 0 }: Props) {
  const insets = useSafeAreaInsets();
  const scrollRef = useRef<ScrollViewInstance>(null);
  useEffect(() => {
    if (scrollTopSignal > 0) scrollRef.current?.scrollTo({ y: 0, animated: false });
  }, [scrollTopSignal]);
  const pull = usePullRefresh(onRefresh ?? (() => {}));
  // Screens without the tab bar (menu, review, payment) have nothing under them, so keep clear of the gesture / button bar.
  // With the keyboard open, the gesture bar is covered, so that space is not needed (the input should sit right on the keyboard).
  const keyboardOpen = useKeyboardOpen();
  const content = [styles.content, { paddingBottom: keyboardOpen ? 12 : Math.max(32, insets.bottom + 16) }];
  return (
    <SafeAreaView style={styles.root} edges={['top', 'left', 'right']}>
      <ShowcaseNote />
      {__DEV__ ? (
        <View style={styles.local} accessible accessibilityLabel="Local development: local data">
          <AppText variant="caption" weight={600} color={colors.white}>
            Local data
          </AppText>
        </View>
      ) : null}
      <KeyboardAvoidingView testID="screen-keyboard" style={styles.fill} behavior={KEYBOARD_BEHAVIOR}>
      {scroll ? (
        <ScrollView
          ref={scrollRef}
          testID="screen-scroll"
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={content}
          refreshControl={onRefresh ? <RefreshControl refreshing={pull.refreshing} onRefresh={pull.onRefresh} colors={[colors.navy]} tintColor={colors.navy} /> : undefined}
        >
          {children}
        </ScrollView>
      ) : (
        <View style={[content, { flex: 1 }]}>{children}</View>
      )}
      {footer ? <View style={{ paddingHorizontal: 16, paddingTop: 8, paddingBottom: clearBottom && !keyboardOpen ? Math.max(8, insets.bottom) : 8 }}>{footer}</View> : null}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.page },
  fill: { flex: 1 },
  content: { padding: 16, paddingBottom: 32, gap: 12 },
  local: { alignSelf: 'flex-end', backgroundColor: colors.navy, paddingHorizontal: 10, paddingVertical: 3, marginTop: 6, marginRight: 12, borderRadius: 999 },
});
