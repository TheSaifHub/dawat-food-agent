import { useCallback, useMemo, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { Chip } from '@/components/Chip';
import { Tile } from '@/components/Tile';
import { ErrorBox, Loading } from '@/components/LoadState';
import { OsmCredit } from '@/components/OsmCredit';
import { CartBar } from '@/components/CartBar';
import { Toast, useToast } from '@/components/Toast';
import { usePullRefresh } from '@/lib/pull';
import { MenuItemRow, categoryLabel, orderCategories, type MenuItem } from '@/components/MenuParts';
import { useArea } from '@/lib/area';
import { useLoad } from '@/lib/browse';
import { qtyInCart, useCart } from '@/lib/cart';
import { haptic } from '@/lib/haptics';
import { usePending } from '@/lib/pending';
import { RATINGS_LABEL, RATINGS_SCOPE } from '@/lib/ratings';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

type BranchData = {
  restaurant: { name: string; cuisines: string[]; veg_only: boolean; is_chain: boolean };
  branch: { branch_id: string; label: string; area: string; street: string | null };
  other_branches: { branch_id: string; label: string; area: string }[];
  free_delivery_from: number;
  max_delivery_km: number;
  delivery?: { status: string; area?: { name: string }; distance_km?: number; delivery_fee?: number; message?: string };
};
type MenuData = { items: MenuItem[]; ratings_on?: boolean };

export default function RestaurantPage() {
  const router = useRouter();
  const { branchId } = useLocalSearchParams<{ branchId: string }>();
  const { area } = useArea();
  const id = encodeURIComponent(String(branchId ?? ''));
  const info = useLoad<BranchData & { status: string }>(`/branches/${id}${area ? `?area=${encodeURIComponent(area.area_id)}` : ''}`);
  const menu = useLoad<MenuData & { status: string }>(`/branches/${id}/menu`);
  const { cart, add, remove, refresh } = useCart();
  const insets = useSafeAreaInsets();
  const { toast, show, hide } = useToast();
  const { setPending } = usePending();
  const pull = usePullRefresh(() => {
    info.reload();
    menu.reload();
    return refresh();
  });
  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );
  const [vegOnly, setVegOnly] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  const back = () => (router.canGoBack() ? router.back() : router.replace('/'));
  const items = useMemo(() => (menu.status === 'ok' ? menu.data.items.filter((i) => !vegOnly || i.is_veg) : []), [menu, vegOnly]);
  const cats = useMemo(() => orderCategories(items.map((i) => i.category)), [items]);

  async function act(item: MenuItem, kind: 'add' | 'minus') {
    setBusy(item.item_id);
    const r = kind === 'add' ? await add(item.item_id, String(branchId), item.name, area ?? null) : await remove(item.item_id, String(branchId), 1);
    setBusy(null);
    if (!r.ok && r.needsLogin) {
      // a guest: remember the dish, ask them to log in (no toast, no haptic); it is added when they are back
      setPending({ kind: 'add', itemId: item.item_id, branchId: String(branchId), name: item.name, area: area ?? null });
      return router.push('/welcome');
    }
    show(r.message, !r.ok);
    if (kind === 'add') haptic(r.ok ? 'add' : 'failure'); // removing a dish (minus) is silent
  }

  return (
    <Screen scroll={false}>
      <ScrollView
        testID="menu-scroll"
        style={{ flex: 1 }}
        contentContainerStyle={{ gap: 12, paddingBottom: 24 }}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={pull.refreshing} onRefresh={pull.onRefresh} colors={[colors.navy]} tintColor={colors.navy} />}
      >
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Back"
          onPress={back}
          style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center' }}
        >
          <Ionicons name="arrow-back" size={24} color={colors.navy} />
        </Pressable>

        {info.status === 'loading' ? <Loading slow={info.slow} /> : null}
        {info.status === 'error' ? <ErrorBox message={info.message} onRetry={info.reload} /> : null}
        {info.status === 'ok' ? <Header data={info.data} /> : null}

        {menu.status === 'loading' && info.status !== 'loading' ? <Loading slow={menu.slow} /> : null}
        {menu.status === 'error' ? <ErrorBox message={menu.message} onRetry={menu.reload} /> : null}
        {menu.status === 'ok' ? (
          <>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
              <Chip label="Veg only" selected={vegOnly} onPress={() => setVegOnly(!vegOnly)} />
            </ScrollView>
            {items.length > 0 ? (
              <AppText variant="caption" color={colors.muted}>
                Photos are illustrative
              </AppText>
            ) : null}
            {items.length > 0 && menu.data.ratings_on === true ? (
              <View style={{ gap: 2 }}>
                <AppText variant="caption" color={colors.muted}>{RATINGS_LABEL}</AppText>
                <AppText variant="caption" color={colors.muted}>{RATINGS_SCOPE}</AppText>
              </View>
            ) : null}
            {items.length === 0 ? (
              <Tile fill="coralTint" title={vegOnly ? 'No vegetarian dishes here' : 'No dishes available right now'} subtitle={vegOnly ? 'Turn off Veg only to see everything.' : 'Please try another restaurant.'} />
            ) : (
              cats.map((c) => (
                <View key={c} style={{ gap: 8 }}>
                  <AppText variant="title" weight={800} accessibilityRole="header">
                    {categoryLabel(c)}
                  </AppText>
                  {items
                    .filter((i) => i.category === c)
                    .map((i) => (
                      <MenuItemRow
                        key={i.item_id}
                        item={i}
                        qty={qtyInCart(cart, i.item_id, String(branchId))}
                        busy={busy === i.item_id}
                        onAdd={() => act(i, 'add')}
                        onMinus={() => act(i, 'minus')}
                      />
                    ))}
                </View>
              ))
            )}
          </>
        ) : null}
        <OsmCredit />
      </ScrollView>

      <View style={{ paddingTop: 8, paddingBottom: Math.max(8, insets.bottom) }}>
        <CartBar />
        {/* Floats just above the bar, so it appears without moving anything. */}
        <View style={{ position: 'absolute', left: 0, right: 0, bottom: '100%', paddingBottom: 8 }} pointerEvents="box-none">
          <Toast toast={toast} onHide={hide} />
        </View>
      </View>
    </Screen>
  );
}

