"""Delete my account against TWO REAL connections (D-099 amendment, 2026-12-06).

The first real test on Supabase failed: the login's deletion (a second connection, made by Supabase Auth) cascades to
rows our own, still uncommitted transaction had deleted, so it waited for our locks until its 10 s timeout. The one-
connection tests hid this, because there the login "lived" inside the same transaction.

Here the request's connection is a real (non-autocommit) connection, and the "login service" deletes through a second,
separate connection with a short lock timeout, exactly like Supabase Auth. These tests COMMIT real rows into the local
test database, so each one cleans up after itself in a `finally` (local database only, D-052).

Planted-bug run: mutants_account_delete.py."""

import uuid

import psycopg
import pytest
from psycopg.rows import dict_row

from app import config
from app.auth_admin import AuthAdminError
from app.db import CONNECT_KWARGS
from app.tools.account import delete_account, leftovers
from app.tools.preferences import save_preference
from app.tools.users import ensure_user

LOCK_WAIT = "-c lock_timeout=1500 -c statement_timeout=30000"      # a short wait: a blocked login fails in 1.5 s, not 10


class SecondConnectionAdmin:
    """Like Supabase Auth: deletes auth.users on its OWN connection, which cascades to public.users and on to anything
    that hangs off it. A lock held by the request's uncommitted transaction makes it fail (as the real timeout did)."""

    def __init__(self):
        self.calls = []

    def delete_user(self, user_id):
        self.calls.append(user_id)
        try:
            with psycopg.connect(config.DATABASE_URL, autocommit=True, options=LOCK_WAIT, **CONNECT_KWARGS) as other:
                row = other.execute("delete from auth.users where id = %s returning id", (user_id,)).fetchone()
        except psycopg.errors.LockNotAvailable:
            raise AuthAdminError("could not reach Supabase Auth (TimeoutError)") from None
        return "deleted" if row else "not_found"


def connect(**kw):
    return psycopg.connect(config.DATABASE_URL, row_factory=dict_row, **kw)


@pytest.fixture
def committed_user(db_conn):
    """A real, COMMITTED account with a profile and a saved preference; removed again afterwards whatever happens."""
    uid = uuid.uuid4()
    with connect(autocommit=True) as c:
        c.execute("insert into auth.users (id) values (%s)", (uid,))
        assert ensure_user(c, uid, "Lock Test") is not None
        assert save_preference(c, uid, "diet", "vegetarian", source="settings")["status"] == "ok"
    try:
        yield uid
    finally:
        with connect(autocommit=True) as c:
            for sql in ("delete from public.user_preferences where user_id = %s", "delete from public.users where user_id = %s",
                        "delete from auth.users where id = %s"):
                c.execute(sql, (uid,))


def state(uid) -> dict:
    with connect(autocommit=True) as c:
        return {"login": c.execute("select count(*) as n from auth.users where id = %s", (uid,)).fetchone()["n"],
                "left": leftovers(c, uid)}


def test_with_the_data_committed_first_the_second_connection_can_delete_the_login(committed_user):
    admin = SecondConnectionAdmin()
    with connect() as conn:
        res = delete_account(conn, committed_user, "DELETE", admin, commit=conn.commit)
        conn.commit()
    assert res["status"] == "deleted" and admin.calls == [committed_user]
    assert state(committed_user) == {"login": 0, "left": {}}


def test_the_lock_is_real_without_the_commit_the_login_call_times_out_and_a_retry_then_works(committed_user):
    """The reproduction of the bug: no commit before the login call → the second connection waits on our uncommitted
    deletes and fails. Then the request ends (committing, as get_conn does), and the retry succeeds."""
    admin = SecondConnectionAdmin()
    with connect() as conn:
        res = delete_account(conn, committed_user, "DELETE", admin, commit=None)
        assert res["status"] == "login_not_deleted"                       # the lock made the login call fail
        conn.commit()                                                     # the request ends: the data deletion is kept
    assert state(committed_user) == {"login": 1, "left": {"users": 1}}    # data gone, profile and login remain
    with connect() as conn:
        retry = delete_account(conn, committed_user, "DELETE", admin, commit=conn.commit)
        conn.commit()
    assert retry["status"] == "deleted" and state(committed_user) == {"login": 0, "left": {}}


def test_a_failed_login_call_after_the_commit_leaves_the_data_gone_and_a_retry_succeeds(committed_user):
    class Down:
        def delete_user(self, user_id):
            raise AuthAdminError("could not reach Supabase Auth (URLError)")
    with connect() as conn:
        res = delete_account(conn, committed_user, "DELETE", Down(), commit=conn.commit)
        conn.commit()
    assert res["status"] == "login_not_deleted"
    assert state(committed_user) == {"login": 1, "left": {"users": 1}}
    with connect() as conn:
        assert delete_account(conn, committed_user, "DELETE", SecondConnectionAdmin(), commit=conn.commit)["status"] == "deleted"
        conn.commit()
    assert state(committed_user) == {"login": 0, "left": {}}


def test_an_account_with_only_a_login_left_is_deleted_by_a_retry(db_conn):
    uid = uuid.uuid4()
    with connect(autocommit=True) as c:
        c.execute("insert into auth.users (id) values (%s)", (uid,))
    try:
        with connect() as conn:
            res = delete_account(conn, uid, "DELETE", SecondConnectionAdmin(), commit=conn.commit)
            conn.commit()
        assert res["status"] == "deleted" and state(uid) == {"login": 0, "left": {}}
    finally:
        with connect(autocommit=True) as c:
            c.execute("delete from auth.users where id = %s", (uid,))
