"""chat_cli housekeeping (M8.7): the terminal chat prints the payment step and takes the same per-user turn lock as the app.
Nothing here starts the chat or calls a model."""

import importlib.util
import inspect
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "chat_cli.py"


def load():
    spec = importlib.util.spec_from_file_location("chat_cli_under_test", CLI)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)             # only defines things; main() is not run
    return mod


def test_payment_line_shows_the_servers_amount():
    line = load().payment_line({"cart_id": "c", "quote_id": "q", "grand_total": 1964})
    assert "₹1,964" in line and "Payment needed" in line and "no real money" in line


def test_payment_line_is_nothing_when_there_is_no_payment_step():
    cli = load()
    assert cli.payment_line(None) is None and cli.payment_line("x") is None and cli.payment_line([]) is None


def test_payment_line_never_invents_an_amount():
    cli = load()
    for bad in (None, "341", 3.5, True):
        assert "₹?" in cli.payment_line({"grand_total": bad})


def test_main_takes_the_turn_lock_around_the_turn_and_prints_the_payment():
    src = inspect.getsource(load().main)
    assert src.index("store.user_turn_lock(") < src.index("loop.run_turn(") < src.index("store.save_turn(")
    assert "payment_line(turn.payment)" in src
