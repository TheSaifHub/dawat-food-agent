"""Backend configuration, read from environment variables.

Locally, values come from backend/.env (loaded below). On Render, they come
from the dashboard's environment variables. Nothing secret is hard-coded here.
"""

import os

from dotenv import load_dotenv

load_dotenv()

DEFAULT_ALLOWED_ORIGINS = "http://localhost:3000"


def parse_allowed_origins(raw: str) -> list[str]:
    """Turn "https://a.com, https://b.com/" into ["https://a.com", "https://b.com"].

    Browsers send the Origin header without a trailing slash, so one is stripped
    here; otherwise a copy-pasted Vercel URL would silently fail to match.
    A wildcard is refused outright rather than quietly allowed.
    """
    origins = [o.strip().rstrip("/") for o in raw.split(",")]
    origins = [o for o in origins if o]

    if "*" in origins:
        raise ValueError("ALLOWED_ORIGINS must list explicit origins; '*' is not allowed.")
    if not origins:
        raise ValueError("ALLOWED_ORIGINS is empty; set at least one origin.")
    return origins


def resolve_allowed_origins(env_value: str | None) -> list[str]:
    """Unset or blank (e.g. `ALLOWED_ORIGINS=` copied straight from .env.example) means the local default."""
    if env_value is None or not env_value.strip():
        env_value = DEFAULT_ALLOWED_ORIGINS
    return parse_allowed_origins(env_value)


ALLOWED_ORIGINS = resolve_allowed_origins(os.getenv("ALLOWED_ORIGINS"))


def blank_to_none(value: str | None) -> str | None:
    """`NAME=` copied from .env.example means "not set", not an empty string."""
    return value.strip() if value and value.strip() else None


# Supabase (Phase 4). Optional at import time so /health works without them; the auth and database
# layers refuse with a clear 503 if they are missing when actually needed.
SUPABASE_URL = (blank_to_none(os.getenv("SUPABASE_URL")) or "").rstrip("/") or None
DATABASE_URL = blank_to_none(os.getenv("DATABASE_URL"))
# Account deletion (R2, Session 39): the Supabase SECRET key lets this server delete a user's login. It lives only in the
# server's environment (the backend env file or the hosting dashboard); it is never sent to the app, logged, or put in a
# response or a trace.
SUPABASE_SECRET_KEY = blank_to_none(os.getenv("SUPABASE_SECRET_KEY"))

# D-053: how often (seconds) the in-memory reference copy reads its one-row version stamp. Tests use 0.
REFERENCE_CHECK_S = float(blank_to_none(os.getenv("REFERENCE_CHECK_S")) or 60)

# Dawat AI's models, tried in this order, once each (D-031/D-032; chain from Saif, Session 15, D-036), in LiteLLM
# "provider/model" form. Blank means these defaults. Google's free quotas are per model, so a rate limit on
# Flash-Lite leaves 3.8 Flash available; Groq is last because its free 8,000 tokens a minute fit only one step.
DEFAULT_LLM_PRIMARY_MODEL = "gemini/gemini-3.5-flash-lite"
DEFAULT_LLM_FALLBACK_MODEL = "gemini/gemini-3.8-flash"
DEFAULT_LLM_FALLBACK_2_MODEL = "groq/openai/gpt-oss-120b"
LLM_PRIMARY_MODEL = blank_to_none(os.getenv("LLM_PRIMARY_MODEL")) or DEFAULT_LLM_PRIMARY_MODEL
LLM_FALLBACK_MODEL = blank_to_none(os.getenv("LLM_FALLBACK_MODEL")) or DEFAULT_LLM_FALLBACK_MODEL
LLM_FALLBACK_2_MODEL = blank_to_none(os.getenv("LLM_FALLBACK_2_MODEL")) or DEFAULT_LLM_FALLBACK_2_MODEL

# Phase 10 step 3: the middle model (3.8 Flash, free quota 20 requests a day) is optional. "0" leaves it out.
LLM_MIDDLE_ENABLED = (blank_to_none(os.getenv("LLM_MIDDLE_ENABLED")) or "1") != "0"

# v1.1 feature 1 (D-114): numbered picks in chat ("2", "second one", "2 wala"). OFF here unless NUMBERED_PICKS=1; ON
# in production (Saif set it on Render on 2026-12-22). On = the picks prompt (prompts.PICKS_VERSION) is the one users get.
NUMBERED_PICKS = (blank_to_none(os.getenv("NUMBERED_PICKS")) or "0") == "1"

