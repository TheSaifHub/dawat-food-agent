import { useState } from 'react';
import { AppStack } from './AppStack';
import { NameModal } from './NameModal';
import { PendingRunner } from './PendingRunner';
import { Screen } from './Screen';
import { AppText } from './AppText';
import { Button } from './Button';
import { routeAccess } from '@/lib/access';
import { useSession, type SessionState } from '@/lib/session';

/** Chooses what the user can reach from who they are (lib/access.ts). Guests browse; only a real 401 drops a user back to guest (lib/session.tsx). */
export function Gate() {
  const { state, retry } = useSession();
  // Once the app has shown its screens, a "who am I?" round trip (logging in) must not tear them down: that would throw
  // away the navigation state, and "back on the same menu after login" would become "back on Home". So while loading, the
  // last signed-in / signed-out state keeps being shown. Only the very first launch shows "Loading…".
  const [settled, setSettled] = useState<SessionState | null>(null);
  if ((state.status === 'signedIn' || state.status === 'signedOut') && settled !== state) setSettled(state);
  const shown = state.status === 'loading' && settled ? settled : state;
  if (shown.status === 'loading') {
    return (
      <Screen scroll={false}>
        <AppText variant="title" weight={700} accessibilityLiveRegion="polite">
          {shown.slow ? 'Waking up Dawat AI…' : 'Loading…'}
        </AppText>
      </Screen>
    );
  }
  if (shown.status === 'unreachable') {
    return (
      <Screen scroll={false}>
        <AppText variant="title" weight={700}>
          Can&apos;t reach Dawat
        </AppText>
        <AppText accessibilityLiveRegion="polite">{shown.message}</AppText>
        <AppText variant="caption">You are still signed in. Check that the backend is running and the USB link is set up.</AppText>
        <Button label="Try again" onPress={retry} />
      </Screen>
    );
  }
  return (
    <>
      <AppStack state={shown} />
      {routeAccess(shown).confirmName ? <NameModal /> : null}
      <PendingRunner />
    </>
  );
}
