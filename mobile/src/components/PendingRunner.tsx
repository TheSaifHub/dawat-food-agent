import { useEffect, useRef } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { Toast, useToast } from './Toast';
import { useCart } from '@/lib/cart';
import { haptic } from '@/lib/haptics';
import { usePending, type AccountTab } from '@/lib/pending';
import { useSession } from '@/lib/session';

const TAB_PATH: Record<AccountTab, string> = {
  chat: '/chat',
  cart: '/cart',
  orders: '/orders',
  profile: '/profile',
};

/**
 * Carries out what a guest was about to do, once they are signed in AND their name is confirmed AND their cart has
 * loaded (so "the first dish in an empty cart" is decided on the real cart, not a blank one).
 *  - an Add runs exactly as a normal Add would, and its answer, a success or the normal refusal (too far, closed, more
 *    than 3 restaurants), is shown as a message on the same screen;
 *  - a tab intent opens that tab.
 * It runs once: the wish is taken out of the store before anything is called.
 */
export function PendingRunner() {
  const { state } = useSession();
  const { pending, clearPending } = usePending();
  const { add, cart, loading, loadError } = useCart();
  const { toast, show, hide } = useToast();
  const running = useRef(false);
  const ready = state.status === 'signedIn' && state.me.name_confirmed && !loading && (cart !== null || loadError !== null);

  useEffect(() => {
    if (!pending || !ready || running.current) return;
    running.current = true;
    const wish = pending;
    clearPending();
    if (wish.kind === 'tab') {
      router.navigate(TAB_PATH[wish.tab] as never);
      running.current = false;
      return;
    }
    void add(wish.itemId, wish.branchId, wish.name, wish.area)
      .then((r) => {
        show(r.message, !r.ok);
        haptic(r.ok ? 'add' : 'failure');
      })
      .finally(() => {
        running.current = false;
      });
  }, [pending, ready, add, clearPending, show]);

  if (!toast) return null;
  return (
    <View pointerEvents="box-none" style={{ position: 'absolute', left: 16, right: 16, bottom: 96 }}>
      <Toast toast={toast} onHide={hide} />
    </View>
  );
}
