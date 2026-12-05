import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { Card } from '@/components/BillParts';
import { OsmCredit } from '@/components/OsmCredit';
import { PRIVACY_SECTIONS, PRIVACY_TITLE } from '@/lib/privacy';
import { MIN_TARGET, colors } from '@/theme/tokens';

/** Reachable without logging in (from the log-in screen and from Profile → About). Plain text only: nothing is fetched. */
export default function Privacy() {
  const back = () => (router.canGoBack() ? router.back() : router.replace('/'));
  return (
    <Screen>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={back} style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>
          <Ionicons name="arrow-back" size={24} color={colors.navy} />
        </Pressable>
        <AppText variant="display" weight={800} accessibilityRole="header">
          {PRIVACY_TITLE}
        </AppText>
      </View>
      {PRIVACY_SECTIONS.map((s) => (
        <Card key={s.title}>
          <AppText variant="title" weight={800} accessibilityRole="header">
            {s.title}
          </AppText>
          {s.lines.map((line) => (
            <AppText key={line}>• {line}</AppText>
          ))}
        </Card>
      ))}
      <OsmCredit />
    </Screen>
  );
}
