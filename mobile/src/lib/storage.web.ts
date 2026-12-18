// Browser build only (Metro picks this file instead of storage.ts on web). expo-secure-store has no browser version, so
// the sign-in token, the welcome flag and the delivery area live in localStorage here. Trade-off: localStorage is readable
// by any script running on this page (the keystore on a phone is not), so the web build loads no third-party script into
// the app page (the map runs in a sandboxed frame). Recorded in DECISIONS.md (D-113). Same call shapes as expo-secure-store;
// failures throw, and every caller already treats a throw as "nothing stored".

function ls(): Storage {
  if (typeof window === 'undefined' || !window.localStorage) throw new Error('storage unavailable');
  return window.localStorage;
}

export const storage = {
  async getItemAsync(key: string): Promise<string | null> {
    return ls().getItem(key);
  },
  async setItemAsync(key: string, value: string): Promise<void> {
    ls().setItem(key, value);
  },
  async deleteItemAsync(key: string): Promise<void> {
    ls().removeItem(key);
  },
};
