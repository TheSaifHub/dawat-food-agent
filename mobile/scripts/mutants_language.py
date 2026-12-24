"""Planted bugs for the app language (v1.1 feature 3, D-119). Uses the runner of mutants_photo_zoom: one change at a time, the Jest
files must fail, the file is put back byte for byte. From the repo root:
.venv\\Scripts\\python mobile\\scripts\\mutants_language.py"""
import mutants_photo_zoom as base

T, L, X, I = 'mobile/src/lib/translate.ts', 'mobile/src/lib/language.tsx', 'mobile/src/components/AppText.tsx', 'mobile/src/lang/index.ts'
C, P, H, D = 'mobile/src/components/ChatParts.tsx', 'mobile/src/app/(tabs)/profile.tsx', 'mobile/src/app/(tabs)/chat.tsx', 'mobile/src/lang/ta.json'
LANGUAGE = [
    ('a number slot takes any words', T, "slot === 'n' ? '(\\\\d+)' : ", ''),
    ('an amount slot takes any words', T, "slot === 'rs' ? '(₹\\\\d+)' : ", ''),
    ('$ in a name is read as a pattern', T, '() => (Object.hasOwn(pack.text, m[i + 1]) ? pack.text[m[i + 1]] : m[i + 1])', 'm[i + 1]'),
    ('half a sentence is enough', T, 'new RegExp(`^${body}$`)', 'new RegExp(body)'),
    ('built-in names are text', T, 'if (Object.hasOwn(pack.text, text)) return', 'if (pack.text[text]) return'),
    ('lines with a dot stay English', T, "text.includes(' · ')", 'false'),
    ('asks the server at every start', L, 'if (touched.current || !packOf(saved)) return;', 'check();\n        if (touched.current || !packOf(saved)) return;'),
    ('a language switched off stays on', L, 'offered === null || offered.some((o) => o.code === choice) ? packOf(choice) : null', 'packOf(choice)'),
    ('offline flips the screens', L, "else if (r.kind === 'http' && r.status === 404) setOffered([]);", 'else setOffered([]);'),
    ('the choice is not kept', L, 'storage.setItemAsync(KEY, code)', 'Promise.resolve()'),
    ('English is not kept', L, 'storage.deleteItemAsync(KEY)', 'Promise.resolve()'),
    ('unclear means reviewed', L, 'preview: l?.preview !== false', 'preview: l?.preview === true'),
    ('languages without words are offered', L, 'return pack ? [{', "return true ? [{ ...{ code: 'xx', name: '', native: '' }, ...(pack ?? {}) } as never] : pack ? [{"),
    ('the font is loaded again and again', L, 'if (asked.current.has(code) || !FONTS[code]) return;', 'if (!FONTS[code]) return;'),
    ('a font failure is not caught', L, "      .then(() => setFonts((all) => [...all, code]))\n      .catch(() => {});", "      .then(() => setFonts((all) => [...all, code]), () => setFonts((all) => [...all, code]));"),
    ('names are translated', X, 'pack && !verbatim && isPlain', 'pack && isPlain'),
    ('the font is used before it is loaded', X, 'script && fonts.includes(script) ?', 'script ?'),
    ('one weight only', X, "weight >= 600 ? 'bold' : 'regular'", "'regular'"),
    ('messages are translated', C, '<AppText color={color} selectable verbatim>', '<AppText color={color} selectable>'),
    ('bold words in a message are translated', C, 'weight={700} color={color} verbatim>', 'weight={700} color={color}>'),
    ('the Yes button sends another word', C, "export const YES = 'Yes';", "export const YES = 'ஆமா';"),
    ('the buttons read English aloud', 'mobile/src/components/Button.tsx', 'accessibilityLabel ?? tr(label)', 'accessibilityLabel ?? label'),
    ('the setting shows with nothing offered', P, 'if (offered.length === 0) return null;', ''),
    ('the setting is not marked Preview', P, "${o.preview ? ' · Preview' : ''}", ''),
    ('no word that it is unchecked', P, "offered.some((o) => o.preview) ?", 'false ?'),
    ('address labels are translated', P, '<AppText weight={700} verbatim>\n                {a.label}', '<AppText weight={700}>\n                {a.label}'),
    ('no preview note in the chat', H, 'm.id === firstPreview && m.preview ?', 'false ?'),
    ('a preview note under every reply', H, 'm.id === firstPreview && m.preview ?', 'm.preview ?'),
    ('a slot lost in the Tamil text', D, '"{rs} செலுத்து"', '"செலுத்து"'),
    ('the wallet label is translated', D, '"Home": "முகப்பு",', '"Home": "முகப்பு",\n  "Test wallet. No real money.": "வாலட்",'),
    ('text for a screen that does not exist', D, '"Home": "முகப்பு",', '"Home": "முகப்பு",\n  "Track your rider": "ஓட்டுநர்",'),
]
K = 'mobile/src/lang/kn.json'
LANGUAGE += [
    ('Kannada: a slot lost', K, '"{rs} ಪಾವತಿಸಿ"', '"ಪಾವತಿಸಿ"'),
    ('Kannada: the wallet label is translated', K, '"Home": "ಮುಖಪುಟ",', '"Home": "ಮುಖಪುಟ",\n  "Test wallet. No real money.": "ವಾಲೆಟ್",'),
    ('Kannada: a Tamil text left in', K, '"Home": "ಮುಖಪುಟ"', '"Home": "முகப்பு"'),
    ('Kannada: a text missing', K, '"Home": "ಮುಖಪುಟ",', ''),
    ('Kannada: the Tamil font', I, "regular: 'NotoSansKannada_400Regular'", "regular: 'NotoSansTamil_400Regular'"),
    ('Kannada: only one weight is loaded', I, "      NotoSansKannada_700Bold: require('@expo-google-fonts/noto-sans-kannada/700Bold').NotoSansKannada_700Bold,\n", ''),
    ('Kannada: not in the app', I, '[ta, kn]', '[ta]'),
]
base.GROUPS = {
    'language': ([m for m in LANGUAGE if m[1] not in (P, H)], ['__tests__/language.test.tsx']),
    'profile': ([m for m in LANGUAGE if m[1] == P], ['__tests__/account.test.tsx']),
    'chat': ([m for m in LANGUAGE if m[1] == H], ['__tests__/chat.test.tsx']),
}

if __name__ == '__main__':
    base.main()
