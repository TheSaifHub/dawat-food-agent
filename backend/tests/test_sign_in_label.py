"""How the user signed in, for the Profile line (Session 37): GET /me carries `sign_in` and `phone_masked`.

Identity code, so strict. Both fields come ONLY from the verified token (never a body or a query); the full phone
number is never sent to the app; an unknown or malformed claim says nothing rather than something wrong.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth import AuthError, AuthUser, _phone_claim, mask_phone, sign_in_method
from app.auth import get_verifier
from app.db import get_conn
from app.main import app

client = TestClient(app)
DOTS5 = "•" * 5


@pytest.fixture
def api(db, verifier):
    app.dependency_overrides[get_verifier] = lambda: verifier

    def test_db():
        yield db
    app.dependency_overrides[get_conn] = test_db
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def user(db) -> uuid.UUID:
    uid = uuid.uuid4()
    db.execute("insert into auth.users (id, email) values (%s, %s)", (uid, f"{uid.hex[:8]}@example.com"))
    return uid


def me(token, **kw):
    r = client.get("/me", headers={"Authorization": f"Bearer {token}"}, **kw)
    assert r.status_code == 200, r.text
    return r.json()


# ── masking (pure) ─────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("phone, expected", [
    ("+919000000001", f"+91 {DOTS5} 00001"),
    ("+919876543210", f"+91 {DOTS5} 43210"),
    ("+442071838750", f"{DOTS5} 8750"),                    # not Indian: last four only
    ("+1234567", f"{DOTS5} 4567"),
    (None, None), ("", None),
])
def test_mask_phone(phone, expected):
    assert mask_phone(phone) == expected


def test_masked_number_never_contains_the_hidden_digits():
    m = mask_phone("+919876543210")
    assert "98765" not in m and "9876" not in m and m.endswith("43210")


@pytest.mark.parametrize("raw, expected", [
    ("919000000001", "+919000000001"), ("+919000000001", "+919000000001"), ("  919000000001 ", "+919000000001"),
    ("", None), (None, None), (919000000001, None), ("12345", None), ("+91 90000 00001", None),
    ("9190000000011111111", None), ("abc", None), ("91900000000a", None), ({"x": 1}, None), (True, None),
])
def test_phone_claim_is_normalised_or_dropped(raw, expected):
    assert _phone_claim(raw) == expected


def test_sign_in_method_rules():
    uid = uuid.uuid4()
    assert sign_in_method(AuthUser(uid, None, phone="+919000000001", provider="phone")) == "phone"
    assert sign_in_method(AuthUser(uid, "A", phone=None, provider="google")) == "google"
    assert sign_in_method(AuthUser(uid, "A")) is None                                  # nothing said: say nothing
    assert sign_in_method(AuthUser(uid, "A", provider="email")) is None
    assert sign_in_method(AuthUser(uid, "A", phone="+919000000001", provider="google")) == "phone"   # a number wins


# ── the verifier reads the claims, only from the verified token ────────────────────────────────────────────────────

def test_verifier_reads_phone_and_provider(verifier, make_token):
    u = verifier.verify(make_token(phone="919000000001", app_metadata={"provider": "phone"}))
    assert u.phone == "+919000000001" and u.provider == "phone"
    g = verifier.verify(make_token(app_metadata={"provider": "Google"}, user_metadata={"full_name": "Asha"}))
    assert g.phone is None and g.provider == "google"
    n = verifier.verify(make_token())
    assert n.phone is None and n.provider is None


@pytest.mark.parametrize("claims", [
    {"phone": "not a number"}, {"phone": 5}, {"phone": ["919000000001"]}, {"app_metadata": "google"},
    {"app_metadata": {"provider": 7}}, {"app_metadata": {"provider": "  "}}, {"app_metadata": None},
])
def test_verifier_survives_odd_claims(verifier, make_token, claims):
    u = verifier.verify(make_token(**claims))
    assert u.phone is None and u.provider is None


def test_a_forged_token_cannot_carry_a_phone(verifier, make_token):
    from cryptography.hazmat.primitives.asymmetric import ec
    attacker = ec.generate_private_key(ec.SECP256R1())
    with pytest.raises(AuthError):
        verifier.verify(make_token(key=attacker, phone="919000000001"))


# ── GET /me ────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_me_phone_account(api, user, make_token):
    body = me(make_token(user, phone="919000000001", app_metadata={"provider": "phone"}))
    assert body["sign_in"] == "phone" and body["phone_masked"] == f"+91 {DOTS5} 00001"
    assert "919000000001" not in str(body) and "9000000001" not in str(body)           # the full number never leaves


def test_me_google_account_has_no_number(api, user, make_token):
    body = me(make_token(user, app_metadata={"provider": "google"}, user_metadata={"full_name": "Asha Rao"}))
    assert body["sign_in"] == "google" and body["phone_masked"] is None


def test_me_unknown_provider_says_nothing(api, user, make_token):
    body = me(make_token(user))
    assert body["sign_in"] is None and body["phone_masked"] is None


def test_me_cannot_be_told_the_method_by_the_caller(api, user, make_token):
    """A query string or header cannot set the label or the number: only the verified token does."""
    token = make_token(user, app_metadata={"provider": "google"})
    r = client.get("/me?sign_in=phone&phone_masked=%2B91%20hacked", headers={"Authorization": f"Bearer {token}",
                                                                           "X-Sign-In": "phone"})
    assert r.json()["sign_in"] == "google" and r.json()["phone_masked"] is None


def test_me_label_follows_the_token_not_the_account(api, user, make_token):
    """The same account signing in two ways shows each way's own label (nothing is stored)."""
    assert me(make_token(user, phone="919000000001"))["sign_in"] == "phone"
    assert me(make_token(user, app_metadata={"provider": "google"}))["sign_in"] == "google"


# ── the dev logins (local mode) hand out tokens that say the right thing ───────────────────────────────────────────

def test_dev_phone_login_token_says_phone_and_masks(dev_client, db):
    from tests.test_devauth import _me
    demo = dev_client.get("/dev/auth/phone/demo").json()
    tok = dev_client.post("/dev/auth/phone/verify", json={"phone": demo["numbers"][0], "code": demo["code"]}).json()
    body = _me(db, tok["access_token"]).json()
    assert body["sign_in"] == "phone" and body["phone_masked"] == f"+91 {DOTS5} 00001"
    other = dev_client.post("/dev/auth/phone/verify", json={"phone": demo["numbers"][1], "code": demo["code"]}).json()
    assert _me(db, other["access_token"]).json()["phone_masked"] == f"+91 {DOTS5} 00002"


def test_dev_google_login_token_says_google(dev_client, db):
    from tests.test_devauth import _me
    tok = dev_client.post("/dev/auth/google", json={}).json()
    body = _me(db, tok["access_token"]).json()
    assert body["sign_in"] == "google" and body["phone_masked"] is None


from tests.test_devauth import clean_env, dev_client, dev_on  # noqa: E402,F401  (fixtures reused, not copied)
