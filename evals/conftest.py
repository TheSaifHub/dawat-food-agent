"""No eval test may ever reach a real LLM provider (Session 30: a planted-bug run sent 27 real requests).

Two layers, both on for every test in evals/:
  1. DAWAT_EVAL_NO_PROVIDER=1 in the environment (child processes started by tests inherit it);
  2. litellm.completion, the library call that really goes to the network, is replaced by a function that raises.
"""

import os
import re
import sys
from pathlib import Path

os.environ["DAWAT_EVAL_NO_PROVIDER"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

# Settings from this PC's backend/.env never change a test (the same rule as backend/tests/conftest.py).
_CONFIG = Path(__file__).resolve().parent.parent / "backend" / "app" / "config.py"
for _name in set(re.findall(r'getenv\("([A-Z0-9_]+)"\)', _CONFIG.read_text(encoding="utf-8"))) - {"DATABASE_URL"}:
    os.environ[_name] = ""

import litellm  # noqa: E402
import pytest  # noqa: E402


class NetworkClosed(BaseException):
    pass


def _closed(*args, **kwargs):
    raise NetworkClosed("a test tried to send a real provider request")


@pytest.fixture(autouse=True)
def no_real_provider(monkeypatch):
    monkeypatch.setattr(litellm, "completion", _closed)
    monkeypatch.setenv("DAWAT_EVAL_NO_PROVIDER", "1")


@pytest.fixture(autouse=True)
def fresh_circuit_breaker():
    from app.agent.breaker import BREAKER
    BREAKER.reset()
    yield
    BREAKER.reset()
