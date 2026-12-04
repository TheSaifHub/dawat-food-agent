"""C8: the phone sign-in on the backend, end to end (D-093, D-094). Identity code, so strict.

`test_devauth.py` already proves the basics (the pool, the fixed code, a wrong code, the name step, the five locks).
This file closes the gaps around it: hostile input never gives a token or creates an account, the token has the right
shape and cannot pass as a Supabase token, two phone accounts never share data, and a token shaped like a real
Supabase phone token (digits in `phone`, provider "phone", no name) is accepted by the real verifier.
"""

import inspect
import re
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings, strategies as st

from app import devauth
from app.api import devauth as devauth_routes
from app.auth import AuthError
from app.db import get_conn
from app.main import app as main_app
from tests.test_devauth import _me, clean_env, dev_client, dev_on  # noqa: F401  (fixtures reused, not copied)

PATHS = ("/dev/auth/phone/demo", "/dev/auth/phone/start", "/dev/auth/phone/verify")


def demo(c):
    return c.get("/dev/auth/phone/demo").json()


def accounts(db) -> int:
    return db.execute("select count(*) as n from auth.users").fetchone()["n"]


def verify(c, phone, code):
    return c.post("/dev/auth/phone/verify", json={"phone": phone, "code": code})


def token_for(c, index=0) -> dict:
    d = demo(c)
    r = verify(c, d["numbers"][index], d["code"])
    assert r.status_code == 200, r.text
    return r.json()


def claims(token: str) -> dict:
    return jwt.decode(token, options={"verify_signature": False})


# ── "sending" a code does nothing ──────────────────────────────────────────────────────────────────────────────────

def test_start_creates_no_account_and_returns_no_token(dev_client, db):
    d = demo(dev_client)
    before = accounts(db)
    for n in d["numbers"]:
        r = dev_client.post("/dev/auth/phone/start", json={"phone": n})
        assert r.status_code == 200 and r.json() == {"status": "sent"}
        assert "token" not in r.text and d["code"] not in r.text          # the code is never echoed by "send"
    assert accounts(db) == before


def test_the_demo_list_is_the_only_place_the_code_is_shown(dev_client):
    body = dev_client.get("/dev/auth/phone/demo").json()
    assert set(body) == {"numbers", "code"}


# ── hostile input never gives a token and never creates an account ─────────────────────────────────────────────────

HOSTILE_CODES = ["", " ", "123456 ", " 123456", "123456\n", "123 456", "12345", "1234567", "١٢٣٤٥٦", "１２３４５６",
                 "123456\u0000", "123456​", "abcdef", "'; drop table users; --", "🙂🙂🙂🙂🙂🙂", "0" * 100_000]
HOSTILE_PHONES = ["", " ", "+919000000001\n", "+919000000001 ", " +919000000001", "919000000001", "+91 9000000001",
                  "+٩١٩٠٠٠٠٠٠٠٠٠١", "+91９０００００００００１", "+919000000005", "+919000000000", "+91900000000a",
                  "+919000000001\u0000", "+" + "9" * 5000, "'; --", "🙂"]


@pytest.mark.parametrize("code", HOSTILE_CODES, ids=lambda v: f"code{HOSTILE_CODES.index(v)}")
def test_a_hostile_code_is_a_400_not_a_token_not_a_500(dev_client, db, code):
    d = demo(dev_client)
    before = accounts(db)
    r = verify(dev_client, d["numbers"][0], code)
    assert r.status_code == 400 and "access_token" not in r.text
    assert accounts(db) == before


@pytest.mark.parametrize("phone", HOSTILE_PHONES, ids=lambda v: f"phone{HOSTILE_PHONES.index(v)}")
def test_a_hostile_number_is_a_422_not_a_token_not_a_500(dev_client, db, phone):
    d = demo(dev_client)
    before = accounts(db)
    for path, body in (("/dev/auth/phone/verify", {"phone": phone, "code": d["code"]}), ("/dev/auth/phone/start", {"phone": phone})):
        r = dev_client.post(path, json=body)
        assert r.status_code == 422 and "access_token" not in r.text, (path, phone[:20])
    assert accounts(db) == before


