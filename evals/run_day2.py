"""Day 2 of the live pass on prompt v10 (D-120, D-122, D-125). LIVE only with --go, and only after Saif types "run Day 2".

    .venv\\Scripts\\python evals\\run_day2.py            (the plan and the safety checks; no request)
    .venv\\Scripts\\python evals\\run_day2.py --go       (the run; the same command carries on after a stop)

Same as Day 1: local test database only, picks on, Flash-Lite alone, 10 requests a minute, run_evals' own run_case, checks and budget.
503 rule (Saif): wait 2 minutes, rerun the case from its start; stop for good at 3 in a row, 10 in total, or at any other provider error
(a quota error included). Saved after every case. Tamil is on for the Chicken 65 and Tamil sets only. The Tamil set is last, so it is the one cut."""
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "backend")]
os.environ["NUMBERED_PICKS"], os.environ["EXTRA_LANGUAGES"] = "1", ""        # set here, so this PC's settings file can't change the run

import litellm  # noqa: E402
import psycopg  # noqa: E402

import run_evals as r  # noqa: E402
from app.localdb import is_local  # noqa: E402
from budget import quota_day  # noqa: E402

FIRST_DAY = "2026-12-25"                    # the Pacific quota day that starts at 13:30 IST on 25 December
LIMIT, IN_A_ROW, TOTAL, WAIT_S = 345, 3, 10, 120
OUT = r.RESULTS / "phase6_2026-12-25_day2_v10.json"
MODEL = "gemini/gemini-3.5-flash-lite"
PROMPT = "v10"                              # asked for by name: the prompt the server serves may be another one (D-126)
# 10 replies with a private note on Day 1 (3 of them also failed), the 5 other failures, and 2 more multi-restaurant cases
MAIN = ("intent-diet-boyfriend", "intent-hinglish-bhej-do", "intent-telugu-script-order", "intent-yes-but-change-area", "nahi-keeps-the-cart-hinglish",
        "no-keeps-the-cart", "ok-thanks-is-not-a-yes", "order-flow-hinglish", "typo-yes-with-restaurant-name", "yes-but-change",
        "hinglish-quantity-do", "intent-boyfriend-order", "multi-combined-card-two-bills", "multi-fourth-restaurant-refused", "outside-coverage",
        "multi-two-restaurants-one-msg", "multi-hinglish-one-item-missing")
# name, file, only these cases, extra languages, requests expected (measured on Day 1 and 2026-12-19; Tamil and dish numbers estimated)
SETS = (("main", "phase6_cases.json", MAIN, (), 151), ("dish numbers", "dish_number_cases.json", None, ("ta",), 22),
        ("budget", "budget_cases.json", None, (), 8), ("picks", "picks_cases.json", None, (), 82), ("tamil", "tamil_cases.json", None, ("ta",), 61))


class Busy(BaseException):
    """A 503. Not an Exception, so no retry or fallback can swallow it."""


class Stop(BaseException):
    """Any other provider error: the run ends."""


def plan() -> list[tuple[str, tuple, dict]]:
    out = []
    for name, file, only, langs, _ in SETS:
        cases = {c["id"]: c for c in json.loads((ROOT / file).read_text(encoding="utf-8"))["cases"]}
        assert not only or set(only) <= set(cases)
        out += [(name, langs, c) for i, c in cases.items() if not only or i in only]
    assert len({c["id"] for _, _, c in out}) == len(out)
    return out


def code_mark() -> str:
    """One fingerprint of the code, prompts, word lists and cases: the run must begin and end with the same one."""
    h = hashlib.sha256()
    for p in sorted([*(ROOT.parent / "backend" / "app").rglob("*"), *ROOT.glob("*.py"), *ROOT.glob("*_cases.json")]):
        if p.is_file() and p.suffix != ".pyc":
            h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()[:16]


def why_not(today: str, dsn: str) -> str | None:
    if today < FIRST_DAY:
        return f"too early: the new quota day starts at 13:30 IST (it is still {today} in California)"
    if not is_local(dsn):
        return "the database is not on this machine"
    if r.config.LLM_PRIMARY_MODEL != MODEL or not r.config.NUMBERED_PICKS or r.system_prompt(PROMPT)[1] != PROMPT:
        return "the model, the picks switch or the prompt is not the approved one"
    return None


def guard(real, state: dict):
    def one(model, key, *a, **k):
        try:
            out = real(model, key, *a, **k)
        except Exception as e:
            text = r.llm.scrub(f"{type(e).__name__}: {e}", (key,))[:200].replace("\n", " ")
            if isinstance(e, litellm.ServiceUnavailableError) or getattr(e, "status_code", None) == 503:
                state["row"] += 1
                state["total"] += 1
                raise Busy(text) from None
            raise Stop(text) from None
        state["row"] = 0
        return out
    return one


