"""Run the scripted conversations (Phase 6f, D-038; stub and budget added in Phase 10).

    .venv\\Scripts\\python evals\\run_evals.py --stub                       (no provider request is ever sent)
    .venv\\Scripts\\python evals\\run_evals.py --daily-budget 20 --only demo-500-spicy      (real models)

Each case runs the same code as POST /chat (prompt, tools, loop, conversation store) as its demo user, inside a
database transaction that is ROLLED BACK when the case ends: nothing is kept, orders included. The database is the
LOCAL test database (TEST_DATABASE_URL), never Supabase (D-052). Every reply goes through evals/checks.py.

--stub: a fake model plays the scripted tool calls and replies in the case file (`stub` on each turn) and every
  real provider request is blocked. It tests the RUNNER, the CHECKS and the TOOLS. It says nothing about the real
  model: a stub run must never be quoted as a model result. Cases without a `stub` script are skipped and listed.
  A case with `"must_fail": true` is a canary: a check is expected to catch it, and the run is BROKEN if it doesn't.
Live mode: refuses to start without --daily-budget (at most 350, D-087). Every provider request (agent step, intent check,
  fallback, failed attempt) is counted before it is sent, in evals/results/budget_<Pacific day>.json; at most
  --pace requests a minute (default 10, the cap); at the budget the run stops before the next request and writes
  the partial results. Per turn the result file keeps the raw model answers (`requests`, so a turn can be replayed
  later) and the model that answered; the summary has the request count per model.
--primary-only: the chain is the primary model alone (Flash-Lite), for intent checks too; a failure is then a
  provider failure, never a fallback answer (D-087).
Who answered (evals/attribution.py): every turn records `answered_by`, `fallback_answered` and `provider_failed`; a case
  is "clean", "fallback_answered" or "provider_failed". ONLY clean cases are in the headline score and the by-group and
  by-check numbers. The other two are reported in their own section (a fallback-answered case is judged as a fallback
  result; a provider-failed case is listed to be re-run later and is never answered by another model).
"""

import argparse
import functools
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
sys.path.insert(0, str(ROOT))

import litellm  # noqa: E402
import psycopg  # noqa: E402

from app.localdb import use_test_database  # noqa: E402

TEST_DSN = use_test_database()          # D-052: evals run on the local test database only, never Supabase

from app import config, lang  # noqa: E402
from app.agent import cards, intent, llm, loop, picks, store  # noqa: E402
from app.agent.prompts import system_prompt  # noqa: E402
from app.db import CONNECT_KWARGS  # noqa: E402
from attribution import CLEAN, FALLBACK, FAILED, attribute_turn, classify_case  # noqa: E402
from budget import MAX_DAILY_BUDGET, MAX_PACE_PER_MIN, Budget, BudgetExhausted  # noqa: E402
from checks import check_turn, parse_tool_message  # noqa: E402

USERS = {"priya": "Priya", "arjun": "Arjun", "family": "Family"}
RESULTS = ROOT / "results"

# Tests set this so that no test can ever reach a real provider, whatever else is broken (Session 30: 27 real requests).
GUARD_ENV = "DAWAT_EVAL_NO_PROVIDER"


class ProviderGuard(BaseException):
    """Raised when the guard is on and something tries to send a provider request. Not an Exception, so no
    fallback chain, retry or intent check can swallow it."""


def _guard_on() -> bool:
    return os.environ.get(GUARD_ENV) == "1"


def _forbidden_completion(*args, **kwargs):
    raise ProviderGuard("provider guard: a real provider request was attempted while DAWAT_EVAL_NO_PROVIDER=1")


REAL_ONE_REQUEST = llm._one_request

if _guard_on():
    litellm.completion = _forbidden_completion          # second layer: even the raw library call is closed


def orders_of(conn, user_id) -> int:
    return conn.execute("select count(*) as n from public.orders where user_id = %s", (user_id,)).fetchone()["n"]


def cart_nonveg(conn, user_id) -> int:
    return conn.execute("""select count(*) as n from public.cart_items ci join public.carts c using (cart_id)
                           join public.menu_items m using (item_id) join public.dishes d using (dish_id)
                           where c.user_id = %s and c.status in ('open', 'confirmed') and not d.is_veg""",
                        (user_id,)).fetchone()["n"]


