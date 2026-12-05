"""The three limit answers and the low-messages counter (Session 39; Saif approved the wording and the "3 or fewer" rule).

Strict where it matters: the user must be told WHICH limit it was, the real allowed number, and the right reset time
(winter, summer and both daylight-saving change days); the shared cap is never revealed; the counter's numbers come
from the real slot count. The pure functions are tested at exact instants; the endpoint tests run on the local database."""

import datetime as dt

import pytest

from app import config
from app.agent import limits, store
from tests.test_chat_api import events, model, post, rows, signed_in, users  # noqa: F401  (fixtures used by name)
from tests.test_chat_daily_cap import set_today
from tests.test_chat_user_cap import set_user

UTC = dt.timezone.utc


def at(y, mo, d, h=0, mi=0, s=0) -> dt.datetime:
    return dt.datetime(y, mo, d, h, mi, s, tzinfo=UTC)


# ─── the reset time ──────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("now, reset", [
    (at(2026, 12, 5, 12, 51), at(2026, 12, 6, 8)),         # winter (PST, UTC-8): Pacific midnight = 08:00 UTC
    (at(2026, 7, 15, 12, 0), at(2026, 7, 16, 7)),          # summer (PDT, UTC-7): 07:00 UTC
    (at(2026, 12, 6, 7, 59, 59), at(2026, 12, 6, 8)),      # one second before the reset: this reset
    (at(2026, 12, 6, 8, 0, 0), at(2026, 12, 7, 8)),        # exactly at the reset: the NEXT one (a new day has begun)
    (at(2026, 3, 8, 10, 0), at(2026, 3, 9, 7)),            # spring-forward day (23 hours long): the next midnight is PDT
    (at(2026, 3, 7, 12, 0), at(2026, 3, 8, 8)),            # the day before it: still PST
    (at(2026, 11, 1, 12, 0), at(2026, 11, 2, 8)),          # fall-back day (25 hours long): the next midnight is PST
    (at(2026, 10, 31, 12, 0), at(2026, 11, 1, 7)),         # the day before it: PDT
    (at(2026, 12, 31, 20, 0), at(2027, 1, 1, 8)),          # across a year end
])
def test_the_next_reset_is_the_next_pacific_midnight(now, reset):
    assert limits.next_reset(now) == reset


def test_a_clock_without_a_zone_is_refused():
    with pytest.raises(ValueError):
        limits.next_reset(dt.datetime(2026, 12, 5, 12, 0))


def test_the_reset_is_the_same_instant_for_any_zone_the_clock_is_given_in():
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    assert limits.next_reset(at(2026, 12, 5, 12, 51).astimezone(ist)) == at(2026, 12, 6, 8)


@pytest.mark.parametrize("now, phrase", [
    (at(2026, 12, 5, 12, 51), "1:30 pm IST tomorrow"),     # 18:21 IST on the 5th; the reset is 13:30 IST on the 6th
    (at(2026, 7, 15, 12, 0), "12:30 pm IST tomorrow"),     # summer: one hour earlier in IST
    (at(2026, 12, 5, 20, 0), "1:30 pm IST today"),         # 01:30 IST on the 6th: the reset is later the same IST day
    (at(2026, 7, 15, 20, 0), "12:30 pm IST today"),
])
def test_the_reset_is_told_in_ist_with_today_or_tomorrow(now, phrase):
    assert limits.reset_phrase(limits.next_reset(now), now) == phrase


# ─── the wording, exactly ────────────────────────────────────────────────────────────────────────────────────

def test_the_user_limit_message_says_which_limit_how_many_and_when():
    now = at(2026, 12, 5, 12, 51)
    assert limits.user_daily_message(12, limits.next_reset(now), now) == (
        "You've used all 12 Dawat AI messages for today. They reset at 1:30 pm IST tomorrow. "
        "You can still edit your cart and check out from the Cart tab.")


