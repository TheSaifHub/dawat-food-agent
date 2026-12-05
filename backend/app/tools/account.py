"""Delete my account (R2, Session 39): every row the user owns, then their login. Destructive, so strict.

The user id comes only from the verified token. Nothing here takes an id from a request body.

What goes, in this order (the foreign keys decide it): the user's payment attempts, then their orders (which take their
items and status events with them), then the profile row, which takes everything else by cascade: addresses, saved
preferences, carts and their items, conversations with their messages and agent traces, and the per-user daily chat
usage. The shared (global) daily chat counter holds no user id and stays.

All of it happens in ONE transaction with the login's deletion at the end. If anything fails, even the login call, the
work is rolled back and the account is exactly as it was (the user can try again). The deferred constraint checks are
forced to run before the login is deleted, so a failure at commit time cannot come after it.

Accepted risk (D-099): deleting and signing up again gives a fresh daily chat allowance; the global daily cap still
protects the model quota.
"""

import logging
import uuid

from psycopg import Connection

from app.auth_admin import AuthAdmin, AuthAdminError

log = logging.getLogger("dawat.account")

CONFIRM_WORD = "DELETE"

# Every table that can hold a user's rows, and how to count what is left for them. The post-check refuses to finish
# (and rolls back) if any row remains. A test scans the schema and fails if a table with a user_id column, or one that
# hangs off such a table, is missing from this list.
USER_TABLES = {
    "payment_attempts": "select count(*) as n from public.payment_attempts where user_id = %s",
    "orders": "select count(*) as n from public.orders where user_id = %s",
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


class _LoginNotDeleted(Exception):
    pass


def leftovers(conn: Connection, user_id: uuid.UUID) -> dict[str, int]:
    """Rows still belonging to this user, by table (only the non-empty ones)."""
    found = {t: conn.execute(sql, (user_id,)).fetchone()["n"] for t, sql in USER_TABLES.items()}
    return {t: n for t, n in found.items() if n}


def delete_account(conn: Connection, user_id: uuid.UUID, confirm: object, admin: AuthAdmin) -> dict:
    """Delete the user's data and login. Returns {"status": ...}; the caller turns it into HTTP.

    "deleted"            everything is gone (`deleted` has the counts)
    "invalid_input"      the confirm word is not exactly DELETE; nothing was touched
    "demo_account"       the fictional seed accounts can't be deleted; nothing was touched
    "login_not_deleted"  the login could not be removed; NOTHING was deleted (rolled back)
    Raises only for a bug or a database failure; the caller's transaction then rolls back."""
    if confirm != CONFIRM_WORD:
        return {"status": "invalid_input", "message": f"Type {CONFIRM_WORD} to confirm."}
    row = conn.execute("select is_demo from public.users where user_id = %s", (user_id,)).fetchone()
    if row is not None and row["is_demo"]:
        return {"status": "demo_account", "message": "This is a shared demo account and can't be deleted."}

    try:
        with conn.transaction():                           # a savepoint inside the request's own transaction
            # waits for a chat turn that is running for this user (the same key as store.user_turn_lock)
            conn.execute("select pg_advisory_xact_lock(hashtextextended(%s, 46))", (str(user_id),))
            deleted = {
                "payment_attempts": conn.execute("delete from public.payment_attempts where user_id = %s", (user_id,)).rowcount,
                "orders": conn.execute("delete from public.orders where user_id = %s", (user_id,)).rowcount,
                "profile": conn.execute("delete from public.users where user_id = %s", (user_id,)).rowcount,
            }
            conn.execute("set constraints all immediate")  # run the deferred order-total checks NOW, before the login goes
            left = leftovers(conn, user_id)
            if left:                                       # a table the delete missed: refuse and roll everything back
                raise RuntimeError(f"account delete left rows behind: {left}")
            try:
                login = admin.delete_user(user_id)
            except AuthAdminError as e:
                log.error("account delete: the login was not deleted (%s)", e)
                raise _LoginNotDeleted from None
            deleted["login"] = 1 if login == "deleted" else 0
    except _LoginNotDeleted:
        return {"status": "login_not_deleted",
                "message": "We couldn't finish deleting your account, and nothing was deleted. Please try again in a minute."}
    return {"status": "deleted", "deleted": deleted}