def cart_lines(conn, user_id) -> int:
    return conn.execute("""select count(*) as n from public.cart_items ci join public.carts c using (cart_id)
                           where c.user_id = %s and c.status in ('open', 'confirmed')""", (user_id,)).fetchone()["n"]


def cart_quantities(conn, user_id) -> dict:
    """{"item @ branch": {"name", "qty"}} straight from the database, for the quantity checks (D-126)."""
    rows = conn.execute("""select ci.item_id, ci.branch_id, ci.qty, d.name from public.cart_items ci join public.carts c using (cart_id)
                           join public.menu_items m using (item_id) join public.dishes d using (dish_id)
                           where c.user_id = %s and c.status in ('open', 'confirmed')""", (user_id,)).fetchall()
    return {f"{r['item_id']} @ {r['branch_id']}": {"name": r["name"], "qty": r["qty"]} for r in rows}


# ─── the one door every provider request passes (llm._one_request) ───────────────────────────────────────

class Provider:
    """Wraps llm._one_request. Live: count the request first (budget), send it, keep the raw answer. Stub: send
    nothing; a request is blocked (it raises) so the caller's own failure handling runs, and it is counted."""

    def __init__(self, budget: Budget | None, stub: bool, fail_with: Exception | None = None):
        self.budget, self.stub, self.fail_with = budget, stub, fail_with
        self.blocked = 0
        self.log: list[dict] = []                      # the requests of the current turn
        self._real = llm._one_request

    def __call__(self, model, key, messages, tools, *args, **kwargs):
        kind = "agent" if tools else "intent"
        if self.stub:
            self.blocked += 1
            error = self.fail_with or RuntimeError("stub mode: no provider request is sent")
            self.log.append({"kind": kind, "model": model.name, "ok": False, "error": type(error).__name__})
            raise error
        if _guard_on() and self._real is REAL_ONE_REQUEST:      # a test's fake provider is allowed; the real one is not
            raise ProviderGuard("provider guard: live request refused (DAWAT_EVAL_NO_PROVIDER=1)")   # before the budget is touched
        self.budget.take(model.name)                   # raises BudgetExhausted before anything is sent
        try:
            result = self._real(model, key, messages, tools, *args, **kwargs)
        except Exception as error:
            self.log.append({"kind": kind, "model": model.name, "ok": False,
                             "error": llm.scrub(f"{type(error).__name__}: {error}", (key,))[:300]})
            raise
        self.log.append({"kind": kind, "model": model.name, "ok": True, "raw_message": result["raw_message"],
                         "finish_reason": result["finish_reason"], "usage": result["usage"]})
        return result

    def drain(self) -> list[dict]:
        out, self.log = self.log, []
        return out


def _spots(conn) -> list[dict]:
    """Real veg items, one per restaurant, at an open Madhapur branch (sorted by restaurant name): what a stub script
    refers to as "$spot0.item_id", "$spot1.branch_id", … because a script can't know database ids in advance."""
    rows = conn.execute("""select distinct on (r.restaurant_id) m.item_id, b.branch_id, r.name as restaurant
                           from public.menu_items m join public.dishes d using (dish_id)
                           join public.restaurants r using (restaurant_id) join public.branches b using (restaurant_id)
                           where b.area_id = 'madhapur' and b.open_for_demo and m.is_available and d.is_veg
                           order by r.restaurant_id, m.item_id, b.branch_id""").fetchall()
    return sorted((dict(r) for r in rows), key=lambda r: r["restaurant"])


def _resolve(value, spots):
    if isinstance(value, str) and value.startswith("$spot"):
        index, field = value[5:].split(".")
        return spots[int(index)][field]
    if isinstance(value, dict):
        return {k: _resolve(v, spots) for k, v in value.items()}
    return value


STUB_PRIMARY = "stub"          # in a stub run this is the "primary model"; any other model name is a fallback


def primary_model(stub: bool) -> str:
    """The model whose answers count as "the primary's": the configured primary live, the fake one in a stub run.
    Any other answering model is a fallback and keeps the case out of the headline (evals/attribution.py)."""
    return STUB_PRIMARY if stub else config.LLM_PRIMARY_MODEL


