"""R1b (Session 38): the server side of signing in with an emailed code. GET /me says "email" and a masked address.

Supabase's token for an email-code sign-in carries `email`, `phone: ""` and `app_metadata.provider: "email"` (verified in
Supabase's JWT claims reference, 2026-12-04). Identity code, so strict:
  - the label and the masked address come ONLY from the verified token (never a query, header or body);
  - the full address never leaves the server (the app gets "a•••@gmail.com");
  - a Google token carries an email too, but is still "google" and never shows an address: the provider decides;
  - anything that is not a plausible address says nothing rather than something wrong.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth import AuthError, AuthUser, _email_claim, get_verifier, mask_email, sign_in_method
from app.db import get_conn
from app.main import app

client = TestClient(app)
EMAIL = {"provider": "email", "providers": ["email"]}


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


def me(token):
    r = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    return r.json()


# ── pure ───────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("email, expected", [
    ("asha.rao@gmail.com", "a•••@gmail.com"),
    ("x@y.co", "x•••@y.co"),
    ("a+dawat@mail.co.in", "a•••@mail.co.in"),
    (None, None), ("", None), ("no-at-sign", None), ("@gmail.com", None),
])
def test_mask_email(email, expected):
    assert mask_email(email) == expected


def test_masked_address_never_contains_the_hidden_part():
    m = mask_email("asha.rao@gmail.com")
    assert "sha" not in m and "rao" not in m and m.startswith("a") and m.endswith("@gmail.com")


@pytest.mark.parametrize("raw, expected", [
    ("asha@example.com", "asha@example.com"), ("  Asha.Rao@Gmail.COM ", "asha.rao@gmail.com"), ("a+b@mail.co.in", "a+b@mail.co.in"),
    ("", None), (None, None), (5, None), (["a@b.co"], None), ({"e": "a@b.co"}, None), (True, None),     # "" is what a phone user has
    ("not an email", None), ("asha@", None), ("@gmail.com", None), ("asha@gmail", None), ("a@b@c.co", None), ("as ha@gmail.com", None),
    ("asha@gmail..com", None), ("asha@-gmail.com", None), ("asha@gmail-.com", None), ("<asha@gmail.com>", None),
    ("a" * 65 + "@example.com", None), ("a@" + "b" * 250 + ".com", None), ("asha@gmail.com\nBcc: x@y.co", None),
])
def test_email_claim_is_normalised_or_dropped(raw, expected):
    assert _email_claim(raw) == expected


def test_email_claim_total_length_limit():
    """Every label valid, so only the overall 254-character limit can refuse the long one."""
    label = "b" * 60
    assert _email_claim(f"a@{label}.{label}.{label}.{label}.{label}.com") is None
    ok = f"a@{label}.{label}.{label}.com"
    assert _email_claim(ok) == ok


def test_email_claim_only_accepts_real_strings():
    class Sneaky:                                   # a non-string that prints as an address
        def __str__(self):
            return "a@b.co"
    assert _email_claim(Sneaky()) is None
    assert _email_claim(b"a@b.co") is None


def test_mask_email_without_a_local_part_or_a_domain():
    assert mask_email("asha@") is None and mask_email("@x.co") is None and mask_email("@") is None


def test_sign_in_method_rules_with_email():
    uid = uuid.uuid4()
    assert sign_in_method(AuthUser(uid, None, provider="email", email="a@b.co")) == "email"
    assert sign_in_method(AuthUser(uid, None, provider="email")) is None                       # no address: say nothing
    assert sign_in_method(AuthUser(uid, None, email="a@b.co")) is None                         # an address alone proves nothing
    assert sign_in_method(AuthUser(uid, "A", provider="google", email="a@b.co")) == "google"   # Google carries an email too
    assert sign_in_method(AuthUser(uid, None, phone="+919000000001", provider="email", email="a@b.co")) == "phone"  # a number wins
    assert sign_in_method(AuthUser(uid, None, provider="github", email="a@b.co")) is None


# ── the verifier reads the claims ──────────────────────────────────────────────────────────────────────────────────

def test_verifier_reads_the_email_claim_of_an_email_sign_in(verifier, make_token):
    """The shape Supabase documents: an email, an empty phone, provider email."""
    u = verifier.verify(make_token(email="Asha@Example.com", phone="", app_metadata=EMAIL,
                                   user_metadata={"email": "asha@example.com", "email_verified": True}))
    assert u.email == "asha@example.com" and u.phone is None and u.provider == "email" and u.display_name is None


def test_verifier_without_an_email_claim(verifier, make_token):
    assert verifier.verify(make_token()).email is None
    assert verifier.verify(make_token(phone="919000000001", email="", app_metadata={"provider": "phone"})).email is None


@pytest.mark.parametrize("claim", ["not an address", 5, ["a@b.co"], None, "", "a@b", {"x": 1}])
def test_verifier_survives_odd_email_claims(verifier, make_token, claim):
    assert verifier.verify(make_token(email=claim, app_metadata=EMAIL)).email is None


def test_a_forged_token_cannot_carry_an_email(verifier, make_token):
    from cryptography.hazmat.primitives.asymmetric import ec
    with pytest.raises(AuthError):
        verifier.verify(make_token(key=ec.generate_private_key(ec.SECP256R1()), email="a@b.co", app_metadata=EMAIL))


def test_an_anonymous_token_is_still_refused_even_with_an_email(verifier, make_token):
    with pytest.raises(AuthError):
        verifier.verify(make_token(email="a@b.co", app_metadata=EMAIL, is_anonymous=True))


# ── GET /me ────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_me_email_account(api, user, make_token):
    body = me(make_token(user, email="asha.rao@gmail.com", phone="", app_metadata=EMAIL))
    assert body["sign_in"] == "email" and body["email_masked"] == "a•••@gmail.com"
    assert body["phone_masked"] is None and body["account_name"] is None and body["name_confirmed"] is False
    assert "asha.rao" not in str(body) and "sha.rao" not in str(body)                  # the full address never leaves


def test_me_google_account_with_an_email_shows_no_address(api, user, make_token):
    body = me(make_token(user, email="asha.rao@gmail.com", app_metadata={"provider": "google"}, user_metadata={"full_name": "Asha Rao"}))
    assert body["sign_in"] == "google" and body["email_masked"] is None
    assert "gmail" not in str(body)


def test_me_phone_account_has_no_address(api, user, make_token):
    body = me(make_token(user, phone="919000000001", email="", app_metadata={"provider": "phone"}))
    assert body["sign_in"] == "phone" and body["email_masked"] is None


def test_me_an_address_without_a_provider_says_nothing(api, user, make_token):
    body = me(make_token(user, email="asha@example.com"))
    assert body["sign_in"] is None and body["email_masked"] is None and "asha" not in str(body)


def test_me_email_provider_with_a_bad_address_says_nothing(api, user, make_token):
    body = me(make_token(user, email="not an address", app_metadata=EMAIL))
    assert body["sign_in"] is None and body["email_masked"] is None


def test_me_cannot_be_told_the_address_by_the_caller(api, user, make_token):
    token = make_token(user, email="real@example.com", app_metadata=EMAIL)
    r = client.get("/me?sign_in=google&email_masked=hacked@evil.com&email=hacked@evil.com",
                   headers={"Authorization": f"Bearer {token}", "X-Email": "hacked@evil.com"})
    body = r.json()
    assert body["sign_in"] == "email" and body["email_masked"] == "r•••@example.com" and "hacked" not in str(body)


def test_me_label_follows_the_token_not_the_account(api, user, make_token):
    assert me(make_token(user, email="a@b.co", app_metadata=EMAIL))["sign_in"] == "email"
    assert me(make_token(user, app_metadata={"provider": "google"}))["sign_in"] == "google"
    assert me(make_token(user, phone="919000000001"))["sign_in"] == "phone"


def test_an_email_account_is_created_on_first_request_and_must_confirm_a_name(api, make_token, db):
    """No name in the token, so the "Confirm your name" step is required; the placeholder display name is not an address."""
    uid = uuid.uuid4()
    db.execute("insert into auth.users (id, email) values (%s, %s)", (uid, "fresh@example.com"))
    body = me(make_token(uid, email="fresh@example.com", app_metadata=EMAIL))
    assert body["name_confirmed"] is False and body["account_name"] is None
    assert "fresh" not in body["display_name"].lower() and "@" not in body["display_name"]
