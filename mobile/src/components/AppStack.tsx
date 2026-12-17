import { Stack } from 'expo-router';
import { routeAccess } from '@/lib/access';
import type { SessionState } from '@/lib/session';

/**
 * The app's screens, shown or hidden by who the user is (lib/access.ts). The browse screens are listed first, so a guest
 * who opens the app lands on Home. Declaring a screen under a false guard makes it unreachable, by link too.
 */
export function AppStack({ state }: { state: SessionState }) {
  const a = routeAccess(state);
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Protected guard={a.browse}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="restaurants" />
        <Stack.Screen name="restaurant/[branchId]" />
      </Stack.Protected>
      <Stack.Protected guard={a.account}>
        <Stack.Screen name="review-order" />
        <Stack.Screen name="payment" />
        <Stack.Screen name="orders/[orderNo]" />
        <Stack.Screen name="delete-account" />
      </Stack.Protected>
      {/* The log-in sheet is always declared, NOT guarded. Removing the top screen by flipping a guard makes Expo Router
          reset the whole stack to Home, and "back on the same menu after logging in" would be lost. Welcome closes itself
          (router.back) the moment the user is signed in, and a signed-in user who lands on it is sent away the same way. */}
      <Stack.Screen name="welcome" options={{ presentation: 'modal' }} />
      {/* The privacy notice is plain text, for guests too, and is linked from the log-in screen. Never guarded. */}
      <Stack.Screen name="privacy" />
      <Stack.Screen name="intro" />
    </Stack>
  );
}
