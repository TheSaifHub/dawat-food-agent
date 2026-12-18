"""The numbered-picks eval cases and their checks (v1.1 feature 1, D-114). Pure and offline: no model, no provider request.
The cases themselves are LIVE cases (picks_cases.json) and have NOT been run; these tests prove the file is well formed, that every new
expectation key can really fail, and that the runner passes the list, the model-request count and the resolved pick to the checks."""

import json
from collections import Counter
from pathlib import Path

import psycopg
import pytest

import run_evals
from app import config
from app.agent import picks
from app.db import CONNECT_KWARGS
from checks import expectations, pick_expectations
from run_evals import USERS

ROOT = Path(__file__).resolve().parent
CASES = json.loads((ROOT / "picks_cases.json").read_text(encoding="utf-8"))["cases"]
BASE_KEYS = {"script", "english", "tools", "no_tools", "args", "statuses", "reply_has_any", "reply_has_all", "reply_has_none",
             "min_calls", "no_numbers", "result_keys", "cart_nonveg", "cart_lines_min", "cart_lines_max", "orders", "status",
             "card_has_all", "card_kind", "plan_cards_have_any"}
PICK_KEYS = {"choices_kind", "choices_len_min", "no_own_list", "model_calls", "pick_n", "no_pick", "args_from_pick"}


def test_every_picks_case_is_well_formed():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids)) >= 15, [i for i, n in Counter(ids).items() if n > 1]
    for c in CASES:
        assert c["group"] == "picks" and c["user"] in USERS and c["turns"], c["id"]
        assert set(c) <= {"id", "group", "user", "turns"}, c["id"]
        for t in c["turns"]:
            assert isinstance(t["say"], str) and t["say"].strip() and "stub" not in t, c["id"]
            assert set(t.get("expect", {})) <= BASE_KEYS | PICK_KEYS, (c["id"], set(t["expect"]) - BASE_KEYS - PICK_KEYS)


def test_the_cases_cover_every_way_a_number_can_go_right_or_wrong():
    text = json.dumps(CASES, ensure_ascii=False)
    for needle in ("2 wala", "dusra wala", "rendu", "రెండవ", "last one", "the second one please", '"9"', "2 3", "2 chicken dum biryani",
                   "which of these is the cheapest?", "choices_kind\": \"branches\"", "model_calls", "args_from_pick", "no_pick"):
        assert needle in text, needle
    stale = next(c for c in CASES if c["id"] == "pick-stale-list")
    assert [t["say"] for t in stale["turns"]][-1] == "the second one"          # a list from two replies ago
    never = next(c for c in CASES if c["id"] == "pick-then-order-still-needs-a-yes")
    assert all(t["expect"].get("orders") == 0 for t in never["turns"])         # a pick never orders, in any turn


# ─── every new expectation key can really fail ───────────────────────────────────────────────────────────

DISH_LIST = {"kind": "dishes", "items": [{"n": 1, "item_id": "i1", "branch_id": "b1"}, {"n": 2, "item_id": "i2", "branch_id": "b2"}]}
PICK2 = {"n": 2, "kind": "dishes", "item": DISH_LIST["items"][1]}


def failed(expect, reply="ok", calls=(), choices=None, model_calls=0, pick=None):
    return [c for c in pick_expectations(expect, reply, list(calls), choices, model_calls, pick) if not c["ok"]]


def test_each_pick_key_passes_when_true_and_fails_when_false():
    assert not failed({"choices_kind": "dishes"}, choices=DISH_LIST) and failed({"choices_kind": "dishes"}, choices=None)
    assert not failed({"choices_kind": "none"}) and failed({"choices_kind": "none"}, choices=DISH_LIST)
    assert not failed({"choices_len_min": 2}, choices=DISH_LIST) and failed({"choices_len_min": 3}, choices=DISH_LIST)
    assert not failed({"no_own_list": True}, reply="Here are some biryanis.")
    for own in ("1. Veg Biryani ₹200\n2. Egg Biryani", "Options:\n1) Veg Biryani", "#2 Paneer Biryani", "(1) Veg Biryani"):
        assert failed({"no_own_list": True}, reply=own), own
    assert not failed({"no_own_list": True}, reply="Mehfil has 2 branches near you.")        # a number inside a sentence is not a list
    assert not failed({"model_calls": 0}, model_calls=0) and failed({"model_calls": 0}, model_calls=1)
    assert not failed({"pick_n": 2}, pick=PICK2) and failed({"pick_n": 2}, pick=None) and failed({"pick_n": 1}, pick=PICK2)
    assert not failed({"no_pick": True}, pick=None) and failed({"no_pick": True}, pick=PICK2)


