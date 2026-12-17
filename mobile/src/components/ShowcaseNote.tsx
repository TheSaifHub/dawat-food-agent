import { View } from 'react-native';
import { AppText } from './AppText';
import { colors } from '@/theme/tokens';

/** The small, honest line on every screen (it replaces the big yellow demo banner; Saif, 2026-12-17, D-107 plan). Muted ink on the page colour is high contrast. */
export const SHOWCASE_NOTE = 'Showcase app: menus, prices, orders and payments are simulated.';

export function ShowcaseNote() {
  return (
    <View style={{ paddingHorizontal: 16, paddingTop: 6 }} accessible accessibilityRole="text">
      <AppText variant="caption" color={colors.muted} style={{ textAlign: 'center' }}>
        {SHOWCASE_NOTE}
      </AppText>
    </View>
  );
}
