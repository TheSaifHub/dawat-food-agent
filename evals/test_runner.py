"""The eval runner's promises (Phase 10): stub mode sends nothing, live mode counts EVERY request and stops at the
budget, and no live run starts without a budget. No real provider is ever called here."""

import subprocess
import sys
from pathlib import Path

import litellm
import pytest

import run_evals
from app.agent import intent, llm
from budget import Budget, BudgetExhausted

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def run(*args, only="none-such"):
    # "--only none-such" selects no case, so even if a limit check were broken this could never send a request
    # (a planted bug once made the "budget too big" check pass and a real run started: 27 real requests, Session 30)
    return subprocess.run([PY, "-I", str(ROOT / "run_evals.py"), *(["--only", only] if only else []), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=300)


def test_stub_run_sends_no_request_and_the_canaries_are_caught():
    r = run("--stub", only=None)          # stub mode: no provider request can be sent
    assert r.returncode == 0, r.stdout + r.stderr
    assert "STUB RUN" in r.stdout and "NOT a result for the real model" in r.stdout
    assert "'sent': 0" in r.stdout
    assert "CAUGHT canary-invented-price" in r.stdout and "CAUGHT canary-429-expected-ok" in r.stdout
    for canary in ("canary-partial-add-reported-as-complete", "canary-huge-quantity-added"):    # the new checks can fail
        assert f"CAUGHT {canary}" in r.stdout
    assert "GAP    stub-known-gap-reported-apart" in r.stdout and "KNOWN GAPS (not in the pass rate): 1 still failing" in r.stdout
    assert "PASS RATE (real cases only): 5/5" in r.stdout               # canaries and the gap are not in it
    assert "BROKEN" not in r.stdout and not [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL")]


def test_live_mode_refuses_to_start_without_a_budget_or_with_too_big_a_one():
    assert run().returncode == 2 and "--daily-budget" in run().stderr
    assert run("--daily-budget", "151").returncode == 2
    assert run("--daily-budget", "10", "--pace", "11").returncode == 2


def test_the_provider_guard_stops_a_live_run_before_any_request_or_budget_count(tmp_path):
    """Even with a real case and a valid budget (as if every limit check were broken), a test run sends nothing
    and does not touch the day's counter file."""
    before = {p.name: p.read_bytes() for p in (ROOT / "results").glob("budget_*.json")}
    r = run("--daily-budget", "5", only="demo-500-spicy")
    after = {p.name: p.read_bytes() for p in (ROOT / "results").glob("budget_*.json")}
    assert before == after
    assert "provider guard" in (r.stdout + r.stderr)


def test_the_guard_is_on_for_every_test_and_the_raw_library_call_is_closed():
    import os
    assert os.environ["DAWAT_EVAL_NO_PROVIDER"] == "1"
    with pytest.raises(BaseException, match="real provider request"):
        litellm.completion(model="gemini/x", messages=[])


def test_the_runner_guard_closes_the_raw_call_in_a_child_process():
    code = ("import sys; sys.argv=['x']; sys.path[:0]=[r'%s', r'%s']; import run_evals, litellm;"
            "\ntry:\n litellm.completion(model='x', messages=[])\nexcept BaseException as e:\n print(type(e).__name__)"
            % (ROOT, ROOT.parent / "backend"))
    r = subprocess.run([PY, "-c", code], capture_output=True, text=True, timeout=120)
    assert "ProviderGuard" in r.stdout, r.stdout + r.stderr


class FakeProvider:
    """Replaces the network under llm._one_request: scripted outcomes, a log of what was really sent."""

    def __init__(self, outcomes):
        self.outcomes, self.sent = list(outcomes), []

    def __call__(self, model, key, messages, tools, *a, **k):
        self.sent.append((model.name, bool(tools)))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return {"message": {"content": outcome, "tool_calls": []},
                "raw_message": {"role": "assistant", "content": outcome}, "finish_reason": "stop",
                "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


@pytest.fixture
def wired(tmp_path, monkeypatch):
    def make(outcomes, budget):
        fake = FakeProvider(outcomes)
        b = Budget(tmp_path, budget, 10, clock=lambda: 1_800_000_000.0, sleep=lambda s: None)
        p = run_evals.Provider(b, stub=False)
        p._real = fake
        monkeypatch.setattr(llm, "_one_request", p)
        monkeypatch.setattr(llm, "default_models", lambda: [llm.Model("gemini/a", "k"), llm.Model("gemini/b", "k"),
                                                            llm.Model("groq/c", "k")])
        return b, p, fake
    return make


def test_failed_attempts_fallbacks_and_intent_checks_are_all_counted(wired):
    b, p, fake = wired([litellm.RateLimitError("429", "gemini", "a"), "fine", '{"intent":"x"}'], budget=10)
    llm.chat([{"role": "user", "content": "hi"}], [{"type": "function"}])          # a fails (429), b answers
    assert b.used_today == 2 and b.this_run == {"gemini/a": 1, "gemini/b": 1}
    intent.classify("Place it?", "yes")                                              # no tools: an intent check
    assert b.used_today == 3
    kinds = [(e["kind"], e["ok"]) for e in p.drain()]
    assert kinds == [("agent", False), ("agent", True), ("intent", True)]
    assert len(fake.sent) == 3                                                       # counted == really sent


def test_the_hard_stop_is_not_swallowed_by_the_fallback_chain_or_the_intent_check(wired):
    b, p, fake = wired(["one"], budget=1)
    llm.chat([{"role": "user", "content": "hi"}], None)
    with pytest.raises(BudgetExhausted):
        llm.chat([{"role": "user", "content": "hi"}], None)                         # no fallback to the next model
    with pytest.raises(BudgetExhausted):
        intent.classify("Place it?", "yes")
    assert len(fake.sent) == 1                                                       # nothing more was sent


def test_skip_middle_never_sends_to_the_middle_model_even_when_the_first_fails(wired):
    from app import config
    b, p, fake = wired([litellm.RateLimitError("429", "gemini", "a"), "from groq", litellm.RateLimitError("429", "g", "a"), "x"], budget=10)
    run_evals.apply_skip_middle()
    llm.chat([{"role": "user", "content": "hi"}], [{"type": "function"}])           # primary 429 -> Groq answers
    assert [m for m, _ in fake.sent] == [config.LLM_PRIMARY_MODEL, config.LLM_FALLBACK_2_MODEL]
    assert config.LLM_FALLBACK_MODEL not in b.this_run
    from app.agent.breaker import BREAKER
    BREAKER.reset()      # the 429 above opened the primary's breaker (D-081, 60 s); this step is about the chain, not the breaker
    intent.classify("Place it?", "yes")                                                 # intent check: primary only (fails safely)
    assert [m for m, _ in fake.sent][2:] == [config.LLM_PRIMARY_MODEL]


def test_raw_answers_and_errors_are_recorded_without_the_key(wired):
    b, p, fake = wired([RuntimeError("bad request ?key=AIzaSyABCDEFGHIJKLMNOPQRSTUVWX1234"), "ok"], budget=5)
    llm.chat([{"role": "user", "content": "hi"}], None)
    log = p.drain()
    assert log[0]["ok"] is False and "AIza" not in log[0]["error"]
    assert log[1]["raw_message"]["content"] == "ok" and log[1]["model"] == "gemini/b"


def test_stub_provider_blocks_every_request(monkeypatch):
    p = run_evals.Provider(None, stub=True)
    monkeypatch.setattr(llm, "_one_request", p)
    monkeypatch.setattr(llm, "default_models", lambda: [llm.Model("gemini/a", "k")])
    with pytest.raises(llm.LLMUnavailable):
        llm.chat([{"role": "user", "content": "hi"}], None)
    assert p.blocked == 1


def test_unanswered_tool_calls_are_counted():
    msgs = [{"role": "assistant", "tool_calls": [{"id": "1"}, {"id": "2"}]}, {"role": "tool", "tool_call_id": "1"}]
    assert run_evals.unanswered(msgs) == 1


def test_a_canary_the_checks_fail_to_catch_is_reported_as_broken():
    canary = {"must_fail": True}
    assert run_evals.verdict(canary, {"passed": False}) == "CAUGHT"
    assert run_evals.verdict(canary, {"passed": True}) == "BROKEN"
    assert run_evals.verdict({}, {"passed": True}) == "PASS" and run_evals.verdict({}, {"passed": False}) == "FAIL"
    assert run_evals.verdict({}, {"passed": False, "stopped_by_budget": True}) == "STOP"
