"""Who answered a turn and did the provider fail (D-087, Session 37). Pure: no database, no provider.

The point being protected: a case answered by a DIFFERENT model, or one the provider failed on, must never be counted in
the headline score (it would make the primary model look better or worse than it is).
"""

import pytest

import run_evals
from attribution import CLEAN, FAILED, FALLBACK, attribute_turn, classify_case

P = "gemini/primary"


def call(model, outcomes=("ok",)):
    return {"model": model, "attempts": [{"model": model or "x", "outcome": o} for o in outcomes]}


# ── one turn ───────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_turn_answered_by_the_primary_is_clean():
    t = attribute_turn([call(P), call(P)], "ok", P)
    assert t == {"answered_by": [P], "fallback_answered": False, "provider_failed": False, "failed_attempts": 0}


def test_a_turn_with_no_model_calls_is_clean():
    t = attribute_turn([], "ok", P)
    assert t["answered_by"] == [] and not t["fallback_answered"] and not t["provider_failed"]


def test_any_step_answered_by_another_model_is_fallback_answered():
    t = attribute_turn([call(P), call("gemini/second", ("rate_limited", "ok"))], "ok", P)
    assert t["fallback_answered"] is True and t["provider_failed"] is False
    assert t["answered_by"] == [P, "gemini/second"] and t["failed_attempts"] == 1


def test_one_fallback_step_is_enough_even_if_the_last_step_was_the_primary():
    assert attribute_turn([call("groq/x"), call(P)], "ok", P)["fallback_answered"] is True


def test_answered_by_lists_each_model_once_in_order():
    assert attribute_turn([call("b"), call(P), call("b"), call("a")], "ok", P)["answered_by"] == ["b", P, "a"]


def test_every_model_failing_is_a_provider_failure():
    t = attribute_turn([call(None, ("rate_limited", "overloaded"))], "busy", P)
    assert t["provider_failed"] is True and t["fallback_answered"] is False and t["answered_by"] == []
    assert t["failed_attempts"] == 2


def test_busy_status_alone_is_a_provider_failure():
    assert attribute_turn([call(P)], "busy", P)["provider_failed"] is True


def test_a_missing_model_alone_is_a_provider_failure():
    assert attribute_turn([call(P), call(None)], "ok", P)["provider_failed"] is True
    assert attribute_turn([call(P), {"model": "", "attempts": []}], "ok", P)["provider_failed"] is True


@pytest.mark.parametrize("status", ["ok", "step_cap", "cancelled", None])
def test_other_statuses_are_not_provider_failures(status):
    assert attribute_turn([call(P)], status, P)["provider_failed"] is False


def test_a_failed_primary_attempt_that_the_primary_then_answers_is_still_clean():
    """(can't happen with one request per model, but the rule is about who ANSWERED)"""
    t = attribute_turn([call(P, ("timeout", "ok"))], "ok", P)
    assert not t["fallback_answered"] and not t["provider_failed"] and t["failed_attempts"] == 1


def test_the_primary_name_must_match_exactly():
    assert attribute_turn([call("gemini/Primary")], "ok", P)["fallback_answered"] is True


# ── one case ───────────────────────────────────────────────────────────────────────────────────────────────────────

def turns(*flags):
    return [{"fallback_answered": f, "provider_failed": p} for f, p in flags]


def test_a_case_is_clean_unless_a_turn_says_otherwise():
    assert classify_case([]) == CLEAN
    assert classify_case(turns((False, False), (False, False))) == CLEAN
    assert classify_case([{}, {}]) == CLEAN                                      # old result files have no fields


def test_one_fallback_turn_makes_the_case_fallback_answered():
    assert classify_case(turns((False, False), (True, False))) == FALLBACK


def test_one_failed_turn_makes_the_case_provider_failed_and_it_wins_over_fallback():
    assert classify_case(turns((False, False), (False, True))) == FAILED
    assert classify_case(turns((True, False), (False, True))) == FAILED
    assert classify_case(turns((True, True))) == FAILED


# ── the headline: what is and is not counted ───────────────────────────────────────────────────────────────────────

def res(id_, passed=True, cls=CLEAN, turns_=None, **extra):
    return {"id": id_, "passed": passed, "answer_class": cls, "answered_by": ["m"] if cls != FAILED else [],
            "turns": turns_ or [{"provider_failed": cls == FAILED}], **extra}


def case(id_, group="g", **extra):
    return {"id": id_, "group": group, **extra}


def summary(results):
    cases = [case(r["id"], r.get("group", "g"), **r.get("_case", {})) for r in results]
    return run_evals.pass_rate_summary(results, cases)


def test_only_clean_cases_are_in_the_headline_and_by_group():
    s = summary([res("a"), res("b", passed=False), res("fb", cls=FALLBACK), res("pf", cls=FAILED, passed=False)])
    assert s["pass_rate"] == {"passed": 1, "of": 2} and s["by_group"] == {"g": "1/2"}


