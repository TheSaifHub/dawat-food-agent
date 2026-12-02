import { Platform } from 'react-native';
import * as Haptics from 'expo-haptics';

/**
 * Light, rare haptics for the few moments that matter. Never required: any failure is swallowed, and nothing here can
 * block or change what a screen does.
 *
 * The phone's own settings decide whether anything is felt, and this app does not try to override them:
 *  - Android: only `performAndroidHapticsAsync` is used (View.performHapticFeedback). Android applies the user's
 *    "touch / vibration feedback" setting to it. The raw `Vibrator` calls behind `impactAsync` and `notificationAsync`
 *    ignore that setting and need the VIBRATE permission, so they are never called on Android.
 *  - iOS: the system applies the "System Haptics" setting to impact and notification feedback.
 *  - Web: nothing.
 *
 * The moments (nothing else gets a haptic, and plain taps never do):
 *  add      a dish was added to the cart (once the server said yes)
 *  yes / no the Yes and No buttons on a confirmation card
 *  success  a payment went through
 *  failure  a payment failed, or a refusal/error the user needs to notice
 */
export type HapticKind = 'add' | 'yes' | 'no' | 'success' | 'failure';

/** Two haptics closer together than this are one moment: the second is dropped. */
export const MIN_GAP_MS = 150;

let last = -Infinity;

export function forgetHapticsForTests() {
  last = -Infinity;
}

function play(kind: HapticKind): Promise<void> {
  if (Platform.OS === 'android') {
    const A = Haptics.AndroidHaptics;
    const type = { add: A.Context_Click, yes: A.Confirm, no: A.Virtual_Key, success: A.Confirm, failure: A.Reject }[kind];
    return Haptics.performAndroidHapticsAsync(type);
  }
  if (Platform.OS === 'ios') {
    switch (kind) {
      case 'add':
      case 'yes':
        return Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
      case 'no':
        return Haptics.selectionAsync();
      case 'success':
        return Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      case 'failure':
        return Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error);
    }
  }
  return Promise.resolve();
}

export function haptic(kind: HapticKind, now: number = Date.now()): void {
  if (now - last < MIN_GAP_MS) return;
  last = now;
  try {
    void play(kind).catch(() => {});
  } catch {
    // a missing or failing haptics engine must never break the screen
  }
}
