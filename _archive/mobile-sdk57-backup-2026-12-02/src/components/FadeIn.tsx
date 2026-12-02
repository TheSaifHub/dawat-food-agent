import { useEffect, useState, type ReactNode } from 'react';
import { Animated, type StyleProp, type ViewStyle } from 'react-native';
import { reduceMotionNow } from '@/lib/motion';

const STEP_MS = 40;
const MAX_STAGGER = 6;

/**
 * Fades its content in and lifts it a few points when it first appears. `index` staggers a list (capped, so a long
 * list never waits). Plays once, on mount only: later re-renders never replay it. With "reduce motion" on it is
 * simply there, with no movement at all.
 */
export function FadeIn({ children, index = 0, style }: { children: ReactNode; index?: number; style?: StyleProp<ViewStyle> }) {
  const [animate] = useState(() => !reduceMotionNow());
  const [progress] = useState(() => new Animated.Value(animate ? 0 : 1));
  useEffect(() => {
    if (!animate) return;
    const a = Animated.timing(progress, { toValue: 1, duration: 220, delay: Math.min(index, MAX_STAGGER) * STEP_MS, useNativeDriver: true });
    a.start();
    return () => a.stop();
  }, [animate, progress, index]);
  return (
    <Animated.View
      testID="fade-in"
      style={[{ opacity: progress, transform: [{ translateY: progress.interpolate({ inputRange: [0, 1], outputRange: [8, 0] }) }] }, style]}
    >
      {children}
    </Animated.View>
  );
}
