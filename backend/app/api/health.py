"""Health checks. /health confirms the process is alive without touching the database or an LLM (Render's health check, the app's
"Waking up Dawat AI" loader). /health/db also proves the database answers (SELECT 1) so a scheduled call keeps the free Supabase
project from pausing for inactivity. Neither returns any data."""

import threading
import time
from collections import deque

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.deps import Conn

router = APIRouter(tags=["health"])

# /health/db is public (no sign-in), so it is rate-limited: at most DB_PING_LIMIT calls in any DB_PING_WINDOW_S seconds, counted for
# the whole server (a keep-alive needs one call every few days; this only stops someone using it to hammer the database).
DB_PING_LIMIT = 10
DB_PING_WINDOW_S = 60
_pings: deque[float] = deque()
_pings_lock = threading.Lock()


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service="dawat-backend", version="0.1.0")


def _allow_ping(now: float) -> int:
    """0 if this call is allowed (and counted), else the seconds to wait."""
    with _pings_lock:
        while _pings and now - _pings[0] >= DB_PING_WINDOW_S:
            _pings.popleft()
        if len(_pings) >= DB_PING_LIMIT:
            return max(1, int(DB_PING_WINDOW_S - (now - _pings[0])) + 1)
        _pings.append(now)
        return 0


@router.get("/health/db")
def health_db(conn: Conn):
    """Runs `select 1`. 200 {"status": "ok"}; 429 when called too often; 503 if the database is unreachable. Never returns data."""
    wait = _allow_ping(time.monotonic())
    if wait:
        return JSONResponse({"status": "rate_limited"}, status_code=429, headers={"Retry-After": str(wait)})
    try:
        conn.execute("select 1").fetchone()
    except Exception:  # noqa: BLE001 - any database failure is the same answer to a caller: not available
        raise HTTPException(503, "The database is not reachable.") from None
    return {"status": "ok"}
