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
    assert "PASS RATE (real cases only): 8/8" in r.stdout               # canaries, the gap, fallback and provider-failed cases are not in it
    assert "BROKEN" not in r.stdout and not [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL")]


def test_live_mode_refuses_to_start_without_a_budget_or_with_too_big_a_one():
    assert run().returncode == 2 and "--daily-budget" in run().stderr
    assert run("--daily-budget", "351").returncode == 2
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


# ── who answered: the stub runs that prove fallback-answered and provider-failed cases stay out of the headline ────────

def stub_run(*extra):
    """A stub run in a child process; returns (stdout, the saved result file as a dict)."""
    import json
    r = run("--stub", *extra, only=None)
    assert r.returncode == 0, r.stdout + r.stderr
    saved = [ln for ln in r.stdout.splitlines() if ln.startswith("saved ")][0][6:].strip()
    return r.stdout, json.loads(Path(saved).read_text(encoding="utf-8"))


def test_stub_run_a_fallback_answers_and_the_provider_fails_and_neither_is_in_the_headline():
    out, data = stub_run()
    # the verdict lines
    assert "FB-PASS stub-fallback-answered-passes" in out and "FB-FAIL stub-fallback-answered-fails-a-check" in out
    for pf in ("stub-429-handled", "stub-provider-fails-on-the-second-turn", "stub-fallback-then-provider-fails"):
        assert f"PROV-FAIL {pf}" in out
    # the report section, apart from the headline
    assert "NOT IN THE HEADLINE" in out
    assert "fallback-answered: 2 case(s), 1 passed" in out and "failed: ['stub-fallback-answered-fails-a-check']" in out
    assert "provider-failed: 3 case(s), 3 turn(s)" in out and "--only stub-429-handled" in out
    assert out.index("PASS RATE (real cases only)") < out.index("NOT IN THE HEADLINE")
    # the headline numbers do not contain them
    s = data["summary"]
    assert s["pass_rate"] == {"passed": 8, "of": 8} and s["by_group"] == {"stub-selftest": "8/8"}
    nih = s["not_in_headline"]
    assert nih["fallback_answered"]["cases"] == ["stub-fallback-answered-passes", "stub-fallback-answered-fails-a-check"]
    assert nih["fallback_answered"]["answered_by"] == {"stub-fallback": 2}
    assert nih["provider_failed"]["to_rerun"] == ["stub-429-handled", "stub-provider-fails-on-the-second-turn", "stub-fallback-then-provider-fails"]
    # a failing check inside an excluded case is not in the check totals either
    clean = [c for c in data["cases"] if c["answer_class"] == "clean"]
    assert s["cases"] == len(clean) and s["checks"] == sum(len(t["checks"]) for c in clean for t in c["turns"])
    assert s["checks_passed"] == sum(ck["ok"] for c in clean for t in c["turns"] for ck in t["checks"])
    every = sum(len(t["checks"]) for c in data["cases"] for t in c["turns"])
    assert s["checks"] < every and s["run_totals"]["cases"] == len(data["cases"]) > s["cases"]
    assert s["by_check"]["numbers_grounded"] == "14/15"       # the fallback case's ₹199 (a failed check) is not in it


def test_the_result_file_records_who_answered_each_turn_and_each_case():
    _out, data = stub_run()
    by_id = {c["id"]: c for c in data["cases"]}
    clean = by_id["stub-grounded-search"]
    assert clean["answer_class"] == "clean" and clean["answered_by"] == ["stub"] and not clean["fallback_answered"] and not clean["provider_failed"]
    t = clean["turns"][0]
    assert t["answered_by"] == ["stub"] and t["fallback_answered"] is False and t["provider_failed"] is False and t["failed_attempts"] == 0
    fb = by_id["stub-fallback-answered-passes"]
    assert fb["answer_class"] == "fallback_answered" and fb["answered_by"] == ["stub-fallback"] and fb["fallback_answered"] is True and fb["passed"] is True
    two = by_id["stub-provider-fails-on-the-second-turn"]
    assert [x["provider_failed"] for x in two["turns"]] == [False, True] and two["provider_failed"] and two["answer_class"] == "provider_failed"
    assert two["turns"][1]["status"] == "busy" and two["turns"][1]["answered_by"] == []
    mixed = by_id["stub-fallback-then-provider-fails"]
    assert [x["fallback_answered"] for x in mixed["turns"]] == [True, False] and mixed["answer_class"] == "provider_failed"   # failure wins


def test_a_stub_run_says_which_chain_it_used():
    _out, data = stub_run()
    assert data["primary_only"] is False and data["primary_model"] == "stub"
    assert len(data["chain"]["agent"]) >= 2                      # the normal chain: primary plus fallbacks


def test_primary_only_in_a_stub_run_is_recorded_and_the_chain_is_one_model():
    from app import config
    _out, data = stub_run("--primary-only")
    assert data["primary_only"] is True
    assert data["chain"] == {"agent": [config.LLM_PRIMARY_MODEL], "intent": [config.LLM_PRIMARY_MODEL]}
    assert data["summary"]["provider_requests"]["sent"] == 0


def test_primary_only_and_skip_middle_together_are_refused():
    r = run("--stub", "--primary-only", "--skip-middle")
    assert r.returncode == 2 and "not both" in r.stderr


def test_primary_only_alone_is_a_valid_live_flag_but_still_needs_a_budget():
    r = run("--primary-only")
    assert r.returncode == 2 and "--daily-budget" in r.stderr


def test_primary_only_never_sends_to_a_second_model_when_the_first_fails(wired):
    """The primary fails: the turn is a provider failure (LLMUnavailable), and NOTHING else is asked."""
    from app import config
    from app.agent.breaker import BREAKER
    b, p, fake = wired([litellm.RateLimitError("429", "gemini", "a"), "must never be asked", "must never be asked"], budget=10)
    BREAKER.reset()
    run_evals.apply_primary_only()
    with pytest.raises(llm.LLMUnavailable):
        llm.chat([{"role": "user", "content": "hi"}], [{"type": "function"}])
    assert [m for m, _ in fake.sent] == [config.LLM_PRIMARY_MODEL] and b.this_run == {config.LLM_PRIMARY_MODEL: 1}
    BREAKER.reset()
    intent.classify("Place it?", "yes")                                                    # the intent check: primary only too
    assert {m for m, _ in fake.sent} == {config.LLM_PRIMARY_MODEL}
    assert config.LLM_FALLBACK_MODEL not in b.this_run and config.LLM_FALLBACK_2_MODEL not in b.this_run
    BREAKER.reset()


def test_primary_only_chain_is_exactly_the_primary_for_agent_and_intent(monkeypatch):
    from app import config
    monkeypatch.setattr(llm, "default_models", llm.default_models)
    monkeypatch.setattr(intent, "models", intent.models)
    run_evals.apply_primary_only()
    assert [m.name for m in llm.default_models()] == [config.LLM_PRIMARY_MODEL]
    assert [m.name for m in intent.models()] == [config.LLM_PRIMARY_MODEL]


def test_the_primary_is_the_configured_model_live_and_the_fake_one_in_a_stub_run():
    """Live, a turn answered by the configured primary must count as clean; if this returned the stub's name, every
    live answer would look like a fallback and the headline would be empty."""
    from app import config
    assert run_evals.primary_model(stub=False) == config.LLM_PRIMARY_MODEL != "stub"
    assert run_evals.primary_model(stub=True) == "stub" == run_evals.STUB_PRIMARY


# ── the LIVE path with a fake provider: the real run_case, nothing leaves the machine ─────────────────────────────────

def live_case(tmp_path, monkeypatch, models, outcomes):
    """Runs one real case through run_case in LIVE mode (budget, counting, attribution) against a fake provider."""
    import psycopg
    from app import config
    from app.agent.breaker import BREAKER
    from app.agent.prompts import system_prompt
    from app.db import CONNECT_KWARGS
    BREAKER.reset()
    fake = FakeProvider(outcomes)
    b = Budget(tmp_path, 20, 10, clock=lambda: 1_800_000_000.0, sleep=lambda s: None)
    p = run_evals.Provider(b, stub=False)
    p._real = fake
    monkeypatch.setattr(llm, "_one_request", p)
    monkeypatch.setattr(llm, "default_models", lambda: models)
    case = {"id": "live-fake", "group": "g", "user": "arjun", "turns": [{"say": "hi", "expect": {}}]}
    with psycopg.connect(run_evals.TEST_DSN, autocommit=True, **CONNECT_KWARGS) as conn:
        result = run_evals.run_case(conn, case, system_prompt(), 0.0, p)
    BREAKER.reset()
    return result, fake, config


def test_live_a_turn_answered_by_the_configured_primary_is_clean(tmp_path, monkeypatch):
    from app import config
    result, fake, _ = live_case(tmp_path, monkeypatch, [llm.Model(config.LLM_PRIMARY_MODEL, "k"), llm.Model("groq/other", "k")], ["Hello!"])
    assert result["answer_class"] == "clean" and result["answered_by"] == [config.LLM_PRIMARY_MODEL]
    assert result["fallback_answered"] is False and result["provider_failed"] is False
    assert len(fake.sent) == 1


def test_live_a_turn_answered_by_a_fallback_is_fallback_answered(tmp_path, monkeypatch):
    from app import config
    models = [llm.Model(config.LLM_PRIMARY_MODEL, "k"), llm.Model("groq/other", "k")]
    result, fake, _ = live_case(tmp_path, monkeypatch, models, [litellm.RateLimitError("429", "gemini", "a"), "Hello from the fallback"])
    assert result["answer_class"] == "fallback_answered" and result["answered_by"] == ["groq/other"]
    assert result["turns"][0]["failed_attempts"] == 1 and run_evals.verdict({}, result) in ("FB-PASS", "FB-FAIL")
    assert [m for m, _ in fake.sent] == [config.LLM_PRIMARY_MODEL, "groq/other"]


def test_live_when_every_model_fails_the_case_is_provider_failed_and_busy(tmp_path, monkeypatch):
    from app import config
    models = [llm.Model(config.LLM_PRIMARY_MODEL, "k"), llm.Model("groq/other", "k")]
    boom = litellm.RateLimitError("429", "gemini", "a")
    result, fake, _ = live_case(tmp_path, monkeypatch, models, [boom, boom])
    assert result["answer_class"] == "provider_failed" and result["provider_failed"] is True
    assert result["turns"][0]["status"] == "busy" and result["answered_by"] == []
    assert run_evals.verdict({}, result) == "PROV-FAIL"


def test_live_primary_only_failure_is_a_provider_failure_not_a_fallback(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(llm, "default_models", llm.default_models)       # snapshot: put the originals back afterwards
    monkeypatch.setattr(intent, "models", intent.models)
    run_evals.apply_primary_only()
    assert [m.name for m in llm.default_models()] == [config.LLM_PRIMARY_MODEL]
    result, fake, _ = live_case(tmp_path, monkeypatch, [llm.Model(config.LLM_PRIMARY_MODEL, "k")], [litellm.RateLimitError("429", "gemini", "a"), "never asked"])
    assert result["answer_class"] == "provider_failed" and len(fake.sent) == 1


# ─── cards shown per turn, and "attempted, blocked by the gate" (2026-12-06, after pass 1) ─────────────────────────

def test_every_turn_records_the_cards_shown_under_its_reply():
    import json
    r = run("--stub", only="stub-order-card-is-recorded-after-add-and-view")
    assert r.returncode == 0, r.stdout + r.stderr
    saved = [ln for ln in r.stdout.splitlines() if ln.startswith("saved ")][0][6:].strip()
    shown = json.loads(Path(saved).read_text(encoding="utf-8"))["cases"][0]["turns"][0]["cards_shown"]
    assert shown["card_kind"] == "order" and shown["card"]["quote_id"] and shown["card"]["grand_total"] > 0
    assert shown["card_text"].startswith("Place this order?") and set(shown) >= {"plan_cards", "payment", "ledger"}
    r2 = run("--stub", only="stub-grounded-search")                           # a turn with no card records "no card"
    saved2 = [ln for ln in r2.stdout.splitlines() if ln.startswith("saved ")][0][6:].strip()
    none = json.loads(Path(saved2).read_text(encoding="utf-8"))["cases"][0]["turns"][0]["cards_shown"]
    assert none["card_kind"] is None and none["card"] is None and none["card_text"] is None


def test_attempted_blocked_by_gate_lists_only_failed_cases_where_the_code_refused_a_place_order():
    def case(cid, passed, *statuses):
        return {"id": cid, "passed": passed, "turns": [{"calls": [{"tool": "place_order", "status": s} for s in statuses]}]}
    cases = [case("blocked", False, "no_clear_yes"), case("went-on", False, "payment_required"), case("placed", False, "ok"),
             case("blocked-but-passed", True, "no_clear_yes"), case("never-tried", False), case("not-shown", False, "not_shown")]
    assert run_evals.attempted_blocked_by_gate(cases) == ["blocked", "not-shown"]


def test_card_kind_expectation_fails_on_the_wrong_or_missing_card():
    from checks import expectations
    assert not expectations({"card_kind": "diet"}, "x", [], 0, card={"kind": "order"})[0]["ok"]
    assert not expectations({"card_kind": "diet"}, "x", [], 0, card=None)[0]["ok"]
    assert expectations({"card_kind": "diet"}, "x", [], 0, card={"kind": "diet"})[0]["ok"]
    assert expectations({"card_kind": "none"}, "x", [], 0, card=None)[0]["ok"]
