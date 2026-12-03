import type { SessionState } from './session';

/** The Home heading. A guest gets "Hi there"; a signed-in user gets "Hi, <first name>" (just "Hi" if they have no name). */
export function greeting(state: SessionState): string {
  if (state.status === 'signedOut') return 'Hi there';
  const first = state.status === 'signedIn' ? state.me.display_name.trim().split(/\s+/)[0] : '';
  return first ? `Hi, ${first}` : 'Hi';
}
