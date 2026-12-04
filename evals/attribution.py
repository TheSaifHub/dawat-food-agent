"""Who answered a turn, and did the provider fail (Phase 10, D-087, Session 37). Pure: no database, no provider.

Why: the free tier is thin. When Flash-Lite is out of quota the chain falls back to another model, or all of them fail
and Dawat AI says "busy". A case answered by a DIFFERENT model is not a result for the primary model, and a case the
provider failed on says nothing about the agent. Both are reported in their own section and never counted in the
headline score (Saif, D-087). A fallback-answered case is judged as a fallback result; a provider-failed case is
re-run later, it is never "answered by another model".

A turn is made of model calls (agent steps). `llm_calls` is `Turn.llm_calls`: one entry per step, with the model that
answered it, or `model: None` when every model failed on that step (the turn is then "busy").
"""

CLEAN, FALLBACK, FAILED = "clean", "fallback_answered", "provider_failed"


def attribute_turn(llm_calls: list[dict], status: str | None, primary: str) -> dict:
    answered: list[str] = []
    for call in llm_calls:
        model = call.get("model")
        if model and model not in answered:
            answered.append(model)
    failed_step = any(not call.get("model") for call in llm_calls) or status == "busy"
    failed_attempts = sum(1 for call in llm_calls for a in (call.get("attempts") or []) if a.get("outcome") != "ok")
    return {"answered_by": answered,
            "fallback_answered": any(m != primary for m in answered),
            "provider_failed": failed_step,
            "failed_attempts": failed_attempts}


def classify_case(turns: list[dict]) -> str:
    """provider_failed wins over fallback_answered: a case the provider failed on is re-run, not judged."""
    if any(t.get("provider_failed") for t in turns):
        return FAILED
    if any(t.get("fallback_answered") for t in turns):
        return FALLBACK
    return CLEAN