function Header({ data }: { data: BranchData }) {
  const router = useRouter();
  const { restaurant: r, branch: b, delivery: d } = data;
  const where = [b.label, b.street].filter(Boolean).join(' · ');
  return (
    <View style={{ gap: 8 }}>
      <AppText variant="display" weight={800} accessibilityRole="header">
        {r.name}
      </AppText>
      <AppText color={colors.muted}>{r.cuisines.join(' · ')}</AppText>
      <AppText variant="caption" color={colors.muted}>
        Branch: {where}
      </AppText>
      {r.veg_only ? (
        <View style={{ alignSelf: 'flex-start', backgroundColor: colors.sage, borderRadius: radii.pill, paddingHorizontal: 10, paddingVertical: 3 }}>
          <AppText variant="caption" weight={700}>
            Veg only
          </AppText>
        </View>
      ) : null}
      {d?.status === 'ok' && d.delivery_fee !== undefined ? (
        <Tile fill="sky" title={`${d.distance_km} km away · Delivery ₹${d.delivery_fee}`} subtitle={`Free delivery on food from ₹${data.free_delivery_from}. We deliver up to ${data.max_delivery_km} km.`} />
      ) : d?.status === 'too_far' ? (
        <AppText variant="caption" color={colors.muted}>
          {`${d.distance_km} km from ${d.area?.name ?? 'your delivery area'}, beyond Dawat's ${data.max_delivery_km} km delivery range.`}
        </AppText>
      ) : d ? (
        <AppText variant="caption" color={colors.muted}>
          {d.message ?? 'Delivery details are not available for this area.'}
        </AppText>
      ) : (
        <AppText variant="caption" color={colors.muted}>
          Pick a delivery area on Home to see the distance and delivery fee.
        </AppText>
      )}
      {data.other_branches.length > 0 ? (
        <View style={{ gap: 6 }}>
          <AppText weight={700}>Other branches</AppText>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
            {data.other_branches.map((o) => (
              <Chip key={o.branch_id} label={o.label} selected={false} onPress={() => router.replace({ pathname: '/restaurant/[branchId]', params: { branchId: o.branch_id } })} />
            ))}
          </ScrollView>
        </View>
      ) : null}
    </View>
  );
}
