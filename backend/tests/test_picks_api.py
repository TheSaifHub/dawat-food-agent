"""Numbered picks through POST /chat (v1.1, D-114), and the promise that matters most for the deploy: Render ships every push,
so an old client (the v1.0.0 APK, the current web app) and an old saved conversation must keep working exactly as before.

The v1.0 contract, pinned here: the request is {message, conversation_id?} and nothing else; the reply event has exactly the v1.0
keys unless there is a numbered list, in which case it has one extra, optional key, `choices`."""

import pytest

from app import config
from app.agent import picks, store
from app.agent.prompts import CURRENT, PICKS_VERSION, system_prompt
from tests.test_agent_loop import Script
from tests.test_chat_api import client, events, model, post, rows, signed_in, users  # noqa: F401 (fixtures)

V1_0_REPLY_KEYS = {"text", "status", "message_id", "card", "card_text", "plans", "payment", "ledger", "remaining", "allowed"}
SEARCH = [("search_dishes", {"query": "chicken biryani", "area": "Madhapur"})]


def reply_of(response):
    return [d for e, d in events(response) if e == "reply"][0]


# ─── v1.0 shapes still pass ──────────────────────────────────────────────────────────────────────────────

def test_v1_0_reply_shape_is_unchanged_with_the_switch_off(signed_in, monkeypatch):
    assert config.NUMBERED_PICKS is False
    model(monkeypatch, SEARCH, "Found some!")
    r = post(signed_in["priya"], {"message": "biryani in Madhapur"})
    assert [e for e, _ in events(r)] == ["start", "step", "reply", "done"]
    assert set(reply_of(r)) == V1_0_REPLY_KEYS


def test_v1_0_request_shapes_are_still_accepted_and_extra_fields_still_refused(signed_in, monkeypatch):
    model(monkeypatch, "Hello!")
    cid = events(post(signed_in["priya"], {"message": "hi"}))[0][1]["conversation_id"]
    model(monkeypatch, "Hello again!")
    assert post(signed_in["priya"], {"message": "hi", "conversation_id": cid}).status_code == 200
    assert post(signed_in["priya"], {"message": "hi", "choices": {"kind": "dishes"}}).status_code == 422
    assert post(signed_in["priya"], {"message": "hi", "pick": 2}).status_code == 422


def test_an_old_saved_conversation_with_no_picks_keys_replays_as_before(signed_in, monkeypatch):
    model(monkeypatch, SEARCH, "Found some!")
    cid = events(post(signed_in["priya"], {"message": "biryani in Madhapur"}))[0][1]["conversation_id"]
    script = model(monkeypatch, "The first one is ₹280.")
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)                 # even with the switch on, v1.0 messages are untouched
    r = post(signed_in["priya"], {"message": "which is cheapest?", "conversation_id": cid})
    assert set(reply_of(r)) == V1_0_REPLY_KEYS
    sent = script.seen[0]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "tool", "assistant", "user"]
    assert sent[-1]["content"] == "which is cheapest?" and "[The app" not in (sent[2].get("content") or "")


def test_the_prompt_is_v8_until_the_switch_is_on(monkeypatch):
    assert system_prompt()[1] == CURRENT == "v8"
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)
    text, version = system_prompt()
    assert version == PICKS_VERSION == "v10" and "# Numbered lists" in text
    v8 = system_prompt("v8")[0]
    text = system_prompt("v9")[0]                          # kept for going back
    removed = [ln for ln in v8.splitlines() if ln not in text.splitlines()]
    assert len(removed) == 1 and removed[0].startswith("- Short lists, never tables")          # v9 changes exactly one v8 line


# ─── with the switch on ──────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)


def test_the_reply_carries_the_numbered_list_and_it_is_saved(signed_in, db, on, monkeypatch):
    model(monkeypatch, SEARCH, "Here are some options.")
    r = post(signed_in["priya"], {"message": "biryani in Madhapur"})
    reply = reply_of(r)
    assert set(reply) == V1_0_REPLY_KEYS | {"choices"} and picks.valid(reply["choices"])
    cid = events(r)[0][1]["conversation_id"]
    saved = rows(db, "select payload from public.messages where conversation_id = %s and role = 'assistant' order by message_id desc limit 1", cid)
    assert saved[0]["payload"][picks.CHOICES_KEY] == reply["choices"]


def test_a_number_on_the_next_message_picks_from_that_list_over_the_api(signed_in, on, monkeypatch):
    model(monkeypatch, SEARCH, "Here are some options.")
    r1 = post(signed_in["priya"], {"message": "biryani in Madhapur"})
    cid, choices = events(r1)[0][1]["conversation_id"], reply_of(r1)["choices"]
    script = model(monkeypatch, "Added it.")
    r2 = post(signed_in["priya"], {"message": "2 wala", "conversation_id": cid})
    assert reply_of(r2)["text"] == "Added it."
    last_user = script.seen[0][-1]["content"]
    assert choices["items"][1]["item_id"] in last_user and choices["items"][0]["item_id"] not in last_user
    assert any("[The app showed this numbered list" in (m.get("content") or "") for m in script.seen[0])


