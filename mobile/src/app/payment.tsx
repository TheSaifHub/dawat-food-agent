import { useEffect, useRef, useState } from 'react';
import { Pressable, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { AppText } from '@/components/AppText';
import { Button } from '@/components/Button';
import { Tile } from '@/components/Tile';
import { Loading } from '@/components/LoadState';
import { Card, TotalTile, rupees } from '@/components/BillParts';
import { RazorpayAddMoney, RazorpayCartPay } from '@/components/RazorpayPay';
import { useCart } from '@/lib/cart';
import { haptic } from '@/lib/haptics';
import { useSession } from '@/lib/session';
import { TEST_NOTICE, startPayment, type PaidOrder, type Start } from '@/lib/payments';
import type { Instrument, Method } from '@/lib/cardPayments';
import { WALLET_LABEL, loadWallet, payFromWallet, type WalletView } from '@/lib/wallet';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

// v1 shipped wallet-only. v1.1 feature 6 (D-116) adds the Razorpay TEST checkout in the Android app only, when the server offers
// it (components/RazorpayPay.tsx; its .web.tsx twin renders nothing). The simulated card / UPI path, its fixed test values, the failed-payment
// button and Add money live in modules that are required ONLY in a development build. Each condition is written inline on purpose:
// Metro then removes the branch and the modules from a release bundle, and `npm run check:release` fails if any of it is found.
/* eslint-disable @typescript-eslint/no-require-imports -- on purpose, see above */
const card: typeof import('@/lib/cardPayments') | null = __DEV__ ? require('@/lib/cardPayments') : null;
const InstrumentPicker: typeof import('@/components/InstrumentPicker').InstrumentPicker | null = __DEV__ ? require('@/components/InstrumentPicker').InstrumentPicker : null;
const AddMoneySheet: typeof import('@/components/AddMoneySheet').AddMoneySheet | null = __DEV__ ? require('@/components/AddMoneySheet').AddMoneySheet : null;
/* eslint-enable @typescript-eslint/no-require-imports */

type Stage = { s: 'loading' } | { s: 'blocked'; message: string } | { s: 'ready'; start: Start } | { s: 'paid'; orders: PaidOrder[]; total: number; via: 'card' | 'wallet' | 'razorpay'; balance: number | null };
/** The test wallet beside the card: loading, readable, or not reachable (the card path never depends on it). */
type WalletState = { s: 'loading' } | { s: 'ok'; wallet: WalletView } | { s: 'unavailable' };

/**
 * The simulated checkout sheet. The amount is the one the server returned when the payment was opened; this screen
 * sends no amount, and the instrument can only be one of the fixed test values (a choice, never typed text).
 */
export default function PaymentScreen() {
  const router = useRouter();
  const { request } = useSession();
  const { cart, loading, refresh } = useCart();
  const [stage, setStage] = useState<Stage>({ s: 'loading' });
  const [fresh, setFresh] = useState(false);
  const [method, setMethod] = useState<Method>('card');
  const [picked, setPicked] = useState<Instrument | null>(card ? card.INSTRUMENTS[0] : null);
  const [busy, setBusy] = useState<'success' | 'failure' | 'wallet' | 'razorpay' | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [refund, setRefund] = useState(false);
  const [wallet, setWallet] = useState<WalletState>({ s: 'loading' });
  const [adding, setAdding] = useState(false);
  const [suggested, setSuggested] = useState<number | null>(null);
  const inFlight = useRef(false);
  const started = useRef(false);

  // Read the cart again first: a payment is only ever opened for the cart the server says is confirmed.
  useEffect(() => {
    void refresh().finally(() => setFresh(true));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once on open
  }, []);

  useEffect(() => {
    if (!fresh || loading || started.current) return; // wait until the cart has really been read
    started.current = true;
    if (!cart || cart.cart_status !== 'confirmed' || !cart.cart_id) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- shows the blocked notice when there is no confirmed cart
      setStage({ s: 'blocked', message: 'There is nothing to pay yet. Confirm your order from the cart first.' });
      return;
    }
    void startPayment(request, cart.cart_id).then((r) => setStage(r.ok ? { s: 'ready', start: r.start } : { s: 'blocked', message: r.message }));
  }, [fresh, loading, cart, request]);

  const readWallet = async () => {
    const w = await loadWallet(request, 1);
    setWallet(w.ok ? { s: 'ok', wallet: w.wallet } : { s: 'unavailable' });
  };
  useEffect(() => {
    void loadWallet(request, 1).then((w) => setWallet(w.ok ? { s: 'ok', wallet: w.wallet } : { s: 'unavailable' }));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once on open
  }, []);

  const toCart = () => router.replace('/cart');
  // Once paid, the checkout screens (cart review, payment) are finished: every way out pops them off the stack, so Back
  // from the order or from Home never walks through an old checkout screen.
  const paid = stage.s === 'paid';
  const toOrders = () => router.dismissTo('/(tabs)/orders');
  const toHome = () => router.dismissTo('/');
  const track = (orderNo: string) => {
    router.dismissTo('/(tabs)/orders'); // the Orders list is what Back from the order returns to
    router.push({ pathname: '/orders/[orderNo]', params: { orderNo } });
  };
  const back = () => (paid ? toOrders() : router.canGoBack() ? router.back() : toCart());

  async function pay(outcome: 'success' | 'failure') {
    if (!card || !picked || stage.s !== 'ready' || inFlight.current) return; // one payment request at a time
    inFlight.current = true;
    setBusy(outcome);
    setMessage(null);
    const r = await card.payAndVerify(request, stage.start, picked, outcome);
    inFlight.current = false;
    setBusy(null);
    haptic(r.kind === 'paid' ? 'success' : 'failure');
    if (r.kind === 'paid') {
      setStage({ s: 'paid', orders: r.orders, total: r.grandTotal, via: 'card', balance: null });
      void refresh(); // the server emptied the cart
    } else {
      setMessage(r.message);
      setRefund(r.kind === 'refund');
    }
  }

  // The user tapped "Pay from test wallet". The body is the cart id and the confirmed quote id, never an amount; whether the
  // wallet covers it is decided by the server (what is shown here is only what the server last said).
  async function payWallet() {
    if (stage.s !== 'ready' || inFlight.current) return; // one payment request at a time
    inFlight.current = true;
    setBusy('wallet');
    setMessage(null);
    setRefund(false);
    const r = await payFromWallet(request, stage.start.cart_id, stage.start.quote_id);
    inFlight.current = false;
    setBusy(null);
    haptic(r.kind === 'paid' ? 'success' : 'failure');
    if (r.kind === 'paid') {
      setStage({ s: 'paid', orders: r.orders, total: r.grandTotal, via: 'wallet', balance: Number.isFinite(r.balance) ? r.balance : null });
      void refresh();
      return;
    }
    setMessage(r.message);
    if (r.kind === 'short') {
      setSuggested(r.suggested);
      void readWallet();
    }
    setRefund(r.kind === 'changed'); // "Back to cart"
  }

  const header = (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={back} style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>
        <Ionicons name="arrow-back" size={24} color={colors.navy} />
      </Pressable>
      <AppText variant="title" weight={800} accessibilityRole="header" style={{ flex: 1 }}>
        Pay
      </AppText>
    </View>
  );
  const notice = (
    <View style={{ backgroundColor: colors.butter, borderRadius: radii.sm, padding: 12 }} accessible accessibilityLabel={TEST_NOTICE}>
      <AppText weight={700}>{TEST_NOTICE}</AppText>
    </View>
  );

  if (stage.s === 'loading') {
    return (
      <Screen>
        {header}
        <Loading slow={false} />
      </Screen>
    );
  }
  if (stage.s === 'blocked') {
    return (
      <Screen>
        {header}
        <Tile fill="butter" title="Can't start the payment" subtitle={stage.message}>
          <Button label="Back to cart" onPress={toCart} style={{ marginTop: 8 }} />
        </Tile>
      </Screen>
    );
  }
  if (stage.s === 'paid') {
    return (
      <Screen>
        {header}
        {notice}
        <Tile
          fill="sage"
          title={`Paid: ${rupees(stage.total)}`}
          subtitle={
            stage.via === 'wallet'
              ? `Your order is placed. Paid from the test wallet${stage.balance !== null ? `, which now has ${rupees(stage.balance)}` : ''}. Test money: no real money moved.`
              : stage.via === 'razorpay'
                ? 'Your order is placed. Paid with Razorpay in test mode. Test payment, no real money moved.'
                : 'Your order is placed. This was a test payment and no real money moved.'
          }
        >
          {stage.orders.map((o) => (
            <View key={o.order_id} style={{ gap: 6, marginTop: 6 }}>
              <AppText weight={700}>
                {o.order_number} · {o.restaurant} · {rupees(o.total)}
              </AppText>
              <Button label={`Track ${o.order_number}`} onPress={() => track(o.order_number)} />
            </View>
          ))}
        </Tile>
        <Button label="Back to Home" variant="secondary" onPress={toHome} />
      </Screen>
    );
  }

  return (
    <Screen>
      {header}
      {notice}
      <TotalTile total={stage.start.amount_rupees} label="Amount to pay" />

      {wallet.s === 'ok' ? (
        <Card>
          <AppText weight={800}>Test wallet</AppText>
          <AppText accessibilityLabel={`Test wallet balance: ${rupees(wallet.wallet.balance)}`}>Balance {rupees(wallet.wallet.balance)}</AppText>
          <AppText variant="caption" color={colors.muted}>
            {WALLET_LABEL}
          </AppText>
          {wallet.wallet.balance >= stage.start.amount_rupees ? (
            <Button label={`Pay ${rupees(stage.start.amount_rupees)} from test wallet`} loading={busy === 'wallet'} disabled={busy !== null} onPress={() => void payWallet()} />
          ) : (
            <>
              <AppText weight={600}>{`The test wallet has ${rupees(wallet.wallet.balance)}, which is less than ${rupees(stage.start.amount_rupees)}.`}</AppText>
              {AddMoneySheet ? (
                <Button label={suggested !== null ? `Add ${rupees(suggested)} to the test wallet` : 'Add money'} variant="secondary" disabled={busy !== null} onPress={() => setAdding(true)} />
              ) : (
                <AppText color={colors.muted}>Take something out of your cart, or cancel an order to get its test money back, then try again.</AppText>
              )}
              <RazorpayAddMoney wallet={wallet.wallet} initialAmount={suggested} onAdded={() => { setSuggested(null); setMessage(null); void readWallet(); }} />
            </>
          )}
        </Card>
      ) : null}
      <RazorpayCartPay
        offered={stage.start.razorpay}
        cartId={stage.start.cart_id}
        amountRupees={stage.start.amount_rupees}
        disabled={busy !== null && busy !== 'razorpay'}
        onBusy={(b) => {
          inFlight.current = b; // the wallet and card buttons wait while Razorpay is open or being checked
          setBusy(b ? 'razorpay' : null);
        }}
        onPaid={(orders, total) => {
          haptic('success');
          setStage({ s: 'paid', orders, total, via: 'razorpay', balance: null });
          void refresh(); // the server emptied the cart
        }}
        onRefund={(m) => {
          setMessage(m);
          setRefund(true); // "Back to cart"
          void readWallet();
        }}
      />
      {wallet.s === 'unavailable' ? (
        <AppText variant="caption" color={colors.muted}>
          {card ? 'The test wallet is not available right now. You can still pay by card or UPI.' : 'The test wallet is not available right now. Nothing was charged. Please try again in a moment.'}
        </AppText>
      ) : null}
      {wallet.s === 'ok' && AddMoneySheet ? (
        <AddMoneySheet visible={adding} wallet={wallet.wallet} initialAmount={suggested} onClose={() => setAdding(false)} onAdded={() => { setSuggested(null); setMessage(null); void readWallet(); }} />
      ) : null}

      {card && InstrumentPicker && picked ? (
        <>
          <AppText variant="title" weight={800} accessibilityRole="header">
            Pay by card or UPI
          </AppText>
          <InstrumentPicker method={method} picked={picked} onMethod={(m) => { setMethod(m); setPicked(card.INSTRUMENTS.find((i) => i.method === m) ?? null); }} onPick={setPicked} />
        </>
      ) : null}

      {message ? (
        <View style={{ backgroundColor: colors.coralTint, borderRadius: radii.sm, padding: 12, gap: 8 }} accessibilityLiveRegion="polite">
          <AppText weight={600}>{message}</AppText>
          {refund ? <Button label="Back to cart" variant="secondary" onPress={toCart} /> : null}
        </View>
      ) : null}

      {card ? (
        <>
          <Button label={`Pay ${rupees(stage.start.amount_rupees)}`} loading={busy === 'success'} disabled={busy !== null} onPress={() => pay('success')} />
          <Button label="Simulate failed payment" variant="secondary" loading={busy === 'failure'} disabled={busy !== null} onPress={() => pay('failure')} />
        </>
      ) : null}
      <AppText variant="caption" color={colors.muted}>
        {TEST_NOTICE}
      </AppText>
    </Screen>
  );
}
