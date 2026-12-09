-- ════════════════════════════════════════════════════════════════════════════════════════
-- 0018 · Account deletion may remove the deleting user's own wallet ledger   (W8, D-104)
--
-- Why: account deletion commits the user's data FIRST and removes the login (which cascades the profile row) afterwards
-- (D-099). The ledger rows point at orders and payment attempts (deferred foreign keys), so they must go in the SAME
-- transaction as those, while the profile row still exists. 0017 only allowed a ledger delete once the profile row was gone.
--
-- The ledger stays append-only for everything else. A delete is allowed ONLY when the transaction has said, for that
-- exact user id, "I am deleting this account" (a transaction-local setting that vanishes at commit or rollback). Updates
-- and TRUNCATE stay refused. Only app/tools/account.py may set it (a test scans the source for that).
-- Additive: replaces one function. Local databases first; Supabase only after Saif approves.
-- ════════════════════════════════════════════════════════════════════════════════════════
create or replace function public.wallet_transactions_refuse_change() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'DELETE' and (
       not exists (select 1 from public.users where user_id = old.user_id)
       or current_setting('dawat.deleting_account', true) = old.user_id::text) then
    return old;
  end if;
  raise exception 'wallet refused: the ledger is append-only (%)', tg_op using errcode = 'check_violation';
end $$;
