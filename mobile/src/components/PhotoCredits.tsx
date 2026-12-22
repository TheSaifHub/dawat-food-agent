import { useMemo, useState } from 'react';
import { Linking, Pressable, View } from 'react-native';
import { AppText } from './AppText';
import { PHOTOS } from '@/data/photoData';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

/** The only sites a credit may open. Every link in the data is https and on one of these. */
const ALLOWED_HOSTS = new Set(['commons.wikimedia.org', 'www.pexels.com', 'creativecommons.org']);

export function isAllowedLink(url: string): boolean {
  const m = /^https:\/\/([a-z0-9.-]+)\//i.exec(url);
  return !!m && ALLOWED_HOSTS.has(m[1].toLowerCase());
}

async function openLink(url: string) {
  if (!isAllowedLink(url)) return;
  try {
    await Linking.openURL(url);
  } catch {
    // no browser to open it: nothing to do, the credit text is still on screen
  }
}

/** A credit or licence link. Opens only https links on the allowed sites (also used by the photo viewer). */
export function CreditLink({ text, url, hint, muted = false }: { text: string; url: string; hint: string; muted?: boolean }) {
  return (
    <Pressable
      accessibilityRole="link"
      accessibilityLabel={`${text}. ${hint}`}
      onPress={() => openLink(url)}
      style={{ minHeight: MIN_TARGET, justifyContent: 'center' }}
    >
      <AppText variant="caption" weight={muted ? 500 : 600} color={muted ? colors.muted : colors.navy} style={{ textDecorationLine: 'underline' }}>
        {text}
      </AppText>
    </Pressable>
  );
}

const LICENCES: { text: string; url: string }[] = [
  { text: 'Pexels License', url: 'https://www.pexels.com/license/' },
  { text: 'CC0 1.0', url: 'https://creativecommons.org/publicdomain/zero/1.0/' },
  { text: 'CC BY-SA 4.0', url: 'https://creativecommons.org/licenses/by-sa/4.0/' },
  { text: 'CC BY-SA 3.0', url: 'https://creativecommons.org/licenses/by-sa/3.0/' },
];

/**
 * Profile > About Dawat > Photo credits. Every bundled food photo, its author, its licence and a tappable link to its
 * source page and to its licence. Closed by default (there are many), opened by one button.
 */
export function PhotoCredits() {
  const [open, setOpen] = useState(false);
  const list = useMemo(() => Object.entries(PHOTOS).sort(([, a], [, b]) => a.label.localeCompare(b.label)), []);
  return (
    <View style={{ gap: 8 }}>
      <AppText variant="title" weight={800} accessibilityRole="header">
        Photo credits
      </AppText>
      <AppText variant="caption" color={colors.muted}>
        Food photos are illustrative. They show the kind of dish, not any restaurant&apos;s own food. Photos were resized for the app. Copies of CC BY-SA photos are shared under the same licence.
      </AppText>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        accessibilityLabel={open ? 'Hide photo credits' : `Show all ${list.length} photo credits`}
        onPress={() => setOpen(!open)}
        style={{ minHeight: MIN_TARGET, justifyContent: 'center', alignSelf: 'flex-start', paddingHorizontal: 16, borderRadius: radii.pill, borderWidth: 1.5, borderColor: colors.navy, backgroundColor: colors.card }}
      >
        <AppText weight={600} color={colors.navy}>
          {open ? 'Hide credits' : `Show all ${list.length} credits`}
        </AppText>
      </Pressable>
      {open ? (
        <View style={{ gap: 8 }}>
          {list.map(([id, p]) => (
            <View key={id} style={{ backgroundColor: colors.card, borderRadius: radii.sm, paddingHorizontal: 12, paddingVertical: 4 }}>
              <CreditLink text={p.credit} url={p.pageUrl} hint={`Opens the photo page on ${p.source}`} />
              <CreditLink text={`Licence: ${p.licence}`} url={p.licenceUrl} hint="Opens the licence" muted />
            </View>
          ))}
          <AppText variant="caption" weight={600}>
            Licences
          </AppText>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', columnGap: 16 }}>
            {LICENCES.map((l) => (
              <CreditLink key={l.url} text={l.text} url={l.url} hint="Opens the licence" />
            ))}
          </View>
        </View>
      ) : null}
    </View>
  );
}