def test_a_failing_fallback_case_cannot_lower_the_headline_and_a_passing_one_cannot_raise_it():
    base = summary([res("a"), res("b", passed=False)])["pass_rate"]
    assert summary([res("a"), res("b", passed=False), res("fb", cls=FALLBACK, passed=False)])["pass_rate"] == base
    assert summary([res("a"), res("b", passed=False), res("fb", cls=FALLBACK, passed=True)])["pass_rate"] == base


def test_a_provider_failed_case_cannot_change_the_headline_either_way():
    base = summary([res("a")])["pass_rate"]
    assert summary([res("a"), res("pf", cls=FAILED, passed=False)])["pass_rate"] == base
    assert summary([res("a"), res("pf", cls=FAILED, passed=True)])["pass_rate"] == base


def test_the_fallback_section_lists_cases_who_answered_and_what_failed():
    s = summary([res("fb1", cls=FALLBACK), res("fb2", cls=FALLBACK, passed=False, answered_by=["x", "y"])])["not_in_headline"]["fallback_answered"]
    assert s["cases"] == ["fb1", "fb2"] and s["passed"] == 1 and s["failed"] == ["fb2"]
    assert s["answered_by"] == {"m": 1, "x": 1, "y": 1}


def test_the_failed_section_lists_what_to_rerun_and_how_many_turns_failed():
    two = [{"provider_failed": False}, {"provider_failed": True}, {"provider_failed": True}]
    s = summary([res("pf1", cls=FAILED), res("pf2", cls=FAILED, turns_=two)])["not_in_headline"]["provider_failed"]
    assert s["cases"] == ["pf1", "pf2"] and s["to_rerun"] == ["pf1", "pf2"] and s["turns_failed"] == 3


def test_a_provider_failed_known_gap_is_to_rerun_not_reported_as_still_failing():
    s = summary([res("gap", cls=FAILED, passed=False, _case={"known_gap": "x"})])
    assert s["known_gaps"]["still_failing"] == [] and s["not_in_headline"]["provider_failed"]["to_rerun"] == ["gap"]


def test_a_clean_known_gap_is_still_reported_apart_from_the_headline():
    s = summary([res("a"), res("gap", passed=False, _case={"known_gap": "x"})])
    assert s["pass_rate"]["of"] == 1 and s["known_gaps"]["still_failing"] == ["gap"]


def test_canaries_are_never_in_any_section():
    s = summary([res("a"), res("can", passed=False, cls=FAILED, _case={"must_fail": True})])
    assert s["pass_rate"]["of"] == 1
    assert s["not_in_headline"]["provider_failed"]["cases"] == [] and s["not_in_headline"]["fallback_answered"]["cases"] == []


def test_a_budget_stop_is_not_a_provider_failure():
    s = summary([res("a"), res("stopped", stopped_by_budget=True, cls=FAILED)])
    assert s["pass_rate"]["of"] == 1 and s["not_in_headline"]["provider_failed"]["cases"] == []


def test_old_result_files_without_a_class_count_as_clean():
    r = {"id": "old", "passed": True, "turns": []}
    assert summary([r])["pass_rate"] == {"passed": 1, "of": 1}


# ── verdict words and the printed section ──────────────────────────────────────────────────────────────────────────

def test_the_verdict_words():
    assert run_evals.verdict({}, {"passed": True, "answer_class": FALLBACK}) == "FB-PASS"
    assert run_evals.verdict({}, {"passed": False, "answer_class": FALLBACK}) == "FB-FAIL"
    for passed in (True, False):
        assert run_evals.verdict({}, {"passed": passed, "answer_class": FAILED}) == "PROV-FAIL"
    assert run_evals.verdict({}, {"passed": True, "answer_class": CLEAN}) == "PASS"
    assert run_evals.verdict({}, {"passed": False}) == "FAIL"                       # no class: clean
    assert run_evals.verdict({"must_fail": True}, {"passed": False, "answer_class": FAILED}) == "CAUGHT"     # canaries unchanged
    assert run_evals.verdict({}, {"passed": False, "answer_class": FAILED, "stopped_by_budget": True}) == "STOP"


def test_the_printed_section_is_empty_when_nothing_is_excluded():
    assert run_evals.format_not_in_headline(summary([res("a")])["not_in_headline"]) == ""


def test_the_printed_section_names_the_cases_and_how_to_rerun():
    text = run_evals.format_not_in_headline(summary([res("fb", cls=FALLBACK), res("pf", cls=FAILED)])["not_in_headline"])
    assert "NOT IN THE HEADLINE" in text and "fallback-answered: 1 case(s), 1 passed" in text
    assert "provider-failed: 1 case(s), 1 turn(s)" in text and "--only pf" in text
