import { useCallback, useRef, useState } from 'react';
import { Pressable, View } from 'react-native';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { Button } from '@/components/Button';
import { Tile } from '@/components/Tile';
import { Loading } from '@/components/LoadState';
import { VegMark } from '@/components/MenuParts';
import { BillRow, Card, rupees } from '@/components/BillParts';
import { TrackingMap } from '@/components/TrackingMap';
import { haptic } from '@/lib/haptics';
import { useSession } from '@/lib/session';
import { WALLET_LABEL, canCancel, cancelOrder, type CancelResult } from '@/lib/wallet';
import { RateDishes } from '@/components/RatingParts';
import { sendRating, type MyRating } from '@/lib/ratings';
import { STEPS, nextPollDelayMs, reachedAt, type Track } from '@/lib/orders';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

const RETRY_MS = 10_000;

/** One order: its status timeline, the rider's position and the bill, all from the server. No delivery estimate. */
export default function OrderTracking() {
  const router = useRouter();
  const { request } = useSession();
  const { orderNo } = useLocalSearchParams<{ orderNo: string }>();
  const [order, setOrder] = useState<Track | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const loaded = useRef(false);
  const [reloadN, setReloadN] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [result, setResult] = useState<CancelResult | null>(null);
  const cancelInFlight = useRef(false);

  // Polls while the screen is in view and stops when it is not (and when the order is delivered or not simulated).
  useFocusEffect(
    useCallback(() => {
      let live = true;
      let timer: ReturnType<typeof setTimeout> | undefined;
      const tick = async () => {
        const r = await request<Track>(`/orders/${encodeURIComponent(String(orderNo ?? ''))}`);
        if (!live) return;
        if (r.ok && r.data.status === 'ok') {
          loaded.current = true;
          setOrder(r.data);
          setProblem(null);
          const wait = nextPollDelayMs(r.data);
          if (wait !== null) timer = setTimeout(tick, wait);
        } else if (!r.ok && r.kind === 'http' && r.status === 404) {
          setMissing(true);
        } else {
          setProblem(r.ok ? "That didn't work." : r.message);
          timer = setTimeout(tick, RETRY_MS);
        }
      };
      void tick();
      return () => {
        live = false;
        if (timer) clearTimeout(timer);
      };
      // eslint-disable-next-line react-hooks/exhaustive-deps -- reloadN is a counter: bumping it re-reads the order after a cancel
    }, [orderNo, request, reloadN]),
  );

  // The user confirmed. No body is sent (the refund is the order's own total, worked out by the server); the answer's numbers are shown
  // as they come, and the order is read again so the status on screen is the server's.
  async function doCancel() {
    if (!order || cancelInFlight.current) return;
    cancelInFlight.current = true;
    setCancelling(true);
    const r = await cancelOrder(request, order.order_id);
    cancelInFlight.current = false;
    setCancelling(false);
    setConfirming(false);
    setResult(r);
    haptic(r.kind === 'cancelled' ? 'success' : 'failure');
    setReloadN((n) => n + 1);
  }

  // The server's answer is the new rating: put it on its line (nothing is worked out here).
  const onRated = (itemId: string, rating: MyRating) =>
    setOrder((o) => (o ? { ...o, items: o.items.map((i) => (i.item_id === itemId ? { ...i, my_rating: rating } : i)) } : o));

  const back = () => (router.canGoBack() ? router.back() : router.replace('/'));
  const header = (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={back} style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>
        <Ionicons name="arrow-back" size={24} color={colors.navy} />
      </Pressable>
      <AppText variant="title" weight={800} accessibilityRole="header" style={{ flex: 1 }}>
        {order ? `Order ${order.order_number}` : 'Order'}
      </AppText>
    </View>
  );

  if (missing) {
    return (
      <Screen>
        {header}
        <Tile fill="coralTint" title="We couldn't find that order" subtitle="It may belong to a different account.">
          <Button label="Back to Home" onPress={() => router.replace('/')} style={{ marginTop: 8 }} />
        </Tile>
      </Screen>
    );
  }
  if (!order) {
    return (
      <Screen>
        {header}
        {problem ? <AppText accessibilityLiveRegion="polite">{problem} Trying again…</AppText> : <Loading slow={false} />}
      </Screen>
    );
  }

  const cancelled = order.order_status === 'cancelled';
  const cancellable = canCancel(order);
  const current = STEPS.findIndex((s) => s.status === order.order_status);
  return (
    <Screen>
      {header}
      {problem ? (
        <AppText accessibilityLiveRegion="polite" variant="caption" color={colors.muted}>
          {problem} Showing the last update. Trying again…
        </AppText>
      ) : null}
      <Tile fill="navy" title={cancelled ? 'Cancelled' : (STEPS[current]?.label ?? order.order_status)} subtitle={`${order.restaurant} · ${order.branch_label}`}>
        <AppText variant="caption" color={colors.white}>
          {order.simulated_tracking ? 'Demo: progress is simulated.' : 'Progress is not simulated for this order.'}
        </AppText>
      </Tile>

      {result?.kind === 'cancelled' ? (
        <Tile
          fill="sage"
          title="Order cancelled"
          subtitle={result.repeat ? 'This order was already cancelled. Nothing more was changed.' : `${rupees(result.refund)} was added to your test wallet, which now has ${rupees(result.balance)}. Test money: no real money moved.`}
        />
      ) : null}
      {result && result.kind !== 'cancelled' ? (
        <View style={{ backgroundColor: colors.coralTint, borderRadius: radii.sm, padding: 12 }} accessibilityLiveRegion="polite">
          <AppText weight={600}>{result.message}</AppText>
        </View>
      ) : null}
      {cancelled && !result ? (
        <Card>
          <AppText weight={700}>This order was cancelled.</AppText>
          {order.payment_status === 'refunded' ? <AppText>{`${rupees(order.total)} went back to your test wallet. ${WALLET_LABEL}`}</AppText> : null}
        </Card>
      ) : null}
      {cancellable && !confirming ? (
        <Card>
          <AppText weight={700}>Changed your mind?</AppText>
          <AppText variant="caption" color={colors.muted}>
            {`You can cancel until the restaurant starts preparing. The ${rupees(order.total)} you paid goes back to your test wallet. ${WALLET_LABEL}`}
          </AppText>
          <Button label="Cancel this order" accessibilityLabel={`Cancel order ${order.order_number}`} variant="secondary" onPress={() => { setResult(null); setConfirming(true); }} />
        </Card>
      ) : null}
      {cancellable && confirming ? (
        <Card>
          <AppText weight={800}>{`Cancel order ${order.order_number}?`}</AppText>
          <AppText>{`${rupees(order.total)} will be added to your test wallet. This cannot be undone. ${WALLET_LABEL}`}</AppText>
          <Button label="Yes, cancel order" loading={cancelling} disabled={cancelling} onPress={() => void doCancel()} />
          <Button label="Keep my order" variant="secondary" disabled={cancelling} onPress={() => setConfirming(false)} />
        </Card>
      ) : null}

      {order.can_rate === true && order.order_status === 'delivered' ? (
        <RateDishes items={order.items} send={(itemId, stars, change) => sendRating(request, order.order_id, itemId, stars, change)} onRated={onRated} />
      ) : null}

      <Card>
        <AppText weight={800} variant="title">Progress</AppText>
        {STEPS.map((s, i) => {
          const at = reachedAt(order, s.status);
          const done = at !== null;
          return (
            <View key={s.status} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 32 }} accessible accessibilityLabel={`${s.label}${done ? `, reached at ${at}` : ', not yet'}${i === current ? ', now' : ''}`}>
              <Ionicons name={done ? 'checkmark-circle' : 'ellipse-outline'} size={22} color={done ? colors.navy : colors.muted} />
              <AppText weight={i === current ? 800 : 400} color={done ? colors.ink : colors.muted} style={{ flex: 1 }}>
                {s.label}
              </AppText>
              {at ? <AppText variant="caption" color={colors.muted}>{at}</AppText> : null}
            </View>
          );
        })}
      </Card>

      {cancelled ? null : <TrackingMap from={order.route.from} to={order.route.to} rider={order.rider ? { lat: order.rider.lat, lon: order.rider.lon } : null} />}

      <Card>
        <AppText weight={800} variant="title">Your order</AppText>
        {order.items.map((i) => (
          <View key={i.item_id} style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
            <VegMark isVeg={i.is_veg} withLabel={false} />
            <AppText style={{ flex: 1 }}>{i.qty} × {i.dish_name}</AppText>
            <AppText variant="caption" color={colors.muted}>{rupees(i.unit_price)} each</AppText>
          </View>
        ))}
        <View style={{ gap: 6, borderTopWidth: 1, borderTopColor: colors.surface, paddingTop: 10 }}>
          <BillRow label="Items" value={rupees(order.items_total)} />
          <BillRow label="Delivery" value={rupees(order.delivery_fee)} />
          <BillRow label="GST" value={rupees(order.taxes)} />
          <BillRow label="Total" value={rupees(order.total)} bold />
        </View>
        {order.delivery_area ? <AppText variant="caption" color={colors.muted}>Delivering to {order.delivery_area}</AppText> : null}
      </Card>
    </Screen>
  );
}
