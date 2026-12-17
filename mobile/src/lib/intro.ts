// The one-time "Welcome to Dawat" screen (release v1, D-107 plan 2.1). The "seen" flag is device-wide: it is NOT a per-user
// thing, so signing out (which clears the token and the per-user data) never brings the screen back.
import * as SecureStore from 'expo-secure-store';

const KEY = 'dawat.intro_seen';

/** True if this install has already shown the welcome. A storage failure counts as "not seen" (the screen shows again, harmlessly). */
export async function readIntroSeen(): Promise<boolean> {
  try {
    return (await SecureStore.getItemAsync(KEY)) === '1';
  } catch {
    return false;
  }
}

export async function markIntroSeen(): Promise<void> {
  try {
    await SecureStore.setItemAsync(KEY, '1');
  } catch {
    // The screen may show once more next launch; nothing else depends on it.
  }
}

export const INTRO_POINTS: readonly string[] = [
  'Restaurant names and locations are real, from OpenStreetMap.',
  'Menus, prices, orders and payments are simulated.',
  'No food is delivered and no real money is charged.',
  'Dawat is not affiliated with any restaurant.',
];
