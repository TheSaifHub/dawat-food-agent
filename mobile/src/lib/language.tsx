// The app language (v1.1 feature 3, D-119): which language the SCREENS use. Dawat AI does not need it: it answers in the language the
// person writes in. The choice is kept on this phone, like the welcome note: it is not account data.
//
// The server's GET /languages decides what is offered (empty on a server with the feature off, 404 on an older one). It is asked only
// when Profile opens or when a choice is already saved, so a person using English makes no extra request at start.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import * as Font from 'expo-font';
import { FONTS, packOf, type LanguagePack } from '@/lang';
import { api } from './api';
import { storage } from './storage';
import { translate } from './translate';

const KEY = 'dawat.language';

export type Offered = { code: string; name: string; native: string; preview: boolean };

type LanguageCtx = {
  /** The language of the screens; null = English. */
  pack: LanguagePack | null;
  /** What the server offers and this app has words for. Empty: no language setting is shown. */
  offered: Offered[];
  choose: (code: string | null) => void;
  /** Ask the server what it offers (Profile calls this). */
  check: () => void;
  /** Codes whose font is loaded. */
  fonts: readonly string[];
  needFont: (code: string) => void;
};

const Ctx = createContext<LanguageCtx>({ pack: null, offered: [], choose: () => {}, check: () => {}, fonts: [], needFont: () => {} });

export const useLanguage = (): LanguageCtx => useContext(Ctx);

/** For text that is not drawn by AppText: placeholders and labels read aloud. */
export function useTranslate(): (text: string) => string {
  const { pack } = useLanguage();
  return useCallback((text: string) => translate(text, pack), [pack]);
}

/** The server's list, kept only where every field makes sense and this app has the words; null when the answer is not a list. */
export function readOffered(data: unknown): Offered[] | null {
  const list = (data as { languages?: unknown } | null)?.languages;
  if (!Array.isArray(list)) return null;
  return (list as (Partial<Offered> | null)[]).flatMap((l) => {
    const pack = typeof l?.code === 'string' ? packOf(l.code) : null;
    return pack ? [{ code: pack.code, name: pack.name, native: pack.native, preview: l?.preview !== false }] : []; // unclear = still a preview
  });
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [choice, setChoice] = useState<string | null>(null);
  const [offered, setOffered] = useState<Offered[] | null>(null); // null: not asked, or no usable answer
  const [fonts, setFonts] = useState<string[]>([]);
  const asked = useRef(new Set<string>());
  const touched = useRef(false);

  const check = useCallback(() => {
    void api<unknown>('/languages', { retries: 0 }).then((r) => {
      if (r.ok) setOffered(readOffered(r.data) ?? []);
      else if (r.kind === 'http' && r.status === 404) setOffered([]); // a server without the feature
      // no answer: keep what we had, so being offline never flips the screens
    });
  }, []);

  useEffect(() => {
    storage
      .getItemAsync(KEY)
      .then((saved) => {
        if (touched.current || !packOf(saved)) return; // a choice made meanwhile wins
        setChoice(saved);
        check();
      })
      .catch(() => {}); // unreadable storage: English
  }, [check]);

  const choose = useCallback((code: string | null) => {
    touched.current = true;
    setChoice(packOf(code) ? code : null);
    (code ? storage.setItemAsync(KEY, code) : storage.deleteItemAsync(KEY)).catch(() => {}); // not saved: asked again next launch
  }, []);

  const needFont = useCallback((code: string) => {
    if (asked.current.has(code) || !FONTS[code]) return;
    asked.current.add(code);
    Font.loadAsync(FONTS[code].files())
      .then(() => setFonts((all) => [...all, code]))
      .catch(() => {}); // the phone's own font draws the text instead
  }, []);

  // A saved language the server no longer offers goes back to English on screen.
  const pack = offered === null || offered.some((o) => o.code === choice) ? packOf(choice) : null;
  const value = useMemo(() => ({ pack, offered: offered ?? [], choose, check, fonts, needFont }), [pack, offered, choose, check, fonts, needFont]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
