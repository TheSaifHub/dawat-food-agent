import { Image, View } from 'react-native';
import { MaterialCommunityIcons } from '@expo/vector-icons';
import { AppText } from './AppText';
import { colors } from '@/theme/tokens';
import type { FoodVisual } from '@/lib/photos';

type Glyph = React.ComponentProps<typeof MaterialCommunityIcons>['name'];

/**
 * The picture for a food item or restaurant: its photo, or a plain category icon on a soft palette tile. Which one is
 * decided by src/lib/photos.ts (never here). A photo is announced as an illustrative photo; the icon is decoration.
 */
export function FoodImage({ visual, size = 56, alt }: { visual: FoodVisual; size?: number; alt: string }) {
  const box = { width: size, height: size, borderRadius: size / 2 };
  if (visual.kind === 'photo') {
    return (
      <Image
        testID="food-photo"
        source={visual.source}
        accessible
        accessibilityRole="image"
        accessibilityLabel={`Illustrative photo: ${alt}`}
        resizeMode="cover"
        style={{ ...box, backgroundColor: colors.surface }}
      />
    );
  }
  return (
    <View
      testID="food-icon"
      importantForAccessibility="no-hide-descendants"
      accessibilityElementsHidden
      style={{ ...box, backgroundColor: colors[visual.icon.fill], alignItems: 'center', justifyContent: 'center' }}
    >
      <MaterialCommunityIcons name={visual.icon.glyph as Glyph} size={Math.round(size * 0.5)} color={colors.ink} />
    </View>
  );
}

/** The small label that goes with photos: they illustrate the kind of dish, they are not pictures of a restaurant's own food. */
export function IllustrativeNote({ plural = false }: { plural?: boolean }) {
  return (
    <AppText variant="caption" color={colors.muted}>
      {plural ? 'Illustrative photos' : 'Illustrative photo'}
    </AppText>
  );
}
