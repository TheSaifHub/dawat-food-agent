"""The three "you can't chat right now" answers, and the numbers behind them (Session 39; Saif approved the wording).

Pure functions only: no database, no clock. The caller passes `now`, so every case is testable at an exact instant,
including the two daylight-saving changes. The wording is built here, by code, from the real caps and the real reset
time. The app never types a number or a time of its own.

Which limit was hit, and what the user is told:
  user_daily_limit  this user used all their messages today        "You've used all 12 ... resets at 1:30 pm IST tomorrow"
  daily_limit       everyone's shared daily cap is used up         "Dawat AI is busy for everyone today ..."
  rate_limited      this user sent too many messages in an hour    "... try again in about N minutes"

The day is the PACIFIC day (Google's free quotas reset at Pacific midnight; the slot SQL in store.py uses the same zone).
The reset time is shown in IST because the demo is for Hyderabad. Pacific midnight is 12:30 pm IST in summer (PDT) and
1:30 pm IST in winter (PST); zoneinfo knows which, so no offset is written down here.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
IST = ZoneInfo("Asia/Kolkata")
LOW_COUNTER_AT = 3          # the app shows "N messages left" only when this many or fewer remain

CART_NOTE = "You can still edit your cart and check out from the Cart tab."


def next_reset(now: datetime) -> datetime:
    """The next Pacific midnight after `now`, as an aware UTC datetime. `now` must be timezone-aware."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local = now.astimezone(PACIFIC)
    tomorrow = local.date() + timedelta(days=1)
    return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=PACIFIC).astimezone(timezone.utc)


def seconds_until(reset: datetime, now: datetime) -> int:
    return max(0, int((reset - now).total_seconds()))


def reset_phrase(reset: datetime, now: datetime) -> str:
    """"1:30 pm IST tomorrow" (or "today", when the reset falls on the same IST calendar day as `now`)."""
    r = reset.astimezone(IST)
    hour = r.hour % 12 or 12
    clock = f"{hour}:{r.minute:02d} {'am' if r.hour < 12 else 'pm'} IST"
    day = "today" if r.date() == now.astimezone(IST).date() else "tomorrow"
    return f"{clock} {day}"


def remaining(allowed: int, used: int) -> int:
    return max(0, allowed - used)


def user_daily_message(allowed: int, reset: datetime, now: datetime) -> str:
    return (f"You've used all {allowed} Dawat AI messages for today. They reset at {reset_phrase(reset, now)}. "
            f"{CART_NOTE}")


def global_daily_message(reset: datetime, now: datetime) -> str:
    return (f"Dawat AI is busy for everyone today. It's back at {reset_phrase(reset, now)}. "
            "Meanwhile, you can still browse and use the Cart tab as usual.")


def hourly_message(allowed: int, wait_s: int) -> str:
    minutes = max(1, -(-wait_s // 60))           # round up: never promise sooner than it is
    unit = "minute" if minutes == 1 else "minutes"
    return (f"You've sent {allowed} Dawat AI messages in the last hour, which is the limit. "
            f"Please try again in about {minutes} {unit}. {CART_NOTE}")


def quota_fields(allowed: int, used: int, now: datetime) -> dict:
    """What `start` and `reply` carry: {remaining, allowed}, plus `resets_in_s` ONLY when this message was the last one,
    so the app can pause the box at once instead of waiting for the next 429."""
    left = remaining(allowed, used)
    out = {"remaining": left, "allowed": allowed}
    if left == 0:
        out["resets_in_s"] = seconds_until(next_reset(now), now)
    return out


def user_daily_body(allowed: int, used: int, now: datetime) -> dict:
    reset = next_reset(now)
    return {"status": "user_daily_limit", "message": user_daily_message(allowed, reset, now),
            "allowed": allowed, "used": min(used, allowed), "remaining": 0,
            "resets_at": reset.isoformat(), "resets_in_s": seconds_until(reset, now)}


def global_daily_body(now: datetime) -> dict:
    """Nothing about the shared cap or its count is sent: only that it is full and when it resets."""
    reset = next_reset(now)
    return {"status": "daily_limit", "message": global_daily_message(reset, now),
            "resets_at": reset.isoformat(), "resets_in_s": seconds_until(reset, now)}


def hourly_body(allowed: int, wait_s: int) -> dict:
    return {"status": "rate_limited", "message": hourly_message(allowed, wait_s),
            "allowed": allowed, "retry_in_s": wait_s}
