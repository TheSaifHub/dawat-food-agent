import { useEffect } from 'react';
import { Text, type TextProps, type TextStyle } from 'react-native';
import { colors, fontFamilies, type Weight } from '@/theme/tokens';
import { FONTS, packForScript } from '@/lang';
import { useLanguage } from '@/lib/language';
import { hasTelugu, plainText } from '@/lib/script';
import { translate } from '@/lib/translate';

const SIZES = { display: 30, title: 20, body: 15, caption: 12 } as const;
export type TextVariant = keyof typeof SIZES;

type Props = TextProps & {
  variant?: TextVariant;
  weight?: Weight;
  color?: string;
  /** Never translated: what a person or Dawat AI wrote, and names (a dish, a place, an address label). */
  verbatim?: boolean;
};

const isPlain = (c: unknown): boolean => c === null || c === undefined || typeof c === 'boolean' || typeof c === 'string' || typeof c === 'number' || (Array.isArray(c) && c.every(isPlain));

/**
 * Text that picks Noto Sans Telugu for Telugu script, an extra language's font for its script, and the UI font otherwise. Scales with
 * the user's text size. In an extra app language the English text is translated here (lib/translate.ts); in English it is drawn as is.
 */
export function AppText({ variant = 'body', weight = 400, color = colors.ink, verbatim, style, children, ...rest }: Props) {
  const { pack, fonts, needFont } = useLanguage();
  const english = plainText(children);
  const shown = pack && !verbatim && isPlain(children) ? translate(english, pack) : english;
  const script = packForScript(shown)?.code;
  useEffect(() => {
    if (script) needFont(script);
  }, [script, needFont]);
  const extra = script && fonts.includes(script) ? FONTS[script][weight >= 600 ? 'bold' : 'regular'] : null;
  const family = hasTelugu(shown) ? fontFamilies.telugu[weight] : (extra ?? fontFamilies.ui[weight]);
  const size = SIZES[variant];
  const base: TextStyle = { fontFamily: family, fontSize: size, lineHeight: Math.round(size * 1.4), color };
  return (
    <Text {...rest} style={[base, style]}>
      {shown === english ? children : shown}
    </Text>
  );
}
