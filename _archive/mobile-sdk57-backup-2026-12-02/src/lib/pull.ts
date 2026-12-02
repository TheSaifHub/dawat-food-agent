// Pull-to-refresh state for a scroll view. The spinner stays up until the refresh finishes, and at least MIN_MS, so a
// refresh that answers instantly still shows that something happened (and one that only restarts a load, with no
// promise to wait for, is not a flicker).

import { useCallback, useEffect, useRef, useState } from 'react';

const MIN_MS = 600;

export function usePullRefresh(refresh: () => void | Promise<void>): { refreshing: boolean; onRefresh: () => void } {
  const [refreshing, setRefreshing] = useState(false);
  const live = useRef(true);
  const busy = useRef(false);
  const latest = useRef(refresh);
  useEffect(() => {
    latest.current = refresh;
  });
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);
  const onRefresh = useCallback(() => {
    if (busy.current) return; // one at a time
    busy.current = true;
    setRefreshing(true);
    const wait = new Promise<void>((r) => setTimeout(r, MIN_MS));
    const work = Promise.resolve()
      .then(() => latest.current())
      .catch(() => {});
    void Promise.all([work, wait]).then(() => {
      busy.current = false;
      if (live.current) setRefreshing(false);
    });
  }, []);
  return { refreshing, onRefresh };
}