def test_the_everyone_limit_message_is_different_and_says_it_is_not_the_users_fault():
    now = at(2026, 12, 5, 12, 51)
    msg = limits.global_daily_message(limits.next_reset(now), now)
    assert msg == ("Dawat AI is busy for everyone today. It's back at 1:30 pm IST tomorrow. "
                   "Meanwhile, you can still browse and use the Cart tab as usual.")
    assert "You've used" not in msg


def test_the_hourly_message_rounds_up_and_never_promises_sooner():
    assert limits.hourly_message(30, 1) == (
        "You've sent 30 Dawat AI messages in the last hour, which is the limit. Please try again in about 1 minute. "
        "You can still edit your cart and check out from the Cart tab.")
    assert "about 1 minute." in limits.hourly_message(30, 60)
    assert "about 2 minutes." in limits.hourly_message(30, 61)
    assert "about 15 minutes." in limits.hourly_message(30, 15 * 60)


def test_the_hourly_number_is_the_one_passed_in_not_a_fixed_thirty():
    assert "You've sent 25 Dawat AI messages" in limits.hourly_message(25, 60)
    assert "You've sent 7 Dawat AI messages" in limits.hourly_body(7, 60)["message"]


def test_seconds_until_never_goes_negative():
    r = at(2026, 12, 6, 8)
    assert limits.seconds_until(r, r - dt.timedelta(seconds=90)) == 90
    assert limits.seconds_until(r, r) == 0
    assert limits.seconds_until(r, r + dt.timedelta(seconds=5)) == 0


def test_the_three_messages_are_all_different():
    now = at(2026, 12, 5, 12, 51)
    r = limits.next_reset(now)
    assert len({limits.user_daily_message(12, r, now), limits.global_daily_message(r, now), limits.hourly_message(30, 600)}) == 3


def test_bodies_carry_the_numbers_and_the_shared_cap_stays_private():
    now = at(2026, 12, 5, 12, 51)
    u = limits.user_daily_body(12, 12, now)
    assert u["status"] == "user_daily_limit" and u["allowed"] == 12 and u["used"] == 12 and u["remaining"] == 0
    assert u["resets_at"] == "2026-12-06T08:00:00+00:00" and u["resets_in_s"] == 68_940
    g = limits.global_daily_body(now)
    assert g["status"] == "daily_limit" and g["resets_at"] == u["resets_at"] and g["resets_in_s"] == 68_940
    assert not ({"allowed", "used", "remaining", "limit"} & set(g))
    h = limits.hourly_body(30, 600)
    assert h == {"status": "rate_limited", "message": limits.hourly_message(30, 600), "allowed": 30, "retry_in_s": 600}


def test_remaining_never_goes_below_zero():
    assert [limits.remaining(12, n) for n in (0, 9, 12, 13)] == [12, 3, 0, 0]


# ─── the reset time agrees with the database's own Pacific-day arithmetic (the slot SQL) ──────────────────

@pytest.mark.parametrize("now", [at(2026, 12, 5, 12, 51), at(2026, 7, 15, 12), at(2026, 3, 8, 10), at(2026, 3, 8, 7, 59),
                                 at(2026, 3, 8, 8, 0), at(2026, 3, 9, 6, 59), at(2026, 3, 9, 7, 0), at(2026, 11, 1, 6, 59),
                                 at(2026, 11, 1, 7, 0), at(2026, 11, 2, 7, 59), at(2026, 11, 2, 8, 0), at(2026, 12, 31, 23, 59)])
def test_the_reset_matches_postgres_and_the_slot_day_really_changes_there(db, now):
    row = db.execute("""select ((date_trunc('day', %(n)s at time zone 'America/Los_Angeles') + interval '1 day')
                                at time zone 'America/Los_Angeles') as r,
                               (%(n)s at time zone 'America/Los_Angeles')::date as day_now,
                               ((%(r)s::timestamptz - interval '1 second') at time zone 'America/Los_Angeles')::date as day_before,
                               (%(r)s::timestamptz at time zone 'America/Los_Angeles')::date as day_at""",
                     {"n": now, "r": limits.next_reset(now)}).fetchone()
    assert row["r"] == limits.next_reset(now)
    assert row["day_before"] == row["day_now"] and row["day_at"] > row["day_now"]    # the slot day flips exactly at the reset


