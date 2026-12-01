"""The dev API server listens on loopback only (Saif, Session 34).

`dev_server.check_host` accepts only a literal loopback IP; `start` refuses a bad --host or a bad UVICORN_HOST before
it reads state or launches anything, and always passes --host explicitly to uvicorn.

Safety of these tests: every start() call has subprocess.Popen replaced, so a broken guard can never start a real
server (the Session 30 lesson: a planted-bug harness must not be able to reach the real thing).
"""

import pytest

import dev_server


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.2", "::1"])
def test_loopback_literals_are_accepted(host):
    assert dev_server.check_host(host) == host


@pytest.mark.parametrize("host", [
    "0.0.0.0", "::", "", " ", "localhost", "LOCALHOST", "192.168.1.5", "10.0.0.2", "8.8.8.8", "my-pc.local",
    " 127.0.0.1", "127.0.0.1 ", "127.0.0.1\n", "127.0.0.1,0.0.0.0", "127.0.0.1;0.0.0.0", "127.0.0.1/8", "127.1",
    "0127.0.0.1", "lan", "tunnel", "*", "[::1]",
])
def test_everything_else_is_refused(host):
    with pytest.raises(ValueError):
        dev_server.check_host(host)


def test_a_non_text_host_is_refused():
    with pytest.raises(ValueError):
        dev_server.check_host(None)  # type: ignore[arg-type]


@pytest.mark.parametrize("env", [{}, {"UVICORN_HOST": ""}, {"UVICORN_HOST": "127.0.0.1"}, {"UVICORN_HOST": "::1"}])
def test_env_host_loopback_or_unset_is_fine(env):
    dev_server.check_env_host(env)


@pytest.mark.parametrize("value", ["0.0.0.0", "::", "192.168.1.5", "localhost", " ", "lan"])
def test_env_host_non_loopback_is_refused(value):
    with pytest.raises(ValueError):
        dev_server.check_env_host({"UVICORN_HOST": value})


class _NoLaunch:
    """Stands in for subprocess.Popen: records the call (or fails the test if it must not happen)."""

    def __init__(self, allowed: bool):
        self.allowed, self.calls = allowed, []

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        assert self.allowed, f"a server was launched although the host should have been refused: {argv}"

        class _P:
            pid = 99999999

            @staticmethod
            def poll():
                return None
        return _P()


@pytest.fixture()
def sandbox(monkeypatch, tmp_path):
    """Isolate start(): temp state files, no real launch, no database, a healthy server, no inherited UVICORN_HOST."""
    monkeypatch.setattr(dev_server, "PID_FILE", tmp_path / "pid")
    monkeypatch.setattr(dev_server, "LOG_FILE", tmp_path / "log")
    monkeypatch.setattr(dev_server, "_server_env", lambda supabase: {})
    monkeypatch.setattr(dev_server, "_healthy", lambda port, host=dev_server.DEFAULT_HOST: True)
    monkeypatch.delenv("UVICORN_HOST", raising=False)
    return tmp_path


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.5", "localhost", "", "lan", "tunnel"])
def test_start_refuses_a_bad_host_before_anything_happens(monkeypatch, sandbox, capsys, host):
    popen = _NoLaunch(allowed=False)
    monkeypatch.setattr(dev_server.subprocess, "Popen", popen)
    assert dev_server.start(8000, False, host) == 2
    assert not popen.calls
    assert not (sandbox / "pid").exists() and not (sandbox / "log").exists()
    assert "Refused" in capsys.readouterr().out


def test_start_refuses_a_bad_env_host_even_with_a_good_host_argument(monkeypatch, sandbox):
    monkeypatch.setenv("UVICORN_HOST", "0.0.0.0")
    popen = _NoLaunch(allowed=False)
    monkeypatch.setattr(dev_server.subprocess, "Popen", popen)
    assert dev_server.start(8000, False, "127.0.0.1") == 2
    assert not popen.calls and not (sandbox / "pid").exists()


def test_the_refusal_comes_before_the_already_running_check(monkeypatch, sandbox):
    """A running server must not hide a bad host: refuse first, whatever the state file says."""
    (sandbox / "pid").write_text('{"pid": 1, "port": 8000, "mode": "local"}', encoding="utf-8")
    monkeypatch.setattr(dev_server, "_is_our_python", lambda pid: True)
    popen = _NoLaunch(allowed=False)
    monkeypatch.setattr(dev_server.subprocess, "Popen", popen)
    assert dev_server.start(8000, False, "0.0.0.0") == 2


def test_start_passes_host_explicitly_and_records_it(monkeypatch, sandbox):
    popen = _NoLaunch(allowed=True)
    monkeypatch.setattr(dev_server.subprocess, "Popen", popen)
    assert dev_server.start(8123) == 0
    argv = popen.calls[0]
    assert "--host" in argv and argv[argv.index("--host") + 1] == "127.0.0.1"
    assert argv[argv.index("--port") + 1] == "8123"
    assert "0.0.0.0" not in argv
    assert '"host": "127.0.0.1"' in (sandbox / "pid").read_text(encoding="utf-8")


def test_start_accepts_ipv6_loopback_and_brackets_it_in_the_url(monkeypatch, sandbox, capsys):
    popen = _NoLaunch(allowed=True)
    monkeypatch.setattr(dev_server.subprocess, "Popen", popen)
    assert dev_server.start(8000, False, "::1") == 0
    assert popen.calls[0][popen.calls[0].index("--host") + 1] == "::1"
    assert "http://[::1]:8000" in capsys.readouterr().out


def test_the_command_line_has_a_host_option_whose_default_is_loopback():
    import re
    src = open(dev_server.__file__, encoding="utf-8").read()
    assert re.search(r'add_argument\("--host", default=DEFAULT_HOST', src)
    assert dev_server.DEFAULT_HOST == "127.0.0.1"
