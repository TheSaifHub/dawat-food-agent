import type { ReactNode } from 'react';
import { View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { AppText } from './AppText';
import { Chip } from './Chip';
import { Tile } from './Tile';
import { askRoute } from '@/lib/prompts';
import { colors, type FillName } from '@/theme/tokens';

type IconName = keyof typeof Ionicons.glyphMap;

/** A friendly "nothing here yet" tile with a round icon. The icon is decoration; the words carry the meaning. */
export function EmptyState({ fill = 'butter', icon, title, subtitle, children }: { fill?: FillName; icon: IconName; title: string; subtitle: string; children?: ReactNode }) {
  return (
    <Tile
      fill={fill}
      title={title}
      subtitle={subtitle}
      accessory={
        <View
          importantForAccessibility="no-hide-descendants"
          accessibilityElementsHidden
          style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: colors.card, alignItems: 'center', justifyContent: 'center' }}
        >
          <Ionicons name={icon} size={24} color={colors.navy} />
        </View>
      }
    >
      {children}
    </Tile>
  );
}

/** Tappable example requests. Each opens Dawat AI and sends that text as the person's own message. */
export function AskPrompts({ prompts, lead = 'Or ask Dawat AI:' }: { prompts: readonly string[]; lead?: string }) {
  const router = useRouter();
  return (
    <View style={{ gap: 8, marginTop: 8 }}>
      <AppText variant="caption" weight={600}>
        {lead}
      </AppText>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {prompts.map((p) => (
          <Chip key={p} label={p} selected={false} onPress={() => router.navigate(askRoute(p))} />
        ))}
      </View>
    </View>
  );
}