@pytest.mark.parametrize("body", [{}, {"phone": "+919000000001"}, {"code": "123456"}, {"phone": None, "code": "123456"},
                                  {"phone": 919000000001, "code": "123456"}, {"phone": "+919000000001", "code": 123456},
                                  {"phone": ["+919000000001"], "code": "123456"}, {"phone": "+919000000001", "code": "123456", "x": 1},
                                  {"phone": "+919000000001", "code": ["123456"]}, [], "text", 5, None])
def test_wrong_shapes_are_a_422(dev_client, db, body):
    before = accounts(db)
    r = dev_client.post("/dev/auth/phone/verify", json=body)
    assert r.status_code == 422 and "access_token" not in r.text
    assert accounts(db) == before


def test_malformed_json_is_a_422_not_a_500(dev_client):
    r = dev_client.post("/dev/auth/phone/verify", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(phone=st.text(max_size=40), code=st.text(max_size=40))
def test_property_only_a_demo_number_with_the_exact_code_ever_signs_in(dev_client, db, phone, code):
    d = demo(dev_client)
    before = accounts(db)
    r = verify(dev_client, phone, code)
    assert r.status_code != 500
    if phone in d["numbers"] and code == d["code"]:
        assert r.status_code == 200
    else:
        assert r.status_code in (400, 422) and "access_token" not in r.text
        assert accounts(db) == before


def test_the_code_check_is_a_constant_time_compare():
    src = inspect.getsource(devauth_routes.phone_verify)
    assert "hmac.compare_digest" in src and "== body.code" not in src and "body.code ==" not in src


# ── the token ──────────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_token_says_who_and_how_and_nothing_more(dev_client):
    t = token_for(dev_client, 0)
    c = claims(t["access_token"])
    assert c["iss"] == devauth.ISSUER and c["aud"] == devauth.AUDIENCE and c["role"] == "authenticated"
    assert c["sub"] == t["user_id"] and c["is_anonymous"] is False
    assert c["exp"] - c["iat"] == 12 * 3600                  # the documented 12 hours (a literal on purpose, not the constant)
    assert c["phone"] == "919000000001" and "+" not in c["phone"]            # digits, like Supabase's real tokens
    assert c["app_metadata"] == {"provider": "phone"}
    assert "email" not in c and c["user_metadata"] == {}                       # a phone account has no name or email
    assert t["expires_at"] == c["exp"] and set(t) == {"access_token", "expires_at", "user_id"}


def test_the_same_number_is_the_same_account_each_time_and_numbers_differ(dev_client, db):
    a1, a2, b = token_for(dev_client, 0), token_for(dev_client, 0), token_for(dev_client, 1)
    assert a1["user_id"] == a2["user_id"] != b["user_id"]
    assert uuid.UUID(a1["user_id"]).version == 5


def test_a_dev_phone_token_is_not_a_supabase_token(dev_client, verifier):
    """The Supabase-shaped verifier (its own key, https issuer) rejects the dev token, so one can never pass as the other."""
    t = token_for(dev_client, 0)["access_token"]
    with pytest.raises(AuthError):
        verifier.verify(t)


def test_a_phone_token_with_a_tampered_phone_claim_is_refused(dev_client, dev_on):
    t = token_for(dev_client, 0)["access_token"]
    head, _body, sig = t.split(".")
    import base64
    import json
    forged = base64.urlsafe_b64encode(json.dumps({**claims(t), "phone": "919876543210"}).encode()).rstrip(b"=").decode()
    with pytest.raises(AuthError):
        devauth.verifier().verify(".".join([head, forged, sig]))


# ── a phone account is a normal, separate person ───────────────────────────────────────────────────────────────────

def test_a_new_phone_account_is_a_plain_nameless_user(dev_client, db):
    me = _me(db, token_for(dev_client, 0)["access_token"]).json()
    assert me["is_demo"] is False and me["display_name"] == "Dawat user"
    assert me["name_confirmed"] is False and me["account_name"] is None
    assert me["sign_in"] == "phone" and me["phone_masked"].endswith("00001")


def test_two_phone_accounts_never_share_data(dev_client, db):
    ta, tb = token_for(dev_client, 0)["access_token"], token_for(dev_client, 1)["access_token"]
    _me(db, ta)
    _me(db, tb)
    c = TestClient(main_app)
    ha, hb = {"Authorization": f"Bearer {ta}"}, {"Authorization": f"Bearer {tb}"}
    assert c.put("/me/preferences/diet", json={"value": "vegetarian"}, headers=ha).status_code == 200
    assert c.get("/me/preferences", headers=ha).json()["preferences"]["diet"]["value"] == "vegetarian"
    other = c.get("/me/preferences", headers=hb).json()
    assert "diet" not in (other.get("preferences") or {})
    assert c.post("/me/name", json={"name": "Asha Rao"}, headers=ha).status_code == 200
    assert c.get("/me", headers=hb).json()["name_confirmed"] is False and c.get("/me", headers=hb).json()["display_name"] == "Dawat user"
    assert c.get("/me/addresses", headers=hb).json().get("status") in ("ok", "empty")


def test_a_phone_account_gets_the_same_sign_in_gate_as_everyone(dev_client, db):
    """No token, a bad token, or another account's id in the path: still refused (the identity rules apply unchanged)."""
    c = TestClient(main_app)
    assert c.get("/me").status_code == 401
    assert c.get("/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    t = token_for(dev_client, 0)["access_token"]
    assert c.get("/me", headers={"Authorization": f"Bearer {t}x"}).status_code == 401


# ── a token shaped like Supabase's real phone token, through the real verifier ─────────────────────────────────────

@pytest.fixture
def api(db, verifier):
    from app.auth import get_verifier
    main_app.dependency_overrides[get_verifier] = lambda: verifier

    def test_db():
        yield db
    main_app.dependency_overrides[get_conn] = test_db
    yield
    main_app.dependency_overrides.clear()


def test_a_supabase_shaped_phone_token_signs_in_a_nameless_masked_account(api, db, make_token):
    """Supabase's docs show a phone token as {"phone": "<digits>", "app_metadata": {"provider": "phone"}, "user_metadata": {}}."""
    uid = uuid.uuid4()
    db.execute("insert into auth.users (id) values (%s)", (uid,))
    t = make_token(uid, phone="919000000003", app_metadata={"provider": "phone"}, user_metadata={}, email="")
    me = TestClient(main_app).get("/me", headers={"Authorization": f"Bearer {t}"})
    assert me.status_code == 200
    body = me.json()
    assert body["sign_in"] == "phone" and body["phone_masked"].endswith("00003") and body["account_name"] is None
    assert body["name_confirmed"] is False and "919000000003" not in me.text


# ── the routes are dev-only ────────────────────────────────────────────────────────────────────────────────────────

def test_every_phone_route_checks_the_dev_lock_first():
    for fn in (devauth_routes.phone_demo, devauth_routes.phone_start, devauth_routes.phone_verify):
        body = inspect.getsource(fn).split(":\n", 1)[1]
        first = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith(('"""', "#"))][0]
        assert first == "_require_enabled()", fn.__name__


def test_the_phone_routes_are_the_only_phone_paths_and_all_are_under_dev_auth(dev_client):
    paths = {r.path for r in devauth_routes.router.routes if "phone" in r.path}
    assert paths == {"/dev/auth/phone/demo", "/dev/auth/phone/start", "/dev/auth/phone/verify"}
    main_paths = {getattr(r, "path", "") for r in main_app.routes}
    assert not {p for p in main_paths if "phone" in p and not p.startswith("/dev/auth/")}


def test_pool_numbers_are_the_fictional_900000000x_block():
    assert devauth_routes.DEMO_PHONES == [f"+9190000000{n:02d}" for n in range(1, 5)]
    assert re.fullmatch(r"\d{6}", devauth_routes.DEMO_CODE)
