"""Planted bugs for the "New version ready" bar (D-121). Uses the runner of mutants_photo_zoom: one change at a time, the Jest file must
fail, the file is put back byte for byte. From the repo root:  .venv\\Scripts\\python mobile\\scripts\\mutants_update_bar.py"""
import mutants_photo_zoom as base

U, L, W = 'mobile/src/components/UpdateBar.tsx', 'mobile/src/app/(tabs)/_layout.tsx', 'mobile/src/components/UpdateBar.web.tsx'
BAR = [
    ('shown on iPhone and web', U, "Platform.OS !== 'android' || ", ''),
    ('shown with nothing downloaded', U, '!isUpdatePending || ', ''),
    ('shown as soon as one is available', U, 'const { isUpdatePending } = Updates.useUpdates();', 'const { isUpdateAvailable: isUpdatePending } = Updates.useUpdates();'),
    ('shown while Dawat AI answers', U, 'sending || ', ''),
    ('shown over the keyboard', U, 'keyboardOpen || ', ''),
    ('shown on every screen', U, ' || !UPDATE_BAR_PATHS.includes(path)', ''),
    ('shown in the cart', U, "['/', '/orders']", "['/', '/orders', '/cart']"),
    ('shown on payment', U, "['/', '/orders']", "['/', '/orders', '/payment']"),
    ('a path that only starts the same', U, '!UPDATE_BAR_PATHS.includes(path)', '!UPDATE_BAR_PATHS.some((p) => path.startsWith(p))'),
    ('restarts by itself', U, '  return (\n    <View style={styles.bar}', '  void restart();\n  return (\n    <View style={styles.bar}'),
    ('restarts after a while', U, '  return (\n    <View style={styles.bar}', '  setTimeout(() => void Updates.reloadAsync(), 60000);\n  return (\n    <View style={styles.bar}'),
    ('the button does nothing', U, 'onPress={() => void restart()}', 'onPress={() => {}}'),
    ('two taps restart twice', U, 'if (busy.current) return;', ''),
    ('a failed restart is silent', U, "setState('failed');", "setState('ready');"),
    ('a failed restart cannot be retried', U, 'busy.current = false;', ''),
    ('not wired', L, '          <UpdateBar />\n', ''),
    ('the web app gets the update code', W, 'export function', "import 'expo-updates';\nexport function"),
]
base.GROUPS = {'bar': (BAR, ['__tests__/updatebar.test.tsx'])}

if __name__ == '__main__':
    base.main()
