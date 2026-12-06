"""GET /me: who am I? POST /me/name: confirm or change my name. GET /me/addresses: where can I get food delivered?
POST /me/delete: delete my account (R2, D-099). The user id (and the Google account name) come only from the verified
token (app.api.deps.current_user)."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictStr

from app.api.deps import Conn, CurrentUser, respond
from app.auth_admin import AuthAdmin, AuthAdminUnavailable, make_auth_admin
from app.tools.account import delete_account
from app.tools.users import confirm_name, list_addresses

router = APIRouter(tags=["users"])


class MeResponse(BaseModel):
    user_id: str
    display_name: str
    is_demo: bool
    name_confirmed: bool
    account_name: str | None      # the name Google gave us (from the verified token), for "Keep it, or change it?"
    sign_in: str | None = None    # "phone", "google" or "email" (from the verified token), None when the token doesn't say
    phone_masked: str | None = None   # "+91 ••••• 00001" when sign_in is "phone"; never the full number
    email_masked: str | None = None   # "a•••@gmail.com" when sign_in is "email"; never the full address


class NameBody(BaseModel):
    """`name` omitted or null = keep the Google account name (taken from the token, not from here)."""
    model_config = ConfigDict(extra="forbid")
    name: str | None = None


@router.get("/me", response_model=MeResponse)
def me(user: CurrentUser) -> dict:
    return {"user_id": str(user.user_id), "display_name": user.display_name, "is_demo": user.is_demo,
            "name_confirmed": user.name_confirmed, "account_name": user.account_name,
            "sign_in": user.sign_in, "phone_masked": user.phone_masked, "email_masked": user.email_masked}


@router.post("/me/name")
def set_my_name(body: NameBody, user: CurrentUser, conn: Conn):
    return respond(confirm_name(conn, user.user_id, user.account_name, body.name))


class DeleteBody(BaseModel):
    """The only thing the request carries is the typed word: never a user id."""
    model_config = ConfigDict(extra="forbid")
    confirm: StrictStr


def auth_admin(conn: Conn) -> AuthAdmin:
    try:
        return make_auth_admin(conn)
    except AuthAdminUnavailable:                # decided BEFORE anything is deleted
        raise HTTPException(503, "Deleting accounts isn't available right now. Nothing was deleted.") from None


def committer(conn: Conn):
    """The connection's own commit, called between the data deletion and the login deletion (D-099 amendment): the login
    call must not wait on our uncommitted rows. A dependency so tests, which never commit, can replace it."""
    return conn.commit


@router.post("/me/delete")
def delete_me(body: DeleteBody, user: CurrentUser, conn: Conn, admin: Annotated[AuthAdmin, Depends(auth_admin)],
              commit: Annotated[Callable[[], None], Depends(committer)]):
    """Delete the signed-in user's data, then their login. The user must type DELETE; the id comes only from the token."""
    return respond(delete_account(conn, user.user_id, body.confirm, admin, commit))


@router.get("/me/addresses")
def my_addresses(user: CurrentUser, conn: Conn):
    return respond(list_addresses(conn, user.user_id))