# ─── the endpoint ────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def caps(monkeypatch):
    monkeypatch.setattr(config, "CHAT_DAILY_CAP", 50)
    monkeypatch.setattr(config, "CHAT_USER_DAILY_CAP", 12)


def test_a_user_at_their_cap_is_told_their_own_limit_with_the_real_numbers(signed_in, db, users, caps, monkeypatch):
    set_user(db, users["priya"], 12)
    set_today(db, 7)
    script = model(monkeypatch)
    r = post(signed_in["priya"], {"message": "hi"})
    body = r.json()
    assert r.status_code == 429 and script.seen == []
    assert body["status"] == "user_daily_limit" and body["allowed"] == 12 and body["used"] == 12 and body["remaining"] == 0
    assert body["message"].startswith("You've used all 12 Dawat AI messages for today. They reset at ")
    assert body["message"].endswith("Cart tab.") and "IST" in body["message"]
    assert 0 < body["resets_in_s"] <= 25 * 3600
    assert dt.datetime.fromisoformat(body["resets_at"]).tzinfo is not None


def test_when_everyone_is_out_the_message_is_the_busy_for_everyone_one_and_hides_the_shared_cap(signed_in, db, caps, monkeypatch):
    set_today(db, 50)
    r = post(signed_in["priya"], {"message": "hi"})
    body = r.json()
    assert r.status_code == 429 and body["status"] == "daily_limit"
    assert body["message"].startswith("Dawat AI is busy for everyone today. It's back at ")
    assert not ({"allowed", "used", "remaining", "limit"} & set(body)) and "50" not in body["message"]
    assert body["resets_in_s"] > 0


def test_the_hourly_limit_is_told_with_minutes_and_the_number_allowed(signed_in, db, users, monkeypatch):
    conv = rows(db, "insert into public.conversations (user_id) values (%s) returning conversation_id", users["priya"])
    for i in range(30):
        db.execute("""insert into public.messages (conversation_id, role, content, created_at)
                      values (%s, 'user', %s, now() - interval '50 minutes')""", (conv[0]["conversation_id"], f"m{i}"))
    r = post(signed_in["priya"], {"message": "one more"})
    body = r.json()
    assert r.status_code == 429 and body["status"] == "rate_limited" and body["allowed"] == 30
    assert 590 <= body["retry_in_s"] <= 600                                  # the oldest is 50 minutes old: about 10 left
    assert "about 10 minutes." in body["message"] and "in the last hour" in body["message"]


def test_the_wait_is_measured_from_the_oldest_message_in_the_window(db, users):
    conv = rows(db, "insert into public.conversations (user_id) values (%s) returning conversation_id", users["priya"])
    for minutes in (10, 40, 59):
        db.execute("""insert into public.messages (conversation_id, role, content, created_at)
                      values (%s, 'user', 'x', now() - make_interval(mins => %s))""", (conv[0]["conversation_id"], minutes))
    assert 55 <= store.hourly_wait_seconds(db, users["priya"]) <= 61       # the OLDEST (59 min old) frees up in about a minute


def test_remaining_and_allowed_are_on_the_start_and_reply_events(signed_in, db, users, caps, monkeypatch):
    model(monkeypatch, "Hi Priya")
    ev = events(post(signed_in["priya"], {"message": "hi"}))
    start = next(d for e, d in ev if e == "start")
    reply = next(d for e, d in ev if e == "reply")
    assert (start["remaining"], start["allowed"]) == (11, 12)
    assert (reply["remaining"], reply["allowed"]) == (11, 12)