# Chat messages per day across ALL users, to protect the free Gemini quota (D-048, revised in Phase 10 step 3).
# The day is the PACIFIC day, because Google's free quotas reset at midnight Pacific (13:30 IST in winter, 12:30 IST in summer).
# Flash-Lite allows 500 requests a day and one message uses about 2–3 of them, so 100 messages keeps the demo at
# about 60% of the quota at most (floor(500 × 0.6 / 3)). 0 turns chat off.
DEFAULT_CHAT_DAILY_CAP = 100
CHAT_DAILY_CAP = int(blank_to_none(os.getenv("CHAT_DAILY_CAP")) or DEFAULT_CHAT_DAILY_CAP)
# Messages per user per Pacific day (Saif: 12 to 15), so one visitor cannot use the whole global cap. 0 turns chat off.
DEFAULT_CHAT_USER_DAILY_CAP = 12
CHAT_USER_DAILY_CAP = int(blank_to_none(os.getenv("CHAT_USER_DAILY_CAP")) or DEFAULT_CHAT_USER_DAILY_CAP)

# Phase 8 (D-061): Razorpay TEST mode only. Both blank = payments are not configured (the payment routes answer 503;
# browsing, the cart and the chat still work). A live key (rzp_live_…) is refused by app/payments/razorpay.py.
RAZORPAY_KEY_ID = blank_to_none(os.getenv("RAZORPAY_KEY_ID"))
RAZORPAY_KEY_SECRET = blank_to_none(os.getenv("RAZORPAY_KEY_SECRET"))
TEST_KEY_PREFIX = "rzp_test_"


def refuse_live_keys(key_id: str | None) -> None:
    """The server refuses to START with a Razorpay key id that is not a TEST key (v1.1 feature 6, Saif 2026-12-22). The key is
    never put in the message. (app/payments/razorpay.key_id() refuses it again at every use.)"""
    if key_id is not None and not key_id.startswith(TEST_KEY_PREFIX):
        raise RuntimeError("Refusing to start: RAZORPAY_KEY_ID is not a Razorpay TEST key (it must start with rzp_test_). "
                           "Live keys are never used in this project.")


refuse_live_keys(RAZORPAY_KEY_ID)

# v1.1 feature 6 (D-116): Razorpay checkout in TEST MODE for the Android app ("Pay with Razorpay", Add money through Razorpay).
# OFF unless RAZORPAY_CHECKOUT=1: its routes answer 404 and the app never offers it. It is independent of PAYMENT_GATEWAY, which
# stays "simulated" on Render for the routes the v1.0 apps use.
RAZORPAY_CHECKOUT = (blank_to_none(os.getenv("RAZORPAY_CHECKOUT")) or "0") == "1"

# v1.1 feature 2B (D-117): real dish ratings. OFF unless DISH_RATINGS=1: the rating routes answer 404 and the menu and the order look
# exactly like v1.0. Even when on, nothing shows until migration 0020 is applied (app/tools/ratings.py).
DISH_RATINGS = (blank_to_none(os.getenv("DISH_RATINGS")) or "0") == "1"

# v1.1 feature 3 (D-119): extra chat languages, as a comma-separated list of codes ("ta" = Tamil). EMPTY by default: nothing in
# app/lang runs and the app offers no extra language. A code without a word file (app/lang/<code>.json) is ignored.
EXTRA_LANGUAGES = tuple(c.strip().lower() for c in (blank_to_none(os.getenv("EXTRA_LANGUAGES")) or "").split(",") if c.strip())

# Where this server runs. "production" (set on Render) switches off the simulated-gateway test routes (/payments/simulate and
# /wallet/topup/*): they answer 404, as if they did not exist. Anything else (unset, "development", "test") leaves them on.
ENV = (blank_to_none(os.getenv("ENV")) or "development").lower()


def is_production() -> bool:
    return ENV == "production"


# v1 ships wallet-only: every brand-new (non-demo) account gets this much test money once, as a ledger row shown as
# "Welcome credit". 0 turns it off (the test suite sets 0 so existing balance assertions stay exact; its own tests set it).
WELCOME_CREDIT_RUPEES = int(blank_to_none(os.getenv("WELCOME_CREDIT_RUPEES")) or 2000)

# D-062: which payment gateway the payment routes use. "simulated" (the default) is a local stand-in that needs no
# account and no keys: same routes, same HMAC check, test payment ids, fixed test card/UPI values only.
# "razorpay" is the real test-mode path (D-061), kept for later. Anything else = payments not configured.
PAYMENT_GATEWAY = (blank_to_none(os.getenv("PAYMENT_GATEWAY")) or "simulated").strip().lower()
# Signs the simulated gateway's payments. Blank → a random secret per server process (fine for local use; a restart
# only invalidates checkouts that were open at that moment).
PAYMENT_SIM_SECRET = blank_to_none(os.getenv("PAYMENT_SIM_SECRET"))
