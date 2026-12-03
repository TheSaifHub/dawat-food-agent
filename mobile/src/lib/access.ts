// Who may reach which screens (Saif, Session 36, C1: guests can browse without logging in).
//
//   browse   Home, the restaurant list, a menu (the tabs themselves, whose private tabs show "Log in to continue")
//   account  checkout and orders: review-order, payment, an order's tracking page. Signed-in, name confirmed.
//   welcome  the log-in screen: only for someone who is not signed in
//   confirmName  the "Confirm your name" modal: signed in, name not confirmed yet. It sits OVER the screen the user was on,
//                so browsing stays reachable underneath; account screens wait until the name is confirmed.
//
// Pure, so a test can read the whole table. While the session is loading or the backend is unreachable no screen is
// reachable (the Gate shows its own "Loading" / "Can't reach Dawat" screens before it ever builds the stack).

import type { SessionState } from './session';

export type Access = { browse: boolean; account: boolean; welcome: boolean; confirmName: boolean };

export function routeAccess(state: SessionState): Access {
  switch (state.status) {
    case 'signedOut':
      return { browse: true, account: false, welcome: true, confirmName: false };
    case 'signedIn':
      return state.me.name_confirmed
        ? { browse: true, account: true, welcome: false, confirmName: false }
        : { browse: true, account: false, welcome: false, confirmName: true };
    default:
      return { browse: false, account: false, welcome: false, confirmName: false };
  }
}

/** True when nobody is signed in and the session has finished loading (the user is a guest). */
export const isGuest = (state: SessionState): boolean => state.status === 'signedOut';