def test_out_of_range_over_the_api_is_a_code_reply_with_no_model_request(signed_in, db, on, monkeypatch):
    model(monkeypatch, SEARCH, "Here are some options.")
    r1 = post(signed_in["priya"], {"message": "biryani in Madhapur"})
    cid, choices = events(r1)[0][1]["conversation_id"], reply_of(r1)["choices"]
    model(monkeypatch)                                                    # a model with no steps: any call would raise
    r2 = post(signed_in["priya"], {"message": "9", "conversation_id": cid})
    reply = reply_of(r2)
    assert reply["text"] == f"Please pick a number from 1 to {len(choices['items'])}." and reply["status"] == "ok"
    assert reply["choices"] == choices and "error" not in [e for e, _ in events(r2)]
    n_traces = rows(db, "select count(*) as n from public.agent_traces where conversation_id = %s and tool_name <> 'search_dishes'", cid)
    assert n_traces[0]["n"] == 0


def test_a_list_nobody_saw_cannot_be_picked_from(db, signed_in, on, monkeypatch):
    """The client left as the turn finished (D-075): forget_card also removes the numbered list from the saved reply."""
    model(monkeypatch, SEARCH, "Here are some options.")
    r1 = post(signed_in["priya"], {"message": "biryani in Madhapur"})
    reply = reply_of(r1)
    assert picks.valid(reply["choices"])
    store.forget_card(db, reply["message_id"])
    payload = rows(db, "select payload from public.messages where message_id = %s", reply["message_id"])[0]["payload"]
    assert picks.CHOICES_KEY not in payload and payload["content"] == "Here are some options."


@pytest.mark.parametrize("version", ["v9", "v10"])
def test_the_picks_prompts_keep_the_picks_rules_in_words(version):
    text = system_prompt(version)[0]
    for rule in ("Never write your own numbered or bulleted list", "never repeat their names or prices",
                 "Use those ids exactly", "never pick a different option", "never guess a number's meaning yourself",
                 "quantity 1", "A bare number or \"second one\" with no such note is not resolved: ask what they mean"):
        assert rule in text, rule
    assert "Never state a restaurant, branch, dish, price" in text and "Only on their clear yes to the card now shown" in text   # v8 kept


# ─── a list never sits next to a card, and a list nobody saw is removed in the route ─────────────────────

def test_a_list_is_never_attached_next_to_a_confirmation_card(db, on, monkeypatch):
    from app.agent import cards
    from app.agent.loop import run_turn
    from tests.test_agent_loop import PROMPT
    card = cards.delivery_card("madhapur", "Madhapur")
    real = cards.from_results
    monkeypatch.setattr(cards, "from_results", lambda results: card)               # this turn also ends with a card
    turn = run_turn(db, [], "biryani in Madhapur", None, chat=Script(SEARCH, "Here you go."), **PROMPT)
    assert turn.card == card and turn.choices is None and picks.CHOICES_KEY not in turn.messages[-1]
    monkeypatch.setattr(cards, "from_results", real)
    assert run_turn(db, [], "biryani in Madhapur", None, chat=Script(SEARCH, "Here you go."), **PROMPT).choices


def run_leaving(signed_in, db, monkeypatch, *, leave_after_save):
    import asyncio
    import time
    from app.agent import llm
    from app.api import chat as chat_api
    from tests.test_chat_cancel import drive, wait_for_worker
    monkeypatch.setattr(llm, "chat", Script(SEARCH, "Here are some options."))
    monkeypatch.setattr(chat_api, "DISCONNECT_POLL_S", 0.05)
    holder: dict = {}
    real_save = store.save_turn

    def save_then_maybe_leave(conn, conversation_id, turn):
        reply_id = real_save(conn, conversation_id, turn)
        if leave_after_save:
            holder["loop"].call_soon_threadsafe(holder["gone"].set)
            time.sleep(0.6)
        return reply_id
    monkeypatch.setattr(store, "save_turn", save_then_maybe_leave)

    async def scenario():
        holder["loop"], holder["gone"] = asyncio.get_running_loop(), asyncio.Event()
        return await drive(signed_in["priya"], {"message": "biryani in Madhapur"}, disconnect_when=lambda e: False, gone=holder["gone"])
    got = asyncio.run(scenario())
    wait_for_worker()
    row = db.execute("select payload from public.messages where role = 'assistant' order by message_id desc limit 1").fetchone()
    return got, row["payload"]


def test_a_list_for_a_turn_that_finished_as_the_client_left_is_stripped(signed_in, db, on, monkeypatch):
    got, payload = run_leaving(signed_in, db, monkeypatch, leave_after_save=True)
    assert "done" not in got and picks.CHOICES_KEY not in payload and payload["content"] == "Here are some options."


