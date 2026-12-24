// English screen text -> the chosen language, at the moment it is drawn (D-119). The screens keep their English source text, so with
// no language chosen nothing at all changes, and text without a translation simply stays English.
import type { LanguagePack } from '@/lang';

type Pattern = { re: RegExp; names: string[]; to: string };
const compiled = new WeakMap<LanguagePack, Pattern[]>();

function patterns(pack: LanguagePack): Pattern[] {
  let out = compiled.get(pack);
  if (!out) {
    out = Object.entries(pack.text)
      .filter(([en]) => en.includes('{'))
      .map(([en, to]) => {
        const names: string[] = [];
        const body = en
          .split(/(\{\w+\})/)
          .map((part) => {
            const slot = /^\{(\w+)\}$/.exec(part)?.[1];
            if (!slot) return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            names.push(slot);
            return slot === 'n' ? '(\\d+)' : slot === 'rs' ? '(₹\\d+)' : '(.+)';
          })
          .join('');
        return { re: new RegExp(`^${body}$`), names, to };
      });
    compiled.set(pack, out);
  }
  return out;
}

function whole(text: string, pack: LanguagePack): string | null {
  if (Object.hasOwn(pack.text, text)) return pack.text[text];
  for (const { re, names, to } of patterns(pack)) {
    const m = re.exec(text);
    // what filled a slot (an area, a sort word) is translated only when it is itself a known piece of screen text; numbers never change
    if (m) return names.reduce((s, name, i) => s.replace(`{${name}}`, () => (Object.hasOwn(pack.text, m[i + 1]) ? pack.text[m[i + 1]] : m[i + 1])), to);
  }
  return null;
}

/** The text in `pack`'s language, or unchanged. "A · B" lines are tried whole, then piece by piece. */
export function translate(text: string, pack: LanguagePack | null): string {
  if (!pack || !text) return text;
  const found = whole(text, pack);
  if (found !== null) return found;
  return text.includes(' · ') ? text.split(' · ').map((part) => whole(part, pack) ?? part).join(' · ') : text;
}
