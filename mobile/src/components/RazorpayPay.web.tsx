// The web app stays wallet-only (v1.1 feature 6, D-116; V1_1_PLAN 3.6). Metro picks this file for the web bundle instead of
// RazorpayPay.tsx, so no Razorpay code, address or route reaches the web build (check:release fails if any does).
// Same exports and props as RazorpayPay.tsx; both render nothing.

import type { PaidOrder } from '@/lib/payments';
import type { WalletView } from '@/lib/wallet';

type CartProps = {
  offered: unknown;
  cartId: string;
  amountRupees: number;
  disabled: boolean;
  onBusy: (busy: boolean) => void;
  onPaid: (orders: PaidOrder[], total: number) => void;
  onRefund: (message: string) => void;
};

export function RazorpayCartPay(_props: CartProps): null {
  return null;
}

export function RazorpayAddMoney(_props: { wallet: WalletView; initialAmount?: number | null; onAdded: (balance: number) => void }): null {
  return null;
}
