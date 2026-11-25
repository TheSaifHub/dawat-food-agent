"""The per-model circuit breaker (Phase 10 step 3): a model out of quota gets no more requests until its cooldown ends.
Pure logic with a fake clock, plus llm.chat against a fake provider that counts real requests."""

import litellm
import pytest

from app import config
from app.agent import breaker as br
from app.agent import llm
from app.agent.breaker import Breaker


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def b(clock):
    return Breaker(clock)


def test_a_rate_limit_opens_the_circuit_at_once(b):
    assert b.allow("m")
    b.failure("m", "rate_limited")
    assert not b.allow("m") and b.state("m")["open"]


def test_other_availability_errors_open_it_on_the_second_in_a_row(b):
    b.failure("m", "overloaded")
    assert b.allow("m")
    b.failure("m", "timeout")
    assert not b.allow("m")


def test_request_specific_errors_never_open_it(b):
    for kind in ("bad_request", "too_long", "empty_reply", "auth", "model_not_found", "error"):
        for _ in range(5):
            b.failure("m", kind)
    assert b.allow("m")


def test_a_success_forgets_earlier_failures(b):
    b.failure("m", "overloaded")
    b.success("m")
    b.failure("m", "overloaded")
    assert b.allow("m")                      # 1 failure, not 2


def test_the_cooldown_ends_with_exactly_one_probe(b, clock):
    b.failure("m", "rate_limited")
    clock.now += br.FIRST_COOLDOWN_S - 1
    assert not b.allow("m")
    clock.now += 1
    assert b.allow("m") is True              # the probe
    assert b.allow("m") is False             # nobody else while it is in flight


def test_a_successful_probe_closes_it_and_a_failed_one_doubles_the_cooldown(b, clock):
    b.failure("m", "rate_limited")
    clock.now += br.FIRST_COOLDOWN_S
    assert b.allow("m")
    b.failure("m", "rate_limited")           # the probe failed
    assert b.state("m")["seconds_left"] == 2 * br.FIRST_COOLDOWN_S
    clock.now += 2 * br.FIRST_COOLDOWN_S
    assert b.allow("m")
    b.success("m")
    assert b.state("m") == {"open": False} and b.allow("m")


def test_a_failed_probe_reopens_even_for_a_single_availability_error(b, clock):
    b.failure("m", "overloaded")
    b.failure("m", "overloaded")                       # open (2 in a row)
    clock.now += br.FIRST_COOLDOWN_S
    assert b.allow("m")                                # the probe
    b.failure("m", "overloaded")                       # ONE failure of the probe is enough to open it again, longer
    assert not b.allow("m") and b.state("m")["seconds_left"] == 2 * br.FIRST_COOLDOWN_S


def test_the_cooldown_is_capped(b, clock):
    for _ in range(20):
        b.failure("m", "rate_limited")
        clock.now += br.MAX_COOLDOWN_S + 1
        assert b.allow("m")
    b.failure("m", "rate_limited")
    assert b.state("m")["seconds_left"] <= br.MAX_COOLDOWN_S


def test_a_probe_that_fails_for_another_reason_frees_the_next_probe(b, clock):
    b.failure("m", "rate_limited")
    clock.now += br.FIRST_COOLDOWN_S
    assert b.allow("m")
    b.failure("m", "bad_request")
    assert b.allow("m")


def test_models_are_independent(b):
    b.failure("a", "rate_limited")
    assert not b.allow("a") and b.allow("b")


# ─── through llm.chat ────────────────────────────────────────────────────────────────────────────────────

class Provider:
    def __init__(self, outcomes):
        self.outcomes, self.sent = outcomes, []

    def __call__(self, model, key, messages, tools, *a, **k):
        self.sent.append(model.name)
        o = self.outcomes[model.name]
        if isinstance(o, Exception):
            raise o
        return {"message": {"content": o, "tool_calls": []}, "raw_message": {"role": "assistant", "content": o},
                "finish_reason": "stop", "usage": {}}


MODELS = [llm.Model("gemini/a", "k"), llm.Model("gemini/b", "k"), llm.Model("groq/c", "k")]


def test_chat_stops_sending_to_a_model_that_hit_its_quota(monkeypatch):
    p = Provider({"gemini/a": "from a", "gemini/b": litellm.RateLimitError("429", "gemini", "b"), "groq/c": "from c"})
    p.outcomes["gemini/a"] = litellm.RateLimitError("429", "gemini", "a")
    monkeypatch.setattr(llm, "_one_request", p)
    first = llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS)
    assert first["model"] == "groq/c" and p.sent == ["gemini/a", "gemini/b", "groq/c"]
    p.sent.clear()
    second = llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS)
    assert second["model"] == "groq/c" and p.sent == ["groq/c"]                    # a and b were not asked
    assert [a["outcome"] for a in second["attempts"]] == ["circuit_open", "circuit_open", "ok"]


def test_when_every_model_is_resting_nothing_is_sent_and_the_chat_says_busy(monkeypatch):
    err = litellm.RateLimitError("429", "x", "y")
    p = Provider({"gemini/a": err, "gemini/b": err, "groq/c": err})
    monkeypatch.setattr(llm, "_one_request", p)
    with pytest.raises(llm.LLMUnavailable):
        llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS)
    p.sent.clear()
    with pytest.raises(llm.LLMUnavailable) as e:
        llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS)
    assert p.sent == [] and e.value.user_message == llm.BUSY_MESSAGE


def test_the_circuit_closes_again_after_the_cooldown(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(llm, "BREAKER", Breaker(clock))
    p = Provider({"gemini/a": litellm.RateLimitError("429", "g", "a"), "gemini/b": "b", "groq/c": "c"})
    monkeypatch.setattr(llm, "_one_request", p)
    llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS)
    clock.now += br.FIRST_COOLDOWN_S
    p.outcomes["gemini/a"] = "a is back"
    p.sent.clear()
    out = llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS)
    assert out["model"] == "gemini/a" and p.sent == ["gemini/a"]
    p.sent.clear()
    llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS)           # the probe's success closed it for everyone
    assert p.sent == ["gemini/a"]


def test_a_hard_stop_during_a_probe_frees_the_probe(monkeypatch):
    clock = Clock()
    bk = Breaker(clock)
    monkeypatch.setattr(llm, "BREAKER", bk)
    bk.failure("gemini/a", "rate_limited")
    clock.now += br.FIRST_COOLDOWN_S

    class Stop(BaseException):
        pass

    def stop(*a, **k):
        raise Stop
    monkeypatch.setattr(llm, "_one_request", stop)
    with pytest.raises(Stop):
        llm.chat([{"role": "user", "content": "hi"}], None, models=MODELS[:1])
    assert bk.allow("gemini/a")                                                   # the next caller may probe


def test_the_middle_model_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(config, "LLM_MIDDLE_ENABLED", False)
    assert [m.name for m in llm.default_models()] == [config.LLM_PRIMARY_MODEL, config.LLM_FALLBACK_2_MODEL]
    monkeypatch.setattr(config, "LLM_MIDDLE_ENABLED", True)
    assert len(llm.default_models()) == 3
