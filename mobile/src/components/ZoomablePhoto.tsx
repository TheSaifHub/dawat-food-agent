// The zoomable photo inside the full-screen viewer (v1.1 feature 2A). This is the ONLY file in the app that imports
// react-native-gesture-handler and react-native-reanimated. Both are in the v1.0.0 APK (checked 2026-12-22: libreanimated,
// libworklets and libgesturehandler for all four ABIs, Reanimated's Java version string 4.7.1), but v1.0.0 never ran them.
// So PhotoViewer loads this file lazily, the first time a photo is opened, and falls back to a plain full-screen photo if
// loading or drawing it fails: app start never depends on it.
//
// Pinch and pan run on the UI thread and call the pure maths in src/lib/zoom.ts. The taps run on the JS thread
// (runOnJS: true) because a single tap closes the viewer, which is React state.
import { useState } from 'react';
import { Image, type ImageSourcePropType, type LayoutChangeEvent, View } from 'react-native';
import {
  GestureDetector,
  GestureHandlerRootView,
  useExclusiveGestures,
  usePanGesture,
  usePinchGesture,
  useSimultaneousGestures,
  useTapGesture,
} from 'react-native-gesture-handler';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';
import { RESTING, doubleTap, fitSize, fromCentre, panBy, zoomAround, type Size } from '@/lib/zoom';

const DOUBLE_TAP_MS = 220;

export function ZoomablePhoto({
  source,
  photoSize,
  label,
  reduceMotion,
  onSingleTap,
}: {
  source: ImageSourcePropType;
  /** The photo's real pixel size (src/data/photoSizes.ts): the bundled photos are 640 on the long side, in many shapes. */
  photoSize: Size;
  label: string;
  reduceMotion: boolean;
  onSingleTap: () => void;
}) {
  const [box, setBox] = useState<Size>({ width: 0, height: 0 });
  const fitted = fitSize(photoSize, box);

  const scale = useSharedValue(RESTING.scale);
  const x = useSharedValue(RESTING.x);
  const y = useSharedValue(RESTING.y);

  const pinch = usePinchGesture({
    testID: 'photo-pinch',
    onUpdate: (e) => {
      const next = zoomAround({ scale: scale.value, x: x.value, y: y.value }, scale.value * e.scaleChange, fromCentre(e.focalX, e.focalY, box), fitted, box);
      scale.value = next.scale;
      x.value = next.x;
      y.value = next.y;
    },
  });

  // Incremental (changeX/changeY), so a two-finger drag during a pinch and a one-finger drag after it add up cleanly.
  const pan = usePanGesture({
    testID: 'photo-pan',
    onUpdate: (e) => {
      const next = panBy({ scale: scale.value, x: x.value, y: y.value }, e.changeX, e.changeY, fitted, box);
      x.value = next.x;
      y.value = next.y;
    },
  });

  const twice = useTapGesture({
    testID: 'photo-double-tap',
    numberOfTaps: 2,
    runOnJS: true,
    onActivate: (e) => {
      const next = doubleTap({ scale: scale.value, x: x.value, y: y.value }, fromCentre(e.x, e.y, box), fitted, box);
      if (reduceMotion) {
        scale.value = next.scale;
        x.value = next.x;
        y.value = next.y;
      } else {
        scale.value = withTiming(next.scale, { duration: DOUBLE_TAP_MS });
        x.value = withTiming(next.x, { duration: DOUBLE_TAP_MS });
        y.value = withTiming(next.y, { duration: DOUBLE_TAP_MS });
      }
    },
  });

  // A single tap closes the viewer, but only once a double tap has been ruled out (exclusive: the double tap wins).
  const once = useTapGesture({
    testID: 'photo-tap',
    runOnJS: true,
    onActivate: () => onSingleTap(),
  });

  const taps = useExclusiveGestures(twice, once);
  const gesture = useSimultaneousGestures(pinch, pan, taps);

  const moved = useAnimatedStyle(() => ({
    transform: [{ translateX: x.value }, { translateY: y.value }, { scale: scale.value }],
  }));

  return (
    // Inside a Modal, Android needs its own gesture root (react-native-gesture-handler docs, v3.3.0 getting started).
    <GestureHandlerRootView style={{ flex: 1 }}>
      <GestureDetector gesture={gesture}>
        <View
          testID="zoom-area"
          style={{ flex: 1, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' }}
          onLayout={(e: LayoutChangeEvent) => setBox({ width: e.nativeEvent.layout.width, height: e.nativeEvent.layout.height })}
          accessible
          accessibilityRole="image"
          accessibilityLabel={`Illustrative photo: ${label}`}
          accessibilityHint="Pinch or double tap to zoom. Tap once to close."
        >
          <Animated.View testID="zoom-frame" style={[{ width: fitted.width, height: fitted.height }, moved]}>
            <Image testID="zoom-photo" source={source} resizeMode="contain" style={{ width: '100%', height: '100%' }} />
          </Animated.View>
        </View>
      </GestureDetector>
    </GestureHandlerRootView>
  );
}
