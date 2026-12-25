"""The code-only release of D-126: today's code with prompt v9, the prompt that is live on Render since 2026-12-22.

What is proved here: which prompt a server started with Render's settings sends; that v9 and v10 are word for word what they were; that
nothing v9 tells the model to use is missing from today's code; and that the fixes in this release work under v9.
What is NOT proved here: how the real model behaves with v9 and this code together. No test can show that; only a live run can."""

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psycopg
import pytest

from app import config
from app.agent import prompts
from app.agent.prompts import system_prompt
from app.agent.tools import TOOLS
from tests.test_day2_serious import ADD, BIRYANI_CHAT, BIRYANI_ORDER, CONFIRM, ITEM, PLACE, TELUGU_CHAT, VIEW, Chat

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
AS_THEY_WERE = {"v9": "14db49e862f19bf4", "v10": "a51dc04b2e602e84"}


RENDER = {"NUMBERED_PICKS": "1", "DISH_RATINGS": "1", "RAZORPAY_CHECKOUT": "1"}       # what Saif has set on Render (2026-12-25)


def fresh_env(**settings) -> dict:
    names = re.findall(r'getenv\("([A-Z0-9_]+)"\)', (APP / "config.py").read_text(encoding="utf-8"))
    return {**os.environ, **{n: "" for n in names}, "GEMINI_API_KEY": "", "GROQ_API_KEY": "", "DATABASE_URL": os.environ["DATABASE_URL"], **settings}


def served_with(**settings) -> dict:
    """The switches and the prompt of a fresh server process. Every setting is given here (blank = not set), so no .env value is used."""
    env = fresh_env(**settings)
    code = ("import json; from app import config; from app.agent.prompts import system_prompt; t, v = system_prompt(); import hashlib; "
            "print(json.dumps({'version': v, 'start': t[:40], 'n': len(t), 'languages': list(config.EXTRA_LANGUAGES), 'ratings': config.DISH_RATINGS, "
            "'picks': config.NUMBERED_PICKS, 'razorpay': config.RAZORPAY_CHECKOUT}))")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-500:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_server_with_renders_settings_sends_v9_with_tamil_and_kannada_off():
    got = served_with(**RENDER)
    assert got["version"] == "v9" and got["n"] == len(system_prompt("v9")[0]) and got["picks"] is True
    assert got["languages"] == [] and got["ratings"] is True and got["razorpay"] is True


