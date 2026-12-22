import { useRef, useState } from 'react';
import { Modal, Pressable, View } from 'react-native';
import { Screen } from './Screen';
import { AppText } from './AppText';
import { Button } from './Button';
import { Chip } from './Chip';
import { Tile } from './Tile';
import { Card, rupees } from './BillParts';
import { RazorpayCheckout } from './RazorpayCheckout';
import { haptic } from '@/lib/haptics';
import { useSession } from '@/lib/session';
import type { PaidOrder } from '@/lib/payments';
import { WALLET_LABEL, offeredAmounts, type WalletView } from '@/lib/wallet';
import {
  CHECKOUT_MESSAGES,
  RAZORPAY_NOTICE,
  razorpayOffered,
  startCartCheckout,
  startTopupCheckout,
  verifyCart,
  verifyTopup,
  type CheckoutEvent,
  type Ids,
  type RzpStart,
  type StartResult,
  type VerifyResult,
} from '@/lib/razorpay';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

// Android only (v1.1 feature 6, D-116). RazorpayPay.web.tsx renders nothing, so the web bundle has no Razorpay code at all.

/** Shared flow: open checkout for a start answer, then send the three values to `verify`. One request at a time. */
function useCheckoutFlow(verify: (ids: Ids) => Promise<VerifyResult>, onResult: (r: VerifyResult) => void) {
  const [start, setStart] = useState<RzpStart | null>(null);
  const [busy, setBusy] = useState<'starting' | 'verifying' | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [retryIds, setRetryIds] = useState<Ids | null>(null);
  const inFlight = useRef(false);

  async function check(ids: Ids) {
    inFlight.current = true;
    setBusy('verifying');
    setMessage(null);
    const r = await verify(ids);
    inFlight.current = false;
    setBusy(null);
    setRetryIds(r.kind === 'retry' ? ids : null);
    haptic(r.kind === 'paid' || r.kind === 'added' ? 'success' : 'failure');
    if (r.kind === 'retry' || r.kind === 'error') setMessage(r.message);
    onResult(r);
  }

  /** Ask the server for a Razorpay order; open the checkout only if its amount is the one on screen. null = already busy. */
  async function begin(open: () => Promise<StartResult>, amountShown: number, mismatch: string): Promise<StartResult | null> {
    if (inFlight.current) return null; // one request at a time
    inFlight.current = true;
    setBusy('starting');
    setMessage(null);
    const s = await open();
    inFlight.current = false;
    setBusy(null);
    if (s.ok && s.start.amount_rupees === amountShown) {
      setStart(s.start);
      return s;
    }
    haptic('failure');
    return s.ok ? { ok: false, kind: 'changed', message: mismatch } : s;
  }

  function onEvent(e: CheckoutEvent) {
    setStart(null);
    if (e.kind === 'paid') {
      void check(e.ids);
      return;
    }
    haptic('failure');
    setMessage(CHECKOUT_MESSAGES[e.kind]); // closed, failed, load_failed, error: nothing was sent, nothing changed
  }

  return { start, busy, message, setMessage, retryIds, begin, check, onEvent };
}

function Problem({ message, retry, busy }: { message: string; retry: (() => void) | null; busy: boolean }) {
  return (
    <View style={{ backgroundColor: colors.coralTint, borderRadius: radii.sm, padding: 12, gap: 8 }} accessibilityLiveRegion="polite">
      <AppText weight={600}>{message}</AppText>
      {retry ? <Button label="Check again" variant="secondary" loading={busy} disabled={busy} onPress={retry} /> : null}
    </View>
  );
}

// ---- Pay for the confirmed cart -------------------------------------------------------------------------------------

type CartProps = {
  offered: unknown;
  cartId: string;
  amountRupees: number;
  disabled: boolean;
  onBusy: (busy: boolean) => void;
  onPaid: (orders: PaidOrder[], total: number) => void;
  onRefund: (message: string) => void;
};

/** "Pay ₹X with Razorpay", beside the wallet. Shown only in the Android app and only when the server offered it. */
export function RazorpayCartPay({ offered, cartId, amountRupees, disabled, onBusy, onPaid, onRefund }: CartProps) {
  const { request } = useSession();
  const flow = useCheckoutFlow(
    (ids) => verifyCart(request, ids),
    (r) => {
      onBusy(false);
      if (r.kind === 'paid') onPaid(r.orders, r.grandTotal);
      else if (r.kind === 'refund') onRefund(r.message);
    },
  );
  if (!razorpayOffered(offered)) return null;

  async function open() {
    if (disabled) return;
    onBusy(true);
    // The amount on this screen and the order Razorpay will charge come from the same confirmed cart; if they ever differ,
    // nothing is opened.
    const s = await flow.begin(() => startCartCheckout(request, cartId), amountRupees, 'The amount to pay changed. Please check your cart and confirm again. Nothing was charged.');
    onBusy(false);
    if (!s || s.ok) return;
    if (s.kind === 'changed') onRefund(s.message);
    else flow.setMessage(s.message);
  }

  const retry = flow.retryIds;
  return (
    <Card>
      <AppText weight={800}>Razorpay test checkout</AppText>
      <AppText variant="caption" color={colors.muted}>
        {`${RAZORPAY_NOTICE}. Use Razorpay's test card or test UPI in the checkout.`}
      </AppText>
      <Button
        label={`Pay ${rupees(amountRupees)} with Razorpay`}
        variant="secondary"
        loading={flow.busy !== null}
        disabled={disabled || flow.busy !== null}
        onPress={() => void open()}
      />
      {flow.message ? (
        <Problem
          message={flow.message}
          busy={flow.busy === 'verifying'}
          retry={retry ? () => { onBusy(true); void flow.check(retry); } : null}
        />
      ) : null}
      {flow.start ? (
        <RazorpayCheckout
          key={flow.start.razorpay_order_id}
          start={flow.start}
          onEvent={(e) => {
            if (e.kind === 'paid') onBusy(true); // the wallet button stays off while the payment is checked
            flow.onEvent(e);
          }}
        />
      ) : null}
    </Card>
  );
}

