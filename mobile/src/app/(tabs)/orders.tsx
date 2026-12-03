import { Pressable, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { Button } from '@/components/Button';
import { Pill } from '@/components/Pill';
import { FadeIn } from '@/components/FadeIn';
import { Loading, ErrorBox } from '@/components/LoadState';
import { AskPrompts, EmptyState } from '@/components/EmptyState';
import { START_PROMPTS } from '@/lib/prompts';
import { Card, rupees } from '@/components/BillParts';
import { ORDERS_LIMIT, orderGroups, orderHref, placedLabel, statusLabel, type History, type OrderRow } from '@/lib/account';
import { useUserLoad } from '@/lib/userload';
import { MIN_TARGET, colors } from '@/theme/tokens';
import { forAccount } from '@/components/LoginRequired';

/** The signed-in user's orders, newest first, as the server recorded them. Totals and statuses are the server's. */
function Orders() {
  const router = useRouter();
  const load = useUserLoad<History>(`/orders?limit=${ORDERS_LIMIT}`);
  const groups = load.status === 'ok' ? orderGroups(load.data) : [];
  const empty = load.status === 'ok' && groups.length === 0;
  return (
    <Screen onRefresh={load.reload}>
      <AppText variant="display" weight={800} accessibilityRole="header">
        Your orders
      </AppText>
      {load.status === 'loading' ? <Loading slow={load.slow} /> : null}
      {load.status === 'error' ? <ErrorBox message={load.message} onRetry={load.reload} /> : null}
      {empty ? (
        <EmptyState icon="receipt-outline" title="No orders yet" subtitle="When you place an order it will show up here.">
          <Button label="Browse restaurants" onPress={() => router.navigate('/')} style={{ marginTop: 8 }} />
          <AskPrompts prompts={START_PROMPTS} />
        </EmptyState>
      ) : null}
      {groups.map((g, gi) =>
        g.orders.length > 1 ? (
          <FadeIn key={g.checkout_id} index={gi} style={{ gap: 8 }}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
              <AppText variant="caption" weight={700} color={colors.muted} style={{ flexShrink: 1 }}>
                {g.orders.length} orders · one payment
              </AppText>
              {g.grand_total !== null ? (
                <AppText variant="caption" weight={700}>
                  Together {rupees(g.grand_total)}
                </AppText>
              ) : null}
            </View>
            {g.orders.map((o) => (
              <OrderCard key={o.order_id} order={o} onOpen={() => router.push(orderHref(o.order_number))} />
            ))}
          </FadeIn>
        ) : (
          g.orders.map((o) => (
            <FadeIn key={o.order_id} index={gi}>
              <OrderCard order={o} onOpen={() => router.push(orderHref(o.order_number))} />
            </FadeIn>
          ))
        ),
      )}
      {load.status === 'ok' && load.data.has_more ? (
        <AppText variant="caption" color={colors.muted} style={{ textAlign: 'center' }}>
          Showing your latest {ORDERS_LIMIT} orders.
        </AppText>
      ) : null}
    </Screen>
  );
}

function OrderCard({ order, onOpen }: { order: OrderRow; onOpen: () => void }) {
  const when = placedLabel(order.placed_at);
  const items = order.items.map((i) => `${i.qty} × ${i.name}`).join(', ');
  const status = statusLabel(order.order_status);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Order ${order.order_number}, ${order.restaurant}, ${status}, total ₹${order.total}. Open tracking`}
      onPress={onOpen}
      style={{ minHeight: MIN_TARGET }}
    >
      <Card>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
          <AppText weight={800}>#{order.order_number}</AppText>
          <Pill label={status} />
        </View>
        <AppText weight={700}>
          {order.restaurant}
          {order.branch_label ? ` · ${order.branch_label}` : ''}
        </AppText>
        {items ? (
          <AppText variant="caption" color={colors.muted} numberOfLines={2}>
            {items}
          </AppText>
        ) : null}
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
          <AppText variant="caption" color={colors.muted}>
            {when}
            {order.is_sample ? `${when ? ' · ' : ''}Demo order` : ''}
          </AppText>
          <AppText weight={700}>{rupees(order.total)}</AppText>
        </View>
      </Card>
    </Pressable>
  );
}

export default forAccount(Orders, 'orders', 'Log in to see your orders and track them.');
