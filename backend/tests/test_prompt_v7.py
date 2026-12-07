"""Prompt v7 (D-089): the chat text no longer repeats the cards. Three prompt lines changed, and the planner's
"show the plans" sentence is swapped for a card sentence ON THE CHAT PATH ONLY: the MCP server has no cards, so
Claude Desktop must keep being told to show the plans."""

import json

import pytest

from app.agent import loop
from app.agent.loop import CARD_PLANS_NOTE, for_chat, run_turn
from app.agent.prompts import CURRENT, system_prompt
from app.planner.plan import SHOW_PLANS_NOTE
from app.tools.planner import plan_meal
from tests.test_agent_loop import PROMPT, Script
from tests.test_mcp_server import call, handler_for

DINNER = {"budget": 1000, "people": 4, "veg_count": 2, "non_spicy_count": 1, "meal_type": "dinner", "area": "Madhapur"}


def lines(version):
    return system_prompt(version)[0].splitlines()


def test_v7_is_current_and_differs_from_v6_in_exactly_the_three_card_lines():
    assert CURRENT in ("v7", "v8")                          # v7 stays loadable for the pass 1 and pass 2 records
    v6, v7 = lines("v6"), lines("v7")
    assert len(v6) == len(v7)
    changed = [i + 1 for i, (a, b) in enumerate(zip(v6, v7)) if a != b]
    assert changed == [24, 33, 43]


def test_v7_says_one_short_line_and_never_repeat_the_cards():
    text = system_prompt("v7")[0]
    assert "Your text: ONE short line on how they differ. Never repeat what the cards show." in text
    assert 'Your text: ONE short line, "Shall I place it?" Then wait.' in text
    assert "Your whole text is ONE short question in their language. Never repeat the card's items, prices or totals." in text
    assert "ALWAYS copy its diet_note" not in text and "Ask one short question about it" not in text


def test_v6_is_left_as_it_was_for_old_eval_runs():
    text = system_prompt("v6")[0]
    assert "ALWAYS copy its diet_note line word for word" in text and 'Ask "Shall I place it?" and wait.' in text


# ─── for_chat: the swap happens for an ok plan_meal and nothing else ─────────────────────────────────────────────
def planner_like(status="ok"):
    return {"status": status, "plans": [{"plan_id": "p1"}],
            "message": SHOW_PLANS_NOTE + " When the user picks one, call add_plan_to_cart with the same request and its plan_id."}


def test_an_ok_plan_meal_result_gets_the_card_sentence_and_keeps_the_rest():
    out = for_chat("plan_meal", planner_like())
    assert CARD_PLANS_NOTE in out["message"] and SHOW_PLANS_NOTE not in out["message"]
    assert out["message"].endswith("call add_plan_to_cart with the same request and its plan_id.")
    assert out["plans"] == planner_like()["plans"] and out["status"] == "ok"


@pytest.mark.parametrize("name, result", [
    ("search_dishes", planner_like()),                       # another tool
    ("plan_meal", planner_like("needs_info")),              # not an ok answer
    ("plan_meal", {"status": "ok", "plans": []}),            # no message
    ("plan_meal", {"status": "ok", "message": "something else entirely"}),   # the sentence isn't there: no crash, no change
])
def test_nothing_else_is_touched(name, result):
    assert for_chat(name, result) == result


def test_the_card_sentence_tells_the_model_to_say_one_line_and_not_to_repeat_the_cards():
    assert "ONE short line" in CARD_PLANS_NOTE
    assert "never repeat their items, prices or diet_note" in CARD_PLANS_NOTE
    assert "never change an item, a quantity or a price" in CARD_PLANS_NOTE        # the old safety clause stays


def test_the_real_planner_message_carries_the_sentence_the_swap_looks_for(db):
    out = plan_meal(db, DINNER)
    assert out["status"] == "ok" and SHOW_PLANS_NOTE in out["message"]          # a reworded planner can't silently skip the swap
    swapped = for_chat("plan_meal", out)
    assert CARD_PLANS_NOTE in swapped["message"] and "word for word" not in swapped["message"]
    assert swapped["plans"] == out["plans"]


def test_the_mcp_server_still_tells_its_client_to_show_the_plans(db, verifier, make_token, demo_users):
    err, plan = call(handler_for(db, verifier, make_token(demo_users[0])), "plan_meal", DINNER)
    assert not err and plan["status"] == "ok"
    assert SHOW_PLANS_NOTE in plan["message"] and CARD_PLANS_NOTE not in plan["message"]


def test_the_chat_loop_gives_the_model_the_card_sentence(db, demo_users):
    arjun = demo_users[0]
    script = Script([("plan_meal", DINNER)], "Three plans, pick one.")
    turn = run_turn(db, [], "dinner for 4", arjun, chat=script, **PROMPT)
    tool_messages = [m for step in script.seen for m in step if m.get("role") == "tool"]
    assert tool_messages, "the model was never shown the plan_meal result"
    body = json.loads(tool_messages[-1]["content"])
    assert CARD_PLANS_NOTE in body["message"] and "word for word" not in body["message"]
    assert turn.plans, "the plan cards are still built from the real result"
    assert loop.for_chat is for_chat
