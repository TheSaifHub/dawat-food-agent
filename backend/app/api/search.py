"""GET /search/restaurants (v1.1 feature 8, D-118): the Home search bar. Public, read-only, no LLM; app/tools/search.py.

Rate-limited in memory, checked before a database connection is taken: per caller, and for the whole server. The caller is
the address the hosting proxy reports; a caller can fake that header, so the server-wide limit is the one that always holds.
Only a salted hash of the address is kept, for a minute."""

import threading
import time
from collections import deque
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.deps import Conn, respond
from app.tools import search

WINDOW_S = 60
PER_CALLER, PER_SERVER = 60, 300                # one search is a few letters and a pause; the free server's CPU is small
_all: deque[float] = deque()
_callers: dict[int, deque[float]] = {}
_lock = threading.Lock()


def _wait(caller: int, now: float) -> int:
    """0 if this search is allowed (and counted), else the seconds to wait."""
    with _lock:
        while _all and now - _all[0] >= WINDOW_S:
            _all.popleft()
        for k in [k for k, v in _callers.items() if now - v[-1] >= WINDOW_S]:       # at most PER_SERVER entries, ever
            del _callers[k]
        mine = _callers.get(caller, deque())
        while mine and now - mine[0] >= WINDOW_S:
            mine.popleft()
        full = mine if len(mine) >= PER_CALLER else _all if len(_all) >= PER_SERVER else None
        if full:
            return max(1, int(WINDOW_S - (now - full[0])) + 1)
        mine.append(now)
        _all.append(now)
        _callers[caller] = mine
        return 0


def search_limit(request: Request) -> None:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    caller = hash(forwarded[:64] or (request.client.host if request.client else ""))      # str hashes are salted per process
    if wait := _wait(caller, time.monotonic()):
        raise HTTPException(429, "Too many searches in a short time. Please wait a moment and try again.",
                            headers={"Retry-After": str(wait)})


router = APIRouter(tags=["search"], dependencies=[Depends(search_limit)])


@router.get("/search/restaurants")
def search_restaurants_as_you_type(
        conn: Conn, q: Annotated[str, Query(min_length=search.MIN_CHARS, max_length=search.MAX_QUERY_LEN)],
        area: Annotated[str | None, Query(max_length=80, description="An area id from GET /areas")] = None,
        limit: Annotated[int, Query(ge=1, le=search.MAX_RESULTS)] = search.MAX_RESULTS):
    return respond(search.find_restaurants(conn, q, area_id=area, limit=limit))
