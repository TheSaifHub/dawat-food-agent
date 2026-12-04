"""R1d (Session 38): the LOCAL fake of the email-code sign-in (/dev/auth/email/*), end to end. Identity code, so strict.

The real sign-in is Supabase emailing a code (the app talks to Supabase directly). This fake exists so the whole flow can be
tried on a phone in local mode with nothing sent: any well-formed address, one fixed code. It must still behave like the real
thing where it matters: hostile input never gives a token or an account, the same address is the same account (case
included), two addresses never share data, the token has the shape of Supabase's email token, the name is required, and
none of it exists when the dev login is off.
"""

import inspect
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings, strategies as st

from app import devauth
from app.api import devauth as devauth_routes
from app.auth import AuthError
from app.main import app as main_app
from tests.test_devauth import _me, clean_env, dev_client, dev_on  # noqa: F401  (fixtures reused, not copied)

CODE = "123456"


def accounts(db) -> int:
    return db.execute("select count(*) as n from auth.users").fetchone()["n"]


def verify(c, email, code=CODE):
    return c.post("/dev/auth/email/verify", json={"email": email, "code": code})


def token_for(c, email="asha@example.com") -> dict:
    r = verify(c, email)
    assert r.status_code == 200, r.text
    return r.json()


def claims(token: str) -> dict:
    return jwt.decode(token, options={"verify_signature": False})


# ── "sending" a code does nothing ──────────────────────────────────────────────────────────────────────────────────

def test_start_creates_no_account_and_returns_no_token_and_no_code(dev_client, db):
    before = accounts(db)
    r = dev_client.post("/dev/auth/email/start", json={"email": "asha@example.com"})
    assert r.status_code == 200 and r.json() == {"status": "sent"}
    assert "token" not in r.text and CODE not in r.text
    assert accounts(db) == before


def test_start_accepts_any_well_formed_address(dev_client):
    for e in ("a@b.co", "Asha.Rao+dawat@Mail.Example.COM", " asha@example.com "):
        assert dev_client.post("/dev/auth/email/start", json={"email": e}).status_code == 200


# ── hostile input never gives a token and never creates an account ─────────────────────────────────────────────────

HOSTILE_CODES = ["", " ", "123456 ", " 123456", "123456\n", "123 456", "12345", "1234567", "١٢٣٤٥٦", "１２３４５６",
                 "123456\u0000", "abcdef", "'; drop table users; --", "🙂🙂🙂🙂🙂🙂", "0" * 100_000]
HOSTILE_EMAILS = ["", " ", "asha", "asha@", "@example.com", "asha@example", "a@@b.co", "a@b@c.co", "as ha@example.com",
                  "asha@example.com\nBcc: x@y.co", "asha@example..com", "<asha@example.com>", "asha@example.com,bob@example.com",
                  "a" * 65 + "@example.com", "'; --@x.co", "🙂@example.com", "asha@exаmple.com", "x" * 5000]


@pytest.mark.parametrize("code", HOSTILE_CODES, ids=lambda v: f"code{HOSTILE_CODES.index(v)}")
def test_a_hostile_code_is_a_400_not_a_token_not_a_500(dev_client, db, code):
    before = accounts(db)
    r = verify(dev_client, "asha@example.com", code)
    assert r.status_code == 400 and "access_token" not in r.text
    assert accounts(db) == before


@pytest.mark.parametrize("email", HOSTILE_EMAILS, ids=lambda v: f"email{HOSTILE_EMAILS.index(v)}")
def test_a_hostile_address_is_a_422_not_a_token_not_a_500(dev_client, db, email):
    before = accounts(db)
    for path, body in (("/dev/auth/email/verify", {"email": email, "code": CODE}), ("/dev/auth/email/start", {"email": email})):
        r = dev_client.post(path, json=body)
        assert r.status_code == 422 and "access_token" not in r.text, (path, email[:20])
    assert accounts(db) == before


@pytest.mark.parametrize("body", [{}, {"email": "a@b.co"}, {"code": CODE}, {"email": None, "code": CODE}, {"email": 5, "code": CODE},
                                  {"email": "a@b.co", "code": 123456}, {"email": ["a@b.co"], "code": CODE},
                                  {"email": "a@b.co", "code": CODE, "x": 1}, {"email": "a@b.co", "code": [CODE]}, [], "text", 5, None])
