"""Planted bugs in the DATABASE functions behind W8 (migrations 0018 and 0019), local TEST database only.

    .venv\\Scripts\\python backend\\tests\\mutants_account_delete_wallet_db.py

Each mutant replaces ONE function in dawat_test with a broken copy, runs the tests, and ALWAYS restores the real function by
re-running the migration's own SQL (compared by the function's stored source). It refuses to run anywhere but the local test DB."""

import re
import subprocess
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.localdb import require_test_dsn  # noqa: E402

MIG = ROOT / "backend" / "db" / "migrations"
TESTS = ["backend/tests/test_account_delete.py", "backend/tests/test_wallet_schema.py",
         "backend/tests/test_wallet_concurrency.py::test_deleting_an_account_with_a_wallet_commits_cleanly_and_leaves_no_allowance_behind"]
F18, F19 = MIG / "0018_wallet_account_delete.sql", MIG / "0019_wallet_order_check_skips_deleted.sql"
# (name, migration file holding the real function, old text, new text)
MUTANTS = [
    ("any account-delete setting value unlocks every user's ledger", F18, "or current_setting('dawat.deleting_account', true) = old.user_id::text)", "or current_setting('dawat.deleting_account', true) <> '')"),
    ("the allowance also lets UPDATE through", F18, "if tg_op = 'DELETE' and (", "if (tg_op in ('DELETE', 'UPDATE')) and ("),
    ("the allowance also lets TRUNCATE through", F18, "if tg_op = 'DELETE' and (", "if (tg_op in ('DELETE', 'TRUNCATE')) and ("),
    ("the old rule (profile row gone) no longer works", F18, "not exists (select 1 from public.users where user_id = old.user_id)\n       or ", ""),
    ("the allowance is ignored (0017 behaviour: a delete is refused while the profile row exists)", F18, "or current_setting('dawat.deleting_account', true) = old.user_id::text)", "or false)"),
    ("a deleted wallet order still demands its debit (0019 undone)", F19, "     and exists (select 1 from public.orders where order_id = new.order_id)\n", ""),
    ("an existing wallet order no longer needs its debit", F19, "     and not exists (\n", "     and exists (\n"),
]


def function_sql(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return text[text.index("create or replace function"):]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    dsn = require_test_dsn()                                         # refuses anything but the local test database
    missed = []
    with psycopg.connect(dsn, autocommit=True) as c:
        assert c.execute("select count(*) from public.wallet_transactions").fetchone()[0] == 0, "the test ledger must be empty first"
        try:
            for name, path, old, new in MUTANTS:
                real = function_sql(path)
                if real.count(old) != 1:
                    print(f"NOT APPLIED ({real.count(old)} matches) {name}")
                    missed.append(name)
                    continue
                c.execute(real.replace(old, new))
                try:
                    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=ROOT,
                                       capture_output=True, text=True, encoding="utf-8", errors="replace")
                finally:
                    c.execute(real)                                    # always put the real function back
                tail = ((r.stdout or "").strip().splitlines() or [""])[-1]
                print(f"{'caught' if r.returncode else 'MISSED'} {name}   [{tail}]", flush=True)
                if not r.returncode:
                    missed.append(name)
        finally:
            for path in (F18, F19):                                    # belt and braces: the real functions are back
                c.execute(function_sql(path))
    print(f"\n{len(MUTANTS) - len(missed)} of {len(MUTANTS)} caught; missed or not applied: {missed or 'none'}")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
