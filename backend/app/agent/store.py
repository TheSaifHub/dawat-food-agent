"""Saving and loading Dawat AI conversations (Phase 6e, D-037). Plain functions on a connection, like the tools.

    open_conversation(conn, user_id, conversation_id=None) → conversation_id, or None if it isn't this user's
    load_history(conn, conversation_id) → the earlier messages, in the LLM's format, ready for run_turn
    save_turn(conn, conversation_id, turn) → the message_id of the reply (traces point at it)
    messages_in_last_hour(conn, user_id) → how many messages this user sent in the last hour (the usage limit)
    take_daily_slot(conn, cap) → True and counted, or False when today's global cap is reached (D-048)

Identity: every lookup is by (conversation_id AND user_id from the verified token). Another user's conversation is
answered exactly like one that doesn't exist (None), as with carts and orders (D-026).
"""

import json
import uuid
from contextlib import contextmanager

from psycopg import Connection
from psycopg.types.json import Jsonb

from app.agent.notes import clean_history

HISTORY_MESSAGES = 40       # the most recent messages replayed to the model (the token budget, D-033/D-035)
CONTENT_LIMIT = 20_000      # messages.content check (0003)


def open_conversation(conn: Connection, user_id: uuid.UUID, conversation_id=None) -> uuid.UUID | None:
    if conversation_id is None:
        return conn.execute("insert into public.conversations (user_id) values (%s) returning conversation_id",
                            (user_id,)).fetchone()["conversation_id"]
    try:
        cid = uuid.UUID(str(conversation_id))
    except ValueError:
        return None
    row = conn.execute("select conversation_id from public.conversations where conversation_id = %s and user_id = %s",
                       (cid, user_id)).fetchone()
    return row["conversation_id"] if row else None


def load_history(conn: Connection, conversation_id: uuid.UUID, limit: int = HISTORY_MESSAGES) -> list[dict]:
    """The last `limit` messages, starting at a user message so a tool call is never separated from its result.
    Private notes an old reply leaked are left out of what is read (D-122); the saved rows stay as they are."""
    rows = conn.execute("""select payload from public.messages where conversation_id = %s and payload is not null
                           order by message_id desc limit %s""", (conversation_id, limit)).fetchall()
    history = [r["payload"] for r in reversed(rows)]
    while history and history[0].get("role") != "user":
        history.pop(0)
    return clean_history(history)


def _readable(message: dict) -> str:
    """What messages.content holds: the text the chat shows, or a short label for tool traffic."""
    if message["role"] == "tool":
        return f"[{message.get('name', 'tool')} result]"
    if message.get("tool_calls"):
        return "[calls " + ", ".join(c["function"]["name"] for c in message["tool_calls"]) + "]"
    return (message.get("content") or "")[:CONTENT_LIMIT]


