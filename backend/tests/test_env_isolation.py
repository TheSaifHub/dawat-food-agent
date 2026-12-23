"""What this PC's backend/.env says must never change a test (2026-12-23: RAZORPAY_CHECKOUT=1, set for a phone check, broke one)."""

import os
import subprocess
import sys
from pathlib import Path

from tests.conftest import ENV_SETTINGS

BACKEND = Path(__file__).resolve().parents[1]
SHOW = ("from app import config as c; print(c.RAZORPAY_CHECKOUT, c.DISH_RATINGS, c.NUMBERED_PICKS, c.RAZORPAY_KEY_ID, "
        "c.PAYMENT_GATEWAY, c.ENV, c.CHAT_USER_DAILY_CAP == c.DEFAULT_CHAT_USER_DAILY_CAP)")


def test_every_setting_is_pinned_and_a_child_process_gets_the_defaults():
    assert {"RAZORPAY_CHECKOUT", "DISH_RATINGS", "NUMBERED_PICKS", "PAYMENT_GATEWAY", "CHAT_DAILY_CAP", "SUPABASE_SECRET_KEY"} <= set(ENV_SETTINGS)
    allowed = {"DATABASE_URL", "WELCOME_CREDIT_RUPEES", "REFERENCE_CHECK_S"}               # the three conftest.py itself sets
    assert [n for n in ENV_SETTINGS if n not in allowed and os.environ[n] != ""] == []
    r = subprocess.run([sys.executable, "-c", SHOW], cwd=BACKEND, env=dict(os.environ), capture_output=True, text=True, timeout=120)
    assert r.stdout.split() == ["False", "False", "False", "None", "simulated", "development", "True"], r.stderr[-300:]
