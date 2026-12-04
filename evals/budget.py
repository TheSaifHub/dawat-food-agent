"""The request budget for live eval runs (Phase 10, Session 30). Free-tier quota is the scarce thing, so every
provider request is counted BEFORE it is sent, whether it is an agent step, an intent check, a fallback or an
attempt that later fails (a failed request still uses quota).

  · The count lives in evals/results/budget_<day>.json, so it survives restarts. The day is the Pacific-time date,
    because Google's free-tier quota resets at midnight Pacific (not IST).
  · Pace: at most `pace` requests in any 60 seconds (default 10). The recent request times are in the same file,
    so a restart can't start a burst. A request waits, it is never skipped.
  · Hard stop: when the count has reached the daily budget the next request raises BudgetExhausted. It derives from
    BaseException on purpose: llm.chat and the intent check catch `Exception` and would otherwise treat it as one
    more provider failure and carry on to the next model.
  · The budget may not exceed MAX_DAILY_BUDGET (350: 70% of Flash-Lite's 500 requests a day, Saif's D-087 decision; it
    was 150 before the three-day eval plan; the pace cap stays 10 a minute).
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

MAX_DAILY_BUDGET = 350
MAX_PACE_PER_MIN = 10
QUOTA_TZ = ZoneInfo("America/Los_Angeles")


class BudgetExhausted(BaseException):
    """The daily request budget is used up: stop the run, keep what has been done."""


def quota_day(now: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if now is None else now, QUOTA_TZ).date().isoformat()


class Budget:
    def __init__(self, directory: Path, daily_budget: int, pace_per_min: int = MAX_PACE_PER_MIN, *,
                 clock=time.time, sleep=time.sleep):
        if not 1 <= daily_budget <= MAX_DAILY_BUDGET:
            raise ValueError(f"the daily budget must be 1 to {MAX_DAILY_BUDGET}, got {daily_budget}")
        if not 1 <= pace_per_min <= MAX_PACE_PER_MIN:
            raise ValueError(f"the pace must be 1 to {MAX_PACE_PER_MIN} requests a minute, got {pace_per_min}")
        self.directory, self.daily_budget, self.pace = Path(directory), daily_budget, pace_per_min
        self.clock, self.sleep = clock, sleep
        self.started_with = self._load()["count"]
        self.this_run: dict[str, int] = {}

    def _path(self) -> Path:
        return self.directory / f"budget_{quota_day(self.clock())}.json"

    def _load(self) -> dict:
        try:
            data = json.loads(self._path().read_text(encoding="utf-8"))
            if isinstance(data.get("count"), int) and isinstance(data.get("recent"), list):
                return data
        except (OSError, ValueError):
            pass
        return {"day": quota_day(self.clock()), "count": 0, "by_model": {}, "recent": []}

    def _save(self, data: dict) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self._path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, path)

    @property
    def used_today(self) -> int:
        return self._load()["count"]

    def take(self, model: str) -> None:
        """Call before EVERY provider request. Raises BudgetExhausted at the budget; waits for the pace."""
        data = self._load()
        if data["count"] >= self.daily_budget:
            raise BudgetExhausted(f"daily budget of {self.daily_budget} requests reached")
        now = self.clock()
        recent = [t for t in data["recent"] if now - t < 60]
        if len(recent) >= self.pace:
            self.sleep(max(0.0, 60 - (now - min(recent))))
            now = self.clock()
            recent = [t for t in recent if now - t < 60]
        recent.append(now)
        data["recent"] = recent
        data["count"] += 1
        data["by_model"][model] = data["by_model"].get(model, 0) + 1
        self._save(data)                                       # saved before the request is sent
        self.this_run[model] = self.this_run.get(model, 0) + 1
