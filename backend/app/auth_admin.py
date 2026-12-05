"""Deleting a user's LOGIN (R2, Session 39). The one place the Supabase secret key is used.

Supabase Auth's admin API: `DELETE {SUPABASE_URL}/auth/v1/admin/users/{id}` (a hard delete when the body is empty; 200 with
`{}`, or 404 `user_not_found` when the user is already gone). The secret key goes in the `apikey` header; a legacy JWT
service key (starts with "eyJ") also goes in `Authorization: Bearer`, because the new `sb_secret_...` keys are not JWTs
and must not be sent as a bearer token (Supabase docs, checked 2026-12-05).

The key is read once from the environment, is never put in a log line, an error message, a response or a trace, and
never leaves this module. In local dev mode (the five locks of D-059) there is no Supabase: the "login" is a row in the
local `auth.users`, removed in the same transaction.
"""

import logging
import urllib.error
import urllib.request
import uuid
from typing import Protocol

from psycopg import Connection

from app import config, devauth

log = logging.getLogger("dawat.auth_admin")
TIMEOUT_S = 10


class AuthAdminError(Exception):
    """The login could not be deleted. The message is safe to log and never contains the key."""


class AuthAdminUnavailable(AuthAdminError):
    """Deleting logins is not set up on this server (no URL or key). Raised before anything is deleted."""


class AuthAdmin(Protocol):
    def delete_user(self, user_id: uuid.UUID) -> str:
        """"deleted", or "not_found" when the login was already gone. Raises AuthAdminError on any other outcome."""


class SupabaseAuthAdmin:
    def __init__(self, url: str, secret_key: str):
        self._url = url.rstrip("/")
        self._key = secret_key

    def delete_user(self, user_id: uuid.UUID) -> str:
        headers = {"apikey": self._key, "Accept": "application/json"}
        if self._key.startswith("eyJ"):                       # a legacy JWT service key; sb_secret_ keys are not JWTs
            headers["Authorization"] = f"Bearer {self._key}"
        req = urllib.request.Request(f"{self._url}/auth/v1/admin/users/{user_id}", method="DELETE", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:     # noqa: S310 (a URL from our own config)
                status = resp.status
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "not_found"
            raise AuthAdminError(f"Supabase Auth refused the delete (HTTP {e.code})") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise AuthAdminError(f"could not reach Supabase Auth ({type(e).__name__})") from None
        if status != 200:
            raise AuthAdminError(f"Supabase Auth answered the delete with HTTP {status}")
        return "deleted"


class LocalAuthAdmin:
    """Local dev mode only: the 'login' is a row in the local auth.users, deleted on the request's own connection so it
    commits or rolls back together with the user's data."""

    def __init__(self, conn: Connection):
        self._conn = conn

    def delete_user(self, user_id: uuid.UUID) -> str:
        row = self._conn.execute("delete from auth.users where id = %s returning id", (user_id,)).fetchone()
        return "deleted" if row else "not_found"


def make_auth_admin(conn: Connection) -> AuthAdmin:
    """Local dev mode: the local login table. Otherwise Supabase, which needs the URL and the secret key."""
    if devauth.enabled():
        return LocalAuthAdmin(conn)
    if not config.SUPABASE_URL or not config.SUPABASE_SECRET_KEY:
        raise AuthAdminUnavailable("account deletion is not set up on this server")
    return SupabaseAuthAdmin(config.SUPABASE_URL, config.SUPABASE_SECRET_KEY)
