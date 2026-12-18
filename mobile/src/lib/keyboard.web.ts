import { useEffect, useState } from 'react';

// Browser build only. React Native's Keyboard events never fire on the web, and a KeyboardAvoidingView does nothing there.
// On iPhone Safari the on-screen keyboard shrinks the VISUAL viewport (window.visualViewport) while the page keeps its size,
// so "keyboard open" = the visual viewport is much shorter than the window and the page is not pinch-zoomed.
// The page height itself follows the visual viewport (lib/viewport.web.ts), so a bottom input sits right above the keys.
export const KEYBOARD_BEHAVIOR = 'padding' as const;

const MIN_KEYBOARD_PX = 120;

export function useKeyboardOpen(): boolean {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const vv = typeof window !== 'undefined' ? window.visualViewport : null;
    if (!vv) return;
    const update = () => setOpen(vv.scale <= 1.01 && window.innerHeight - vv.height > MIN_KEYBOARD_PX);
    update();
    vv.addEventListener('resize', update);
    return () => vv.removeEventListener('resize', update);
  }, []);
  return open;
}
