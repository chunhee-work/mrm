"""egm r10: the cutover's env-file helper (Rollout 3.5, 3.6, 3.8) keeps every value byte for byte and checks the real result."""
import importlib.util
import os
import pathlib

import pytest

_spec = importlib.util.spec_from_file_location("worker_env", pathlib.Path(__file__).parents[1] / "mac_host" / "worker_env.py")
we = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(we)


def _systemd_read(text: str) -> dict:
    """systemd's EnvironmentFile rule for a KEY="..." line: inside double quotes a backslash before \\ " ` $ gives that character."""
    env = {}
    for line in text.splitlines():
        k, v = line.split("=", 1)
        assert v[0] == '"' and v[-1] == '"'
        out, i, body = [], 0, v[1:-1]
        while i < len(body):
            c = body[i]
            if c == "\\" and i + 1 < len(body) and body[i + 1] in '\\"`$':
                out.append(body[i + 1])
                i += 2
                continue
            assert c not in '"', "an unescaped quote would end the value"
            out.append(c)
            i += 1
        env[k] = "".join(out)
    return env


def test_build_keeps_every_value_and_drops_the_shell_keys(tmp_path):
    raw = {"DATABASE_URL": "postgres://u:p'a\"s\\s$x`y@h/db", "PWD": "/x", "SHLVL": "2", "_": "/bin/nohup", "OLDPWD": "/",
           "PATH": "/old", "RULES_DIR": "", "HOME": "/home/w", "SPACE": " lead and trail "}
    saved = tmp_path / "saved"
    saved.write_bytes(b"\0".join(f"{k}={v}".encode() for k, v in raw.items()) + b"\0")
    out = tmp_path / "env"
    assert we.build(str(saved), str(out), ["RULES_DIR=/opt/mrm-rules", "PATH=/a:/usr/bin:/bin"]) == 0
    assert oct(os.stat(out).st_mode & 0o777) == "0o600"
    got = _systemd_read(out.read_text())
    assert got == {"DATABASE_URL": raw["DATABASE_URL"], "HOME": "/home/w", "SPACE": " lead and trail ",
                   "RULES_DIR": "/opt/mrm-rules", "PATH": "/a:/usr/bin:/bin"}


@pytest.mark.parametrize("raw", [b"PGTZ=UTC\0A=1\0", b"A=line1\nline2\0"])
def test_build_stops_on_pgtz_or_a_line_break(tmp_path, raw):
    saved = tmp_path / "saved"
    saved.write_bytes(raw)
    assert we.build(str(saved), str(tmp_path / "env"), []) == 2
    assert not (tmp_path / "env").exists()


def test_check_allows_only_the_named_keys_dropped_shell_keys_and_systemd_s_own():
    before = {"A": "1", "PWD": "/x", "PATH": "/old", "HOME": "/h"}
    ok_after = {"A": "1", "PATH": "/new", "RULES_DIR": "/opt", "HOME": "/h", "INVOCATION_ID": "z"}
    assert we.compare(before, ok_after, {"PATH", "RULES_DIR"}) == []
    assert we.compare(before, {**ok_after, "A": "2"}, {"PATH", "RULES_DIR"}) == ["changed A"]
    assert we.compare(before, {k: v for k, v in ok_after.items() if k != "HOME"}, {"PATH", "RULES_DIR"}) == ["missing HOME"]
    assert we.compare(before, {**ok_after, "X": "1"}, {"PATH", "RULES_DIR"}) == ["new X"]
    assert we.compare(before, {**ok_after, "USER": "w", "LANG": "C.UTF-8"}, {"PATH", "RULES_DIR"}) == []  # systemd's User= keys
    assert we.compare(before, {**ok_after, "HOME": "/other"}, {"PATH", "RULES_DIR"}) == ["changed HOME"]


def test_nothing_it_prints_holds_a_value(tmp_path, capsys):
    saved = tmp_path / "saved"
    saved.write_bytes(b"SECRET=hunter2\0")
    we.build(str(saved), str(tmp_path / "env"), ["RULES_DIR=/opt/mrm-rules"])
    assert "hunter2" not in capsys.readouterr().out


def test_systemd_waits_longer_than_the_worker_s_own_stop_time():
    """egm r11: with TimeoutStopSec below WORKER_STOP_SECONDS, systemd killed the worker (KillMode=process: the main process only)
    before it gave the running job back; the job then waited out its lease and lost a try."""
    from autopilot_worker.config import STOP_MAX

    unit = (pathlib.Path(__file__).parents[1] / "mac_host" / "systemd" / "mrm-worker.service").read_text()
    stop = int(next(l.split("=", 1)[1] for l in unit.splitlines() if l.startswith("TimeoutStopSec=")))
    assert stop >= STOP_MAX + 10


def test_systemd_waits_for_a_login_step_in_flight():
    """egm r15: a stop waits for a re-login try or a save-time check (relogin.in_flight): the 90 s login script, up to 15 s to read
    its output after a kill, a 5 s tab close and the database writes must all fit before systemd's SIGKILL."""
    import inspect

    from autopilot_worker import login_flow

    unit = (pathlib.Path(__file__).parents[1] / "mac_host" / "systemd" / "mrm-worker.service").read_text()
    stop = int(next(l.split("=", 1)[1] for l in unit.splitlines() if l.startswith("TimeoutStopSec=")))
    script = inspect.signature(login_flow.script_fetch).parameters["timeout"].default
    assert stop >= script + 15 + 5 + 15
