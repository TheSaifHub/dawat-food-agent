"""Release v1: GET /health/db (a public, rate-limited `select 1` that keeps free Supabase awake) and ENV=production
(the simulated gateway's test routes /payments/simulate and /wallet/topup/* answer 404; everything else, and the welcome credit, still works)."""

import time

import pytest
from fastapi.testclient import TestClient

from app import config
from app.api import health
from app.db import get_conn
from app.main import app
from app.tools import wallet
from app.tools.users import ensure_user

client = TestClient(app, raise_server_exceptions=False)
OK_UPI = "success@razorpay"
SIMULATED = [("/payments/simulate", {"razorpay_order_id": "order_x", "outcome": "success", "method": "upi", "upi_id": OK_UPI}),
             ("/wallet/topup/start", {"amount": 500}),
             ("/wallet/topup/simulate", {"razorpay_order_id": "order_x", "outcome": "success", "method": "upi", "upi_id": OK_UPI}),
             ("/wallet/topup/verify", {"razorpay_order_id": "order_x", "razorpay_payment_id": "pay_x", "razorpay_signature": "a" * 64})]


class FakeConn:
    def __init__(self, fail=False):
        self.sql, self.fail = [], fail

    def execute(self, sql, *a):
        self.sql.append(sql)
        if self.fail:
            raise RuntimeError("down")
        return self

    def fetchone(self):
        return (1,)


@pytest.fixture(autouse=True)
def clean():
    health._pings.clear()
    yield
    health._pings.clear()
    app.dependency_overrides.clear()


def use_conn(conn):
    def dep():
        yield conn
    app.dependency_overrides[get_conn] = dep


def no_connection():
    def dep():
        raise AssertionError("a request that must be refused opened a database connection")
        yield  # noqa: unreachable
    app.dependency_overrides[get_conn] = dep


# ── /health/db ───────────────────────────────────────────────────────────────
def test_health_db_runs_select_1_and_returns_nothing_else():
    c = FakeConn()
    use_conn(c)
    r = client.get("/health/db")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert c.sql == ["select 1"]


def test_health_db_needs_no_sign_in_and_ignores_a_bad_token():
    use_conn(FakeConn())
    assert client.get("/health/db").status_code == 200
    assert client.get("/health/db", headers={"Authorization": "Bearer junk"}).status_code == 200


def test_health_db_is_rate_limited_and_says_when_to_retry():
    use_conn(FakeConn())
    codes = [client.get("/health/db").status_code for _ in range(health.DB_PING_LIMIT + 3)]
    assert codes == [200] * health.DB_PING_LIMIT + [429] * 3
    r = client.get("/health/db")
    assert r.status_code == 429 and r.json() == {"status": "rate_limited"} and 1 <= int(r.headers["retry-after"]) <= health.DB_PING_WINDOW_S + 1


def test_a_limited_call_does_not_touch_the_database():
    c = FakeConn()
    use_conn(c)
    for _ in range(health.DB_PING_LIMIT):
        client.get("/health/db")
    before = len(c.sql)
    assert client.get("/health/db").status_code == 429
    assert len(c.sql) == before


def test_the_limit_window_slides():
    t = 1000.0
    assert [health._allow_ping(t + i * 0.1) for i in range(health.DB_PING_LIMIT)] == [0] * health.DB_PING_LIMIT
    assert health._allow_ping(t + 1) > 0
    assert health._allow_ping(t + health.DB_PING_WINDOW_S + 0.5) == 0       # the oldest calls have aged out


def test_database_down_is_a_503_with_no_details():
    use_conn(FakeConn(fail=True))
    r = client.get("/health/db")
    assert r.status_code == 503 and "down" not in r.text and "RuntimeError" not in r.text


def test_health_db_with_the_real_database(db):
    use_conn(db)
    assert client.get("/health/db").json() == {"status": "ok"}


def test_plain_health_still_never_touches_the_database():
    no_connection()
    assert client.get("/health").status_code == 200


# ── ENV=production ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("path, body", SIMULATED)
def test_in_production_the_test_routes_are_404_for_everyone(monkeypatch, path, body):
    monkeypatch.setattr(config, "ENV", "production")
    no_connection()
    assert client.post(path, json=body).status_code == 404                                     # anonymous (not 401)
    assert client.post(path, json=body, headers={"Authorization": "Bearer junk"}).status_code == 404   # a bad token (not 401)
    assert client.post(path, json={"nonsense": 1}).status_code == 404                           # a bad body (not 422)
    assert client.post(path).status_code == 404                                                 # no body at all
    assert client.post(path, json=body).json() == {"detail": "Not Found"}                       # the same words as an unknown route


@pytest.mark.parametrize("path, body", SIMULATED)
def test_outside_production_the_test_routes_exist(sign_in_configured, monkeypatch, path, body):
    for env in ("development", "test", "staging"):
        monkeypatch.setattr(config, "ENV", env)
        no_connection()
        assert client.post(path, json=body).status_code == 401, (env, path)                    # there, and asking for a sign-in


def test_in_production_the_rest_of_the_wallet_and_payments_still_exist(sign_in_configured, monkeypatch):
    monkeypatch.setattr(config, "ENV", "production")
    no_connection()
    for method, path in [("get", "/wallet"), ("post", "/payments/wallet"), ("post", "/payments/start"), ("post", "/payments/verify"),
                         ("post", "/orders/x1/cancel"), ("get", "/health")]:
        assert client.request(method.upper(), path, json={} if method == "post" else None).status_code != 404 or path == "/orders/x1/cancel", path
    for method, path in [("get", "/wallet"), ("post", "/payments/wallet")]:
        assert client.request(method.upper(), path, json={} if method == "post" else None).status_code == 401


def test_is_production_reads_the_setting_at_call_time(monkeypatch):
    for value, expected in [("production", True), ("development", False), ("", False), ("prod", False)]:
        monkeypatch.setattr(config, "ENV", value)
        assert config.is_production() is expected


def test_the_env_value_is_case_and_blank_tolerant(monkeypatch):
    import importlib
    for raw, expected in [("Production", "production"), (" PRODUCTION ", "production"), ("", "development"), (None, "development")]:
        if raw is None:
            monkeypatch.delenv("ENV", raising=False)
        else:
            monkeypatch.setenv("ENV", raw)
        try:
            assert importlib.reload(config).ENV == expected
        finally:
            monkeypatch.delenv("ENV", raising=False)
            importlib.reload(config)


def test_the_welcome_credit_still_works_in_production(db, anon_user, monkeypatch):
    monkeypatch.setattr(config, "ENV", "production")
    monkeypatch.setattr(config, "WELCOME_CREDIT_RUPEES", 2000)
    ensure_user(db, anon_user)
    assert wallet.balance(db, anon_user) == 2000 and wallet.ledger_problems(db, anon_user) == []


def test_the_default_welcome_credit_is_2000_and_inside_the_wallet_limit():
    import importlib, os
    saved = os.environ.pop("WELCOME_CREDIT_RUPEES", None)
    try:
        assert importlib.reload(config).WELCOME_CREDIT_RUPEES == 2000 <= wallet.MAX_BALANCE == 10000
    finally:
        if saved is not None:
            os.environ["WELCOME_CREDIT_RUPEES"] = saved
        importlib.reload(config)
