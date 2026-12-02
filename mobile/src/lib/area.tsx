// The delivery area the user picked. Not a secret, but it lives in the keystore anyway: the app has one storage
// module (tokenStore.ts) and no AsyncStorage (a test forbids it). A failed read or write only means "pick again".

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

  useEffect(() => {
    let live = true;
    const mine = wiped.current;
    SecureStore.getItemAsync(KEY)
      .then((raw) => live && wiped.current === mine && setAreaState(parseArea(raw)))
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
    if (userId !== null) lastUser.current = userId;
    if (!signedOut && !changed) return;
    lastUser.current = null;
    wiped.current += 1;
    setAreaState(null); // back to "nothing picked" when the owner changes
    SecureStore.deleteItemAsync(KEY).catch(() => {});
  }, [userId, signedOut]);

  const setArea = useCallback((a: PickedArea) => {
    setAreaState(a);
    SecureStore.setItemAsync(KEY, JSON.stringify(a)).catch(() => {});
  }, []);

  const value = useMemo(() => ({ area, ready, setArea }), [area, ready, setArea]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
