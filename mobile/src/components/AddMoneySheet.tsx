import { useRef, useState } from 'react';
import { Modal, Pressable, View } from 'react-native';
import { Screen } from './Screen';
import { AppText } from './AppText';
import { Button } from './Button';
import { Chip } from './Chip';
import { Tile } from './Tile';
import { InstrumentPicker, firstOf } from './InstrumentPicker';
import { rupees } from './BillParts';
import { haptic } from '@/lib/haptics';
import { useSession } from '@/lib/session';
import { TEST_NOTICE } from '@/lib/payments';
import { INSTRUMENTS, payTopup, startTopup, type Instrument, type Method } from '@/lib/cardPayments';
import { WALLET_LABEL, offeredAmounts, type WalletView } from '@/lib/wallet';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';

type Done = { amount: number; balance: number };

/**
 * "Add money" (W3 on the phone). A sheet over the current screen. The amount is one of a few FIXED choices (no typing),
 * the instrument one of the fixed test values; the app sends {amount} to start and nothing but the gateway's three values
 * to verify, and shows the balance the SERVER answers with. Nothing is "added" until the server says so.
 * `initialAmount` pre-selects a suggested amount (the pay flow's shortfall); it only helps if it is one of the offered choices.
 */
export function AddMoneySheet({ visible, wallet, onClose, onAdded, initialAmount = null }: { visible: boolean; wallet: WalletView; onClose: () => void; onAdded: (balance: number) => void; initialAmount?: number | null }) {
  return (
    // A Modal that is not visible renders none of its children, so the body below starts fresh (no old amount, message or result) every time it opens.
    <Modal visible={visible} animationType="slide" onRequestClose={onClose} accessibilityViewIsModal statusBarTranslucent navigationBarTranslucent>
      <SheetBody wallet={wallet} onClose={onClose} onAdded={onAdded} initialAmount={initialAmount} />
    </Modal>
  );
}

function SheetBody({ wallet, onClose, onAdded, initialAmount }: { wallet: WalletView; onClose: () => void; onAdded: (balance: number) => void; initialAmount: number | null }) {
  const { request } = useSession();
  const amounts = offeredAmounts(wallet);
  const [amount, setAmount] = useState<number | null>(initialAmount !== null && amounts.includes(initialAmount) ? initialAmount : null);
  const [method, setMethod] = useState<Method>('card');
  const [picked, setPicked] = useState<Instrument>(INSTRUMENTS[0]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  const inFlight = useRef(false);

  const noneLeft = wallet.topups_left_today <= 0;
  const full = amounts.length === 0;

  async function add() {
    if (amount === null || busy || inFlight.current || noneLeft) return; // one request at a time
    inFlight.current = true;
    setBusy(true);
    setMessage(null);
    const s = await startTopup(request, amount);
    if (!s.ok) {
      inFlight.current = false;
      setBusy(false);
      haptic('failure');
      setMessage(s.message);
      return;
    }
    const r = await payTopup(request, s.start, picked);
    inFlight.current = false;
    setBusy(false);
    if (r.kind === 'added') {
      haptic('success');
      setDone({ amount: r.amount, balance: r.balance });
      onAdded(r.balance);
    } else {
      haptic('failure');
      setMessage(r.message);
    }
  }

  return (
    <Screen>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        <AppText variant="title" weight={800} accessibilityRole="header" style={{ flex: 1 }}>
          Add money
        </AppText>
        <Pressable accessibilityRole="button" accessibilityLabel="Close" onPress={onClose} style={{ minHeight: MIN_TARGET, minWidth: MIN_TARGET, justifyContent: 'center', alignItems: 'center' }}>
          <AppText weight={700} color={colors.navy}>
            Close
          </AppText>
        </Pressable>
      </View>
      <View style={{ backgroundColor: colors.butter, borderRadius: radii.sm, padding: 12, gap: 4 }} accessible accessibilityLabel={`${WALLET_LABEL} ${TEST_NOTICE}`}>
        <AppText weight={700}>{WALLET_LABEL}</AppText>
        <AppText>{TEST_NOTICE}</AppText>
      </View>

      {done ? (
        <>
          <Tile fill="sage" title={`Added ${rupees(done.amount)}`} subtitle={`The test wallet now has ${rupees(done.balance)}. Test money: no real money moved.`} />
          <Button label="Done" onPress={onClose} />
        </>
      ) : (
        <>
          <AppText variant="caption" color={colors.muted}>
            {`${wallet.topups_left_today} of ${wallet.topups_per_day} top-ups left today · the wallet holds at most ${rupees(wallet.max_balance)}`}
          </AppText>
          {noneLeft ? <AppText weight={600}>{`You have used all ${wallet.topups_per_day} top-ups for today. Try again tomorrow.`}</AppText> : null}
          {full ? <AppText weight={600}>{`The test wallet is full (it holds at most ${rupees(wallet.max_balance)}), so there is nothing to add.`}</AppText> : null}
          {!full ? (
            <>
              <AppText weight={700}>Choose an amount</AppText>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {amounts.map((a) => (
                  <Chip key={a} label={rupees(a)} selected={amount === a} onPress={() => setAmount(a)} />
                ))}
              </View>
            </>
          ) : null}
          <InstrumentPicker method={method} picked={picked} onMethod={(m) => { setMethod(m); setPicked(firstOf(m)); }} onPick={setPicked} />
          {message ? (
            <View style={{ backgroundColor: colors.coralTint, borderRadius: radii.sm, padding: 12 }} accessibilityLiveRegion="polite">
              <AppText weight={600}>{message}</AppText>
            </View>
          ) : null}
          <Button label={amount === null ? 'Add money' : `Add ${rupees(amount)}`} loading={busy} disabled={amount === null || busy || noneLeft || full} onPress={() => void add()} />
          <AppText variant="caption" color={colors.muted}>
            {`${WALLET_LABEL} ${TEST_NOTICE}`}
          </AppText>
        </>
      )}
    </Screen>
  );
}