def answers(**settings) -> dict:
    """Starts the real server on this machine, as Render does (uvicorn, production), and asks it over HTTP. No sign-in, no AI key."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = fresh_env(ENV="production", SUPABASE_URL="https://test-project.supabase.co", PAYMENT_SIM_SECRET="x" * 40, RAZORPAY_KEY_ID="rzp_test_made_up",
                    RAZORPAY_KEY_SECRET="made-up", **settings)
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                              cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20) as web:
            for _ in range(80):
                try:
                    health = web.get("/health")
                    break
                except httpx.TransportError:
                    assert server.poll() is None, "the server stopped while starting"
                    time.sleep(0.5)
            with psycopg.connect(os.environ["DATABASE_URL"]) as c:
                branch = c.execute("select branch_id from public.branches where open_for_demo order by branch_id limit 1").fetchone()[0]
            menu = web.get(f"/branches/{branch}/menu")
            code = lambda path: web.post(path, json={}).status_code            # noqa: E731
            return {"health": health.status_code, "menu": menu.status_code, "rating in menu": '"rating"' in menu.text, "ratings": code("/orders/1/ratings"),
                    "razorpay": [code(f"/{x}/razorpay/{y}") for x in ("payments", "wallet") for y in ("start", "verify")],
                    "payments": [code("/payments/start"), code("/payments/wallet"), code("/payments/verify")], "chat": code("/chat"),
                    "test routes": [code("/payments/simulate"), code("/wallet/topup/start")]}
    finally:
        server.terminate()
        server.wait(10)


def test_the_real_server_starts_with_renders_settings_and_every_route_is_there():
    """401 = the route is on and asks for sign-in; 404 = it does not exist."""
    assert answers(**RENDER) == {"health": 200, "menu": 200, "rating in menu": True, "ratings": 401, "razorpay": [401] * 4, "payments": [401] * 3, "chat": 401,
                                 "test routes": [404, 404]}


def test_that_check_would_notice_a_switch_that_is_off():
    got = answers(NUMBERED_PICKS="1")
    assert got["ratings"] == 404 and got["razorpay"] == [404] * 4 and got["rating in menu"] is False and got["payments"] == [401] * 3


def test_without_the_picks_switch_it_is_v8_and_never_v10():
    assert served_with()["version"] == "v8"
    assert prompts.PICKS_VERSION == "v9" and prompts.CURRENT == "v8"


@pytest.mark.parametrize("version", sorted(AS_THEY_WERE))
def test_the_prompt_files_are_word_for_word_what_they_were(version):
    assert hashlib.sha256((APP / "agent" / "prompts" / f"system_{version}.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16] == AS_THEY_WERE[version]


def test_everything_v9_names_is_still_in_the_code():
    """Statuses, fields and tools v9 tells the model about ("stale_quote", "largest_group_within_budget"). Written as words in the code."""
    source = "\n".join(f.read_text(encoding="utf-8") for f in APP.rglob("*.py"))
    names = set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", system_prompt("v9")[0]))
    assert len(names) > 40 and {n for n in names if not re.search(rf"\b{n}\b", source)} == set()
    assert {n for n in names if n.startswith(("search_", "get_", "add_", "view_", "place_", "plan_meal"))} <= set(TOOLS)


@pytest.fixture
def live(db, demo_users, monkeypatch):
    """A chat exactly as the server runs it: picks on, the prompt system_prompt() gives."""
    for name in RENDER:
        monkeypatch.setattr(config, name, True)
    text, version = system_prompt()
    assert version == "v9"

    class Live(Chat):
        prompt = {"system_prompt": text, "prompt_version": version}
    return Live(db, demo_users[0])


def test_both_day2_problems_are_fixed_under_v9(live):
    live.play(BIRYANI_CHAT)
    turn = live.say("haan annapurna wala order palce kardo", BIRYANI_ORDER)
    assert live.lines == {ITEM: 1} and turn.card["grand_total"] == 282 and {t["prompt_version"] for t in turn.traces} == {"v9"}
    assert live.script.seen[0][0]["content"] == system_prompt("v9")[0]
    assert live.say("సరే, ఆర్డర్ పెట్టండి", [[VIEW]] * 13).card["grand_total"] == 282
    assert live.say("అవును", [[CONFIRM], [PLACE], "Pay"]).payment["grand_total"] == 282 and live.orders == 0


def test_the_note_remover_works_under_v9(live):
    live.play(TELUGU_CHAT)
    turn = live.say("show my cart", [[VIEW], "Shall I place it?\n\n[The app showed this card under your reply: Place this order? x]"])
    assert turn.reply == "Shall I place it?" and turn.notes_removed == 1


def test_the_longest_dish_id_can_be_added_under_v9(live):
    row = live.db.execute("""select m.item_id, b.branch_id, a.name as area from public.menu_items m join public.branches b using (restaurant_id)
                             join public.areas a using (area_id) where b.open_for_demo and m.is_available and length(m.item_id) > 60
                             order by length(m.item_id) desc, m.item_id, b.branch_id limit 1""").fetchone()
    from app.tools import cart
    assert cart.set_delivery(live.db, live.user, area=row["area"])["status"] == "ok"
    turn = live.say("add one please", [[(ADD[0], {"item_id": row["item_id"], "branch_id": row["branch_id"], "qty": 1})], "Added."])
    assert turn.traces[0]["result_summary"]["status"] == "ok" and live.lines == {row["item_id"]: 1}
