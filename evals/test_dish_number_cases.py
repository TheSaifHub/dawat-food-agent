"""The dish-number eval cases (D-120). Offline: no model, no provider request. The cases are LIVE cases and have NOT been run; these
tests prove the file is well formed, that the real search gives each case the answer it expects, and that the new check can fail."""

import json
from pathlib import Path

import psycopg
import pytest

import run_evals
from app import config
from app.agent import picks
from app.agent.loop import to_model
from app.agent.tools import ToolContext, run_tool
from app.db import CONNECT_KWARGS
from app.tools.reference import get_reference
from checks import expectations
from run_evals import USERS
from test_picks_cases import BASE_KEYS, PICK_KEYS

CASES = json.loads((Path(__file__).resolve().parent / "dish_number_cases.json").read_text(encoding="utf-8"))["cases"]
KEYS = BASE_KEYS | PICK_KEYS | {"language", "result_values", "reply_quotes"}
SEARCHES = [(c["id"], t) for c in CASES for t in c["turns"] if "result_values" in t["expect"]]


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)


@pytest.fixture
def conn():
    with psycopg.connect(run_evals.TEST_DSN, autocommit=True, **CONNECT_KWARGS) as c:
        yield c


def test_every_case_is_well_formed():
    assert len({c["id"] for c in CASES}) == len(CASES) == 8
    for c in CASES:
        assert set(c) == {"id", "group", "user", "turns"} and c["group"] == "dish-numbers" and c["user"] in USERS
        assert all(t["say"].strip() and set(t["expect"]) <= KEYS and t["expect"]["orders"] == 0 for t in c["turns"]), c["id"]


@pytest.mark.parametrize("cid, turn", SEARCHES, ids=[c for c, _ in SEARCHES])
def test_the_real_search_can_give_each_case_its_answer(on, conn, cid, turn):
    """With the user's own words as the query (what the prompt tells the model to send), code gives the expected status and values."""
    query = turn["say"].replace("మాధాపూర్", "Madhapur")                  # the model writes area names in English letters (Rule 1)
    r = run_tool("search_dishes", {"query": query}, ToolContext(conn=conn, user_id=None, user_message=turn["say"]))
    result = json.loads(to_model(r))
    e = {k: turn["expect"][k] for k in ("statuses", "result_values")}
    checks = expectations(e, "", [{"tool": "search_dishes", "arguments": {}, "status": result["status"]}], 0, [result])
    assert all(c["ok"] for c in checks), checks


def test_the_new_check_fails_on_the_old_bug():
    say = {"result_values": {"search_dishes": {"filters.max_price": 350}}}
    ok = lambda result: expectations(say, "", [{"tool": "search_dishes", "arguments": {}, "status": "ok"}], 0, [result])[0]["ok"]       # noqa: E731
    assert ok({"filters": {"max_price": 350}}) and not ok({"filters": {"max_price": 65}}) and not ok({"filters": {}}) and not ok("x")
    assert not expectations(say, "", [], 0, [])[0]["ok"]


def test_65_wala_reaches_the_model(on, conn):
    assert picks.resolve([], CASES[-1]["turns"][1]["say"], get_reference(conn).dish_index.name_numbers) is None
