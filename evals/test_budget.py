"""The request budget must stop, pace and persist (Phase 10). Pure: a fake clock, no sleeping, no provider."""

import pytest
from budget import MAX_DAILY_BUDGET, Budget, BudgetExhausted, quota_day


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def make(tmp_path, budget=5, pace=10, clock=None):
    c = clock or Clock()
    return Budget(tmp_path, budget, pace, clock=c.now, sleep=c.sleep), c


def test_every_request_is_counted_and_the_hard_stop_comes_before_the_next(tmp_path):
    b, _ = make(tmp_path, budget=3)
    for _ in range(3):
        b.take("m")
    with pytest.raises(BudgetExhausted):
        b.take("m")
    assert b.used_today == 3 and b.this_run == {"m": 3}            # the refused request was not counted or sent


def test_the_budget_is_not_an_Exception(tmp_path):
    assert not issubclass(BudgetExhausted, Exception)             # llm.chat's `except Exception` must not swallow it


def test_the_count_survives_a_restart(tmp_path):
    b, c = make(tmp_path, budget=4)
    b.take("a"), b.take("b")
    b2, _ = make(tmp_path, budget=4, clock=c)
    assert b2.started_with == 2 and b2.used_today == 2
    b2.take("a"), b2.take("a")
    with pytest.raises(BudgetExhausted):
        b2.take("a")


def test_a_restart_does_not_reset_the_pace_window(tmp_path):
    b, c = make(tmp_path, budget=50, pace=3)
    for _ in range(3):
        b.take("m")
    b2, _ = make(tmp_path, budget=50, pace=3, clock=c)
    b2.take("m")
    assert c.slept and c.slept[0] > 0


def test_the_pace_waits_instead_of_bursting(tmp_path):
    b, c = make(tmp_path, budget=100, pace=10)
    start = c.t
    for _ in range(25):
        b.take("m")
    assert c.slept                                                # it had to wait
    assert c.t - start >= 60                                      # 25 requests at 10/min take over a minute
    times = [t for t in b._load()["recent"]]
    assert len([t for t in times if c.t - t < 60]) <= 10


def test_the_daily_cap_is_350_a_day_and_not_a_request_more(tmp_path):
    """D-087: 70% of Flash-Lite's 500 a day. Literals on purpose: raising the constant must fail this test."""
    assert MAX_DAILY_BUDGET == 350
    Budget(tmp_path, 350)                                          # the cap itself is allowed
    Budget(tmp_path, 150)                                          # the old cap is still fine
    for too_big in (351, 400, 500, 1000):
        with pytest.raises(ValueError):
            Budget(tmp_path, too_big)


def test_the_pace_cap_stays_10_a_minute(tmp_path):
    from budget import MAX_PACE_PER_MIN
    assert MAX_PACE_PER_MIN == 10
    Budget(tmp_path, 10, pace_per_min=10)
    with pytest.raises(ValueError):
        Budget(tmp_path, 10, pace_per_min=11)


def test_limits_are_enforced(tmp_path):
    with pytest.raises(ValueError):
        Budget(tmp_path, MAX_DAILY_BUDGET + 1)
    with pytest.raises(ValueError):
        Budget(tmp_path, 0)
    with pytest.raises(ValueError):
        Budget(tmp_path, 10, pace_per_min=11)


def test_the_day_is_the_pacific_day_not_the_ist_day():
    # 2026-10-22 00:30 IST = 2026-10-21 12:00 Pacific: still the 21st for Google's quota
    import datetime as dt
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    t = dt.datetime(2026, 10, 22, 0, 30, tzinfo=ist).timestamp()
    assert quota_day(t) == "2026-10-21"


def test_a_new_day_starts_at_zero(tmp_path):
    b, c = make(tmp_path, budget=2)
    b.take("m"), b.take("m")
    c.t += 24 * 3600
    assert b.used_today == 0
    b.take("m")
