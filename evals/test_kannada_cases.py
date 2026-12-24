"""The Kannada eval cases (v1.1 feature 3, D-123). Pure and offline: no model, no provider request. The cases are LIVE cases and have NOT
been run; these tests prove the file is well formed, that code already reads every message as the case expects, and that the check can fail."""

import json
from pathlib import Path

import psycopg
import pytest

import run_evals
from app import config, lang
from app.agent import picks
from app.db import CONNECT_KWARGS
from app.tools.consent import consent
from app.tools.dishes import search_dishes
from checks import language_expectations, script_of
from run_evals import USERS
from test_picks_cases import BASE_KEYS, PICK_KEYS

CASES = json.loads((Path(__file__).resolve().parent / "kannada_cases.json").read_text(encoding="utf-8"))["cases"]
TURNS = [t for c in CASES for t in c["turns"]]


@pytest.fixture
def kn(monkeypatch):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", ("kn",))
    monkeypatch.setattr(config, "NUMBERED_PICKS", True)


def test_every_kannada_case_is_well_formed_and_covers_the_plan():
    assert len({c["id"] for c in CASES}) == len(CASES) >= 12
    for c in CASES:
        assert set(c) == {"id", "group", "user", "turns"} and c["group"] == "kannada" and c["user"] in USERS and c["turns"], c["id"]
        for t in c["turns"]:
            assert t["say"].strip() and set(t["expect"]) <= BASE_KEYS | PICK_KEYS | {"language", "result_values"}, c["id"]
            assert t["expect"]["orders"] == 0 and ("language" in t["expect"] or t["expect"].get("english")), c["id"]
    keys = {k for t in TURNS for k in t["expect"]}
    assert {"pick_n", "model_calls", "card_kind", "cart_nonveg", "result_keys", "result_values", "args", "english", "no_numbers"} <= keys
    assert {"kn-script", "kn-latin"} == {t["expect"]["language"] for t in TURNS if "language" in t["expect"]} and any(t["say"] == "Yes" for t in TURNS)


@pytest.mark.parametrize("codes", [("kn",), ("ta", "kn")])
def test_code_reads_each_message_as_the_case_says(monkeypatch, codes):
    monkeypatch.setattr(config, "EXTRA_LANGUAGES", codes)
    for c in CASES:
        history = []
        for t in c["turns"]:
            who = lang.spoken(history, t["say"])
            assert (f"{who.code}-{who.style}" if who else None) == t["expect"].get("language"), (c["id"], t["say"])
            history += [{"role": "user", "content": t["say"]}, {"role": "assistant", "content": "ok"}]
            if "place_order" in t["expect"].get("tools", []):
                assert consent(t["say"])["consent"] == "yes", t["say"]
            if "place_order" in t["expect"].get("no_tools", []):
                assert consent(t["say"])["consent"] != "yes", t["say"]
            if "pick_n" in t["expect"]:
                assert picks.parse(t["say"])["n"] == t["expect"]["pick_n"]


def test_the_real_search_can_give_the_answers_the_cases_want(kn):
    said = {c["id"]: c["turns"][0]["say"] for c in CASES}
    with psycopg.connect(run_evals.TEST_DSN, autocommit=True, **CONNECT_KWARGS) as conn:
        r = search_dishes(conn, said["kn-chicken-65-with-a-price"].split(maxsplit=1)[1], "Madhapur")
        assert r["status"] == "ok" and r["filters"]["max_price"] == 350 and r["results"]
        assert "over_budget_for_quantity" in search_dishes(conn, "chicken biryani", "Madhapur", user_text=said["kn-quantity-over-budget"])


def test_the_language_check_can_fail():
    ok = lambda want, reply: language_expectations({"language": want}, reply)[0]["ok"]            # noqa: E731
    assert script_of("ಮಾಧಾಪುರ") == "kannada" and script_of("మాదాపూర్") == "telugu"
    assert ok("kn-script", "ಮಾಧಾಪುರದಲ್ಲಿ ಈ Chicken Dum Biryani ಇದೆ") and ok("kn-latin", "Madhapur alli ee biryani ide. Yaavudu beku?")
    for want, reply in (("kn-script", "Madhapur alli ide, beku?"), ("kn-script", "Here you go"), ("kn-script", "మాదాపూర్ లో ఉంది"), ("kn-latin", "ಮಾಧಾಪುರದಲ್ಲಿ ಇದೆ"),
                        ("kn-latin", "Here are some biryanis in Madhapur"), ("kn-latin", "Bhai, Madhapur mein yeh milega"), ("kn-latin", "Madhapur lo ivi unnayi, edi kaavali?"),
                        ("kn-latin", "Madhapur la indha biryani ellam irukku. Edhu venum?"), ("ta-latin", "Madhapur alli ee biryani ide. Yaavudu beku?"),
                        ("ta-script", "ಮಾಧಾಪುರದಲ್ಲಿ ಇದೆ"), ("kn-typo", "Yaavudu beku ide"), ("xx-latin", "Yaavudu beku ide")):
        assert not ok(want, reply), (want, reply)


def test_the_runner_plays_a_kannada_case_with_the_real_tools(kn):
    case = {"id": "kannada-plumbing", "group": "kannada", "user": "arjun", "turns": [
        {"say": "madhapur alli chicken biryani torisi", "expect": {"language": "kn-latin", "choices_kind": "dishes", "orders": 0},
         "stub": {"steps": [{"tool_calls": [{"name": "search_dishes", "arguments": {"query": "chicken biryani", "area": "Madhapur"}}]},
                            {"reply": "Madhapur alli ee biryani ide."}]}},
        {"say": "ಒಂಬತ್ತು", "expect": {"language": "kn-script", "model_calls": 0, "no_pick": True, "orders": 0}, "stub": {"steps": []}}]}
    with psycopg.connect(run_evals.TEST_DSN, autocommit=True, **CONNECT_KWARGS) as conn:
        result = run_evals.run_case(conn, case, run_evals.system_prompt(), 0.0, run_evals.Provider(None, stub=True))
    assert result["passed"], [c for t in result["turns"] for c in t["checks"] if not c["ok"]]
