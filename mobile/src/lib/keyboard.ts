import { useEffect, useState } from 'react';
import { Keyboard } from 'react-native';

/**
 * How a screen makes room for the on-screen keyboard.
 *
 * Why this exists: Expo apps on Android are edge-to-edge, so the window no longer shrinks when the keyboard opens
 * (`softwareKeyboardLayoutMode` has no effect any more), and a KeyboardAvoidingView with no `behavior` does nothing.
 * The input then sits under the keyboard. The Expo guide says to set `behavior` on BOTH platforms; `padding` works
 * best. Do not combine it with `softwareKeyboardLayoutMode: "pan"` (the input would move up twice), so app.json leaves
 * that setting alone. Every screen gets this through `Screen`; modals (their own window) set it themselves.
 */
export const KEYBOARD_BEHAVIOR = 'padding' as const;

/** True while the keyboard is open. Used to drop the large bottom space that is only there to clear the gesture bar. */
export function useKeyboardOpen(): boolean {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const show = Keyboard.addListener('keyboardDidShow', () => setOpen(true));
    const hide = Keyboard.addListener('keyboardDidHide', () => setOpen(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);
  return open;
}