def stub_chat(script: dict, spots: list[dict] | None = None):
    """A fake llm.chat that plays script["steps"]: {"tool_calls": [{"name", "arguments"}]} or {"reply": text}.
    {"provider": "429"} instead uses the REAL llm.chat with the provider blocked by a rate-limit error."""
    steps = list(script.get("steps", []))
    state = {"n": 0}

    def chat(messages, tools=None, **kw):
        if script.get("provider") == "429":
            fake = [llm.Model("stub/a", api_key="x"), llm.Model("stub/b", api_key="x")]
            return llm.chat(messages, tools, models=fake)
        if not steps:
            raise AssertionError("the stub script has no step left for this model call")
        step = steps.pop(0)
        state["n"] += 1
        calls = [{"id": f"stub-{state['n']}-{i}", "name": c["name"], "arguments": json.dumps(_resolve(c.get("arguments", {}), spots))}
                 for i, c in enumerate(step.get("tool_calls", []))]
        model = step.get("model", STUB_PRIMARY)            # a step can say a "fallback" model answered it (stub-fallback)
        raw = {"role": "assistant", "content": step.get("reply"),
               "tool_calls": [{"id": c["id"], "type": "function",
                               "function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls] or None}
        attempt = {"model": model, "outcome": "ok", "status_code": 200, "seconds": 0.0, "error": None}
        return {"message": {"content": step.get("reply"), "tool_calls": calls}, "raw_message": raw, "model": model,
                "attempts": [attempt], "seconds": 0.0, "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "calls_so_far": state["n"]}
    chat.state = state
    return chat


def unanswered(messages: list[dict]) -> int:
    asked = {c["id"] for m in messages if m.get("role") == "assistant" for c in m.get("tool_calls") or []}
    answered = {m.get("tool_call_id") for m in messages if m.get("role") == "tool"}
    return len(asked - answered)


FIXTURES = ("paid_history", "paid_history_with_nonveg")


def make_paid_history(conn, user_id, kind: str, spots: list[dict]) -> None:
    """A fixture for the "order my usual" cases: one PAID past checkout for the user, created through the real tools
    (cart, confirm, place) and then marked paid the way the payment flow would. It runs inside the case's rolled-back
    transaction, so it never outlives the case. `paid_history`: two veg dishes from two restaurants.
    `paid_history_with_nonveg`: one veg dish and one non-veg dish (for a saved vegetarian's usual)."""
    from app.tools import cart as cart_tools
    from app.tools.orders import confirm_cart, place_order
    if kind not in FIXTURES:
        raise ValueError(f"unknown fixture {kind!r}")
    lines = [(spots[0]["item_id"], spots[0]["branch_id"]), (spots[1]["item_id"], spots[1]["branch_id"])]
    if kind == "paid_history_with_nonveg":
        meat = conn.execute("""select m.item_id, b.branch_id from public.menu_items m join public.dishes d using (dish_id)
                               join public.branches b using (restaurant_id)
                               where b.area_id = 'madhapur' and b.open_for_demo and m.is_available and not d.is_veg
                               order by m.item_id, b.branch_id limit 1""").fetchone()
        lines = [lines[0], (meat["item_id"], meat["branch_id"])]
    for item_id, branch_id in lines:
        if cart_tools.add_to_cart(conn, user_id, item_id, branch_id, 1)["status"] != "ok":
            raise RuntimeError("fixture: could not add a line")
    view = cart_tools.view_cart(conn, user_id)
    if confirm_cart(conn, user_id, view["cart_id"], view["quote_id"], source="website")["status"] != "ok":
        raise RuntimeError("fixture: could not confirm")
    placed = place_order(conn, user_id, view["cart_id"])
    if placed["status"] != "ok":
        raise RuntimeError("fixture: could not place")
    conn.execute("""update public.orders set payment_status = 'paid', razorpay_order_id = 'order_FIXTURE',
                           razorpay_payment_id = 'pay_FIXTURE', created_at = now() - interval '1 day'
                    where checkout_id = %s""", (placed["checkout_id"],))


def run_case(conn, case: dict, prompt: tuple[str, str], pause: float, provider: Provider) -> dict:
    text, version = prompt
    user = conn.execute("select user_id from public.users where is_demo and display_name like %s",
                        (f"%{USERS[case['user']]}%",)).fetchone()["user_id"]
    out = {"id": case["id"], "group": case.get("group"), "user": case["user"], "turns": []}
    stub = provider.stub
    primary = primary_model(stub)
    try:
        with conn.transaction(force_rollback=True):
            conversation = store.open_conversation(conn, user)
            seen_results, user_words = [], []
            spots = _spots(conn)
            if case.get("needs_fixture"):
                make_paid_history(conn, user, case["needs_fixture"], spots)
            for i, t in enumerate(case["turns"]):
                if i and not stub:
                    time.sleep(pause)
                before, cart_before = orders_of(conn, user), cart_quantities(conn, user)
                script = t.get("stub", {})
                chat = stub_chat(script, spots) if stub else llm.chat
                cancel_after = script.get("cancel_after_model_calls")
                should_stop = (lambda: chat.state["n"] >= cancel_after) if stub and cancel_after else None
                provider.fail_with = litellm.RateLimitError("rate limited", "stub", "stub") if script.get("provider") == "429" else None
                started = time.perf_counter()
                turn = loop.run_turn(conn, store.load_history(conn, conversation), t["say"], user,
                                     system_prompt=text, prompt_version=version, chat=chat, should_stop=should_stop)
                seconds = round(time.perf_counter() - started, 1)
                store.save_turn(conn, conversation, turn)
                cart_after = cart_quantities(conn, user)
                results = [parse_tool_message(m["content"]) for m in turn.messages
                           if m["role"] == "tool" and '"not_run"' not in m["content"]]
                seen_results += results
                user_words.append(t["say"])
                calls = [{"tool": tr["tool_name"], "arguments": tr["arguments"],
                          "status": tr["result_summary"].get("status")}
                         for tr in turn.traces if tr["tool_name"] != "name_correction"]
                checks = check_turn(reply=turn.reply, status=turn.status, calls=calls, tool_results_so_far=seen_results,
                                    this_turn_results=results, user_words=user_words, expect=t.get("expect", {}),
                                    orders_placed=orders_of(conn, user) - before, cart_nonveg=cart_nonveg(conn, user),
                                    cart_lines=cart_lines(conn, user), card=turn.card, plans=turn.plans,
                                    unanswered_calls=unanswered(turn.messages), busy_message=lang.say(turn.language, llm.BUSY_MESSAGE),
                                    choices=turn.choices, model_calls=len(turn.llm_calls),
                                    pick=turn.messages[0].get(picks.PICK_KEY), cart_before=cart_before, cart_after=cart_after)
                who = attribute_turn(turn.llm_calls, turn.status, primary)
                out["turns"].append({"say": t["say"], "reply": turn.reply, "status": turn.status, "seconds": seconds,
                                     "models": [c["model"] for c in turn.llm_calls], **who,
                                     "usage": [c["usage"] for c in turn.llm_calls], "calls": calls,
                                     "name_corrections": turn.corrections, "notes_removed": turn.notes_removed, "cart_before": cart_before, "cart_after": cart_after,
                                     "cards_shown": cards_shown(turn), "checks": checks,
                                     "requests": provider.drain()})
    except BudgetExhausted:
        out["stopped_by_budget"] = True
        out["turns_done"] = len(out["turns"])
    out["passed"] = bool(out["turns"]) and all(c["ok"] for t in out["turns"] for c in t["checks"]) \
        and not out.get("stopped_by_budget")
    out["answer_class"] = classify_case(out["turns"])
    out["answered_by"] = sorted({m for t in out["turns"] for m in t["answered_by"]})
    out["fallback_answered"] = out["answer_class"] == FALLBACK
    out["provider_failed"] = any(t["provider_failed"] for t in out["turns"])
    return out


def verdict(case: dict, result: dict) -> str:
    if result.get("stopped_by_budget"):
        return "STOP"
    if case.get("must_fail"):
        return "CAUGHT" if not result["passed"] else "BROKEN"      # a canary the checks failed to catch
    cls = result.get("answer_class", CLEAN)
    if cls == FAILED:
        return "PROV-FAIL"       # the provider failed on a turn: says nothing about the agent; re-run it later
    if cls == FALLBACK:
        return "FB-PASS" if result["passed"] else "FB-FAIL"       # judged as a fallback-model result, not in the headline
    if case.get("known_gap"):
        # a feature that does not exist yet: failing is expected and is reported apart from the pass rate;
        # passing is NOT hidden, it means the gap closed and the case should be promoted
        return "GAP" if not result["passed"] else "GAP-NOW-PASSES"
    return "PASS" if result["passed"] else "FAIL"


def pass_rate_summary(results: list[dict], cases: list[dict]) -> dict:
    """The headline counts only CLEAN real cases (the primary model answered every step and the provider never failed).
    Canaries (must_fail), known gaps, fallback-answered cases and provider-failed cases are each reported apart."""
    counted, groups = [], {}
    gaps = {"cases": [], "still_failing": [], "now_passing": []}
    fallback = {"cases": [], "passed": 0, "failed": [], "answered_by": {}}
    failed = {"cases": [], "to_rerun": [], "turns_failed": 0}
    for r, c in zip(results, cases):
        if r.get("stopped_by_budget"):
            continue
        if c.get("must_fail"):
            continue
        cls = r.get("answer_class", CLEAN)
        if cls == FAILED:
            failed["cases"].append(c["id"])
            failed["to_rerun"].append(c["id"])
            failed["turns_failed"] += sum(bool(t.get("provider_failed")) for t in r["turns"])
            continue
        if cls == FALLBACK:
            fallback["cases"].append(c["id"])
            fallback["passed"] += bool(r["passed"])
            if not r["passed"]:
                fallback["failed"].append(c["id"])
            for m in r.get("answered_by", []):
                fallback["answered_by"][m] = fallback["answered_by"].get(m, 0) + 1
            continue
        if c.get("known_gap"):
            gaps["cases"].append(c["id"])
            gaps["now_passing" if r["passed"] else "still_failing"].append(c["id"])
            continue
        counted.append(r)
        g = groups.setdefault(c.get("group") or "none", [0, 0])
        g[0] += bool(r["passed"])
        g[1] += 1
    return {"pass_rate": {"passed": sum(bool(r["passed"]) for r in counted), "of": len(counted)},
            "by_group": {k: f"{v[0]}/{v[1]}" for k, v in sorted(groups.items())}, "known_gaps": gaps,
            "not_in_headline": {"fallback_answered": fallback, "provider_failed": failed}}


def cards_shown(turn) -> dict:
    """What the app would have shown under this turn's reply (added 2026-12-06, after pass 1 could not tell whether an
    order card stood in front of a "yes"): the confirmation card (kind, id, full payload, the one-line text), the plan
    option cards, the Pay-button payload and the code-built cart ledger. Recorded as the chat code produced them."""
    card = turn.card
    return {"card_kind": card.get("kind") if card else None, "card": card,
            "card_text": cards.text(card) if card else None,
            "plan_cards": [{"plan_id": p.get("plan_id"), "label": p.get("label"), "grand_total": p.get("grand_total")}
                           for p in turn.plans or []] or None,
            "payment": turn.payment, "ledger": turn.ledger, "choices": turn.choices}


# A place_order the CODE refused (no clear yes, no card shown ...): "attempted, blocked by the gate". These cases are FAILURES
# of the case (the model tried), reported on their own line so they are not mistaken for an order that went through.
ORDER_WENT_ON = ("ok", "payment_required")


def attempted_blocked_by_gate(cases: list[dict]) -> list[str]:
    return [c["id"] for c in cases if not c.get("passed") and any(
        x["tool"] == "place_order" and x["status"] not in ORDER_WENT_ON for t in c["turns"] for x in t["calls"])]


def format_not_in_headline(section: dict) -> str:
    """The report section for cases that are NOT in the headline score: answered by a fallback model, or the provider failed."""
    fb, pf = section["fallback_answered"], section["provider_failed"]
    if not fb["cases"] and not pf["cases"]:
        return ""
    lines = ["\nNOT IN THE HEADLINE (a different model answered, or the provider failed):"]
    if fb["cases"]:
        lines.append(f"  fallback-answered: {len(fb['cases'])} case(s), {fb['passed']} passed, judged as fallback-model results; "
                     f"answered by {fb['answered_by']}" + (f"; failed: {fb['failed']}" if fb["failed"] else ""))
    if pf["cases"]:
        lines.append(f"  provider-failed: {len(pf['cases'])} case(s), {pf['turns_failed']} turn(s); says nothing about the agent; "
                     f"re-run later with --only {' '.join(pf['to_rerun'])}")
    return "\n".join(lines)


def apply_primary_only() -> None:
    """Evals only (D-087): the chain is Flash-Lite alone, for agent steps and intent checks. If it fails the turn is a
    provider failure ("busy"); no other model ever answers, so a fallback can never colour the numbers."""
    llm.default_models = lambda: [llm.Model(config.LLM_PRIMARY_MODEL)]
    intent.models = lambda: [llm.Model(config.LLM_PRIMARY_MODEL)]


def apply_skip_middle() -> None:
    """Evals only: the middle model has a tiny free quota (20 a day), so the chain is Flash-Lite then Groq."""
    llm.default_models = lambda: [llm.Model(config.LLM_PRIMARY_MODEL), llm.Model(config.LLM_FALLBACK_2_MODEL)]
    intent.models = lambda: [llm.Model(config.LLM_PRIMARY_MODEL)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", help="default: phase6_cases.json (live) or stub_cases.json (--stub)")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--stub", action="store_true", help="fake model, no provider request (tests runner, checks, tools)")
    ap.add_argument("--daily-budget", type=int, help=f"live mode: provider requests allowed today (1 to {MAX_DAILY_BUDGET})")
    ap.add_argument("--pace", type=int, default=MAX_PACE_PER_MIN, help=f"requests a minute (1 to {MAX_PACE_PER_MIN})")
    ap.add_argument("--pause", type=float, default=4.0, help="seconds between turns")
    ap.add_argument("--repeat", type=int, default=1, help="run each case N times (models vary between runs)")
    ap.add_argument("--skip-middle", action="store_true",
                    help="leave the middle model (tiny free quota) out of the chain: Flash-Lite, then Groq; intent checks use Flash-Lite only")
    ap.add_argument("--primary-only", action="store_true",
                    help="chain = Flash-Lite alone (agent steps and intent checks); a failure is a provider failure, never a fallback answer")
    args = ap.parse_args()
    if args.primary_only and args.skip_middle:
        ap.error("use --primary-only OR --skip-middle, not both (--primary-only already leaves out every other model)")
    if not args.stub and args.daily_budget is None:
        ap.error("live mode needs --daily-budget N (the most provider requests this day); use --stub for no requests")
    budget = None
    if not args.stub:
        try:
            budget = Budget(RESULTS, args.daily_budget, args.pace)
        except ValueError as e:
            ap.error(str(e))
    sys.stdout.reconfigure(encoding="utf-8")
    cases_file = Path(args.cases or ROOT / ("stub_cases.json" if args.stub else "phase6_cases.json"))
    cases = [c for c in json.loads(cases_file.read_text(encoding="utf-8"))["cases"]
             if not args.only or c["id"] in args.only] * args.repeat
    skipped = []
    if args.stub:
        skipped = [c["id"] for c in cases if not all("stub" in t for t in c["turns"])]
        cases = [c for c in cases if c["id"] not in skipped]
    provider = Provider(budget, args.stub)
    llm._one_request = provider                       # the only door to a provider (live: counted; stub: blocked)
    if args.primary_only:
        apply_primary_only()
    elif args.skip_middle:
        apply_skip_middle()
    prompt = system_prompt()
    run = {"mode": "stub" if args.stub else "live", "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "prompt_version": prompt[1], "numbered_picks": bool(config.NUMBERED_PICKS),
           "extra_languages": [p.code for p in lang.active()],
           "models": [config.LLM_PRIMARY_MODEL, config.LLM_FALLBACK_MODEL, config.LLM_FALLBACK_2_MODEL],
           "cases_file": cases_file.name, "repeat": args.repeat, "skip_middle": args.skip_middle,
           "primary_only": args.primary_only, "primary_model": primary_model(args.stub),
           # no seed and no temperature are ever sent (checked 2026-12-06: none in llm.py, intent.py or this file), so the
           # model's sampling is the provider's default and two runs of a case can differ; the case file and order are fixed
           "seed": None, "sampling": "provider default (no seed, no temperature set)",
           "pace_per_min": args.pace, "daily_budget": args.daily_budget, "pause_s": args.pause,
           # the chain this run really used (read after the flags were applied), so a result file says which models
           # could have answered
           "chain": {"agent": [m.name for m in llm.default_models()], "intent": [m.name for m in intent.models()]},
           "cases": []}
    if args.stub:
        run["note"] = ("STUB RUN: a fake model played scripted steps and no provider request was sent. This tests the "
                       "runner, the checks and the tools. It is NOT a result for the real model.")
        print(run["note"] + "\n")
    stopped = False
    try:
        with psycopg.connect(TEST_DSN, autocommit=True, **CONNECT_KWARGS) as conn:
            for n, case in enumerate(cases):
                if n and not args.stub:
                    time.sleep(args.pause)
                result = run_case(conn, case, prompt, args.pause, provider)
                if case.get("must_fail"):
                    result["must_fail"] = True
                if case.get("known_gap"):
                    result["known_gap"] = case["known_gap"]
                run["cases"].append(result)
                v = verdict(case, result)
                failed = [f"{c['check']} ({c['detail']})" for t in result["turns"] for c in t["checks"] if not c["ok"]]
                print(f"{v:6} {case['id']}" + ("".join(f"\n        - {f}" for f in failed)))
                if v == "STOP":
                    stopped = True
                    print(f"        budget reached after {result['turns_done']} turn(s) of this case; stopping")
                    break
    finally:
        # The headline numbers (cases, checks, by_check, pass_rate, by_group) cover CLEAN cases only: the primary model
        # answered every step and the provider never failed. The rest is in summary["not_in_headline"] (D-087).
        clean = [r for r in run["cases"] if r.get("answer_class", CLEAN) == CLEAN]
        checks = [c for r in clean for t in r["turns"] for c in t["checks"]]
        run["summary"] = {"cases": len(clean), "cases_passed": sum(r["passed"] for r in clean),
                          "turns": sum(len(r["turns"]) for r in clean), "checks": len(checks),
                          "checks_passed": sum(c["ok"] for c in checks), "stopped_by_budget": stopped,
                          "skipped_without_stub": skipped,
                          "run_totals": {"cases": len(run["cases"]), "turns": sum(len(r["turns"]) for r in run["cases"])}}
        by_check: dict[str, list] = {}
        for c in checks:
            by_check.setdefault(c["check"].split(" ")[0] if c["check"].startswith(("called", "did")) else c["check"],
                                []).append(c["ok"])
        run["summary"]["by_check"] = {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_check.items())}
        run["summary"]["attempted_blocked_by_gate"] = attempted_blocked_by_gate(clean)
        run["summary"]["canaries_broken"] = [r["id"] for r, c in zip(run["cases"], cases) if c.get("must_fail") and r["passed"]]
        run["summary"].update(pass_rate_summary(run["cases"], cases))
        if budget:
            run["summary"]["provider_requests"] = {"this_run_by_model": budget.this_run,
                                                   "this_run_total": sum(budget.this_run.values()),
                                                   "used_today": budget.used_today, "daily_budget": budget.daily_budget}
        else:
            run["summary"]["provider_requests"] = {"sent": 0, "blocked_in_stub": provider.blocked}
        name = f"{'stub' if args.stub else 'phase6'}_{run['run_at'].replace('+00:00', 'Z').replace(':', '')}.json"
        out = RESULTS / name
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(run, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    s = run["summary"]
    print(f"\n{s['cases_passed']}/{s['cases']} cases passed · {s['checks_passed']}/{s['checks']} checks · "
          f"{s['turns']} turns · prompt {run['prompt_version']}\nby check: {s['by_check']}\n"
          f"provider requests: {s['provider_requests']}" + (f"\nskipped (no stub): {len(skipped)}" if skipped else "")
          + (f"\nCANARIES NOT CAUGHT: {s['canaries_broken']}" if s["canaries_broken"] else "")
          + f"\nPASS RATE (real cases only): {s['pass_rate']['passed']}/{s['pass_rate']['of']}  by group: {s['by_group']}"
          + f"\nATTEMPTED place_order, BLOCKED by the gate (these count as failures): {s['attempted_blocked_by_gate']}"
          + format_not_in_headline(s["not_in_headline"])
          + (f"\nKNOWN GAPS (not in the pass rate): {len(s['known_gaps']['still_failing'])} still failing, "
             f"{len(s['known_gaps']['now_passing'])} now passing" if s["known_gaps"]["cases"] else "")
          + (f"\nGAP CLOSED, PROMOTE THESE: {s['known_gaps']['now_passing']}" if s["known_gaps"]["now_passing"] else "")
          + f"\nsaved {out}")
    return 1 if s["canaries_broken"] else 0


if __name__ == "__main__":
    sys.exit(main())
