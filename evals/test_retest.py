"""The retest runner's promises. No request is sent."""

import json
from collections import Counter

import pytest

from test_day2 import LOCAL, d  # noqa: F401  (puts the environment back after run_day2 is imported)
import run_retest as t
from budget import MAX_DAILY_BUDGET


@pytest.fixture
def retest(monkeypatch):
    for name in ("FIRST_DAY", "LIMIT", "SETS", "PROMPT", "plan", "OUT"):
        monkeypatch.setattr(d, name, getattr(d, name))                       # put back afterwards: test_day2 uses the same module
    monkeypatch.setattr(d.r.config, "NUMBERED_PICKS", True)
    monkeypatch.setattr(d.r.config, "LLM_PRIMARY_MODEL", d.MODEL)
    return t.configure


def test_the_serious_cases_run_five_times_and_every_other_day2_failure_once():
    day2 = json.loads((d.r.RESULTS / "phase6_2026-12-25_day2_v10.json").read_text(encoding="utf-8"))["cases"]
    count = Counter(c["id"].split("#")[0] for _, _, c in t.plan())
    assert set(count) == {c["id"] for c in day2 if not c["passed"]}
    assert {i for i, n in count.items() if n == 5} == set(t.SERIOUS) and sum(count.values()) == 19
    assert len({c["id"] for _, _, c in t.plan()}) == 19 and [n for n, *_ in t.plan()][:10] == ["serious"] * 10
    assert sum(s[4] for s in t.SETS) == 210 and t.LIMIT == 345 <= MAX_DAILY_BUDGET
    langs = {c["id"]: c.get("set") for c in day2}
    assert all((extra == ("ta",)) == (langs[c["id"].split("#")[0]] in ("dish numbers", "tamil")) for _, extra, c in t.plan())


@pytest.mark.parametrize("prompt", ["v10", "v9"])
def test_not_before_26_december_and_never_off_this_machine(retest, prompt):
    retest(prompt)
    assert d.why_not("2026-12-26", LOCAL) is None and "too early" in d.why_not("2026-12-25", LOCAL)
    assert "not on this machine" in d.why_not("2026-12-26", "postgresql://u@db.example.supabase.co:5432/postgres")
    assert d.OUT.name == f"phase6_2026-12-26_retest_{prompt}.json" and d.r.system_prompt(d.PROMPT)[1] == prompt


def test_without_go_nothing_is_sent(retest, monkeypatch, capsys):
    monkeypatch.setattr(t.sys, "argv", ["run_retest.py"])
    monkeypatch.setattr(d.sys.stdout, "reconfigure", lambda **_: None, raising=False)
    monkeypatch.setattr(d.r, "Budget", lambda *_: pytest.fail("a run was started"))
    assert t.main() == 0 and "nothing sent" in capsys.readouterr().out and d.PROMPT == "v10"
    with pytest.raises(SystemExit):
        retest("v8")