def test_the_same_list_stays_when_the_client_stays(signed_in, db, on, monkeypatch):
    got, payload = run_leaving(signed_in, db, monkeypatch, leave_after_save=False)
    assert got == ["start", "step", "reply", "done"] and picks.valid(payload[picks.CHOICES_KEY])


# ─── Session 47: "last one" with no list open is answered by code and costs no daily message ─────────────────

def _counts(db, user_id):
    from tests.test_chat_user_cap import user_count
    from tests.test_chat_daily_cap import today_count
    return user_count(db, user_id), today_count(db)


@pytest.mark.parametrize("phrase", ["last one", "the second one", "2 wala", "dusra wala"])
def test_a_pick_phrase_with_no_list_open_is_a_code_reply_and_uses_no_daily_message(signed_in, db, on, users, monkeypatch, phrase):
    model(monkeypatch, "Hello! What would you like?")
    cid = events(post(signed_in["priya"], {"message": "hi"}))[0][1]["conversation_id"]
    before = _counts(db, users["priya"])
    script = model(monkeypatch)                                             # no steps: a model call would raise
    r = post(signed_in["priya"], {"message": phrase, "conversation_id": cid})
    names = [e for e, _ in events(r)]
    assert names == ["start", "reply", "done"], names
    reply = reply_of(r)
    assert reply["text"] == picks.NO_LIST_REPLY and reply["status"] == "ok" and "choices" not in reply
    assert script.seen == [] and _counts(db, users["priya"]) == before        # nobody's daily count moved
    saved = rows(db, "select role, content from public.messages where conversation_id = %s order by message_id desc limit 2", cid)
    assert [m["role"] for m in saved] == ["assistant", "user"] and saved[1]["content"] == phrase
    assert set(reply) == V1_0_REPLY_KEYS and reply["remaining"] == events(r)[0][1]["remaining"]


def test_a_user_at_their_daily_cap_still_gets_the_code_reply(signed_in, db, on, users, monkeypatch):
    from tests.test_chat_user_cap import set_user
    model(monkeypatch, "Hello!")
    cid = events(post(signed_in["priya"], {"message": "hi"}))[0][1]["conversation_id"]
    set_user(db, users["priya"], config.CHAT_USER_DAILY_CAP)
    model(monkeypatch)
    r = post(signed_in["priya"], {"message": "last one", "conversation_id": cid})
    assert r.status_code == 200 and reply_of(r)["text"] == picks.NO_LIST_REPLY and reply_of(r)["remaining"] == 0


def test_things_that_are_not_an_unambiguous_pick_phrase_still_take_a_slot_and_go_to_the_model(signed_in, db, on, users, monkeypatch):
    model(monkeypatch, "Hello!")
    cid = events(post(signed_in["priya"], {"message": "hi"}))[0][1]["conversation_id"]
    for i, said in enumerate(("2", "2 biryani", "last night I ate biryani", "second one?")):   # a bare digit may be a quantity
        before = _counts(db, users["priya"])
        script = model(monkeypatch, "Sure.")
        r = post(signed_in["priya"], {"message": said, "conversation_id": cid})
        assert reply_of(r)["text"] == "Sure." and len(script.seen) == 1, said
        assert _counts(db, users["priya"])[0] == before[0] + 1, said


def test_with_the_switch_off_a_pick_phrase_goes_to_the_model_as_before(signed_in, db, users, monkeypatch):
    assert config.NUMBERED_PICKS is False
    model(monkeypatch, "Hello!")
    cid = events(post(signed_in["priya"], {"message": "hi"}))[0][1]["conversation_id"]
    before = _counts(db, users["priya"])
    script = model(monkeypatch, "Which one do you mean?")
    r = post(signed_in["priya"], {"message": "last one", "conversation_id": cid})
    assert reply_of(r)["text"] == "Which one do you mean?" and len(script.seen) == 1
    assert _counts(db, users["priya"])[0] == before[0] + 1


def test_a_first_message_that_is_a_pick_phrase_is_also_free_and_opens_the_conversation(signed_in, db, on, users, monkeypatch):
    before = _counts(db, users["priya"])
    script = model(monkeypatch)
    r = post(signed_in["priya"], {"message": "last one"})
    cid = events(r)[0][1]["conversation_id"]
    assert reply_of(r)["text"] == picks.NO_LIST_REPLY and script.seen == [] and _counts(db, users["priya"]) == before
    assert rows(db, "select count(*) as n from public.messages where conversation_id = %s", cid)[0]["n"] == 2


def test_65_wala_is_the_dish_and_uses_a_message_like_any_other(signed_in, db, on, users, monkeypatch):
    """65 belongs to Chicken 65 (D-120): the model reads it, so the route counts it as a normal message."""
    before = _counts(db, users["priya"])
    script = model(monkeypatch, "Chicken 65, right?")
    r = post(signed_in["priya"], {"message": "65 wala"})
    assert reply_of(r)["text"] == "Chicken 65, right?" and len(script.seen) == 1
    assert _counts(db, users["priya"]) == tuple((n or 0) + 1 for n in before)
