"""Delete my account (R2, Session 39): every row the user owns, then their login. Destructive, so strict.

The user id comes only from the verified token. Nothing here takes an id from a request body.

What goes, in this order (the foreign keys decide it): the user's wallet (ledger, top-ups, lock row; any test money
left is forfeited, W8), their payment attempts, then their orders (which take their
items, status events and dish ratings with them, so the dishes' averages change at once), then carts (with their items), conversations (with messages and agent traces),
addresses, saved preferences and the per-user daily chat usage. The profile row (public.users) is NOT deleted here:
Supabase Auth removes it when the login goes (ON DELETE CASCADE from auth.users). The shared (global) daily chat
counter holds no user id and stays.

Data first, login last, safe to retry (D-099 amendment, 2026-12-06). The data is deleted in one transaction and
COMMITTED, and only then is the login deleted. Deleting the login while our own transaction still held the profile row
made Supabase Auth wait for our lock until its 10 s timeout (the first real test), so the old "everything in one
transaction, roll back if the login fails" cannot work against real Supabase. If the login call fails, the data is
already gone and the profile row remains; the user simply retries, and a retry on an account with no data left works.
The deferred constraint checks are forced to run before the commit.

Accepted risk (D-099): deleting and signing up again gives a fresh daily chat allowance; the global daily cap still
protects the model quota.
"""

import logging
import re
import uuid

from psycopg import Connection

from app.auth_admin import AuthAdmin, AuthAdminError

log = logging.getLogger("dawat.account")

CONFIRM_WORD = "DELETE"

# Every table that can hold a user's rows, and how to count what is left for them. The post-check refuses to finish
# (and rolls back) if any row remains. A test scans the schema and fails if a table with a user_id column, or one that
# hangs off such a table, is missing from this list.
USER_TABLES = {
    "wallet_transactions": "select count(*) as n from public.wallet_transactions where user_id = %s",
    "wallet_topups": "select count(*) as n from public.wallet_topups where user_id = %s",
    "wallets": "select count(*) as n from public.wallets where user_id = %s",
    "payment_attempts": "select count(*) as n from public.payment_attempts where user_id = %s",
    "orders": "select count(*) as n from public.orders where user_id = %s",
    "dish_ratings": "select count(*) as n from public.dish_ratings where user_id = %s",
    "order_items": "select count(*) as n from public.order_items i join public.orders o using (order_id) where o.user_id = %s",
    "order_status_events": "select count(*) as n from public.order_status_events e join public.orders o using (order_id) where o.user_id = %s",
    "cart_items": "select count(*) as n from public.cart_items i join public.carts c using (cart_id) where c.user_id = %s",
    "carts": "select count(*) as n from public.carts where user_id = %s",
    "addresses": "select count(*) as n from public.addresses where user_id = %s",
    "user_preferences": "select count(*) as n from public.user_preferences where user_id = %s",
    "agent_traces": "select count(*) as n from public.agent_traces t join public.conversations c using (conversation_id) where c.user_id = %s",
    "messages": "select count(*) as n from public.messages m join public.conversations c using (conversation_id) where c.user_id = %s",
    "conversations": "select count(*) as n from public.conversations where user_id = %s",
    "chat_user_daily_usage": "select count(*) as n from public.chat_user_daily_usage where user_id = %s",
    "users": "select count(*) as n from public.users where user_id = %s",
}

# Tables a deploy can be ahead of: not counted while their migration isn't applied, so deleting an account keeps working.
NEW_TABLES = ("dish_ratings",)                               # migration 0020


def leftovers(conn: Connection, user_id: uuid.UUID) -> dict[str, int]:
    """Rows still belonging to this user, by table (only the non-empty ones)."""
    absent = {t for t in NEW_TABLES if conn.execute("select to_regclass(%s) is null as gone", (f"public.{t}",)).fetchone()["gone"]}
    found = {t: conn.execute(sql, (user_id,)).fetchone()["n"] for t, sql in USER_TABLES.items() if t not in absent}
    return {t: n for t, n in found.items() if n}


