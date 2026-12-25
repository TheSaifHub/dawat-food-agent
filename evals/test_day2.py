"""The Day 2 runner's promises: the approved cases, at most 345 requests, the 503 rule, never early, never off this machine. No request is sent."""

import json
import os

import pytest

_before = dict(os.environ)
import run_day2 as d  # noqa: E402

os.environ.update({k: _before.get(k, "") for k in ("NUMBERED_PICKS", "EXTRA_LANGUAGES")})     # the runner sets these for itself, not for other tests

from budget import MAX_DAILY_BUDGET  # noqa: E402

LOCAL = "postgresql://postgres@127.0.0.1:5432/dawat_test"
BUSY = type("E", (Exception,), {"status_code": 503})


@pytest.fixture
def approved(monkeypatch):
    monkeypatch.setattr(d.r.config, "NUMBERED_PICKS", True)
    monkeypatch.setattr(d.r.config, "LLM_PRIMARY_MODEL", d.MODEL)


def test_the_plan_is_the_approved_one():
    count = {name: sum(n == name for n, _, _ in d.plan()) for name, *_ in d.SETS}
    assert count == {"main": 17, "dish numbers": 8, "budget": 3, "picks": 16, "tamil": 12}
    assert sum(s[4] for s in d.SETS) == 324 and d.LIMIT == 345 <= MAX_DAILY_BUDGET
    assert {name for name, langs, _ in d.plan() if langs == ("ta",)} == {"dish numbers", "tamil"} and d.plan()[-1][0] == "tamil"


def test_the_main_cases_are_the_day_1_failures_and_note_leaks_plus_two():
    day1 = json.loads((d.r.RESULTS / "phase6_2026-12-24_day1_v10.json").read_text(encoding="utf-8"))["cases"]
    from rescore_notes import rescore
    leaks = {x.rsplit(" T", 1)[0] for x in rescore(day1)["leaks"]}
    failed = {c["id"] for c in day1 if not all(k["ok"] for t in c["turns"] for k in t["checks"])}
    assert set(d.MAIN) == leaks | failed | {"multi-two-restaurants-one-msg", "multi-hinglish-one-item-missing"} and len(d.MAIN) == 17


def test_it_starts_only_on_the_day_on_this_machine_with_the_approved_settings(approved, monkeypatch):
    assert d.why_not("2026-12-25", LOCAL) is None
    assert "too early" in d.why_not("2026-12-24", LOCAL)
    assert "not on this machine" in d.why_not("2026-12-25", "postgresql://u@db.example.supabase.co:5432/postgres")
    monkeypatch.setattr(d.r.config, "NUMBERED_PICKS", False)
    assert "not the approved one" in d.why_not("2026-12-25", LOCAL)


def test_without_go_nothing_is_sent(monkeypatch, capsys):
    monkeypatch.setattr(d.sys, "argv", ["run_day2.py"])
    monkeypatch.setattr(d.sys.stdout, "reconfigure", lambda **_: None, raising=False)
    monkeypatch.setattr(d.r, "Budget", lambda *_: pytest.fail("a run was started"))
    assert d.main() == 0 and "nothing sent" in capsys.readouterr().out


def drive(answers, cases=3):
    """answers: what the provider does on each request; one request per case."""
    state, done, hits, waits, saved = {"row": 0, "total": 0}, [], [], [], []
    feed = iter(answers)

    def real(model, key):
        a = next(feed)
        if isinstance(a, Exception):
            raise a
        return a
    request = d.guard(real, state)

    def one(langs, case):
        request("m", "k")
        return {"id": case["id"], "turns": [], "passed": True}
    why = d.drive([("main", (), {"id": f"c{i}"}) for i in range(cases)], done, one, saved.append, state, hits, sleep=waits.append, log=lambda *a, **k: None)
    return why, [c["id"] for c in done], hits, waits, saved


def test_a_503_waits_two_minutes_and_reruns_the_case():
    why, done, hits, waits, saved = drive(["ok", BUSY(), "ok", "ok"])
    assert why is None and done == ["c0", "c1", "c2"] and [h["case"] for h in hits] == ["c1"] and waits == [120]
    assert len(saved) == 4                                          # saved after every case and every 503


def test_three_in_a_row_or_ten_in_total_stops_for_good():
    why, done, hits, waits, _ = drive(["ok", BUSY(), BUSY(), BUSY(), "ok"])
    assert why == "3 x 503 in a row" and done == ["c0"] and len(waits) == 2
    why, done, hits, *_ = drive([x for _ in range(10) for x in (BUSY(), "ok")], cases=12)
    assert why == "10 x 503 in total" and len(hits) == 10 and len(done) == 9


def test_a_quota_error_stops_at_once():
    why, done, hits, waits, _ = drive(["ok", type("E", (Exception,), {"status_code": 429})("quota"), "ok"])
    assert why.startswith("provider error") and done == ["c0"] and not hits and not waits


def test_the_fingerprint_sees_a_code_change(monkeypatch, tmp_path):
    (tmp_path / "evals").mkdir()
    (tmp_path / "backend" / "app").mkdir(parents=True)
    f = tmp_path / "backend" / "app" / "a.py"
    monkeypatch.setattr(d, "ROOT", tmp_path / "evals")
    f.write_text("1")
    first = d.code_mark()
    f.write_text("2")
    assert d.code_mark() != first
