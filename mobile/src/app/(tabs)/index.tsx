import { useCallback, useEffect, useRef, useState } from 'react';
import { BackHandler, Keyboard, Pressable, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { Wordmark } from '@/components/Wordmark';
import { AppText } from '@/components/AppText';
import { Tile } from '@/components/Tile';
import { Button } from '@/components/Button';
import { AreaPicker } from '@/components/AreaPicker';
import { RestaurantCard } from '@/components/RestaurantCard';
import { CartBar } from '@/components/CartBar';
import { useCart } from '@/lib/cart';
import { FadeIn } from '@/components/FadeIn';
import { ErrorBox, Loading } from '@/components/LoadState';
import { OsmCredit } from '@/components/OsmCredit';
import { SearchBar, SearchResults } from '@/components/SearchParts';
import { useSearch } from '@/lib/search';
import { greeting } from '@/lib/greeting';
import { useSession } from '@/lib/session';
import { useArea } from '@/lib/area';
import { homePath, useLoad, type HomeData } from '@/lib/browse';
import { MIN_TARGET, colors, radii, type FillName } from '@/theme/tokens';

const CUISINE_FILLS: FillName[] = ['butter', 'sky', 'sage', 'surface'];

export default function Home() {
  const router = useRouter();
  const { state } = useSession();
  const { area, ready, setArea } = useArea();
  const [picking, setPicking] = useState(false);
  const [pull, setPull] = useState(0);
  // Sign-out leaves this tab mounted, and the shorter guest page would stay scrolled past its end (a blank screen).
  // So when the user goes from signed in to not signed in, scroll back to the top.
  const [toTop, setToTop] = useState(0);
  const wasSignedIn = useRef(state.status === 'signedIn');
  useEffect(() => {
    const now = state.status === 'signedIn';
    if (wasSignedIn.current && !now) setToTop((n) => n + 1);
    wasSignedIn.current = now;
  }, [state.status]);
  const { refresh: refreshCart } = useCart();
  // Search (feature 8): while something is typed, the results take the place of the rest of Home, right under the bar, so the
  // keyboard has nothing to hide. Android's back button clears the search first instead of leaving the app.
  const [text, setText] = useState('');
  const searching = text.trim() !== '';
  const { retry, ...found } = useSearch(text, area?.area_id ?? null, pull);
  useFocusEffect(
    useCallback(() => {
      if (!searching) return;
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        setText('');
        return true;
      });
      return () => sub.remove();
    }, [searching]),
  );
  const openMenu = (branchId: string) => {
    Keyboard.dismiss();
    router.push({ pathname: '/restaurant/[branchId]', params: { branchId } });
  };
  const open = (params: Record<string, string> = {}) => router.push({ pathname: '/restaurants', params });

  return (
    <Screen
      onRefresh={() => {
        setPull((p) => p + 1);
        return refreshCart();
      }}
      footer={searching ? null : <CartBar />}
      scrollTopSignal={toTop}
    >
      {searching ? null : <Wordmark />}
      {searching ? null : (
        <AppText variant="display" weight={800} accessibilityRole="header">
          {greeting(state)}
        </AppText>
      )}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={area ? `Delivery area ${area.name}. Change` : 'Pick your delivery area'}
        onPress={() => setPicking(true)}
        style={{
          flexDirection: 'row',
          alignItems: 'center',
          gap: 8,
          minHeight: MIN_TARGET,
          alignSelf: 'flex-start',
          backgroundColor: colors.card,
          borderRadius: radii.pill,
          paddingHorizontal: 16,
        }}
      >
        <Ionicons name="location" size={18} color={colors.accent} />
        <AppText weight={700}>{area ? area.name : 'Pick your delivery area'}</AppText>
        <Ionicons name="chevron-down" size={16} color={colors.navy} />
      </Pressable>

      <SearchBar value={text} onChange={setText} onSubmit={() => Keyboard.dismiss()} />
      {searching ? <SearchResults text={text} state={found} retry={retry} onOpen={openMenu} /> : null}

      {searching ? null : (
        <Tile
          fill="sky"
          title="Ask Dawat AI"
          subtitle="e.g. biryani for 2, less spicy"
          onPress={() => router.navigate('/chat')}
          accessibilityLabel="Ask Dawat AI. Open the chat"
        />
      )}

      {!ready || searching ? null : area ? <Browse areaId={area.area_id} open={open} pull={pull} /> : (
        <Tile fill="butter" title="Where should we deliver?" subtitle="Pick your area to see restaurants near you.">
          <Button label="Pick area" onPress={() => setPicking(true)} style={{ marginTop: 8 }} />
        </Tile>
      )}

      <OsmCredit />
      <AreaPicker
        visible={picking}
        onClose={() => setPicking(false)}
        onPick={(a) => {
          setArea(a);
          setPicking(false);
        }}
      />
    </Screen>
  );
}

function Browse({ areaId, open, pull }: { areaId: string; open: (p?: Record<string, string>) => void; pull: number }) {
  const router = useRouter();
  const home = useLoad<HomeData & { status: string }>(homePath(areaId), pull);
  if (home.status === 'loading') return <Loading slow={home.slow} shape="tiles" />;
  if (home.status === 'error') return <ErrorBox message={home.message} onRetry={home.reload} />;
  const { cuisines, chains, restaurants_in_range, area } = home.data;
  if (restaurants_in_range === 0) {
    return <Tile fill="coralTint" title="No restaurants deliver to this area yet" subtitle="Try a nearby area." />;
  }
  return (
    <FadeIn style={{ gap: 12 }}>
      <View style={{ flexDirection: 'row', gap: 12 }}>
        <Tile fill="sage" title="Veg only" subtitle="Vegetarian restaurants" onPress={() => open({ veg: '1' })} style={{ flex: 1 }} />
        <Tile fill="surface" title="All" subtitle={`${restaurants_in_range} near ${area.name}`} onPress={() => open()} style={{ flex: 1 }} />
      </View>

      <AppText variant="title" weight={800} accessibilityRole="header">
        Cuisines
      </AppText>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
        {cuisines.map((c, i) => (
          <Tile
            key={c.cuisine}
            fill={CUISINE_FILLS[i % CUISINE_FILLS.length]}
            title={c.cuisine}
            subtitle={`${c.restaurants} restaurants`}
            onPress={() => open({ cuisine: c.cuisine })}
            style={{ width: '47.5%' }}
          />
        ))}
      </View>

      {chains.length > 0 ? (
        <>
          <AppText variant="title" weight={800} accessibilityRole="header">
            Chains near you
          </AppText>
          {chains.map((r) => (
            <RestaurantCard key={r.restaurant_id} r={r} onPress={() => router.push({ pathname: '/restaurant/[branchId]', params: { branchId: r.branch.branch_id } })} />
          ))}
        </>
      ) : null}
      <Button label="See all restaurants" onPress={() => open()} />
    </FadeIn>
  );
}
