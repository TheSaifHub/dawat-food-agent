// The delivery area the user picked. Not a secret, but it lives in the keystore anyway: the app has one storage
// module (tokenStore.ts) and no AsyncStorage (a test forbids it). A failed read or write only means "pick again".
//
// Whose area it is (D-090, Session 36):
//   - a GUEST's pick lives in memory only: nothing is written to the keystore, so a relaunch starts with no area;
//   - when the guest logs in, the pick carries over (it is saved to the keystore then), so the dish they were about
//     to add is delivered where they were browsing;
//   - sign-out wipes it (memory and keystore); a different user signing in never inherits a previous user's area.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import * as SecureStore from 'expo-secure-store';
import { useSession } from './session';

const KEY = 'dawat.area';

export type PickedArea = { area_id: string; name: string };

type AreaCtx = { area: PickedArea | null; ready: boolean; setArea: (a: PickedArea) => void };

const Ctx = createContext<AreaCtx | null>(null);

export function useArea(): AreaCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('useArea must be used inside <AreaProvider>');
  return c;
}

export function parseArea(raw: string | null): PickedArea | null {
  if (!raw) return null;
  try {
    const v = JSON.parse(raw) as Partial<PickedArea>;
    return typeof v.area_id === 'string' && v.area_id && typeof v.name === 'string' && v.name
      ? { area_id: v.area_id, name: v.name }
      : null;
  } catch {
    return null;
  }
}

export function AreaProvider({ children }: { children: ReactNode }) {
  const { state } = useSession();
  const userId = state.status === 'signedIn' ? state.me.user_id : null;
  const signedOut = state.status === 'signedOut';
  const [area, setAreaState] = useState<PickedArea | null>(null);
  const [ready, setReady] = useState(false);
  const wiped = useRef(0); // bumped by every wipe; a stored value read before a wipe must not come back
  const lastUser = useRef<string | null>(null);
  const areaRef = useRef<PickedArea | null>(null); // what is on screen now (read by effects that must not re-run on a pick)
  const userRef = useRef<string | null>(null);
  useEffect(() => {
    userRef.current = userId; // read by setArea (an event handler): only a signed-in user's pick is stored
  }, [userId]);

  useEffect(() => {
    let live = true;
    const mine = wiped.current;
    SecureStore.getItemAsync(KEY)
      .then((raw) => {
        if (!live || wiped.current !== mine) return;
        const stored = parseArea(raw);
        if (stored && areaRef.current === null) {
          areaRef.current = stored;
          setAreaState(stored);
        }
      })
      .catch(() => {})
      .finally(() => live && setReady(true));
    return () => {
      live = false;
    };
  }, []);

  // The area belongs to whoever is signed in. It is wiped (memory and keystore) when nobody is signed in, and when a
  // different person signs in. Never when the same person merely relaunches or retries "who am I?".
  useEffect(() => {
    const changed = userId !== null && lastUser.current !== null && lastUser.current !== userId;
    const justSignedIn = userId !== null && lastUser.current === null;
    if (userId !== null) lastUser.current = userId;
    if (justSignedIn && areaRef.current) {
      // a guest's pick carries over to the account that just logged in, and is saved for them now
      SecureStore.setItemAsync(KEY, JSON.stringify(areaRef.current)).catch(() => {});
    }
    if (!signedOut && !changed) return;
    lastUser.current = null;
    wiped.current += 1;
    areaRef.current = null;
    setAreaState(null); // back to "nothing picked" when the owner changes
    SecureStore.deleteItemAsync(KEY).catch(() => {});
  }, [userId, signedOut]);

  const setArea = useCallback((a: PickedArea) => {
    areaRef.current = a;
    setAreaState(a);
    // Only a signed-in user's pick is stored; a guest's stays in memory.
    if (userRef.current !== null) SecureStore.setItemAsync(KEY, JSON.stringify(a)).catch(() => {});
  }, []);

  const value = useMemo(() => ({ area, ready, setArea }), [area, ready, setArea]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
