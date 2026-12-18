// Small key-value storage with the same three calls as expo-secure-store. On a phone this IS expo-secure-store (the platform
// keystore): nothing about Android or iOS native storage changes. The browser build uses storage.web.ts (localStorage).
import * as SecureStore from 'expo-secure-store';

export const storage = SecureStore;
