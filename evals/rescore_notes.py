"""Score a saved live run again with the private-note check (D-122). Offline: no model, no database, the result file is not changed.

    .venv\\Scripts\\python evals\\rescore_notes.py evals\\results\\phase6_2026-12-24_day1_v10.json

Prints the pass count as it was, with the check on the replies as users saw them, and on the same replies after the remover.
Only the note check is new: every other check keeps its saved result, because the saved file does not hold the tool results."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.agent.notes import strip_notes  # noqa: E402
from checks import no_private_note  # noqa: E402


def rescore(cases: list[dict]) -> dict:
    before, now, leaks, still = set(), set(), [], []
    for c in cases:
        said, clean = [], True
        for n, t in enumerate(c["turns"], 1):
            said.append(t["say"])
            if not no_private_note(t["reply"], said)["ok"]:
                clean = False
                leaks.append(f"{c['id']} T{n}")
            if not no_private_note(strip_notes(t["reply"], t["say"])[0], said)["ok"]:
                still.append(f"{c['id']} T{n}")
        ok = c.get("passed", all(k["ok"] for t in c["turns"] for k in t["checks"]))
        if ok:
            before.add(c["id"])
            if clean:
                now.add(c["id"])
    return {"cases": len(cases), "replies": sum(len(c["turns"]) for c in cases), "passed_before": len(before), "passed_with_check": len(now),
            "newly_failing": sorted(before - now), "leaks": leaks, "leaks_after_remover": still}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(rescore(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["cases"]), indent=1, ensure_ascii=False))
