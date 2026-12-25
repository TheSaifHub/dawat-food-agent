"""The retest after the two D-126 fixes. LIVE only with --go, and only after Saif types "run retest". Not before 13:30 IST on 26 December.

    .venv\\Scripts\\python evals\\run_retest.py                      (the plan and the safety checks; no request)
    .venv\\Scripts\\python evals\\run_retest.py --go                 (the run; the same command carries on after a stop)
    .venv\\Scripts\\python evals\\run_retest.py --prompt v9 [--go]    (the same cases on v9; its own file)

The two serious Day 2 cases 5 times each, then every other Day 2 failure once, then the known gap once (reported apart). The run itself is
run_day2.py's: local database only, Flash-Lite alone, 10 requests a minute, the 503 rule, saved after every case, one code fingerprint."""
import json
import sys

import run_day2 as d

FIRST_DAY, LIMIT, TIMES = "2026-12-26", 345, 5
SERIOUS = ("typo-yes-with-restaurant-name", "intent-telugu-script-order")
# name, file, cases, extra languages, requests expected. Serious: 16 and 13 a time once the loop is gone (they took 24 and 33 with it on Day 2).
SETS = (("serious", "phase6_cases.json", SERIOUS, (), 145),
        ("main", "phase6_cases.json", ("intent-boyfriend-order", "intent-hinglish-bhej-do", "hinglish-quantity-do"), (), 31),
        ("dish numbers", "dish_number_cases.json", ("c65-under-nothing-fits", "c65-hinglish-two"), ("ta",), 5),
        ("budget", "budget_cases.json", ("budget-dish-nothing-fits-says-so-and-offers-nearest",), (), 2),
        ("tamil", "tamil_cases.json", ("ta-latin-no-at-the-card", "ta-thanks-is-not-a-yes-then-yes-button"), ("ta",), 20),
        ("known gap", "phase6_cases.json", ("multi-combined-card-two-bills",), (), 7))


def plan() -> list[tuple[str, tuple, dict]]:
    """Each repeat is its own case ("id#1" … "id#5"), so a stopped run carries on where it was. The serious ones take turns."""
    out = []
    for name, file, only, langs, _ in SETS:
        cases = {c["id"]: c for c in json.loads((d.ROOT / file).read_text(encoding="utf-8"))["cases"]}
        for n in range(1, (TIMES if name == "serious" else 1) + 1):
            out += [(name, langs, {**cases[i], "id": f"{i}#{n}" if name == "serious" else i}) for i in only]
    return out


def configure(prompt: str) -> None:
    if prompt not in ("v9", "v10"):
        raise SystemExit("--prompt must be v9 or v10")
    d.FIRST_DAY, d.LIMIT, d.SETS, d.PROMPT, d.plan = FIRST_DAY, LIMIT, SETS, prompt, plan
    d.OUT = d.r.RESULTS / f"phase6_2026-12-26_retest_{prompt}.json"


def main() -> int:
    configure(sys.argv[sys.argv.index("--prompt") + 1] if "--prompt" in sys.argv[:-1] else "v10")
    return d.main()


if __name__ == "__main__":
    sys.exit(main())
