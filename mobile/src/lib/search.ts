// Restaurant search on Home (v1.1 feature 8, D-118). The server decides what matches and in which order; the app only shows it.
import { useCallback, useEffect, useState } from 'react';
import { api } from './api';

export const MIN_LETTERS = 2;
export const MAX_LETTERS = 60;
/** The pause after the last key before the server is asked. */
export const SEARCH_DELAY_MS = 300;

export type SearchHit = {
  restaurant_id: string;
  name: string;
  cuisines: string[];
  veg_only: boolean;
  branch: { branch_id: string; label: string; area: string; distance_km: number | null };
  more_branches: number;
  /** Whether this branch delivers to the chosen area; null when no area is chosen. */
  delivers: boolean | null;
  matched_on: 'name' | 'cuisine' | 'dish' | 'veg_only';
  matched: string[];
};
export type SearchData = { status: string; total: number; results: SearchHit[] };

export type SearchState =
  | { status: 'idle' }
  | { status: 'loading'; slow: boolean }
  /** `stale`: these are the results of the previous letters, shown while the new ones load. */
  | { status: 'ok'; data: SearchData; stale: boolean }
  | { status: 'error'; message: string };

export const tidy = (text: string): string => text.replace(/\s+/g, ' ').trim();
/** Is there enough to search for? Counts characters, not UTF-16 halves. */
export const searchable = (text: string): boolean => [...tidy(text)].length >= MIN_LETTERS;

export function searchPath(text: string, areaId: string | null): string {
  return `/search/restaurants?q=${encodeURIComponent([...tidy(text)].slice(0, MAX_LETTERS).join(''))}${areaId ? `&area=${encodeURIComponent(areaId)}` : ''}`;
}

/**
 * Results for what is typed now. Every new letter cancels the wait and the request before it, and an answer is used only if
 * its own request is still the current one, so a late reply for older letters can never replace newer results.
 */
export function useSearch(text: string, areaId: string | null, refreshKey = 0): SearchState & { retry: () => void } {
  const [state, setState] = useState<SearchState>({ status: 'idle' });
  const [again, setAgain] = useState(0);
  const path = searchable(text) ? searchPath(text, areaId) : null;
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- nothing to search for: results of an earlier search go away at once
    if (path === null) return setState({ status: 'idle' });
    const ctl = new AbortController();
    setState((s) => (s.status === 'ok' ? { ...s, stale: true } : { status: 'loading', slow: false }));
    const timer = setTimeout(async () => {
      const r = await api<SearchData>(path, {
        signal: ctl.signal,
        onSlow: () => {
          if (!ctl.signal.aborted) setState({ status: 'loading', slow: true });
        },
      });
      if (ctl.signal.aborted) return;
      if (r.ok && r.data && Array.isArray(r.data.results)) return setState({ status: 'ok', data: r.data, stale: false });
      const missing = !r.ok && r.kind === 'http' && r.status === 404; // an older server without this route
      setState({ status: 'error', message: r.ok || missing ? "Search isn't available right now. Clear the search to browse instead." : r.message });
    }, SEARCH_DELAY_MS);
    return () => {
      ctl.abort();
      clearTimeout(timer);
    };
  }, [path, refreshKey, again]);
  const retry = useCallback(() => setAgain((n) => n + 1), []);
  return { ...state, retry };
}

/** "Madhapur · 0.7 km", and an honest note when it can't be ordered from there. */
export function placeLine(h: SearchHit): string {
  const km = h.branch.distance_km;
  const parts = [h.branch.area];
  if (km !== null) parts.push(km < 0.1 ? 'Under 0.1 km' : `${km} km`);
  if (h.more_branches > 0) parts.push(`${h.more_branches} more ${h.more_branches === 1 ? 'branch' : 'branches'}`);
  return parts.join(' · ');
}

/** Why it is in the list, when its name does not say so. */
export function whyLine(h: SearchHit): string {
  if (h.matched_on === 'dish') return `Serves ${h.matched.join(', ')}`;
  if (h.matched_on === 'veg_only') return 'Vegetarian restaurant';
  return h.cuisines.join(' · ');
}
