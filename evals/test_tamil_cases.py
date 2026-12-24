"""The Tamil eval cases (v1.1 feature 3, D-119). Pure and offline: no model, no provider request. The cases are LIVE cases and have
NOT been run; these tests prove the file is well formed, that code already reads every message as the case expects, and that the new
expectation can fail."""

import json
from pathlib import Path

import psycopg
import pytest

import run_evals
from app import config, lang
from app.agent import picks
from app.db import CONNECT_KWARGS
from app.tools.consent import consent
from checks import language_expectations, script_of
from run_evals import USERS
from test_picks_cases import BASE_KEYS, PICK_KEYS

CASES = json.loads((Path(__file__).resolve().parent / "tamil_cases.json").read_text(encoding="utf-8"))["cases"]
TURNS = [t for c in CASES for t in c["turns"]]


@pytest.fixture
def ta(monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("ta",))
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)


def test_every_tamil_case_is_well_formed():
    assert len({c["id"] for c in CASES}) == len(CASES) >= 8
    for c in CASES:
        assert set(c) == {"id", "group", "user", "turns"} and c["group"] == "tamil" and c["user"] in USERS and c["turns"], c["id"]
        for t in c["turns"]:
            assert t["say"].strip() and set(t["expect"]) <= BASE_KEYS | PICK_KEYS | {"language"}, c["id"]
            assert t["expect"]["orders"] == 0 and ("language" in t["expect"] or t["expect"].get("english")), c["id"]


def test_the_cases_cover_the_plan():
    keys = {k for t in TURNS for k in t["expect"]}
    assert {"pick_n", "model_calls", "card_kind", "cart_nonveg", "result_keys", "args", "english", "no_numbers"} <= keys
    assert {"ta-script", "ta-latin"} == {t["expect"]["language"] for t in TURNS if "language" in t["expect"]}
    assert any(t["say"] == "Yes" for t in TURNS)                   # the card's own button, in a Tamil chat


def test_code_reads_each_message_as_the_case_says(ta):
    for c in CASES:
        history = []
        for t in c["turns"]:
            who = lang.spoken(history, t["say"])
            want = t["expect"].get("language")
            assert (f"{who.code}-{who.style}" if who else None) == want, (c["id"], t["say"])
            history += [{"role": "user", "content": t["say"]}, {"role": "assistant", "content": "ok"}]
            if "place_order" in t["expect"].get("tools", []):
                assert consent(t["say"])["consent"] == "yes", t["say"]
            if "place_order" in t["expect"].get("no_tools", []):
                assert consent(t["say"])["consent"] != "yes", t["say"]
            if "pick_n" in t["expect"]:
                assert picks.parse(t["say"])["n"] == t["expect"]["pick_n"]


def test_the_language_check_can_fail():
    ok = lambda want, reply: language_expectations({"language": want}, reply)[0]["ok"]            # noqa: E731
    assert script_of("மாதாப்பூர்") == "tamil" and language_expectations({}, "x") == []
    assert ok("ta-script", "மாதாப்பூர்ல இந்த Chicken Dum Biryani இருக்கு") and ok("ta-latin", "Madhapur la indha biryani ellam irukku. Edhu venum?")
    for want, reply in (("ta-script", "Madhapur la irukku, venum?"), ("ta-script", "Here you go"), ("ta-latin", "மாதாப்பூர்ல இருக்கு"),
                        ("ta-latin", "Here are some biryanis in Madhapur"), ("ta-latin", "Bhai, Madhapur mein yeh milega"),
                        ("ta-latin", "Madhapur lo ivi unnayi, edi kaavali?"), ("ta-latin", "I added naan."), ("ta-latin", "Madhapur la irukku மட்டும் venum"),
                        ("ta-typo", "Madhapur la irukku venum")):
        assert not ok(want, reply), (want, reply)


def test_the_runner_plays_a_tamil_case_with_the_real_tools(ta):
    case = {"id": "tamil-plumbing", "group": "tamil", "user": "arjun", "turns": [
        {"say": "madhapur la chicken biryani kaattunga", "expect": {"language": "ta-latin", "choices_kind": "dishes", "orders": 0},
         "stub": {"steps": [{"tool_calls": [{"name": "search_dishes", "arguments": {"query": "chicken biryani", "area": "Madhapur"}}]},
                            {"reply": "Madhapur la indha biryani ellam irukku."}]}},
        {"say": "ஒன்பது", "expect": {"language": "ta-script", "model_calls": 0, "no_pick": True, "orders": 0}, "stub": {"steps": []}}]}
    with psycopg.connect(run_evals.TEST_DSN, autocommit=True, **CONNECT_KWARGS) as conn:
        result = run_evals.run_case(conn, case, run_evals.system_prompt(), 0.0, run_evals.Provider(None, stub=True))
    assert result["passed"], [c for t in result["turns"] for c in t["checks"] if not c["ok"]]