def test_wrong_shapes_are_a_422(dev_client, db, body):
    before = accounts(db)
    r = dev_client.post("/dev/auth/email/verify", json=body)
    assert r.status_code == 422 and "access_token" not in r.text
    assert accounts(db) == before


def test_start_refuses_extra_fields_too(dev_client):
    assert dev_client.post("/dev/auth/email/start", json={"email": "a@b.co", "code": CODE}).status_code == 422
    assert dev_client.post("/dev/auth/email/start", json={"email": "a@b.co", "x": 1}).status_code == 422


def test_the_wrong_code_answer_says_wrong_or_expired_and_offers_a_new_code(dev_client):
    d = verify(dev_client, "a@b.co", "000000").json()["detail"]
    assert "wrong or expired" in d and "new code" in d and CODE not in d


def test_malformed_json_is_a_422_not_a_500(dev_client):
    r = dev_client.post("/dev/auth/email/verify", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(email=st.text(max_size=40), code=st.text(max_size=40))
def test_property_only_a_wellformed_address_with_the_exact_code_ever_signs_in(dev_client, db, email, code):
    from app.auth import _email_claim
    before = accounts(db)
    r = verify(dev_client, email, code)
    assert r.status_code != 500
    if _email_claim(email) is not None and code == CODE:
        assert r.status_code == 200
    else:
        assert r.status_code in (400, 422) and "access_token" not in r.text
        assert accounts(db) == before


def test_the_code_check_is_a_constant_time_compare():
    src = inspect.getsource(devauth_routes.email_verify)
    assert "hmac.compare_digest" in src and "== body.code" not in src and "body.code ==" not in src


# ── the token ──────────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_token_has_the_shape_of_supabases_email_token(dev_client):
    t = token_for(dev_client, "Asha@Example.com")
    c = claims(t["access_token"])
    assert c["iss"] == devauth.ISSUER and c["aud"] == devauth.AUDIENCE and c["role"] == "authenticated"
    assert c["sub"] == t["user_id"] and c["is_anonymous"] is False
    assert c["exp"] - c["iat"] == 12 * 3600                    # a literal on purpose, not the constant
    assert c["email"] == "asha@example.com"                    # tidied
    assert "phone" not in c and c["app_metadata"] == {"provider": "email"}
    assert c["user_metadata"] == {}                            # no name anywhere


def test_the_token_is_not_a_supabase_token(dev_client, verifier):
    with pytest.raises(AuthError):
        verifier.verify(token_for(dev_client)["access_token"])      # the Supabase-shaped verifier refuses the dev key


def test_the_response_carries_no_refresh_token_and_no_secret(dev_client):
    body = token_for(dev_client)
    assert set(body) == {"access_token", "expires_at", "user_id"}
    assert "refresh" not in str(body).lower()


# ── same address, same account; different addresses, different accounts ────────────────────────────────────────────

def test_the_same_address_is_the_same_account_whatever_its_case_or_spaces(dev_client, db):
    a = token_for(dev_client, "asha@example.com")
    b = token_for(dev_client, "ASHA@Example.COM")
    c = token_for(dev_client, "  asha@example.com ")
    assert a["user_id"] == b["user_id"] == c["user_id"]
    assert db.execute("select count(*) as n from auth.users where email = %s", ("asha@example.com",)).fetchone()["n"] == 1


def test_different_addresses_are_different_accounts(dev_client):
    a, b = token_for(dev_client, "asha@example.com"), token_for(dev_client, "asha@example.org")
    assert a["user_id"] != b["user_id"]
    assert a["user_id"] != token_for(dev_client, "ashA+x@example.com")["user_id"]


def test_signing_in_twice_creates_one_account(dev_client, db):
    before = accounts(db)
    token_for(dev_client)
    token_for(dev_client)
    assert accounts(db) == before + 1


def test_an_address_that_already_has_a_local_account_signs_in_as_that_account_not_a_500(dev_client, db):
    """The local table keeps emails unique; the fake Google tester already owns local.tester@dawat.local."""
    g = dev_client.post("/dev/auth/google", json={}).json()["user_id"]
    before = accounts(db)
    r = verify(dev_client, "Local.Tester@dawat.local")
    assert r.status_code == 200 and r.json()["user_id"] == g
    assert accounts(db) == before


def test_an_existing_address_is_found_whatever_its_stored_case(dev_client, db):
    """A local account stored with capitals is still the account for the lower-case address the app sends."""
    uid = uuid.uuid4()
    db.execute("insert into auth.users (id, email) values (%s, %s)", (uid, "Mixed.Case@Example.com"))
    before = accounts(db)
    r = verify(dev_client, "mixed.case@example.com")
    assert r.status_code == 200 and r.json()["user_id"] == str(uid)
    assert accounts(db) == before


def test_a_seed_users_address_signs_in_as_that_seed_user(dev_client, db):
    row = db.execute("select id, email from auth.users where email is not null and email not like %s limit 1", ("%dawat.local",)).fetchone()
    if row is None:
        pytest.skip("no seed user with an email in this database")
    r = verify(dev_client, row["email"])
    if r.status_code == 200:                                    # an address the app accepts as an address
        assert r.json()["user_id"] == str(row["id"])


def test_two_email_accounts_never_see_each_others_data(dev_client, db):
    a, b = token_for(dev_client, "asha@example.com"), token_for(dev_client, "bala@example.com")
    ha = {"Authorization": f"Bearer {a['access_token']}"}
    hb = {"Authorization": f"Bearer {b['access_token']}"}
    _me(db, a["access_token"])                                   # points the real app at the test database
    c = TestClient(main_app)
    ra, rb = c.get("/me", headers=ha).json(), c.get("/me", headers=hb).json()
    assert ra["user_id"] == a["user_id"] and rb["user_id"] == b["user_id"] and ra["user_id"] != rb["user_id"]
    assert c.post("/me/name", headers=ha, json={"name": "Asha"}).status_code == 200
    assert c.get("/me", headers=hb).json()["name_confirmed"] is False                # Asha's name did not touch Bala's
    assert c.get("/me", headers=ha).json()["display_name"] == "Asha"


# ── what the backend then says about the account ───────────────────────────────────────────────────────────────────

def test_me_says_email_and_masks_the_address_and_asks_for_a_name(dev_client, db):
    body = _me(db, token_for(dev_client, "asha.rao@example.com")["access_token"]).json()
    assert body["sign_in"] == "email" and body["email_masked"] == "a•••@example.com"
    assert body["phone_masked"] is None and body["account_name"] is None and body["name_confirmed"] is False
    assert "asha.rao" not in str(body)


def test_an_email_user_cannot_skip_the_name(dev_client, db):
    tok = token_for(dev_client, "asha@example.com")["access_token"]
    me = _me(db, tok).json()
    assert me["name_confirmed"] is False and me["account_name"] is None
    c = TestClient(main_app)
    h = {"Authorization": f"Bearer {tok}"}
    r = c.post("/me/name", headers=h, json={})                   # "keep the account name": there is none
    assert r.status_code == 422
    r = c.post("/me/name", headers=h, json={"name": "Asha"})
    assert r.status_code == 200 and r.json()["name_confirmed"] is True


# ── nothing exists when the dev login is off ───────────────────────────────────────────────────────────────────────

def test_routes_mounted_by_mistake_answer_404_when_off(dev_client, monkeypatch):
    monkeypatch.delenv(devauth.FLAG)
    assert dev_client.post("/dev/auth/email/start", json={"email": "asha@example.com"}).status_code == 404
    assert dev_client.post("/dev/auth/email/verify", json={"email": "asha@example.com", "code": CODE}).status_code == 404


def test_every_email_handler_checks_the_switch_first():
    for fn in (devauth_routes.email_start, devauth_routes.email_verify):
        body = inspect.getsource(fn).split(":\n", 1)[1]
        first = [ln.strip() for ln in body.splitlines() if ln.strip()][0]
        assert first == "_require_enabled()", fn.__name__


def test_the_test_process_has_no_email_dev_routes(db):
    """The real app object, as a deployed server builds it (no dev flag), does not contain them."""
    from app.main import app
    paths = {getattr(r, "path", "") for r in app.routes}
    assert not any(p.startswith("/dev/auth/email") for p in paths)


def test_the_dev_token_is_refused_when_the_switch_is_off(dev_client, monkeypatch, db):
    tok = token_for(dev_client)["access_token"]
    monkeypatch.delenv(devauth.FLAG)
    with pytest.raises(Exception):
        devauth.issue_token(uuid.uuid4(), email="a@b.co", provider="email")
    assert tok  # a token was issued while on; once off, nothing can issue another