@pytest.mark.parametrize("already, left", [(8, 3), (9, 2), (10, 1), (11, 0)])
def test_the_remaining_number_counts_this_message_too(signed_in, db, users, caps, monkeypatch, already, left):
    set_user(db, users["priya"], already)
    model(monkeypatch, "ok")
    reply = next(d for e, d in events(post(signed_in["priya"], {"message": "hi"})) if e == "reply")
    assert reply["remaining"] == left and reply["allowed"] == 12


def test_the_counter_follows_the_configured_cap_not_a_fixed_twelve(signed_in, db, users, caps, monkeypatch):
    monkeypatch.setattr(config, "CHAT_USER_DAILY_CAP", 5)
    model(monkeypatch, "ok")
    reply = next(d for e, d in events(post(signed_in["priya"], {"message": "hi"})) if e == "reply")
    assert (reply["remaining"], reply["allowed"]) == (4, 5)
    set_user(db, users["priya"], 5)
    r = post(signed_in["priya"], {"message": "again"})
    assert r.json()["allowed"] == 5 and r.json()["message"].startswith("You've used all 5 Dawat AI messages")


def test_a_refused_message_costs_no_slot_and_the_counter_does_not_move(signed_in, db, users, caps, monkeypatch):
    set_user(db, users["priya"], 12)
    post(signed_in["priya"], {"message": "hi"})
    assert store.user_count_today(db, users["priya"]) == 12
    set_user(db, users["arjun"], 3)
    set_today(db, 50)                                                        # everyone is out: arjun's slot is given back
    post(signed_in["arjun"], {"message": "hi"})
    assert store.user_count_today(db, users["arjun"]) == 3


# ── the last message pauses the app's box at once (backlog from Session 39) ────────────────────────────────────────────

@pytest.mark.parametrize("already", [0, 5, 9, 10])
def test_only_the_last_message_carries_a_reset_time(signed_in, db, users, caps, monkeypatch, already):
    set_user(db, users["priya"], already)
    model(monkeypatch, "ok")
    ev = events(post(signed_in["priya"], {"message": "hi"}))
    for name in ("start", "reply"):
        d = next(d for e, d in ev if e == name)
        assert d["remaining"] > 0 and "resets_in_s" not in d


def test_the_twelfth_message_carries_the_seconds_to_the_pacific_midnight_on_start_and_reply(signed_in, db, users, caps, monkeypatch):
    set_user(db, users["priya"], 11)
    model(monkeypatch, "ok")
    ev = events(post(signed_in["priya"], {"message": "hi"}))
    now = store.db_now(db)
    want = limits.seconds_until(limits.next_reset(now), now)
    for name in ("start", "reply"):
        d = next(d for e, d in ev if e == name)
        assert d["remaining"] == 0 and d["allowed"] == 12
        assert isinstance(d["resets_in_s"], int) and abs(d["resets_in_s"] - want) <= 5


def test_quota_fields_unit():
    now = dt.datetime(2026, 12, 5, 12, 0, tzinfo=dt.timezone.utc)
    d = limits.quota_fields(12, 12, now)
    assert d == {"remaining": 0, "allowed": 12, "resets_in_s": limits.seconds_until(limits.next_reset(now), now)}
    assert limits.quota_fields(12, 11, now) == {"remaining": 1, "allowed": 12}
    assert limits.quota_fields(12, 13, now)["remaining"] == 0 and "resets_in_s" in limits.quota_fields(12, 13, now)


def test_quota_fields_follow_the_clock_change_in_march():
    before = dt.datetime(2027, 3, 14, 6, 0, tzinfo=dt.timezone.utc)      # Pacific midnight on the 14th is 08:00 UTC; on the 15th, 07:00 UTC
    d = limits.quota_fields(12, 12, dt.datetime(2027, 3, 14, 9, 0, tzinfo=dt.timezone.utc))
    assert d["resets_in_s"] == 22 * 3600                                  # 09:00 UTC -> 07:00 UTC next day (summer time already started)
    assert limits.quota_fields(12, 12, before)["resets_in_s"] == 2 * 3600
