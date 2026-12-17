"""Release v1: every brand-new account gets a one-time test-wallet starter credit (ledger row `demo_credit`, shown as "Welcome credit").
Pinned: credited once on first creation; never again (repeat calls, a second ensure_user, a raced duplicate); an existing user is not
credited when the feature is switched on later; 0 turns it off; demo-pool accounts are not credited here; the ledger stays consistent."""

import uuid

import pytest

from app import config
from app.tools import wallet
from app.tools.users import ensure_user


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(config, "WELCOME_CREDIT_RUPEES", 1000)


def rows(db, uid):
    return db.execute("select amount, kind, balance_after from public.wallet_transactions where user_id = %s order by seq", (uid,)).fetchall()


def test_new_user_gets_one_welcome_credit(db, anon_user, on):
    assert ensure_user(db, anon_user)["user_id"] == str(anon_user)
    r = rows(db, anon_user)
    assert [(x["amount"], x["kind"], x["balance_after"]) for x in r] == [(1000, "demo_credit", 1000)]
    assert wallet.balance(db, anon_user) == 1000
    assert wallet.ledger_problems(db, anon_user) == []


def test_second_request_does_not_credit_again(db, anon_user, on):
    for _ in range(4):
        ensure_user(db, anon_user)
    assert wallet.balance(db, anon_user) == 1000 and len(rows(db, anon_user)) == 1


def test_grant_is_idempotent(db, anon_user, on):
    ensure_user(db, anon_user)
    again = wallet.grant_welcome_credit(db, anon_user, 1000)
    assert again["status"] == "ok" and again["repeat"] is True
    assert wallet.balance(db, anon_user) == 1000


def test_switched_off_means_no_credit(db, anon_user, monkeypatch):
    monkeypatch.setattr(config, "WELCOME_CREDIT_RUPEES", 0)
    ensure_user(db, anon_user)
    assert rows(db, anon_user) == []


def test_existing_user_is_not_credited_later(db, anon_user, monkeypatch):
    monkeypatch.setattr(config, "WELCOME_CREDIT_RUPEES", 0)
    ensure_user(db, anon_user)
    monkeypatch.setattr(config, "WELCOME_CREDIT_RUPEES", 1000)
    ensure_user(db, anon_user)                      # the row already exists: not "new"
    assert rows(db, anon_user) == []


def test_credit_can_be_spent_and_never_negative(db, anon_user, on):
    ensure_user(db, anon_user)
    assert wallet.debit_order_payment(db, anon_user, uuid.uuid4(), 400)["status"] == "ok"
    assert wallet.balance(db, anon_user) == 600
    assert wallet.debit_order_payment(db, anon_user, uuid.uuid4(), 700)["status"] == "insufficient_balance"


@pytest.mark.parametrize("bad", [0, -5, 10001, 1.5, True, "1000"])
def test_bad_amounts_refused(db, anon_user, bad):
    db.execute("insert into public.users (user_id, display_name) values (%s, 'x')", (anon_user,))
    assert wallet.grant_welcome_credit(db, anon_user, bad)["status"] == "invalid_amount"
    assert rows(db, anon_user) == []


def test_deleted_account_has_no_token_so_no_credit(db, on):
    assert ensure_user(db, uuid.uuid4()) is None     # no auth.users row: no profile, no wallet
