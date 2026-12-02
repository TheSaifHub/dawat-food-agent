import { Pressable } from 'react-native';
import { useRouter, useSegments } from 'expo-router';
import { AppText } from './AppText';
import { useCart } from '@/lib/cart';
import { colors, radii } from '@/theme/tokens';

/** The text on the bar. The total is the server's `grand_total`, shown as it came; with no server total, no price. */
export function cartBarText(itemCount: number, grandTotal: number | null | undefined): string {
  const items = `${itemCount} ${itemCount === 1 ? 'item' : 'items'}`;
  return typeof grandTotal === 'number' && grandTotal > 0 ? `View cart · ${items} · ₹${grandTotal}` : `View cart · ${items}`;
}

/**
 * A bar pinned above the tab bar / bottom edge whenever the cart has dishes. Tapping opens the cart TAB, never a second
 * copy of the tabs:
 *  - on a tab screen (Home) it switches tab;
 *  - on a screen above the tabs (the restaurant list, a menu) it pops back down to the tabs that are already underneath
 *    and shows the Cart tab there. (`navigate('/cart')` from those screens pushed a second tabs screen on top, so Back from
 *    Orders later walked down into the old menu and list. `dismissTo` does not switch tabs from inside the tabs, hence both.)
 */
export function CartBar() {
  const router = useRouter();
  const inTabs = useSegments()[0] === '(tabs)';
  const { cart, itemCount } = useCart();
  if (itemCount === 0) return null;
  const text = cartBarText(itemCount, cart?.status === 'ok' && !cart.unavailable?.length ? cart.grand_total : null);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={text.replace(/ · /g, ', ').replace('₹', 'rupees ')}
      onPress={() => (inTabs ? router.navigate('/cart') : router.dismissTo('/(tabs)/cart'))}
      style={{ minHeight: 52, borderRadius: radii.pill, backgroundColor: colors.navy, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 }}
    >
      <AppText weight={700} color={colors.white}>
        {text}
      </AppText>
    </Pressable>
  );
}
