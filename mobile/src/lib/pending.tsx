// What a guest was about to do when we asked them to log in (C3, Session 36). Kept in memory only: nothing is stored on
// the device, and it is dropped when they close the log-in sheet, or when someone signs out.
//
//   add   a dish they tapped Add on. After login (and the name step) it is added, on the same menu screen.
//   tab   a tab that needs an account. After login the app opens that tab.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useSession } from './session';
import type { BrowseArea } from './cart';

export type AccountTab = 'chat' | 'cart' | 'orders' | 'profile';
export type PendingIntent =
  | {
      kind: 'add';
      itemId: string;
      branchId: string;
      name: string;
      area: BrowseArea | null;
    }
  | { kind: 'tab'; tab: AccountTab };

type PendingCtx = {
  pending: PendingIntent | null;
  /** The newest wish replaces an older one. */
  setPending: (p: PendingIntent) => void;
  /** Drop it (the sheet was closed, or it has been carried out). */
  clearPending: () => void;
};

const Ctx = createContext<PendingCtx | null>(null);

export function usePending(): PendingCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('usePending must be used inside <PendingProvider>');
  return c;
}

export function PendingProvider({ children }: { children: ReactNode }) {
  const { state } = useSession();
  const signedIn = state.status === 'signedIn';
  const [pending, setState] = useState<PendingIntent | null>(null);
  const wasSignedIn = useRef(false);

  // A sign-out (someone was signed in, now nobody is) forgets any wish: it must never be carried out for the next person.
  useEffect(() => {
    if (wasSignedIn.current && !signedIn) setState(null);
    wasSignedIn.current = signedIn;
  }, [signedIn]);

  const setPending = useCallback((p: PendingIntent) => setState(p), []);
  const clearPending = useCallback(() => setState(null), []);
  const value = useMemo(() => ({ pending, setPending, clearPending }), [pending, setPending, clearPending]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
