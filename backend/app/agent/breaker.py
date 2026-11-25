"""A circuit breaker per model (Phase 10, step 3): stop sending requests to a model that is out of quota or down.

Why: the free tiers are tiny (Gemini 3.8 Flash: 20 requests a day). Without a breaker every chat turn would first
spend a request on a model that is certain to answer 429, and the request would count against the quota again.

Rules (one instance per server process, thread-safe; the clock is injectable for tests):
  · A model that fails with a quota or availability error (rate_limited, overloaded, timeout, provider_error,
    connection) is counted. rate_limited opens the circuit at once; the others open it on the 2nd failure in a row.
    Request-specific failures (bad_request, too_long, empty_reply, auth, model_not_found) are NOT counted: another
    request might work, and a wrong key is not a reason to rest the model.
  · Open: the model gets no request ("circuit_open") for the cooldown: 60 s, doubling each time a probe fails, at most
    1 hour.
  · After the cooldown ONE probe request is allowed (half-open). Success closes the circuit and forgets the history;
    a failure opens it again with the doubled cooldown. Other calls during the probe stay skipped.
A skipped model is never an error for the user: the chain moves on to the next model, and if every model is open the
chat says "busy" without sending anything.
"""

import threading
import time
from collections.abc import Callable

COUNTED = {"rate_limited", "overloaded", "timeout", "provider_error", "connection"}
OPEN_AT_ONCE = {"rate_limited"}
FAILURES_TO_OPEN = 2
FIRST_COOLDOWN_S = 60
MAX_COOLDOWN_S = 3600


class _State:
    __slots__ = ("failures", "opens", "open_until", "probing")

    def __init__(self):
        self.failures = 0          # consecutive counted failures while closed
        self.opens = 0             # how many times in a row it has opened without a success in between
        self.open_until = 0.0      # monotonic time the cooldown ends (0: closed)
        self.probing = False       # a half-open probe request is in flight


class Breaker:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock, self._lock, self._models = clock, threading.Lock(), {}

    def allow(self, model: str) -> bool:
        """True if a request may be sent to `model` now. After a cooldown exactly one caller gets True (the probe)."""
        with self._lock:
            s = self._models.get(model)
            if s is None or s.open_until == 0.0:
                return True
            if self._clock() < s.open_until or s.probing:
                return False
            s.probing = True
            return True

    def success(self, model: str) -> None:
        with self._lock:
            self._models.pop(model, None)

    def failure(self, model: str, kind: str) -> None:
        if kind not in COUNTED:
            with self._lock:
                s = self._models.get(model)
                if s is not None:
                    s.probing = False          # a probe that failed for another reason frees the next probe
            return
        with self._lock:
            s = self._models.setdefault(model, _State())
            if s.open_until != 0.0:            # a failed probe: open again, longer
                s.opens += 1
                self._open(s)
                return
            s.failures += 1
            if kind in OPEN_AT_ONCE or s.failures >= FAILURES_TO_OPEN:
                s.opens += 1
                self._open(s)

    def _open(self, s: _State) -> None:
        cooldown = min(FIRST_COOLDOWN_S * 2 ** (s.opens - 1), MAX_COOLDOWN_S)
        s.open_until, s.failures, s.probing = self._clock() + cooldown, 0, False

    def state(self, model: str) -> dict:
        with self._lock:
            s = self._models.get(model)
            if s is None or s.open_until == 0.0:
                return {"open": False}
            return {"open": True, "seconds_left": max(0.0, round(s.open_until - self._clock(), 1)), "opens": s.opens}

    def reset(self) -> None:
        with self._lock:
            self._models.clear()


BREAKER = Breaker()