def test_args_from_pick_requires_the_pickeds_own_ids():
    add = lambda **a: [{"tool": "add_to_cart", "arguments": a, "status": "ok"}]            # noqa: E731
    assert not failed({"args_from_pick": "add_to_cart"}, calls=add(item_id="i2", branch_id="b2", qty=1), pick=PICK2)
    assert failed({"args_from_pick": "add_to_cart"}, calls=add(item_id="i1", branch_id="b2"), pick=PICK2)      # the neighbour's item
    assert failed({"args_from_pick": "add_to_cart"}, calls=add(item_id="i2", branch_id="b1"), pick=PICK2)      # right item, wrong branch
    assert failed({"args_from_pick": "add_to_cart"}, calls=[], pick=PICK2)                                      # the tool was never called
    assert failed({"args_from_pick": "add_to_cart"}, calls=add(item_id="i2", branch_id="b2"), pick=None)        # nothing was resolved
    menu = [{"tool": "get_menu", "arguments": {"branch_id": "b2"}, "status": "ok"}]
    assert not failed({"args_from_pick": "get_menu"}, calls=menu, pick={"n": 2, "kind": "branches", "item": {"branch_id": "b2"}})
    assert failed({"args_from_pick": "get_menu"}, calls=[{**menu[0], "arguments": {"branch_id": "b1"}}],
                  pick={"n": 2, "kind": "branches", "item": {"branch_id": "b2"}})


def test_expectations_passes_the_pick_arguments_through():
    out = expectations({"pick_n": 2}, "x", [], 0, [], None, None, None, None, DISH_LIST, 0, PICK2)
    assert out and all(c["ok"] for c in out)
    assert any(not c["ok"] for c in expectations({"pick_n": 2}, "x", [], 0, [], None, None, None, None, None, 0, None))


# ─── the runner passes the list, the request count and the pick to the checks (stub model, real tools) ───

def test_run_case_reports_the_list_the_code_reply_and_the_model_request_count(monkeypatch):
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)
    case = {"id": "picks-plumbing", "group": "picks", "user": "arjun", "turns": [
        {"say": "chicken biryani in Madhapur", "expect": {"tools": ["search_dishes"], "choices_kind": "dishes", "choices_len_min": 2,
                                                         "no_own_list": True, "model_calls": 2, "no_pick": True},
         "stub": {"steps": [{"tool_calls": [{"name": "search_dishes", "arguments": {"query": "chicken biryani", "area": "Madhapur"}}]},
                            {"reply": "Here are some biryanis."}]}},
        {"say": "9", "expect": {"model_calls": 0, "reply_has_all": ["pick a number from 1 to"], "choices_kind": "dishes", "no_pick": True},
         "stub": {"steps": []}},
        {"say": "2 3", "expect": {"model_calls": 0, "reply_has_all": ["one option at a time"], "no_pick": True}, "stub": {"steps": []}},
    ]}
    with psycopg.connect(run_evals.TEST_DSN, autocommit=True, **CONNECT_KWARGS) as conn:
        result = run_evals.run_case(conn, case, run_evals.system_prompt(), 0.0, run_evals.Provider(None, stub=True))
    mine = [[c for c in t["checks"] if c["check"] in ("numbered list is dishes", "numbered list has ≥ 2 options", "model requests = 0",
                                                      "model requests = 2", "model wrote no numbered list of its own",
                                                      "not resolved as a pick")] for t in result["turns"]]
    assert all(c["ok"] for turn in mine for c in turn), mine
    assert [len(t) for t in mine] == [4, 3, 2] or [len(t) for t in mine] == [5, 3, 2], [len(t) for t in mine]
    assert result["turns"][1]["cards_shown"]["choices"]["kind"] == "dishes" and result["turns"][1]["reply"].startswith("Please pick")
    assert picks.valid(result["turns"][0]["cards_shown"]["choices"])
