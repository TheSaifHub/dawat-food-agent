import { useState } from 'react';
import { View } from 'react-native';
import { AppText } from './AppText';
import { labelRect, placeLabels, projectPoints, type LatLon } from '@/lib/orders';
import { colors } from '@/theme/tokens';

export const MAP_HEIGHT = 280;

type Props = { from: LatLon; to: LatLon; rider: LatLon | null };

/** Positions only: the restaurant, the delivery point and the rider as labelled dots on a plain background. */
export function PlainMap({ from, to, rider }: Props) {
  const [size, setSize] = useState({ w: 0, h: MAP_HEIGHT });
  const pts = [from, to, ...(rider ? [rider] : [])];
  const xy = size.w > 0 ? projectPoints(pts, size.w, size.h) : [];
  const dots = [
    { label: 'Restaurant', color: colors.butter },
    { label: 'You', color: colors.sky },
    ...(rider ? [{ label: 'Rider', color: colors.accent }] : []),
  ];
  const sides = xy.length ? placeLabels(xy, dots.map((d) => d.label)) : [];
  return (
    <View style={{ flex: 1 }} onLayout={(e) => setSize({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })} accessible accessibilityLabel={`Positions: ${dots.map((d) => d.label).join(', ')}`}>
      {sides.map((side, i) => {
        const r = labelRect(side, xy[i], dots[i].label);
        return (
          <View key={dots[i].label} pointerEvents="none" style={{ position: 'absolute', left: 0, top: 0, right: 0, bottom: 0 }}>
            <View style={{ position: 'absolute', left: xy[i].x - 11, top: xy[i].y - 11, width: 22, height: 22, borderRadius: 11, backgroundColor: dots[i].color, borderWidth: 3, borderColor: colors.navy }} />
            <AppText variant="caption" weight={700} maxFontSizeMultiplier={1.3} style={{ position: 'absolute', left: r.left, top: r.top, width: r.width, height: r.height, textAlign: 'center' }} numberOfLines={1}>
              {dots[i].label}
            </AppText>
          </View>
        );
      })}
    </View>
  );
}
