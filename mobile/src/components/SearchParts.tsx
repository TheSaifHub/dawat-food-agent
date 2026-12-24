import { useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { AppText } from './AppText';
import { ErrorBox, Loading } from './LoadState';
import { Tile } from './Tile';
import { MAX_LETTERS, placeLine, tidy, whyLine, type SearchHit, type SearchState } from '@/lib/search';
import { useTranslate } from '@/lib/language';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

export function SearchBar({ value, onChange, onSubmit }: { value: string; onChange: (t: string) => void; onSubmit: () => void }) {
  const tr = useTranslate();
  // The focus mark goes round the whole bar (a browser would draw a square inside it).
  const [focused, setFocused] = useState(false);
  return (
    <View style={{ outlineWidth: focused ? 2 : 0, outlineColor: colors.navy, outlineStyle: 'solid', flexDirection: 'row', alignItems: 'center', backgroundColor: colors.card, borderRadius: radii.pill, borderWidth: 1.5, borderColor: colors.navy, paddingLeft: 16 }}>
      <Ionicons name="search" size={18} color={colors.navy} />
      <TextInput
        value={value}
        onChangeText={onChange}
        onSubmitEditing={onSubmit}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        placeholder={tr('Search restaurants or dishes')}
        placeholderTextColor={colors.muted}
        accessibilityLabel="Search restaurants or dishes"
        autoCorrect={false}
        autoCapitalize="none"
        returnKeyType="search"
        maxLength={MAX_LETTERS}
        style={{ outlineWidth: 0, flex: 1, minWidth: 0, minHeight: MIN_TARGET, paddingHorizontal: 10, color: colors.ink, fontSize: 16 }}
      />
      {value ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Clear search"
          onPress={() => onChange('')}
          style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, alignItems: 'center', justifyContent: 'center' }}
        >
          <Ionicons name="close-circle" size={20} color={colors.navy} />
        </Pressable>
      ) : null}
    </View>
  );
}

export function SearchResults({ text, state, retry, onOpen }: { text: string; state: SearchState; retry: () => void; onOpen: (branchId: string) => void }) {
  if (state.status === 'idle') return <AppText color={colors.muted}>Type at least 2 letters.</AppText>;
  if (state.status === 'loading') return <Loading slow={state.slow} />;
  if (state.status === 'error') return <ErrorBox message={state.message} onRetry={retry} />;
  const { results, total } = state.data;
  if (results.length === 0) {
    // while the next letters load, "nothing found" would be about the letters before them
    return state.stale ? <Loading slow={false} /> : (
      <View accessibilityLiveRegion="polite">
        <Tile fill="coralTint" title="Nothing found" subtitle={`No restaurant, cuisine or dish matches "${tidy(text)}". Check the spelling, or try a dish like biryani.`} />
      </View>
    );
  }
  return (
    <View style={{ gap: 8 }}>
      <AppText variant="caption" color={colors.muted} accessibilityLiveRegion="polite">
        {state.stale ? 'Searching…' : total > results.length ? `Showing the best ${results.length} of ${total} places` : `${total} ${total === 1 ? 'place' : 'places'}`}
      </AppText>
      {results.map((h) => (
        <ResultRow key={h.restaurant_id} hit={h} onPress={() => onOpen(h.branch.branch_id)} />
      ))}
    </View>
  );
}

function ResultRow({ hit, onPress }: { hit: SearchHit; onPress: () => void }) {
  const far = hit.delivers === false;
  const label = [hit.name, placeLine(hit), whyLine(hit), hit.veg_only ? 'Vegetarian only' : null, far ? 'Too far to deliver to your area' : null].filter(Boolean).join('. ');
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${label}. Open menu`}
      onPress={onPress}
      style={{ minHeight: MIN_TARGET, gap: 2, backgroundColor: colors.card, borderRadius: radii.md, paddingHorizontal: 14, paddingVertical: 10 }}
    >
      <AppText weight={700}>{hit.name}</AppText>
      <AppText variant="caption" weight={600}>{placeLine(hit)}</AppText>
      <AppText variant="caption" color={colors.muted}>{whyLine(hit)}</AppText>
      {far ? <AppText variant="caption" weight={600} color={colors.muted}>Too far to deliver to your area</AppText> : null}
    </Pressable>
  );
}
