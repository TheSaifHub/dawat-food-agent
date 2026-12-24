"""GET /languages: the extra languages switched on for this server (v1.1 feature 3, D-119). Public, no user data.

The app offers a language in Profile only while it is in this list, so one setting (EXTRA_LANGUAGES) turns a language on or off
everywhere. English, Hinglish and Telugu are always there and are not listed."""

from fastapi import APIRouter

from app import lang

router = APIRouter(tags=["languages"])


@router.get("/languages")
def languages():
    return {"status": "ok", "languages": [{"code": p.code, "name": p.name, "native": p.native, "preview": p.data["preview"]}
                                          for p in lang.active()]}
