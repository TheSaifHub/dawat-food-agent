import { View } from 'react-native';
import { Screen } from './Screen';
import { Wordmark } from './Wordmark';
import { AppText } from './AppText';
import { Tile } from './Tile';
import { Button } from './Button';
import { INTRO_POINTS } from '@/lib/intro';
import { colors } from '@/theme/tokens';

/** "Welcome to Dawat": what is real and what is simulated, in plain words (shown once; reachable again from Profile → About Dawat). */
export function IntroScreen({ onDone, label = "Got it, let's explore" }: { onDone: () => void; label?: string }) {
  return (
    <Screen>
      <Wordmark />
      <AppText variant="display" weight={800} accessibilityRole="header">
        Welcome to Dawat
      </AppText>
      <AppText>Dawat is a showcase app for ordering food by chat, in English, Hinglish or Telugu.</AppText>
      <Tile fill="sky" title="Please read this first">
        <View style={{ gap: 8, marginTop: 4 }}>
          {INTRO_POINTS.map((p) => (
            <View key={p} style={{ flexDirection: 'row', gap: 8 }}>
              <AppText weight={700}>•</AppText>
              <AppText style={{ flex: 1 }}>{p}</AppText>
            </View>
          ))}
        </View>
      </Tile>
      <AppText variant="caption" color={colors.muted}>
        © OpenStreetMap contributors
      </AppText>
      <Button label={label} onPress={onDone} />
    </Screen>
  );
}
