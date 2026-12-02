import { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable } from 'react-native';
import { AppText } from './AppText';
import { FadeIn } from './FadeIn';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

export type ToastState = { id: number; text: string; bad: boolean } | null;

/** Good news goes away by itself after 2.5 s; a problem stays 6 s (and can be tapped away), so it can be read. */
export const TOAST_OK_MS = 2500;
export const TOAST_BAD_MS = 6000;

/** One toast at a time: a new one replaces the old one and restarts the timer. The timer never outlives the screen. */
export function useToast(): { toast: ToastState; show: (text: string, bad?: boolean) => void; hide: () => void } {
  const [toast, setToast] = useState<ToastState>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const counter = useRef(0);
  const clear = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  }, []);
  const hide = useCallback(() => {
    clear();
    setToast(null);
  }, [clear]);
  const show = useCallback(
    (text: string, bad = false) => {
      clear();
      setToast({ id: ++counter.current, text, bad });
      timer.current = setTimeout(() => setToast(null), bad ? TOAST_BAD_MS : TOAST_OK_MS);
    },
    [clear],
  );
  useEffect(() => clear, [clear]);
  return { toast, show, hide };
}

/** The message. It is read out by screen readers when it appears. Tap to dismiss. */
export function Toast({ toast, onHide }: { toast: ToastState; onHide: () => void }) {
  if (!toast) return null;
  return (
    <FadeIn key={toast.id}>
      <Pressable
        accessibilityRole="alert"
        accessibilityLiveRegion="polite"
        accessibilityLabel={toast.text}
        accessibilityHint="Double tap to dismiss"
        onPress={onHide}
        style={{
          minHeight: MIN_TARGET,
          justifyContent: 'center',
          backgroundColor: toast.bad ? colors.coralTint : colors.card,
          borderRadius: radii.md,
          paddingHorizontal: 14,
          paddingVertical: 10,
          borderWidth: 1.5,
          borderColor: toast.bad ? colors.accent : colors.navy,
        }}
      >
        <AppText weight={600}>{toast.text}</AppText>
      </Pressable>
    </FadeIn>
  );
}
