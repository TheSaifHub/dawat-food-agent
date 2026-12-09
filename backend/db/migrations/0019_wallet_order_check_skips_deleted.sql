-- ════════════════════════════════════════════════════════════════════════════════════════
-- 0019 · The wallet-order debit check ignores an order that no longer exists   (W8, D-104)
--
-- The check from 0017 ("a paid wallet order has its ledger debit") runs at commit time for every order inserted or updated in
-- the transaction. When account deletion removes the order AND its ledger rows in that same transaction, the queued check
-- would still look for a debit for an order that is gone and refuse the delete. An order that does not exist needs no debit.
-- Everything else is unchanged: a wallet order that still exists and is paid or refunded without its debit is still refused.
-- Additive: replaces one function. Local databases first; Supabase only after Saif approves.
-- ════════════════════════════════════════════════════════════════════════════════════════
create or replace function public.orders_wallet_needs_debit() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.payment_method = 'wallet' and new.payment_status in ('paid', 'refunded')
     and exists (select 1 from public.orders where order_id = new.order_id)
     and not exists (
       select 1 from public.wallet_transactions
       where user_id = new.user_id and kind = 'order_payment' and checkout_id = new.checkout_id) then
    raise exception 'order refused: wallet order % has no ledger debit', new.order_id using errcode = 'check_violation';
  end if;
  return null;
end $$;