def save_turn(conn: Connection, conversation_id: uuid.UUID, turn) -> int:
    """Every message of the turn (payload as sent to the model) and every tool trace, in one transaction."""
    with conn.transaction():
        reply_id = None
        for m in turn.messages:
            payload = json.loads(json.dumps(m, default=str))           # plain JSON (LiteLLM objects included)
            reply_id = conn.execute("""insert into public.messages (conversation_id, role, content, payload)
                                       values (%s, %s, %s, %s) returning message_id""",
                                    (conversation_id, m["role"], _readable(m), Jsonb(payload))).fetchone()["message_id"]
        for t in turn.traces:
            conn.execute("""insert into public.agent_traces (conversation_id, message_id, step, tool_name, arguments,
                                result_summary, ok, error, latency_ms, provider, model, prompt_version)
                            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                         (conversation_id, reply_id, t["step"], t["tool_name"], Jsonb(t["arguments"]),
                          Jsonb(t["result_summary"]), t["ok"], t["error"], t["latency_ms"], t["provider"], t["model"],
                          t["prompt_version"]))
        conn.execute("update public.conversations set updated_at = now() where conversation_id = %s", (conversation_id,))
    return reply_id


def forget_card(conn: Connection, message_id: int) -> None:
    """Remove the confirmation card from a saved reply nobody saw (the client left before it was delivered), so the
    next message's yes can never act on it (D-075). The reply text and everything else stay."""
    from app.agent.cards import CARD_KEY
    from app.agent.picks import CHOICES_KEY       # a numbered list nobody saw can't be picked from either
    conn.execute("update public.messages set payload = payload - %s - %s where message_id = %s",
                 (CARD_KEY, CHOICES_KEY, message_id))


def messages_in_last_hour(conn: Connection, user_id: uuid.UUID) -> int:
    return conn.execute("""select count(*) as n from public.messages m join public.conversations c using (conversation_id)
                           where c.user_id = %s and m.role = 'user' and m.created_at > now() - interval '1 hour'""",
                        (user_id,)).fetchone()["n"]


PACIFIC_DAY = "(now() at time zone 'America/Los_Angeles')::date"     # Google's free quotas reset at Pacific midnight


def take_daily_slot(conn: Connection, cap: int) -> bool:
    """One message's slot from today's global count (D-048), or False at the cap. A single statement: the conflict
    update only fires while count < cap, so two messages at once can't both take the last slot. The day is the
    PACIFIC day (Phase 10 step 3), the day Google's free quotas run on."""
    if cap <= 0:
        return False
    row = conn.execute(f"""insert into public.chat_daily_usage as u (day, count)
                          values ({PACIFIC_DAY}, 1)
                          on conflict (day) do update set count = u.count + 1, updated_at = now()
                          where u.count < %s
                          returning u.count""", (cap,)).fetchone()
    return row is not None


def _take_user_count(conn: Connection, user_id: uuid.UUID, cap: int) -> int | None:
    """The user's count for the Pacific day AFTER taking one slot, or None at their cap (nothing taken)."""
    if cap <= 0:
        return None
    row = conn.execute(f"""insert into public.chat_user_daily_usage as u (user_id, day, count)
                          values (%s, {PACIFIC_DAY}, 1)
                          on conflict (user_id, day) do update set count = u.count + 1, updated_at = now()
                          where u.count < %s
                          returning u.count""", (user_id, cap)).fetchone()
    return None if row is None else row["count"]


def take_user_slot(conn: Connection, user_id: uuid.UUID, cap: int) -> bool:
    """One message's slot from THIS user's count for the Pacific day (migration 0016), or False at their cap. Atomic
    in the same way as take_daily_slot, and only ever touches the row of the user it is given."""
    return _take_user_count(conn, user_id, cap) is not None


def user_count_today(conn: Connection, user_id: uuid.UUID) -> int:
    """How many of today's (Pacific day) slots this user has used. Read only."""
    row = conn.execute(f"select count from public.chat_user_daily_usage where user_id = %s and day = {PACIFIC_DAY}",
                       (user_id,)).fetchone()
    return 0 if row is None else row["count"]


def db_now(conn: Connection):
    """The database's clock, the same one the Pacific-day slot SQL uses (aware, UTC)."""
    return conn.execute("select now() as t").fetchone()["t"]


def hourly_wait_seconds(conn: Connection, user_id: uuid.UUID) -> int:
    """Seconds until this user's oldest message in the last hour is an hour old (when one more can be sent)."""
    row = conn.execute("""select extract(epoch from (min(m.created_at) + interval '1 hour' - now())) as s
                          from public.messages m join public.conversations c using (conversation_id)
                          where c.user_id = %s and m.role = 'user' and m.created_at > now() - interval '1 hour'""",
                       (user_id,)).fetchone()
    return 60 if row is None or row["s"] is None else max(1, int(row["s"]))


class _GlobalFull(Exception):
    pass


def take_chat_slots(conn: Connection, user_id: uuid.UUID, global_cap: int, user_cap: int) -> str:
    """Both daily slots for one message: "ok", "user_daily_limit" (this user is out) or "daily_limit" (everyone is out).
    The user's slot is taken first; if the global cap then refuses, the user's slot is given back (a savepoint), so a
    refused message never costs anyone a slot."""
    return take_chat_slots_counted(conn, user_id, global_cap, user_cap)[0]


def take_chat_slots_counted(conn: Connection, user_id: uuid.UUID, global_cap: int, user_cap: int) -> tuple[str, int]:
    """take_chat_slots, plus how many of the user's slots are used afterwards (0 when refused for the shared cap
    after giving the slot back; user_cap when refused for their own)."""
    used = 0
    try:
        with conn.transaction():
            used = _take_user_count(conn, user_id, user_cap)
            if used is None:
                return "user_daily_limit", user_cap
            if not take_daily_slot(conn, global_cap):
                raise _GlobalFull
    except _GlobalFull:
        return "daily_limit", 0
    return "ok", used


@contextmanager
def user_turn_lock(conn: Connection, user_id: uuid.UUID):
    """One chat turn at a time per user (D-046, fourth rule-breaker run): two messages sent at once both loaded the
    same history and both used one diet card. A session-level advisory lock on the turn's own connection; the second
    request waits, then loads the history the first one saved."""
    conn.execute("select pg_advisory_lock(hashtextextended(%s, 46))", (str(user_id),))
    try:
        yield
    finally:
        conn.execute("select pg_advisory_unlock(hashtextextended(%s, 46))", (str(user_id),))
