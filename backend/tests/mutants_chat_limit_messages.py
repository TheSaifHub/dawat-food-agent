"""Planted-bug runner for the limit messages and the low counter (Session 39).

    .venv\\Scripts\\python backend\\tests\\mutants_chat_limit_messages.py

Same method as mutants_chat_caps.py: ONE change in app code per mutant, related tests run with -x, the file is put back and
compared byte for byte. Saif's list: swapped messages, a wrong cap number, a wrong reset time, daylight saving, and more."""

import sys

import mutants_chat_caps as base

base.TESTS = ["backend/tests/test_chat_limit_messages.py", "backend/tests/test_chat_user_cap.py",
              "backend/tests/test_chat_daily_cap.py", "backend/tests/test_chat_api.py"]
L = "agent/limits.py"
base.MUTANTS = [
    # swapped messages / wrong branch
    ("swap: the user limit gets the everyone message", "api/chat.py", "limits.user_daily_body(allowed, used, store.db_now(conn))",
     "limits.global_daily_body(store.db_now(conn))"),
    ("swap: the everyone limit gets the user message", "api/chat.py", "limits.global_daily_body(store.db_now(conn)), status_code=429)",
     "limits.user_daily_body(allowed, used, store.db_now(conn)), status_code=429)"),
    ("swap: the hourly limit gets the user daily wording", L, "return (f\"You've sent {allowed} Dawat AI messages in the last hour, which is the limit. \"",
     "return (f\"You've used all {allowed} Dawat AI messages for today. \""),
    ("swap: the user message text says busy for everyone", L, "return (f\"You've used all {allowed} Dawat AI messages for today. They reset at",
     "return (f\"Dawat AI is busy for everyone today. {allowed} reset at"),
    # wrong cap number
    ("number: the user message hard-codes 12", L, "You've used all {allowed} Dawat AI messages", "You've used all 12 Dawat AI messages"),
    ("number: allowed in the body is the global cap", "api/chat.py", "limits.user_daily_body(allowed, used,", "limits.user_daily_body(config.CHAT_DAILY_CAP, used,"),
    ("number: the hourly message hard-codes 30", L, "You've sent {allowed} Dawat AI messages in the last hour", "You've sent 30 Dawat AI messages in the last hour"),
    ("number: remaining is allowed minus used minus one", L, "return max(0, allowed - used)", "return max(0, allowed - used - 1)"),
    ("number: remaining ignores this message", "api/chat.py", "limits.remaining(allowed, used)", "limits.remaining(allowed, used - 1)"),
    ("number: remaining may go negative", L, "return max(0, allowed - used)", "return allowed - used"),
    ("number: the shared cap is revealed", L, '''    return {"status": "daily_limit", "message": global_daily_message(reset, now),
            "resets_at"''', '''    return {"status": "daily_limit", "message": global_daily_message(reset, now), "allowed": 100,
            "resets_at"'''),
    # wrong reset time / daylight saving
    ("reset: today's midnight, not the next", L, "tomorrow = local.date() + timedelta(days=1)", "tomorrow = local.date()"),
    ("reset: UTC midnight", L, "tzinfo=PACIFIC).astimezone(timezone.utc)", "tzinfo=timezone.utc)"),
    ("reset: a fixed UTC-8 offset (breaks summer and DST days)", L, "tzinfo=PACIFIC).astimezone(timezone.utc)",
     "tzinfo=timezone(timedelta(hours=-8))).astimezone(timezone.utc)"),
    ("reset: a fixed +24 hours from now", L, "    local = now.astimezone(PACIFIC)\n", "    return now + timedelta(hours=24)\n    local = now.astimezone(PACIFIC)\n"),
    ("reset: the IST day is taken in UTC", L, "r.date() == now.astimezone(IST).date()", "r.date() == now.astimezone(timezone.utc).date()"),
    ("reset: IST shown as +5:00", L, 'IST = ZoneInfo("Asia/Kolkata")', "IST = timezone(timedelta(hours=5))"),
    ("reset: 12-hour clock wrong at noon", L, "hour = r.hour % 12 or 12", "hour = r.hour % 12"),
    ("reset: am/pm swapped", L, "'am' if r.hour < 12 else 'pm'", "'pm' if r.hour < 12 else 'am'"),
    ("reset: seconds-until negative allowed", L, "return max(0, int((reset - now).total_seconds()))", "return int((reset - now).total_seconds())"),
    ("reset: a naive clock is accepted", L, "    if now.tzinfo is None:\n        raise ValueError(\"now must be timezone-aware\")\n", ""),
    ("reset: the body sends the reset in the wrong field", L, '"resets_at": reset.isoformat(), "resets_in_s": seconds_until(reset, now)}\n\n\ndef global_daily_body',
     '"resets_at": now.isoformat(), "resets_in_s": seconds_until(reset, now)}\n\n\ndef global_daily_body'),
    # hourly
    ("hourly: minutes rounded down", L, "minutes = max(1, -(-wait_s // 60))", "minutes = max(1, wait_s // 60)"),
    ("hourly: always plural", L, "unit = \"minute\" if minutes == 1 else \"minutes\"", "unit = \"minutes\""),
    ("hourly: the wait is the newest message's, not the oldest", "agent/store.py", "min(m.created_at) + interval '1 hour'", "max(m.created_at) + interval '1 hour'"),
    # counter on the events
    ("counter: not on the start event", "api/chat.py", 'yield _sse("start", {"conversation_id": str(conversation_id), **quota})', 'yield _sse("start", {"conversation_id": str(conversation_id)})'),
    ("counter: not on the reply event", "api/chat.py", '"ledger": turn.ledger, **quota}))', '"ledger": turn.ledger}))'),
    ("counter: cart note dropped", L, 'CART_NOTE = "You can still edit your cart and check out from the Cart tab."', 'CART_NOTE = ""'),
    ("counter: the user slot is not returned when the shared cap refuses", "agent/store.py", '        return "daily_limit", 0', '        return "daily_limit", user_cap'),
]

if __name__ == "__main__":
    sys.exit(base.main())
