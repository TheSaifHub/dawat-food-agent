// The sign-in token lives only in the platform keystore (expo-secure-store), never in AsyncStorage, never logged.
// A keystore failure is treated as "no token" on read (the user signs in again) and as a failed save on write.

import * as SecureStore from 'expo-secure-store';

const KEY = 'dawat.access_token';
const REFRESH_KEY = 'dawat.refresh_token';

export async function readToken(): Promise<string | null> {
  try {
    return (await SecureStore.getItemAsync(KEY)) || null;
  } catch {
    return null;
  }
}

/** True if the token was saved. */
export async function saveToken(token: string): Promise<boolean> {
  try {
    await SecureStore.setItemAsync(KEY, token);
    return true;
  } catch {
    return false;
  }
}

async function remove(key: string): Promise<void> {
  try {
    await SecureStore.deleteItemAsync(key);
  } catch {
    // nothing more to do; the in-memory session is already cleared by the caller
  }
}

/** Deletes the access token AND the refresh token: signing out must never leave a way back in. */
export async function clearToken(): Promise<void> {
  await remove(KEY);
  await remove(REFRESH_KEY);
}

export const clearRefreshToken = () => remove(REFRESH_KEY);

// The refresh token (real sign-ins only; the local dev login has none). Same keystore, its own key.
export async function readRefreshToken(): Promise<string | null> {
  try {
    return (await SecureStore.getItemAsync(REFRESH_KEY)) || null;
  } catch {
    return null;
  }
}

/** True if saved. A failure is not fatal: the session still works until the access token expires. */
export async function saveRefreshToken(token: string): Promise<boolean> {
  try {
    await SecureStore.setItemAsync(REFRESH_KEY, token);
    return true;
  } catch {
    return false;
  }
}
