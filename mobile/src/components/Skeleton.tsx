import { useEffect, useState, type ReactNode } from 'react';
import { Animated, View, type DimensionValue, type StyleProp, type ViewStyle } from 'react-native';
import { colors, radii } from '@/theme/tokens';
import { useReduceMotion } from '@/lib/motion';

/**
 * Grey placeholder shapes shown while a screen loads. They hold no text and no numbers, so nothing here can be
 * mistaken for real data. A group pulses softly (one animation for the whole group); with "reduce motion" on it stays still.
 */
export function SkeletonGroup({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  const reduce = useReduceMotion();
  const [opacity] = useState(() => new Animated.Value(1));
  useEffect(() => {
    if (reduce) {
      opacity.setValue(1);
      return;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, { toValue: 0.55, duration: 800, useNativeDriver: true }),
        Animated.timing(opacity, { toValue: 1, duration: 800, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [reduce, opacity]);
  return (
    <Animated.View testID="skeleton-group" style={[{ opacity, gap: 12 }, style]} importantForAccessibility="no-hide-descendants" accessibilityElementsHidden>
      {children}
    </Animated.View>
  );
}

export function Bone({ width = '100%', height = 14, radius = radii.sm, style }: { width?: DimensionValue; height?: number; radius?: number; style?: StyleProp<ViewStyle> }) {
  return <View style={[{ width, height, borderRadius: radius, backgroundColor: colors.surface }, style]} />;
}

/** A restaurant-card shape: round picture and three lines. */
export function CardBone() {
  return (
    <View style={{ flexDirection: 'row', gap: 12, backgroundColor: colors.card, borderRadius: radii.md, padding: 12, alignItems: 'center' }}>
      <Bone width={56} height={56} radius={28} />
      <View style={{ flex: 1, gap: 8 }}>
        <Bone width="60%" height={16} />
        <Bone width="85%" />
        <Bone width="45%" />
      </View>
    </View>
  );
}

/** A tile shape (home's bento grid). */
export function TileBone({ style }: { style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[{ backgroundColor: colors.card, borderRadius: radii.lg, padding: 16, gap: 10, minHeight: 88 }, style]}>
      <Bone width="55%" height={16} />
      <Bone width="75%" />
    </View>
  );
}

/** A plain row shape: a title line and a shorter line, on a card. */
export function RowBone() {
  return (
    <View style={{ backgroundColor: colors.card, borderRadius: radii.md, padding: 16, gap: 10 }}>
      <Bone width="50%" height={16} />
      <Bone width="80%" />
    </View>
  );
}
