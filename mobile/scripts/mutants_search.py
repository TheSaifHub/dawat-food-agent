"""Planted bugs for the app side of restaurant search (v1.1 feature 8, D-118). Uses the runner of mutants_photo_zoom: one change at
a time, the Jest file must fail, the file is put back byte for byte. From the repo root:
.venv\\Scripts\\python mobile\\scripts\\mutants_search.py"""
import mutants_photo_zoom as base

L, P, H = 'mobile/src/lib/search.ts', 'mobile/src/components/SearchParts.tsx', 'mobile/src/app/(tabs)/index.tsx'
SEARCH = [
    ('late replies accepted', L, '      if (ctl.signal.aborted) return;\n', ''),
    ('old request not cancelled', L, '      ctl.abort();\n', ''),
    ('no pause', L, '}, SEARCH_DELAY_MS);', '}, 0);'),
    ('timer not cancelled and not aborted', L, '      ctl.abort();\n      clearTimeout(timer);\n', ''),
    ('one letter searched', L, 'export const MIN_LETTERS = 2;', 'export const MIN_LETTERS = 1;'),
    ('emoji counted twice', L, '[...tidy(text)].length >= MIN_LETTERS', 'tidy(text).length >= MIN_LETTERS'),
    ('text not escaped', L, "encodeURIComponent([...tidy(text)].slice(0, MAX_LETTERS).join(''))", "[...tidy(text)].slice(0, MAX_LETTERS).join('')"),
    ('length not cut', L, '.slice(0, MAX_LETTERS)', ''),
    ('area not sent', L, "${areaId ? `&area=${encodeURIComponent(areaId)}` : ''}", ''),
    ('results stay after clearing', L, "if (path === null) return setState({ status: 'idle' });", 'if (path === null) return;'),
    ('old results not marked', L, '{ ...s, stale: true }', '{ ...s, stale: false }'),
    ('waking not shown', L, "if (!ctl.signal.aborted) setState({ status: 'loading', slow: true });", ''),
    ('old server: raw message', L, 'r.ok || missing ?', 'r.ok ?'),
    ('answer without results crashes', L, ' && Array.isArray(r.data.results)', ''),
    ('retry does nothing', L, 'setAgain((n) => n + 1)', 'setAgain((n) => n)'),
    ('dish not named', L, "`Serves ${h.matched.join(', ')}`", "h.cuisines.join(' · ')"),
    ('area not shown', L, 'const parts = [h.branch.area];', 'const parts = [h.branch.label];'),
    ('no clear button', P, '      {value ? (', '      {false ? ('),
    ('box takes any length', P, '        maxLength={MAX_LETTERS}\n', ''),
    ('nothing found while loading', P, 'return state.stale ? <Loading slow={false} /> : (', 'return false ? <Loading slow={false} /> : ('),
    ('too far hidden', P, 'const far = hit.delivers === false;', 'const far = false;'),
    ('too far on every row', P, 'const far = hit.delivers === false;', 'const far = true;'),
    ('order changed by the app', P, 'results.map((h) =>', '[...results].reverse().map((h) =>'),
    ('total hidden', P, 'total > results.length ?', 'false ?'),
    ('tap opens the restaurant id', P, 'onOpen(h.branch.branch_id)', 'onOpen(h.restaurant_id)'),
    ('no way to try again', P, '<ErrorBox message={state.message} onRetry={retry} />', '<ErrorBox message={state.message} onRetry={() => undefined} />'),
    ('results under the rest of Home', H, '{!ready || searching ? null : area ?', '{!ready ? null : area ?'),
    ('the chat tile stays above', H, '      {searching ? null : (\n        <Tile', '      {false ? null : (\n        <Tile'),
    ('back leaves the app', H, "        setText('');\n        return true;", '        return false;'),
    ('back always caught', H, '      if (!searching) return;\n', ''),
    ('keyboard stays open', H, '    Keyboard.dismiss();\n    router.push', '    router.push'),
    ('home ignores the area', H, 'useSearch(text, area?.area_id ?? null, pull)', 'useSearch(text, null, pull)'),
]
base.GROUPS = {'search': (SEARCH, ['__tests__/search.test.tsx'])}

if __name__ == '__main__':
    base.main()
