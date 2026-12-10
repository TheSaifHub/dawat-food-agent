import { View } from 'react-native';
import { AppText } from './AppText';
import { Button } from './Button';
import { Card, rupees } from './BillParts';
import { colors, radii } from '@/theme/tokens';
import { WALLET_LABEL, kindLabel, signedRupees, spokenRupees, whenLabel, type Txn, type WalletView } from '@/lib/wallet';

/**
 * The balance, exactly as the server sent it, on a navy tile (white text: 12.4:1). The label "Test wallet. No real money."
 * is always on it. `onAdd` shows the Add money button (secondary: white on navy, so it stays visible).
 */
export function WalletTile({ wallet, onAdd }: { wallet: Pick<WalletView, 'balance'>; onAdd?: () => void }) {
  return (
    <View style={{ backgroundColor: colors.navy, borderRadius: radii.lg, padding: 16, gap: 8 }} accessible={!onAdd} accessibilityLabel={`Test wallet balance: ${rupees(wallet.balance)}. ${WALLET_LABEL}`}>
      <AppText weight={700} color={colors.white}>
        Test wallet
      </AppText>
      <AppText variant="display" weight={800} color={colors.white}>
        {rupees(wallet.balance)}
      </AppText>
      <AppText variant="caption" color={colors.white}>
        {WALLET_LABEL}
      </AppText>
      {onAdd ? <Button label="Add money" accessibilityLabel="Add money to the test wallet" variant="secondary" onPress={onAdd} style={{ marginTop: 4 }} /> : null}
    </View>
  );
}

/** One ledger row: what it was, when, the signed amount (sign AND words, never colour alone) and the balance after it. */
export function TxnRow({ t }: { t: Txn }) {
  const when = whenLabel(t.created_at);
  const label = kindLabel(t.kind);
  return (
    <View
      style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 12, borderTopWidth: 1, borderTopColor: colors.surface, paddingTop: 10 }}
      accessible
      accessibilityLabel={`${label}, ${spokenRupees(t.amount)}${when ? `, ${when}` : ''}, balance after ${rupees(t.balance_after)}`}
    >
      <View style={{ flex: 1 }}>
        <AppText weight={600}>{label}</AppText>
        {when ? (
          <AppText variant="caption" color={colors.muted}>
            {when}
          </AppText>
        ) : null}
      </View>
      <View style={{ alignItems: 'flex-end' }}>
        <AppText weight={700}>{signedRupees(t.amount)}</AppText>
        <AppText variant="caption" color={colors.muted}>
          Balance {rupees(t.balance_after)}
        </AppText>
      </View>
    </View>
  );
}

/** The newest ledger rows, newest first (the server's order). An empty ledger says so. */
export function WalletHistory({ transactions }: { transactions: Txn[] }) {
  if (transactions.length === 0) return <AppText color={colors.muted}>No wallet activity yet.</AppText>;
  return (
    <Card>
      {transactions.map((t) => (
        <TxnRow key={t.txn_id} t={t} />
      ))}
    </Card>
  );
}
