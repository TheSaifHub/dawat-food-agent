import { View } from 'react-native';
import { CardBone, RowBone, SkeletonGroup, TileBone } from './Skeleton';
import { AppText } from './AppText';
import { Button } from './Button';
import { Tile } from './Tile';
import { colors } from '@/theme/tokens';

export type LoadShape = 'cards' | 'tiles' | 'rows';

/**
 * Loading: grey skeleton shapes in the shape of the screen that is coming (M8.9), and after 4 s the cold-start
 * message. Screen readers get one "Loading" announcement instead of the shapes.
 */
export function Loading({ slow, shape = 'rows' }: { slow: boolean; shape?: LoadShape }) {
  return (
    <View
      style={{ gap: 12, paddingVertical: 8 }}
      accessible
      accessibilityLabel={slow ? 'Waking up the Dawat server, this can take up to a minute...' : 'Loading'}
      accessibilityLiveRegion="polite"
    >
      <SkeletonGroup>
        {shape === 'cards' ? (
          <>
            <CardBone />
            <CardBone />
            <CardBone />
          </>
        ) : shape === 'tiles' ? (
          <>
            <View style={{ flexDirection: 'row', gap: 12 }}>
              <TileBone style={{ flex: 1 }} />
              <TileBone style={{ flex: 1 }} />
            </View>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
              {[0, 1, 2, 3].map((i) => (
                <TileBone key={i} style={{ width: '47.5%' }} />
              ))}
            </View>
          </>
        ) : (
          <>
            <RowBone />
            <RowBone />
          </>
        )}
      </SkeletonGroup>
      {slow ? (
        <View style={{ alignItems: 'center', gap: 4 }}>
          <AppText weight={600} style={{ textAlign: 'center' }}>Waking up the Dawat server, this can take up to a minute...</AppText>
          <AppText variant="caption" color={colors.muted} style={{ textAlign: 'center' }}>
            The free server sleeps when nobody uses it. Dawat keeps trying by itself.
          </AppText>
        </View>
      ) : null}
    </View>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <Tile fill="coralTint" title="Couldn't load this">
      <AppText accessibilityLiveRegion="polite">{message}</AppText>
      <Button label="Try again" onPress={onRetry} variant="secondary" style={{ marginTop: 8 }} />
    </Tile>
  );
}
