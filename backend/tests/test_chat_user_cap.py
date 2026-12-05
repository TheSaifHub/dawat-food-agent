"""The per-user daily chat cap and the Pacific day (Phase 10 step 3, D-081).

A visitor can't use up everyone's messages; a refused message costs nobody a slot; two messages at once can't pass a
cap; the day is the Pacific day (Google's free quotas reset at Pacific midnight)."""

import datetime as dt
import threading
from zoneinfo import ZoneInfo

import psycopg
import pytest
from psycopg.rows import dict_row

from app import config
from app.agent import store
from app.api import chat as chat_api
from tests.test_chat_api import model, post, rows, signed_in, users  # noqa: F401  (fixtures used by name)
from tests.test_chat_daily_cap import counts, set_today, today_count

USER_CAP = 3


def pacific_today() -> dt.date:
    return dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()


def set_user(db, user_id, count: int) -> None:
    db.execute("""insert into public.chat_user_daily_usage (user_id, day, count) values (%s, %s, %s)
                  on conflict (user_id, day) do update set count = excluded.count""", (user_id, pacific_today(), count))


def user_count(db, user_id) -> int | None:
    r = db.execute("select count from public.chat_user_daily_usage where user_id = %s and day = %s",
                   (user_id, pacific_today())).fetchone()
    return r["count"] if r else None


@pytest.fixture
def caps(monkeypatch):
    monkeypatch.setattr(config, "CHAT_DAILY_CAP", 50)
    monkeypatch.setattr(config, "CHAT_USER_DAILY_CAP", USER_CAP)


def test_a_user_at_their_cap_gets_the_message_and_nothing_is_called_saved_or_counted(signed_in, db, users, caps, monkeypatch):
    set_today(db, 7)
    set_user(db, users["priya"], USER_CAP)
    before = counts(db, users["priya"])
    script = model(monkeypatch)                                            # no steps: any model call would fail
    r = post(signed_in["priya"], {"message": "biryani in Madhapur"})
    assert r.status_code == 429
    body = r.json()                                                        # the full wording and numbers: test_chat_limit_messages.py
    assert body["status"] == "user_daily_limit" and body["allowed"] == USER_CAP and body["remaining"] == 0
    assert str(USER_CAP) in body["message"] and "Cart tab" in body["message"] and body["resets_in_s"] > 0
    assert script.seen == [] and counts(db, users["priya"]) == before
    assert today_count(db) == 7 and user_count(db, users["priya"]) == USER_CAP      # the global count did not move


def test_one_users_cap_does_not_stop_another_user(signed_in, db, users, caps, monkeypatch):
    set_user(db, users["priya"], USER_CAP)
    model(monkeypatch, "Hi Arjun")
    assert post(signed_in["arjun"], {"message": "hi"}).status_code == 200
    assert user_count(db, users["arjun"]) == 1 and user_count(db, users["priya"]) == USER_CAP


def test_each_message_takes_one_slot_from_the_user_and_one_from_everyone(signed_in, db, users, caps, monkeypatch):
    set_today(db, 4)
    set_user(db, users["priya"], 1)
    model(monkeypatch, "Hi")
    assert post(signed_in["priya"], {"message": "hi"}).status_code == 200
    assert user_count(db, users["priya"]) == 2 and today_count(db) == 5


def test_the_last_slot_is_usable_and_the_next_message_is_refused(signed_in, db, users, caps, monkeypatch):
    set_user(db, users["priya"], USER_CAP - 1)
    model(monkeypatch, "Hi")
    assert post(signed_in["priya"], {"message": "hi"}).status_code == 200
    script = model(monkeypatch)
    assert post(signed_in["priya"], {"message": "again"}).status_code == 429 and script.seen == []


def test_when_everyone_is_out_the_users_slot_is_given_back(signed_in, db, users, monkeypatch):
    monkeypatch.setattr(config, "CHAT_DAILY_CAP", 5)
    monkeypatch.setattr(config, "CHAT_USER_DAILY_CAP", USER_CAP)
    set_today(db, 5)
    set_user(db, users["priya"], 1)
    script = model(monkeypatch)
    r = post(signed_in["priya"], {"message": "hi"})
    assert r.status_code == 429 and r.json()["status"] == "daily_limit" and script.seen == []
    assert user_count(db, users["priya"]) == 1 and today_count(db) == 5             # nobody was charged


def test_the_user_cap_is_checked_before_the_global_one(signed_in, db, users, monkeypatch):
    monkeypatch.setattr(config, "CHAT_DAILY_CAP", 5)
    monkeypatch.setattr(config, "CHAT_USER_DAILY_CAP", USER_CAP)
    set_today(db, 5)
    set_user(db, users["priya"], USER_CAP)
    assert post(signed_in["priya"], {"message": "hi"}).json()["status"] == "user_daily_limit"


def test_someone_elses_conversation_spends_no_user_slot(signed_in, db, users, caps, monkeypatch):
    conv = rows(db, "insert into public.conversations (user_id) values (%s) returning conversation_id", users["arjun"])
    r = post(signed_in["priya"], {"message": "hi", "conversation_id": str(conv[0]["conversation_id"])})
    assert r.status_code == 404 and user_count(db, users["priya"]) is None


def test_user_cap_zero_turns_chat_off_and_creates_no_row(db, users):
    assert store.take_user_slot(db, users["priya"], 0) is False and user_count(db, users["priya"]) is None


def test_take_user_slot_only_touches_the_given_users_row(db, users):
    assert store.take_user_slot(db, users["priya"], 5) is True
    assert user_count(db, users["priya"]) == 1 and user_count(db, users["arjun"]) is None


