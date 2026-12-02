"""2026-12-02 (owner: the whole worker, not only the Mac batch scripts, now also runs on the owner's Mac mini): a /Users/ path
used to mean a dev's own Mac path leaked into a Linux worker's config, so photos.py, chrome.py and config.py refused it outright.
On a real Mac host (sys.platform == "darwin") that same path is this host's own and must not be refused."""
from autopilot_worker import chrome, config, photos


def test_predict_command_allows_users_path_only_on_darwin(monkeypatch):
    monkeypatch.setattr(photos.sys, "platform", "darwin")
    cmd, extra = photos.predict_command("/Users/chunhee/apc-worker/venv/bin/python", "/Users/chunhee/apc-worker/mrm/x.py",
                                         ["/Users/chunhee/apc-worker/state/a.jpg"], vehicle="v", prod_file="p", batch=8)
    assert cmd[1] == "/Users/chunhee/apc-worker/mrm/x.py"
    monkeypatch.setattr(photos.sys, "platform", "linux")
    try:
        photos.predict_command("python3", "/Users/chunhee/apc-worker/mrm/x.py", [], vehicle="v", prod_file="p", batch=8)
        assert False, "should have raised"
    except photos.ModelError as e:
        assert str(e) == "mac path"


def test_chrome_argv_allows_users_paths_only_on_darwin(monkeypatch):
    monkeypatch.setattr(chrome.sys, "platform", "darwin")
    argv = chrome.chrome_argv("/Users/chunhee/apc-worker/Chrome.app/MacOS/Chrome", 9322, "/Users/chunhee/apc-worker/state/chrome/default")
    assert argv[0] == "/Users/chunhee/apc-worker/Chrome.app/MacOS/Chrome"
    monkeypatch.setattr(chrome.sys, "platform", "linux")
    for binary, profile in [("/Users/chunhee/Chrome", "/var/lib/profile"), ("/usr/bin/chromium", "/Users/chunhee/profile")]:
        try:
            chrome.chrome_argv(binary, 9322, profile)
            assert False, "should have raised"
        except ValueError:
            pass


def test_profile_dir_allows_users_state_dir_only_on_darwin(monkeypatch):
    monkeypatch.setattr(chrome.sys, "platform", "darwin")
    assert chrome.profile_dir("/Users/chunhee/apc-worker/state", "default") == "/Users/chunhee/apc-worker/state/chrome/default"
    monkeypatch.setattr(chrome.sys, "platform", "linux")
    try:
        chrome.profile_dir("/Users/chunhee/apc-worker/state", "default")
        assert False, "should have raised"
    except ValueError:
        pass


def test_config_from_env_allows_users_worker_state_only_on_darwin(monkeypatch):
    monkeypatch.setattr(config.sys, "platform", "darwin")
    assert config.Config.from_env({"WORKER_STATE": "/Users/chunhee/apc-worker/state"}).state_dir == "/Users/chunhee/apc-worker/state"
    monkeypatch.setattr(config.sys, "platform", "linux")
    try:
        config.Config.from_env({"WORKER_STATE": "/Users/chunhee/apc-worker/state"})
        assert False, "should have raised"
    except ValueError as e:
        assert "Linux path" in str(e)
