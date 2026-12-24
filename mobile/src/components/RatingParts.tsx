import { useRef, useState } from 'react';
import { Pressable, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { AppText } from './AppText';
import { Button } from './Button';
import { Card } from './BillParts';
import { haptic } from '@/lib/haptics';
import type { Track } from '@/lib/orders';
import { RATINGS_LABEL, editUntil, ratingText, starWord, type DishRating, type MyRating, type RateResult } from '@/lib/ratings';
import { MIN_TARGET, colors } from '@/theme/tokens';

/** A dish's score on a menu row: a star and "4.3 (12)", or "No ratings yet". Nothing if the server sent none. */
export function RatingLine({ rating }: { rating?: DishRating | null }) {
  const r = ratingText(rating);
  if (!r) return null;
  return (
    <View accessible accessibilityLabel={r.spoken} style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
      {r.rated ? <Ionicons name="star" size={14} color={colors.navy} /> : null}
      <AppText variant="caption" weight={r.rated ? 700 : 400} color={r.rated ? colors.ink : colors.muted}>
        {r.text}
      </AppText>
    </View>
  );
}

type Item = Track['items'][number];
type Send = (itemId: string, stars: number, change: boolean) => Promise<RateResult>;

/** The "Rate your dishes" card of a delivered order. */
export function RateDishes({ items, send, onRated }: { items: Item[]; send: Send; onRated: (itemId: string, rating: MyRating) => void }) {
  return (
    <Card>
      <AppText weight={800} variant="title" accessibilityRole="header">Rate your dishes</AppText>
      <AppText variant="caption" color={colors.muted}>{RATINGS_LABEL}</AppText>
      {items.map((i) => (
        <RateDish key={i.item_id} item={i} send={send} onRated={onRated} />
      ))}
    </Card>
  );
}

/**
 * One dish. Tapping a star only picks it; "Save rating" sends it, because a rating can be changed only once and a slip of the
 * finger should not use that up.
 */
function RateDish({ item, send, onRated }: { item: Item; send: Send; onRated: (itemId: string, rating: MyRating) => void }) {
  const mine = item.my_rating ?? null;
  const [picked, setPicked] = useState<number | null>(null);
  const [changing, setChanging] = useState(false);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const inFlight = useRef(false);
  const open = mine === null || (changing && mine.can_edit);
  const shown = open ? (picked ?? mine?.stars ?? 0) : (mine?.stars ?? 0);
  const until = mine ? editUntil(mine) : null;

  async function save() {
    if (picked === null || inFlight.current) return;
    inFlight.current = true;
    setSaving(true);
    setNote(null);
    const r = await send(item.item_id, picked, mine !== null);
    inFlight.current = false;
    setSaving(false);
    haptic(r.kind === 'saved' ? 'success' : 'failure');
    if (r.kind !== 'saved') setNote(r.message);
    if (r.kind === 'error') return; // the picked stars stay, so Save can be pressed again
    setPicked(null);
    setChanging(false);
    if (r.rating) onRated(item.item_id, r.rating);
  }

  return (
    <View style={{ gap: 4, borderTopWidth: 1, borderTopColor: colors.surface, paddingTop: 10 }}>
      <AppText weight={700} verbatim>{item.dish_name}</AppText>
      {open ? (
        <View accessibilityRole="radiogroup" accessibilityLabel={`Stars for ${item.dish_name}`} style={{ flexDirection: 'row' }}>
          {[1, 2, 3, 4, 5].map((n) => (
            <Pressable
              key={n}
              accessibilityRole="radio"
              accessibilityLabel={`${starWord(n)} for ${item.dish_name}`}
              accessibilityState={{ checked: shown === n, disabled: saving }}
              disabled={saving}
              onPress={() => setPicked(n)}
              style={{ minWidth: MIN_TARGET, minHeight: MIN_TARGET, alignItems: 'center', justifyContent: 'center' }}
            >
              <Ionicons name={n <= shown ? 'star' : 'star-outline'} size={28} color={colors.navy} />
            </Pressable>
          ))}
        </View>
      ) : (
        <View accessible accessibilityLabel={`You gave ${item.dish_name} ${starWord(shown)}`} style={{ flexDirection: 'row', gap: 4, paddingVertical: 4 }}>
          {[1, 2, 3, 4, 5].map((n) => (
            <Ionicons key={n} name={n <= shown ? 'star' : 'star-outline'} size={22} color={colors.navy} />
          ))}
        </View>
      )}
      {note ? (
        <AppText accessibilityLiveRegion="polite" weight={600}>{note}</AppText>
      ) : null}
      {open ? (
        <>
          {picked !== null && picked !== mine?.stars ? (
            <Button label="Save rating" accessibilityLabel={`Save ${starWord(picked)} for ${item.dish_name}`} loading={saving} onPress={() => void save()} />
          ) : null}
          {mine ? (
            <Button label="Keep my rating" accessibilityLabel={`Keep my rating for ${item.dish_name}`} variant="secondary" disabled={saving} onPress={() => { setPicked(null); setChanging(false); }} />
          ) : null}
        </>
      ) : mine?.can_edit ? (
        <>
          <AppText variant="caption" color={colors.muted}>{until ? `You can change it once, until ${until}.` : 'You can change it once, within 24 hours.'}</AppText>
          <Button label="Change rating" accessibilityLabel={`Change my rating for ${item.dish_name}`} variant="secondary" onPress={() => { setNote(null); setChanging(true); }} />
        </>
      ) : (
        <AppText variant="caption" color={colors.muted}>Thank you. This rating can no longer be changed.</AppText>
      )}
    </View>
  );
}
