"""Planted-bug runner for "Delete my account" (R2, Session 39, D-099).

    .venv\\Scripts\\python backend\\tests\\mutants_account_delete.py

Each mutant changes ONE thing in app code, runs test_account_delete.py with -x and expects a failure; the file is put
back and compared byte for byte. Local test database only; no network except the tests' own fake server."""

import sys

import mutants_chat_caps as base

base.TESTS = ["backend/tests/test_account_delete.py"]
T = "tools/account.py"
A = "auth_admin.py"
M = "api/me.py"
base.MUTANTS = [
    # the confirmation word
    ("confirm: any word accepted", T, "    if confirm != CONFIRM_WORD:\n        return", "    if False:\n        return"),
    ("confirm: case-insensitive", T, "if confirm != CONFIRM_WORD:", "if str(confirm).upper() != CONFIRM_WORD:"),
    ("confirm: surrounding spaces allowed", T, "if confirm != CONFIRM_WORD:", "if str(confirm).strip() != CONFIRM_WORD:"),
    ("confirm: a prefix is enough", T, "if confirm != CONFIRM_WORD:", "if not str(confirm).startswith(CONFIRM_WORD):"),
    ("demo accounts can be deleted", T, "    if row is not None and row[\"is_demo\"]:", "    if False:"),
    # scope: only this user's rows
    ("scope: ALL orders deleted", T, "conn.execute(\"delete from public.orders where user_id = %s\", (user_id,)).rowcount",
     "conn.execute(\"delete from public.orders where %s is not null\", (user_id,)).rowcount"),
    ("scope: ALL payment attempts deleted", T, "conn.execute(\"delete from public.payment_attempts where user_id = %s\", (user_id,)).rowcount",
     "conn.execute(\"delete from public.payment_attempts where %s is not null\", (user_id,)).rowcount"),
    ("scope: ALL profiles deleted", T, "conn.execute(\"delete from public.users where user_id = %s\", (user_id,)).rowcount",
     "conn.execute(\"delete from public.users where not is_demo and %s is not null\", (user_id,)).rowcount"),
    ("scope: the login call names another user", T, "login = admin.delete_user(user_id)", "login = admin.delete_user(uuid.uuid4())"),
    ("scope: the login call is made with the string id", T, "login = admin.delete_user(user_id)", "login = admin.delete_user(str(user_id))"),
    # what is deleted
    ("orders are not deleted", T, "                \"orders\": conn.execute(\"delete from public.orders where user_id = %s\", (user_id,)).rowcount,\n", "                \"orders\": 0,\n"),
    ("payment attempts are not deleted", T, "                \"payment_attempts\": conn.execute(\"delete from public.payment_attempts where user_id = %s\", (user_id,)).rowcount,\n", "                \"payment_attempts\": 0,\n"),
    ("the profile is not deleted", T, "                \"profile\": conn.execute(\"delete from public.users where user_id = %s\", (user_id,)).rowcount,\n", "                \"profile\": 0,\n"),
    ("the leftover check is gone", T, "            if left:                                       # a table the delete missed: refuse and roll everything back", "            if False:"),
    ("the leftover list forgets messages", T, "    \"messages\": \"select count(*) as n from public.messages m join public.conversations c using (conversation_id) where c.user_id = %s\",\n", ""),
    ("the leftover list forgets payment attempts", T, "    \"payment_attempts\": \"select count(*) as n from public.payment_attempts where user_id = %s\",\n", ""),
    ("the leftover count ignores the user", T, "\"select count(*) as n from public.conversations where user_id = %s\"", "\"select 0 * count(*) as n from public.conversations where user_id = %s\""),
    # a failure leaves nothing broken
    ("no savepoint: a login failure keeps the data deleted", T, "        with conn.transaction():                           # a savepoint inside the request's own transaction", "        if True:"),
    ("a login failure is ignored", T, "                raise _LoginNotDeleted from None", "                login = \"deleted\""),
    ("a login failure reported as deleted", T, "        return {\"status\": \"login_not_deleted\",", "        return {\"status\": \"deleted\", \"deleted\": {}, \"was\": \"login_not_deleted\","),
    ("the login is asked BEFORE the data goes", T, "            deleted = {\n                \"payment_attempts\"", "            admin.delete_user(user_id)\n            deleted = {\n                \"payment_attempts\""),
    ("no wait for a running chat turn", T, "            conn.execute(\"select pg_advisory_xact_lock(hashtextextended(%s, 46))\", (str(user_id),))", "            (lambda *a: None)(\"x\")"),
    ("a login that was already gone is a failure", A, "            if e.code == 404:\n                return \"not_found\"\n", ""),
    ("not_found counted as an error by the local admin", A, "return \"deleted\" if row else \"not_found\"", "return \"deleted\" if row else (_ for _ in ()).throw(AuthAdminError('x'))"),
    # the route
    ("route: extra fields allowed", M, "    model_config = ConfigDict(extra=\"forbid\")\n    confirm: StrictStr", "    confirm: StrictStr"),
    ("route: a non-string word is coerced", M, "    confirm: StrictStr", "    confirm: str"),
    ("route: 503 when not configured becomes a 500", M, "raise HTTPException(503,", "raise HTTPException(500,"),
    ("status map: login_not_deleted is a 500", "api/deps.py", "\"login_not_deleted\": 502", "\"login_not_deleted\": 500"),
    ("status map: demo_account is a 200", "api/deps.py", "\"demo_account\": 403", "\"demo_account\": 200"),
    # the Supabase call
    ("supabase: GET instead of DELETE", A, "method=\"DELETE\"", "method=\"GET\""),
    ("supabase: the wrong path", A, "/auth/v1/admin/users/{user_id}", "/auth/v1/users/{user_id}"),
    ("supabase: the key is not sent", A, "headers = {\"apikey\": self._key, \"Accept\": \"application/json\"}", "headers = {\"Accept\": \"application/json\"}"),
    ("supabase: sb_secret_ also sent as a bearer", A, "if self._key.startswith(\"eyJ\"):", "if True:"),
    ("supabase: a JWT key not sent as a bearer", A, "if self._key.startswith(\"eyJ\"):", "if False:"),
    ("supabase: any 2xx counts", A, "        if status != 200:\n", "        if False:\n"),
    ("supabase: the key is in the error text", A, "raise AuthAdminError(f\"Supabase Auth refused the delete (HTTP {e.code})\") from None", "raise AuthAdminError(f\"Supabase Auth refused the delete (HTTP {e.code}) key={self._key}\") from None"),
    ("supabase: no timeout", A, "urllib.request.urlopen(req, timeout=TIMEOUT_S)", "urllib.request.urlopen(req)"),
    ("supabase: a network error escapes unwrapped", A, "        except (urllib.error.URLError, TimeoutError, OSError) as e:\n            raise AuthAdminError(f\"could not reach Supabase Auth ({type(e).__name__})\") from None\n", ""),
    ("supabase: 500 treated as already gone", A, "            if e.code == 404:", "            if e.code in (404, 500):"),
    ("choice: the local login table is used outside dev mode", A, "    if devauth.enabled():\n        return LocalAuthAdmin(conn)", "    if True:\n        return LocalAuthAdmin(conn)"),
    ("choice: missing settings fall back to local", A, "        raise AuthAdminUnavailable(\"account deletion is not set up on this server\")", "        return LocalAuthAdmin(conn)"),
]

if __name__ == "__main__":
    sys.exit(base.main())
