// The extra languages the app has words for (v1.1 feature 3, D-119). To add one: a JSON file like ta.json, its font package, one line
// in PACKS and one in FONTS. The server decides which of these are offered (GET /languages); English is not a pack, it is the source.
import kn from './kn.json';
import ta from './ta.json';

export type LanguagePack = {
  code: string;
  /** The English name and the language's own name. */
  name: string;
  native: string;
  /** First and last character of its script (hex), to pick the font. */
  script: string[];
  /** Example messages for the empty chat, sent exactly as shown. */
  prompts: string[];
  /** English screen text -> this language. Slots: {n} a number, {rs} a rupee amount, any other name = any words. */
  text: Record<string, string>;
};

export const PACKS: LanguagePack[] = [ta, kn];

export type LanguageFont = { regular: string; bold: string; files: () => Record<string, number> };

/** Two weights each, imported one by one: importing the whole font package would ship all nine. Loaded only when needed. */
/* eslint-disable @typescript-eslint/no-require-imports -- on purpose: a font is read only when its language is used */
export const FONTS: Record<string, LanguageFont> = {
  ta: {
    regular: 'NotoSansTamil_400Regular',
    bold: 'NotoSansTamil_700Bold',
    files: () => ({
      NotoSansTamil_400Regular: require('@expo-google-fonts/noto-sans-tamil/400Regular').NotoSansTamil_400Regular,
      NotoSansTamil_700Bold: require('@expo-google-fonts/noto-sans-tamil/700Bold').NotoSansTamil_700Bold,
    }),
  },
  kn: {
    regular: 'NotoSansKannada_400Regular',
    bold: 'NotoSansKannada_700Bold',
    files: () => ({
      NotoSansKannada_400Regular: require('@expo-google-fonts/noto-sans-kannada/400Regular').NotoSansKannada_400Regular,
      NotoSansKannada_700Bold: require('@expo-google-fonts/noto-sans-kannada/700Bold').NotoSansKannada_700Bold,
    }),
  },
};
/* eslint-enable @typescript-eslint/no-require-imports */

export const packOf = (code: string | null): LanguagePack | null => PACKS.find((p) => p.code === code) ?? null;

/** The pack whose script appears in the text, if any. */
export function packForScript(text: string): LanguagePack | null {
  for (const p of PACKS) {
    const [from, to] = p.script.map((h) => parseInt(h, 16));
    for (const c of text) {
      const n = c.codePointAt(0) ?? 0;
      if (n >= from && n <= to) return p;
    }
  }
  return null;
}
