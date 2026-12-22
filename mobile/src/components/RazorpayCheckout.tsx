import { useMemo, useRef, useState } from 'react';
import { KeyboardAvoidingView, Linking, Modal, Pressable, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';
import { AppText } from './AppText';
import { KEYBOARD_BEHAVIOR } from '@/lib/keyboard';
import { CHECKOUT_MESSAGES, PAGE_BASE_URL, RAZORPAY_NOTICE, checkoutHtml, intentToUrl, parseCheckoutMessage, returnUrl, urlDecision, type CheckoutEvent, type RzpStart } from '@/lib/razorpay';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

type Props = { start: RzpStart | null; onEvent: (e: CheckoutEvent) => void };

/**
 * Razorpay's TEST checkout in a full-screen window (v1.1 feature 6, D-116). It shows only Razorpay's own page for the server's
 * order; the WebView may go to razorpay.com, our callback page and UPI apps, and nowhere else. Close and the Back button count
 * as "cancelled". Every message from the page is untrusted and is parsed for THIS order only (lib/razorpay.ts).
 */
export function RazorpayCheckout({ start, onEvent }: Props) {
  const done = useRef(false);
  const [hint, setHint] = useState<string | null>(null);
  const callback = returnUrl();
  const html = useMemo(() => (start ? checkoutHtml(start, callback) : ''), [start, callback]);
  if (!start) return null;

  // One outcome per checkout: the first event wins, later ones (a "closed" after "paid") are ignored.
  const finish = (e: CheckoutEvent) => {
    if (done.current) return;
    done.current = true;
    onEvent(e);
  };
  // A UPI app is opened by the phone. If there is none, the checkout stays open with a hint shown INSIDE this window (anything
  // behind it would be hidden), so the user can pick another way to pay.
  const handOver = (url: string): boolean => {
    const target = url.startsWith('intent:') ? intentToUrl(url) : url;
    if (target) Linking.openURL(target).catch(() => setHint(CHECKOUT_MESSAGES.no_app));
    return false;
  };

  return (
    <Modal visible animationType="slide" onRequestClose={() => finish({ kind: 'closed' })} accessibilityViewIsModal statusBarTranslucent navigationBarTranslucent>
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.page }} edges={['top', 'left', 'right', 'bottom']}>
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={KEYBOARD_BEHAVIOR}>
          <View style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, gap: 8 }}>
            <View style={{ flex: 1, backgroundColor: colors.butter, borderRadius: radii.sm, padding: 10 }} accessible accessibilityLabel={RAZORPAY_NOTICE}>
              <AppText weight={700}>{RAZORPAY_NOTICE}</AppText>
            </View>
            <Pressable accessibilityRole="button" accessibilityLabel="Close the checkout" onPress={() => finish({ kind: 'closed' })} style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>
              <AppText weight={700} color={colors.navy}>
                Close
              </AppText>
            </Pressable>
          </View>
          {hint ? (
            <View style={{ backgroundColor: colors.coralTint, borderRadius: radii.sm, padding: 10, marginHorizontal: 12, marginTop: 6 }} accessibilityLiveRegion="polite">
              <AppText weight={600}>{hint}</AppText>
            </View>
          ) : null}
          <WebView<object>
            testID="razorpay-webview"
            style={{ flex: 1 }}
            // '*' on purpose: react-native-webview hands any URL OUTSIDE this list straight to the phone (Linking) without asking
            // onShouldStartLoadWithRequest. With '*' every URL comes to urlDecision, which allows Razorpay, our callback and UPI only.
            originWhitelist={['*']}
            source={{ html, baseUrl: PAGE_BASE_URL }}
            javaScriptEnabled
            domStorageEnabled
            thirdPartyCookiesEnabled
            setSupportMultipleWindows
            onShouldStartLoadWithRequest={(req) => {
              const d = urlDecision(req.url, callback);
              if (d === 'external') return handOver(req.url);
              return d === 'load';
            }}
            onOpenWindow={(e) => {
              // A page asked for a new window. Only a UPI hand-off is allowed; nothing else leaves the checkout.
              const url = e.nativeEvent.targetUrl;
              if (urlDecision(url, callback) === 'external') handOver(url);
            }}
            onMessage={(e) => {
              const ev = parseCheckoutMessage(e.nativeEvent.data, start.razorpay_order_id);
              if (ev) finish(ev);
            }}
            onError={() => finish({ kind: 'load_failed' })}
          />
        </KeyboardAvoidingView>
      </SafeAreaView>
    </Modal>
  );
}
