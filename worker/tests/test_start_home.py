"""The worker does not start with the login user's own HOME on a Mac that has the worker's (owner 2026-12-15, plan N1.1b)."""
import pytest

from autopilot_worker.__main__ import _say_merimen_path, refuse_owner_home


def _home(tmp_path, with_worker_home=True):
    if with_worker_home:
        (tmp_path / "apc-worker" / "home").mkdir(parents=True)
    return str(tmp_path)


def test_the_login_users_home_is_refused_and_the_sentence_names_the_right_one(tmp_path):
    home = _home(tmp_path)
    for env in ({"HOME": home}, {"HOME": home + "/"}, {}, {"HOME": ""}):  # not set = every "~" is the login user's folder
        with pytest.raises(SystemExit) as e:
            refuse_owner_home({"WORKER_MAC_SCRIPTS": "on", **env}, platform="darwin", login_home=home)
        assert f"HOME={home}/apc-worker/home" in str(e.value)


def test_the_workers_own_home_starts(tmp_path):
    home = _home(tmp_path)
    (tmp_path / "short").symlink_to(tmp_path / "apc-worker" / "home")
    for own in (f"{home}/apc-worker/home", f"{home}/apc-worker/home/", f"{home}/short"):
        refuse_owner_home({"WORKER_MAC_SCRIPTS": "on", "HOME": own}, platform="darwin", login_home=home)


def test_any_other_home_is_refused_too(tmp_path, monkeypatch):
    """launchd does not expand "~": the folder it names is empty, every script is missing, and nobody hears of it for 12 hours."""
    home = _home(tmp_path)
    (tmp_path / "else").mkdir()
    monkeypatch.chdir(tmp_path)
    for wrong in ("~/apc-worker/home", f"{home}/else", f"{home}/apc-worker/hme", f"{home}/apc-worker"):
        with pytest.raises(SystemExit) as e:
            refuse_owner_home({"WORKER_MAC_SCRIPTS": "on", "HOME": wrong}, platform="darwin", login_home=home)
        assert f"HOME is {wrong}," in str(e.value) and f"HOME={home}/apc-worker/home " in str(e.value)


def test_it_looks_only_at_a_mac_that_has_the_workers_home_and_runs_the_scripts(tmp_path):
    home = _home(tmp_path)
    refuse_owner_home({"WORKER_MAC_SCRIPTS": "on", "HOME": home}, platform="linux", login_home=home)
    refuse_owner_home({"HOME": home}, platform="darwin", login_home=home)
    other = _home(tmp_path / "other", with_worker_home=False)
    refuse_owner_home({"WORKER_MAC_SCRIPTS": "on", "HOME": other}, platform="darwin", login_home=other)


def test_a_worker_chrome_no_account_is_mapped_to_is_said_at_start():
    class Cfg:
        live_writes, accounts = True, {"main": 9322, "b": 9323}
    say = lambda ports: "\n".join(_say_merimen_path(Cfg(), env={"WORKER_MAC_SCRIPTS": "on", "MRM_PORT_ACCOUNTS": ports}, out=lambda line: None))  # noqa: E731
    assert "does not map it" not in say("9322:ONE,9323:TWO")
    assert "'b' is on port 9323 and MRM_PORT_ACCOUNTS does not map it" in say("9322:ONE")