# Deleted in this order, inside one transaction. `users` is deliberately absent: the login's deletion removes it.
_DELETES = (
    "delete from public.wallet_transactions where user_id = %s",     # first: its rows point at orders and payment attempts (W8)
    "delete from public.wallet_topups where user_id = %s",
    "delete from public.wallets where user_id = %s",
    "delete from public.payment_attempts where user_id = %s",
    "delete from public.orders where user_id = %s",
    "delete from public.carts where user_id = %s",
    "delete from public.conversations where user_id = %s",
    "delete from public.addresses where user_id = %s",
    "delete from public.user_preferences where user_id = %s",
    "delete from public.chat_user_daily_usage where user_id = %s",
)


def _table_of(sql: str) -> str:
    """The table a delete statement names (the counts are reported by table, not by position)."""
    found = re.search(r"delete from public\.(\w+)", sql)
    return found.group(1) if found else sql


def delete_account(conn: Connection, user_id: uuid.UUID, confirm: object, admin: AuthAdmin, commit=None) -> dict:
    """Delete the user's data, then their login. Returns {"status": ...}; the caller turns it into HTTP.

    `commit`: called once the data deletion is done and checked, BEFORE the login is deleted (the route passes the
    connection's own commit). Tests that run inside a never-committed transaction leave it None.

    "deleted"            everything is gone (`deleted` has the counts)
    "invalid_input"      the confirm word is not exactly DELETE; nothing was touched
    "demo_account"       the fictional seed accounts can't be deleted; nothing was touched
    "login_not_deleted"  the data is deleted but the login could not be removed; the user retries
    Raises only for a bug or a database failure; the caller's transaction then rolls back (nothing is committed yet)."""
    if confirm != CONFIRM_WORD:
        return {"status": "invalid_input", "message": f"Type {CONFIRM_WORD} to confirm."}
    row = conn.execute("select is_demo from public.users where user_id = %s", (user_id,)).fetchone()
    if row is not None and row["is_demo"]:
        return {"status": "demo_account", "message": "This is a shared demo account and can't be deleted."}

    with conn.transaction():                               # a savepoint inside the request's own transaction
        # waits for a chat turn that is running for this user (the same key as store.user_turn_lock)
        conn.execute("select pg_advisory_xact_lock(hashtextextended(%s, 46))", (str(user_id),))
        had_profile = row is not None
        # The ledger is append-only; the database lets THIS user's rows go only when this transaction says so, for this id (0018).
        conn.execute("select set_config('dawat.deleting_account', %s, true)", (str(user_id),))
        counts = {_table_of(sql): conn.execute(sql, (user_id,)).rowcount for sql in _DELETES}
        deleted = {"payment_attempts": counts["payment_attempts"], "orders": counts["orders"], "profile": 0, "login": 0}
        conn.execute("set constraints all immediate")      # run the deferred order-total checks NOW, before the commit
        left = {t: n for t, n in leftovers(conn, user_id).items() if t != "users"}
        if left:                                           # a table the delete missed: refuse and roll everything back
            raise RuntimeError(f"account delete left rows behind: {left}")
    if commit is not None:
        commit()                                           # the data is gone for good, and our locks are released

    try:
        login = admin.delete_user(user_id)
    except AuthAdminError as e:
        log.error("account delete: the data is deleted but the login was not (%s)", e)
        return {"status": "login_not_deleted",
                "message": "Your data has been deleted, but we couldn't finish removing your login. Please try again in a minute."}
    deleted["login"] = 1 if login == "deleted" else 0
    # The login's deletion removes the profile row by cascade; if the login was already gone, remove the row ourselves.
    conn.execute("delete from public.users where user_id = %s", (user_id,))
    deleted["profile"] = 1 if had_profile else 0
    left = leftovers(conn, user_id)
    if left:
        raise RuntimeError(f"account delete left rows behind: {left}")
    return {"status": "deleted", "deleted": deleted}