// ---- Add money to the test wallet -----------------------------------------------------------------------------------

/** "Add money with Razorpay": a button that opens a sheet with fixed amounts. Android only, when the server offered it. */
export function RazorpayAddMoney({ wallet, initialAmount = null, onAdded }: { wallet: WalletView; initialAmount?: number | null; onAdded: (balance: number) => void }) {
  const [open, setOpen] = useState(false);
  if (!razorpayOffered(wallet.razorpay_topup)) return null;
  return (
    <>
      <Button label="Add money with Razorpay" variant="secondary" onPress={() => setOpen(true)} />
      <Modal visible={open} animationType="slide" onRequestClose={() => setOpen(false)} accessibilityViewIsModal statusBarTranslucent navigationBarTranslucent>
        {open ? <AddMoneyBody wallet={wallet} initialAmount={initialAmount} onClose={() => setOpen(false)} onAdded={onAdded} /> : null}
      </Modal>
    </>
  );
}

function AddMoneyBody({ wallet, initialAmount, onClose, onAdded }: { wallet: WalletView; initialAmount: number | null; onClose: () => void; onAdded: (balance: number) => void }) {
  const { request } = useSession();
  const amounts = offeredAmounts(wallet);
  const [amount, setAmount] = useState<number | null>(initialAmount !== null && amounts.includes(initialAmount) ? initialAmount : null);
  const [done, setDone] = useState<{ amount: number; balance: number } | null>(null);
  const flow = useCheckoutFlow(
    (ids) => verifyTopup(request, ids),
    (r) => {
      if (r.kind === 'added') {
        setDone({ amount: r.amount, balance: r.balance });
        onAdded(r.balance);
      }
    },
  );
  const noneLeft = wallet.topups_left_today <= 0;
  const full = amounts.length === 0;

  async function pay() {
    if (amount === null || noneLeft) return;
    const s = await flow.begin(() => startTopupCheckout(request, amount), amount, 'The amount did not match what you picked, so the checkout was not opened. Nothing was charged.');
    if (s && !s.ok) flow.setMessage(s.message);
  }

  const retry = flow.retryIds;
  return (
    <Screen>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        <AppText variant="title" weight={800} accessibilityRole="header" style={{ flex: 1 }}>
          Add money with Razorpay
        </AppText>
        <Pressable accessibilityRole="button" accessibilityLabel="Close" onPress={onClose} style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>
          <AppText weight={700} color={colors.navy}>
            Close
          </AppText>
        </Pressable>
      </View>
      <View style={{ backgroundColor: colors.butter, borderRadius: radii.sm, padding: 12, gap: 4 }} accessible accessibilityLabel={`${WALLET_LABEL} ${RAZORPAY_NOTICE}`}>
        <AppText weight={700}>{WALLET_LABEL}</AppText>
        <AppText>{RAZORPAY_NOTICE}</AppText>
      </View>
      {done ? (
        <>
          <Tile fill="sage" title={`Added ${rupees(done.amount)}`} subtitle={`The test wallet now has ${rupees(done.balance)}. Test payment, no real money moved.`} />
          <Button label="Done" onPress={onClose} />
        </>
      ) : (
        <>
          {noneLeft ? <AppText weight={600}>{"You can't add more test money today. Please try again tomorrow."}</AppText> : null}
          {full ? <AppText weight={600}>{`The test wallet is full (it holds at most ${rupees(wallet.max_balance)}), so there is nothing to add.`}</AppText> : null}
          {!full && !noneLeft ? (
            <>
              <AppText weight={700}>Choose an amount</AppText>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {amounts.map((a) => (
                  <Chip key={a} label={rupees(a)} selected={amount === a} onPress={() => setAmount(a)} />
                ))}
              </View>
            </>
          ) : null}
          {flow.message ? <Problem message={flow.message} busy={flow.busy === 'verifying'} retry={retry ? () => void flow.check(retry) : null} /> : null}
          <Button
            label={amount === null ? 'Choose an amount' : `Pay ${rupees(amount)} with Razorpay`}
            loading={flow.busy !== null}
            disabled={amount === null || flow.busy !== null || noneLeft || full}
            onPress={() => void pay()}
          />
          <AppText variant="caption" color={colors.muted}>
            {`${WALLET_LABEL} ${RAZORPAY_NOTICE}.`}
          </AppText>
        </>
      )}
      {flow.start ? <RazorpayCheckout key={flow.start.razorpay_order_id} start={flow.start} onEvent={flow.onEvent} /> : null}
    </Screen>
  );
}
