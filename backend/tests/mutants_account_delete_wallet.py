"""Planted-bug runner for the wallet part of "Delete my account" (W8, D-104).

    .venv\\Scripts\\python backend\\tests\\mutants_account_delete_wallet.py

Reuses the runner of mutants_chat_caps: each mutant changes ONE thing in app code, runs the account-delete tests (plus the one
committed-path wallet test) with -x and expects a failure; the file is put back and compared byte for byte. Local test DB only.
The database-function mutants (migrations 0018/0019) are in mutants_account_delete_wallet_db.py."""

import sys

import mutants_chat_caps as base

base.TESTS = ["backend/tests/test_account_delete.py", "backend/tests/test_account_delete_locks.py",
              "backend/tests/test_wallet_concurrency.py::test_deleting_an_account_with_a_wallet_commits_cleanly_and_leaves_no_allowance_behind"]
T = "tools/account.py"
LEDGER = '    "delete from public.wallet_transactions where user_id = %s",     # first: its rows point at orders and payment attempts (W8)\n'
base.MUTANTS = [
    ("the ledger is not deleted", T, LEDGER, '    "select 1 where %s is null",\n'),
    ("the top-ups are not deleted", T, '    "delete from public.wallet_topups where user_id = %s",\n', '    "select 1 where %s is null",\n'),
    ("the wallet lock row is not deleted", T, '    "delete from public.wallets where user_id = %s",\n', '    "select 1 where %s is null",\n'),
    ("scope: ALL ledger rows (the database refuses; the delete must not pass)", T, LEDGER, '    "delete from public.wallet_transactions where %s is not null",\n'),
    ("scope: ALL top-ups deleted", T, '    "delete from public.wallet_topups where user_id = %s",\n', '    "delete from public.wallet_topups where %s is not null",\n'),
    ("scope: ALL wallet lock rows deleted", T, '    "delete from public.wallets where user_id = %s",\n', '    "delete from public.wallets where %s is not null",\n'),
    ("the allowance is never set", T, "        conn.execute(\"select set_config('dawat.deleting_account', %s, true)\", (str(user_id),))\n", ""),
    ("the allowance names another user", T, "(str(user_id),))\n        counts", "(str(uuid.uuid4()),))\n        counts"),
    ("the allowance lasts the whole session, not the transaction", T, "'dawat.deleting_account', %s, true)", "'dawat.deleting_account', %s, false)"),
    ("the leftover list forgets the ledger", T, '    "wallet_transactions": "select count(*) as n from public.wallet_transactions where user_id = %s",\n', ""),
    ("the leftover list forgets the top-ups", T, '    "wallet_topups": "select count(*) as n from public.wallet_topups where user_id = %s",\n', ""),
    ("the leftover list forgets the lock row", T, '    "wallets": "select count(*) as n from public.wallets where user_id = %s",\n', ""),
    ("the leftover count for the ledger ignores the user", T, '"select count(*) as n from public.wallet_transactions where user_id = %s"', '"select 0 * count(*) as n from public.wallet_transactions where user_id = %s"'),
    ("the delete counts are read from the wrong delete (orders count wrong)", T, 'counts["orders"]', 'counts["carts"]'),
    ("a missing delete line reports a count of 0 (EQUIVALENT: the foreign keys already refuse the carts delete first)", T, 'counts["orders"]', 'counts.get("orders", 0)'),
]

if __name__ == "__main__":
    sys.exit(base.main())
