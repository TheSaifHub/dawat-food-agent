import { useEffect } from 'react';
import { Gate } from '@/components/Gate';
import { PendingProvider } from '@/lib/pending';
import { StatusBar } from 'expo-status-bar';
import { useFonts } from 'expo-font';
import * as SplashScreen from 'expo-splash-screen';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { LanguageProvider } from '@/lib/language';
import { SessionProvider } from '@/lib/session';
import { useWebViewportFit } from '@/lib/viewport';
import { AreaProvider } from '@/lib/area';
import { CartProvider } from '@/lib/cart';
import { ChatProvider } from '@/lib/chat-context';
import {
  PlusJakartaSans_400Regular,
  PlusJakartaSans_500Medium,
  PlusJakartaSans_600SemiBold,
  PlusJakartaSans_700Bold,
  PlusJakartaSans_800ExtraBold,
} from '@expo-google-fonts/plus-jakarta-sans';
import { Outfit_700Bold } from '@expo-google-fonts/outfit';
import {
  NotoSansTelugu_400Regular,
  NotoSansTelugu_500Medium,
  NotoSansTelugu_600SemiBold,
  NotoSansTelugu_700Bold,
} from '@expo-google-fonts/noto-sans-telugu';

SplashScreen.preventAutoHideAsync().catch(() => {});

export default function RootLayout() {
  useWebViewportFit(); // browser build only; does nothing on a phone
  const [loaded, error] = useFonts({
    PlusJakartaSans_400Regular,
    PlusJakartaSans_500Medium,
    PlusJakartaSans_600SemiBold,
    PlusJakartaSans_700Bold,
    PlusJakartaSans_800ExtraBold,
    Outfit_700Bold,
    NotoSansTelugu_400Regular,
    NotoSansTelugu_500Medium,
    NotoSansTelugu_600SemiBold,
    NotoSansTelugu_700Bold,
  });

  useEffect(() => {
    // Show the app even if a font fails to load (system font is the fallback).
    if (loaded || error) SplashScreen.hideAsync().catch(() => {});
  }, [loaded, error]);

  if (!loaded && !error) return null;
  return (
    <SafeAreaProvider>
      <StatusBar style="dark" />
      <LanguageProvider>
      <SessionProvider>
        <AreaProvider>
          <CartProvider>
            <ChatProvider>
              <PendingProvider>
                <Gate />
              </PendingProvider>
            </ChatProvider>
          </CartProvider>
        </AreaProvider>
      </SessionProvider>
      </LanguageProvider>
    </SafeAreaProvider>
  );
}