def drive(todo, done, run_one, save, state, hits, sleep=time.sleep, log=print) -> str | None:
    """Runs what is left. Returns why it stopped, or None when everything is finished."""
    for name, langs, case in todo:
        while True:
            try:
                res = run_one(langs, case)
            except Busy as e:
                hits.append({"case": case["id"], "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": str(e)})
                log(f"503     {case['id']} (in a row {state['row']}, total {state['total']})", flush=True)
                why = (f"{state['row']} x 503 in a row" if state["row"] >= IN_A_ROW else
                       f"{state['total']} x 503 in total" if state["total"] >= TOTAL else None)
                save(why)
                if why:
                    return why
                sleep(WAIT_S)
                continue
            except Stop as e:
                save(f"provider error: {e}")
                return f"provider error: {e}"
            if res.get("stopped_by_budget"):
                save("request limit")
                return "request limit"
            done.append({**res, "set": name})
            save(None)
            log(f"{r.verdict(case, res):8}[{name}] {case['id']}" + "".join(
                f"\n        - {c['check']} ({c['detail']})" for t in res["turns"] for c in t["checks"] if not c["ok"]), flush=True)
            break
    return None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    full, mark, no = plan(), code_mark(), why_not(quota_day(), r.TEST_DSN)
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    done, hits = old.get("cases", []), old.get("http_503", [])
    finished = {c["id"] for c in done}
    todo = [x for x in full if x[2]["id"] not in finished]
    for name, _, _, langs, expected in SETS:
        mine = [c for n, _, c in full if n == name]
        print(f"{name:13}{len(mine):3} cases {sum(len(c['turns']) for c in mine):3} turns  about {expected} requests  extra languages: {', '.join(langs) or 'off'}")
    print(f"total {len(full)} cases, {sum(len(c['turns']) for _, _, c in full)} turns, about {sum(s[4] for s in SETS)} requests, never more than {LIMIT}")
    print(f"finished {len(done)}, to run {len(todo)}; database on this machine: {is_local(r.TEST_DSN)}; prompt {r.system_prompt(PROMPT)[1]}; code {mark}")
    if "--go" not in sys.argv:
        print(f"nothing sent. Ready now: {no or 'yes'}")
        return 0
    if old and old["code"] != mark:
        no = no or "the code changed since the finished cases ran"
    if no:
        print("REFUSED:", no)
        return 2
    prompt, state = r.system_prompt(PROMPT), {"row": 0, "total": len(hits)}
    budget = r.Budget(r.RESULTS, LIMIT, 10)
    r.llm._one_request = guard(r.llm._one_request, state)
    provider = r.Provider(budget, False)
    r.llm._one_request = provider
    r.apply_primary_only()
    head = {"mode": "live", "run_at": old.get("run_at") or datetime.now(timezone.utc).isoformat(timespec="seconds"), "prompt_version": prompt[1],
            "numbered_picks": True, "extra_languages": {s[0]: s[3] for s in SETS}, "primary_only": True, "primary_model": MODEL, "seed": None,
            "sampling": "provider default (no seed, no temperature set)", "pace_per_min": 10, "daily_budget": LIMIT, "pause_s": 4.0, "code": mark}
    by_id = {c["id"]: c for _, _, c in full}

    def save(why):
        doc = {**head, "http_503": hits, "stopped": why, "cases": done, "code_at_last_save": code_mark(), "used_today": budget.used_today,
               "summary": {name: r.pass_rate_summary(rs, [by_id[c["id"]] for c in rs]) for name in dict.fromkeys(c["set"] for c in done)
                           if (rs := [c for c in done if c["set"] == name])},
               "attempted_blocked_by_gate": r.attempted_blocked_by_gate(done)}
        tmp = OUT.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        os.replace(tmp, OUT)

    with psycopg.connect(r.TEST_DSN, autocommit=True, **r.CONNECT_KWARGS) as conn:
        def one(langs, case):
            time.sleep(4)
            provider.drain()
            r.config.EXTRA_LANGUAGES = langs
            return r.run_case(conn, case, prompt, 4.0, provider)
        why = drive(todo, done, one, save, state, hits)
    print("DONE" if why is None else f"STOPPED: {why}", f"{len(done)} of {len(full)} cases; 503s: {len(hits)}; requests today: {budget.used_today}",
          "" if code_mark() == mark else "WARNING: the code changed during the run", flush=True)
    return 0 if why is None else 1


if __name__ == "__main__":
    sys.exit(main())
