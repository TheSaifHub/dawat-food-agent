import { useEffect, useState } from 'react';
import { AppStack } from './AppStack';
import { NameModal } from './NameModal';
import { PendingRunner } from './PendingRunner';
import { Screen } from './Screen';
import { AppText } from './AppText';
import { Button } from './Button';
import { IntroScreen } from './IntroScreen';
import { routeAccess } from '@/lib/access';
import { markIntroSeen, readIntroSeen } from '@/lib/intro';
import { useSession, type SessionState } from '@/lib/session';

export const GATE_AUTO_RETRIES = 6;
export const GATE_AUTO_DELAY_MS = 8000;

/** Chooses what the user can reach from who they are (lib/access.ts). Guests browse; only a real 401 drops a user back to guest (lib/session.tsx). */
export function Gate() {
  const { state, retry } = useSession();
  // The one-time welcome (device-wide flag). null = not read yet.
  const [introSeen, setIntroSeen] = useState<boolean | null>(null);
  useEffect(() => {
    let live = true;
    void readIntroSeen().then((v) => live && setIntroSeen(v));
    return () => {
      live = false;
    };
  }, []);
  // Once the app has shown its screens, a "who am I?" round trip (logging in) must not tear them down: that would throw
  // away the navigation state, and "back on the same menu after login" would become "back on Home". So while loading, the
  // last signed-in / signed-out state keeps being shown. Only the very first launch shows "Loading…".
  const [settled, setSettled] = useState<SessionState | null>(null);
  // A sleeping free server: while the session says "unreachable", try again by itself (a few times, spaced out) and say so, instead of a dead end.
  const [autoTries, setAutoTries] = useState(0);
  useEffect(() => {
    if (state.status !== 'unreachable' || autoTries >= GATE_AUTO_RETRIES) return;
    const t = setTimeout(() => {
      setAutoTries((n) => n + 1);
      retry();
    }, GATE_AUTO_DELAY_MS);
    return () => clearTimeout(t);
  }, [state.status, autoTries, retry]);
  if ((state.status === 'signedIn' || state.status === 'signedOut') && autoTries !== 0) setAutoTries(0); // reached the server: start the count afresh next time
  if ((state.status === 'signedIn' || state.status === 'signedOut') && settled !== state) setSettled(state);
  const shown = state.status === 'loading' && settled ? settled : state;
  if (shown.status === 'loading') {
    return (
      <Screen scroll={false}>
        <AppText variant="title" weight={700} accessibilityLiveRegion="polite">
          {shown.slow ? 'Waking up the Dawat server, this can take up to a minute...' : 'Loading…'}
        </AppText>
      </Screen>
    );
  }
  if (shown.status === 'unreachable' && autoTries < GATE_AUTO_RETRIES) {
    return (
      <Screen scroll={false}>
        <AppText variant="title" weight={700} accessibilityLiveRegion="polite">
          Waking up the Dawat server, this can take up to a minute...
        </AppText>
        <AppText variant="caption">Dawat is trying again by itself.</AppText>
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
        <AppText variant="caption">If you were signed in, you still are. The server may still be waking up: wait a moment and tap Try again.</AppText>
        <Button label="Try again" onPress={retry} />
      </Screen>
    );
  }
  if (introSeen === null) return null; // a blink on the splash colour while the flag is read
  if (!introSeen) {
    return (
      <IntroScreen
        onDone={() => {
          setIntroSeen(true);
          void markIntroSeen();
        }}
      />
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
