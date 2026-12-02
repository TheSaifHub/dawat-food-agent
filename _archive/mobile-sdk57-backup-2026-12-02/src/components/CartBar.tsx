import { Pressable } from 'react-native';
import { useRouter } from 'expo-router';
import { AppText } from './AppText';
import { useCart } from '@/lib/cart';
import { colors, radii } from '@/theme/tokens';

/** The text on the bar. The total is the server's `grand_total`, shown as it came; with no server total, no price. */
export function cartBarText(itemCount: number, grandTotal: number | null | undefined): string {
  const items = `${itemCount} ${itemCount === 1 ? 'item' : 'items'}`;
  return typeof grandTotal === 'number' && grandTotal > 0 ? `View cart · ${items} · ₹${grandTotal}` : `View cart · ${items}`;
}

/** A bar pinned above the tab bar / bottom edge whenever the cart has dishes. Tapping opens the cart tab. */
export function CartBar() {
  const router = useRouter();
  const { cart, itemCount } = useCart();
  if (itemCount === 0) return null;
  const text = cartBarText(itemCount, cart?.status === 'ok' && !cart.unavailable?.length ? cart.grand_total : null);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={text.replace(/ · /g, ', ').replace('₹', 'rupees ')}
      onPress={() => router.navigate('/cart')}
      style={{ minHeight: 52, borderRadius: radii.pill, backgroundColor: colors.navy, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 }}
    >
      <AppText weight={700} color={colors.white}>
        {text}
      </AppText>
    </Pressable>
  );
}