def test_the_day_is_the_pacific_day_not_the_ist_day(db):
    """12:30 AM IST on 26 Oct is 12:00 noon on 25 Oct in Pacific time: the quota day is still the 25th."""
    frozen = store.PACIFIC_DAY.replace("now()", "timestamptz '2026-10-25 19:00+00'")
    assert db.execute(f"select {frozen} as d").fetchone()["d"] == dt.date(2026, 10, 25)
    ist = db.execute("select (timestamptz '2026-10-25 19:00+00' at time zone 'Asia/Kolkata')::date as d").fetchone()["d"]
    assert ist == dt.date(2026, 10, 26)                                              # the two days really differ here
    # 8:00 PM Pacific on the 25th is 03:00 UTC on the 26th: UTC would be the wrong day here
    frozen = store.PACIFIC_DAY.replace("now()", "timestamptz '2026-10-26 03:00+00'")
    assert db.execute(f"select {frozen} as d").fetchone()["d"] == dt.date(2026, 10, 25)
    # just after Pacific midnight (07:30 UTC) the new day starts
    frozen = store.PACIFIC_DAY.replace("now()", "timestamptz '2026-10-26 07:30+00'")
    assert db.execute(f"select {frozen} as d").fetchone()["d"] == dt.date(2026, 10, 26)


def test_the_rows_are_keyed_by_the_pacific_day(db, users):
    store.take_user_slot(db, users["priya"], 5)
    store.take_daily_slot(db, 50)
    assert user_count(db, users["priya"]) == 1 and today_count(db) is not None


RACE_TIMEOUTS = "-c lock_timeout=2000 -c statement_timeout=10000"


@pytest.fixture
def race_user(db_conn):
    """A demo user's row for the race, put back exactly as it was even if the test times out or crashes.
    The cleanup runs with its own short timeouts and never raises past the test's own failure."""
    uid = db_conn.execute("select user_id from public.users where is_demo order by display_name limit 1").fetchone()["user_id"]
    today = pacific_today()
    saved = db_conn.execute("select count from public.chat_user_daily_usage where user_id = %s and day = %s",
                            (uid, today)).fetchone()
    yield uid, today
    with psycopg.connect(config.DATABASE_URL, autocommit=True, options="-c lock_timeout=2000 -c statement_timeout=5000",
                         row_factory=dict_row) as c:
        if saved is None:
            c.execute("delete from public.chat_user_daily_usage where user_id = %s and day = %s", (uid, today))
        else:
            c.execute("update public.chat_user_daily_usage set count = %s where user_id = %s and day = %s",
                      (saved["count"], uid, today))


def _race(uid, results, errors, start, cap):
    try:
        with psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row, prepare_threshold=None,
                             options=RACE_TIMEOUTS) as conn:
            start.wait(10)
            results.append(store.take_user_slot(conn, uid, cap))
    except Exception as e:                                 # a lock timeout or a connection problem: the test must fail
        errors.append(repr(e))


def test_messages_at_the_same_moment_cannot_pass_a_users_cap(db_conn, race_user):
    """8 messages from ONE user race for their last slot on separate connections: exactly one wins. Commits to the
    LOCAL test database (D-052); the fixture puts the row back."""
    uid, today = race_user
    db_conn.execute("""insert into public.chat_user_daily_usage (user_id, day, count) values (%s, %s, %s)
                       on conflict (user_id, day) do update set count = excluded.count""", (uid, today, USER_CAP - 1))
    start, results, errors = threading.Barrier(8), [], []
    threads = [threading.Thread(target=_race, args=(uid, results, errors, start, USER_CAP)) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(15)
    assert not [t for t in threads if t.is_alive()], "a race thread is still running"
    assert errors == []
    final = db_conn.execute("select count from public.chat_user_daily_usage where user_id = %s and day = %s",
                            (uid, today)).fetchone()
    assert len(results) == 8 and results.count(True) == 1 and final["count"] == USER_CAP


def _row(uid, today):
    with psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row,
                         options="-c lock_timeout=2000 -c statement_timeout=5000") as c:
        r = c.execute("select count from public.chat_user_daily_usage where user_id = %s and day = %s", (uid, today)).fetchone()
        return r["count"] if r else None


def test_the_cleanup_fixture_runs_even_when_the_test_really_fails(db_conn):
    """A REAL failure, in a child pytest run (order-independent): the inner test writes the race row and then raises.
    This test then checks the row is back to what it was. Its own finally puts the row back whatever happens, so a
    broken fixture can never leave a row behind (Session 31: it once did)."""
    import os
    import subprocess
    import sys
    from pathlib import Path
    uid = db_conn.execute("select user_id from public.users where is_demo order by display_name limit 1").fetchone()["user_id"]
    today = pacific_today()
    before = _row(uid, today)
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            str(Path(__file__).with_name("planted_crash_inner.py"))],
                           capture_output=True, text=True, timeout=120, env={**os.environ, "PLANTED_INNER": "1"})
        assert r.returncode == 1 and "1 failed" in r.stdout, r.stdout[-400:]      # the inner test really failed
        assert "planted crash" in r.stdout
        assert _row(uid, today) == before                                          # and the fixture cleaned up after it
    finally:
        with psycopg.connect(config.DATABASE_URL, autocommit=True, options="-c lock_timeout=2000 -c statement_timeout=5000") as c:
            if before is None:
                c.execute("delete from public.chat_user_daily_usage where user_id = %s and day = %s", (uid, today))
            else:
                c.execute("update public.chat_user_daily_usage set count = %s where user_id = %s and day = %s", (before, uid, today))
