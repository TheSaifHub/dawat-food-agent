"""The local dev login's routes (D-059), mounted ONLY when app.devauth.enabled() (see app/main.py).

    GET  /dev/auth/users        the seed users (is_demo: the ones chat_cli and the evals use) to sign in as
    POST /dev/auth/google       the fake Google user ("Continue with Google" in local mode): a local-only name and
                                email, the same user each time ({"new_user": true} makes a fresh one)
    POST /dev/auth/seed-user    {user_id} of a seed user → a token for that user
    GET  /dev/auth/phone/demo   the demo phone numbers and the fixed code (the app shows one as a hint)
    POST /dev/auth/phone/start  {phone}: "sends" a code (nothing is sent; only a demo number is accepted)
    POST /dev/auth/phone/verify {phone, code} → a token for the phone's account (the same account each time)
    POST /dev/auth/email/start  {email}: "sends" a code (nothing is emailed; any well-formed address is accepted)
    POST /dev/auth/email/verify {email, code}: a token for that address's account (the same account each time)

These play the part of Supabase Auth: they create the account and hand out the token. Every other route still takes
the user id only from a verified token. Each handler re-checks enabled() as well, so a router mounted by mistake
answers 404.
"""

import hmac
import json
import re
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from app import devauth
from app.api.deps import Conn
from app.auth import _email_claim

router = APIRouter(prefix="/dev/auth", tags=["dev"])


def _require_enabled() -> None:
    if not devauth.enabled():
        raise HTTPException(404, "Not Found")


class SeedUserBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: uuid.UUID


@router.get("/users")
def seed_users(conn: Conn):
    _require_enabled()
    rows = conn.execute("select user_id, display_name from public.users where is_demo order by display_name").fetchall()
    return {"users": [{"user_id": str(r["user_id"]), "display_name": r["display_name"]} for r in rows]}


# The fake Google user (D-064): what "Continue with Google" signs in as in local dev mode. A local-only name and email;
# it exists only in the local auth.users, created by this route, which exists only when the dev login is enabled.
FAKE_GOOGLE_NAME = "Local Tester"
FAKE_GOOGLE_EMAIL = "local.tester@dawat.local"
_FAKE_NS = uuid.UUID("5f1c3f0e-6b0a-4d63-9f6e-0d0a7a1d2b11")


class FakeGoogleBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_user: bool = False          # true: a brand-new fake user (to test the first-time "Confirm your name" again)


@router.post("/google")
def fake_google(conn: Conn, body: FakeGoogleBody | None = None):
    _require_enabled()
    fresh = bool(body and body.new_user)
    user_id = uuid.uuid4() if fresh else uuid.uuid5(_FAKE_NS, FAKE_GOOGLE_EMAIL)
    email = f"local.tester.{user_id.hex[:8]}@dawat.local" if fresh else FAKE_GOOGLE_EMAIL
    conn.execute("""insert into auth.users (id, email, raw_user_meta_data) values (%s, %s, %s)
                    on conflict (id) do nothing""",
                 (user_id, email, json.dumps({"dev_login": True, "full_name": FAKE_GOOGLE_NAME, "provider": "google"})))
    return devauth.issue_token(user_id, display_name=FAKE_GOOGLE_NAME, email=email, provider="google")


@router.post("/seed-user")
def seed_user(body: SeedUserBody, conn: Conn):
    _require_enabled()
    row = conn.execute("select u.display_name from public.users u join auth.users a on a.id = u.user_id "
                       "where u.user_id = %s and u.is_demo", (body.user_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "No such seed user.")
    return devauth.issue_token(body.user_id, display_name=row["display_name"])


# The fake mobile-number sign-in (D-088): what the phone option signs in as in local dev mode. Supabase's real "test phone
# numbers" work the same way (fixed numbers, a fixed code, no SMS), and that real check is Saif's, at deploy. These
# numbers are fictional and nothing is ever sent. A phone account has NO name: the name is asked for at first login.
DEMO_PHONES = ["+919000000001", "+919000000002", "+919000000003", "+919000000004"]
DEMO_CODE = "123456"
_PHONE_NS = uuid.UUID("9a4d2c1e-3b7f-4c58-8e21-6f0d5b7a9c13")
_E164_IN = re.compile(r"^\+91\d{10}$")


class PhoneStartBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str


class PhoneVerifyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str
    code: str


def _check_demo_phone(phone: str) -> None:
    if not _E164_IN.match(phone) or phone not in DEMO_PHONES:
        raise HTTPException(422, "Demo mode: only the demo numbers work. Use the number shown on this screen.")


@router.get("/phone/demo")
def phone_demo():
    _require_enabled()
    return {"numbers": DEMO_PHONES, "code": DEMO_CODE}


@router.post("/phone/start")
def phone_start(body: PhoneStartBody):
    _require_enabled()
    _check_demo_phone(body.phone)
    return {"status": "sent"}


@router.post("/phone/verify")
def phone_verify(body: PhoneVerifyBody, conn: Conn):
    _require_enabled()
    _check_demo_phone(body.phone)
    if not hmac.compare_digest(body.code.encode(), DEMO_CODE.encode()):
        raise HTTPException(400, "That code didn't work. Check it and try again.")
    user_id = uuid.uuid5(_PHONE_NS, body.phone)
    conn.execute("""insert into auth.users (id, raw_user_meta_data) values (%s, %s)
                    on conflict (id) do nothing""",
                 (user_id, json.dumps({"dev_login": True, "provider": "phone", "phone": body.phone})))
    return devauth.issue_token(user_id, phone=body.phone, provider="phone")


# The fake email-code sign-in (R1, Session 38): what the email option signs in as in local dev mode. The real thing is
# Supabase Auth emailing a 6-digit code (lib/emailAuth.ts); here nothing is ever emailed, any well-formed address is
# accepted, and the code is always the same. An email account has NO name: the name is asked for at first login. The token
# looks like Supabase's: an `email` claim, provider "email", no phone.
_EMAIL_NS = uuid.UUID("c3b8e5a2-71d4-4f06-9a1b-2e8f6d0c4b57")


class EmailStartBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str


class EmailVerifyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    code: str


def _check_email(email: str) -> str:
    tidy = _email_claim(email)
    if tidy is None:
        raise HTTPException(422, "That email address can't be used. Check it, or try a different one.")
    return tidy


@router.post("/email/start")
def email_start(body: EmailStartBody):
    _require_enabled()
    _check_email(body.email)
    return {"status": "sent"}


@router.post("/email/verify")
def email_verify(body: EmailVerifyBody, conn: Conn):
    _require_enabled()
    email = _check_email(body.email)
    if not hmac.compare_digest(body.code.encode(), DEMO_CODE.encode()):
        raise HTTPException(400, "That code didn't work. It may be wrong or expired. Check it, or send a new code.")
    # An address that already belongs to a local account (a seed user, the fake Google tester) signs in as THAT account, as
    # Supabase links an email to the account that has it; the local table keeps emails unique, so a second row would fail.
    row = conn.execute("select id from auth.users where lower(email) = %s", (email,)).fetchone()
    user_id = row["id"] if row else uuid.uuid5(_EMAIL_NS, email)
    if row is None:
        conn.execute("""insert into auth.users (id, email, raw_user_meta_data) values (%s, %s, %s)
                        on conflict (id) do nothing""",
                     (user_id, email, json.dumps({"dev_login": True, "provider": "email"})))
    return devauth.issue_token(user_id, email=email, provider="email")
