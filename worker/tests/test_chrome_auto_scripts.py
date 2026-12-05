"""Plan #254 C: every Merimen script the worker, its agents or a playbook can run takes its Chrome from CDP and its session file from
SESSF (or its argument, which tools/batch/mrm.py maps to SESSF). A fixed 9222 or session_base.txt would send an auto account's
step into the owner's window or session."""
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BOT = os.path.join(ROOT, "tools", "mrm-bot")
# human-only: never run by the worker or its agents (the agent's deny list blocks them); a playbook may name one only as the owner's
# own command, in the files listed
HUMAN_ONLY = {"relogin.example.mjs": (), "tilewin.mjs": ("00-start-and-rules.md",)}
_OK_CDP = re.compile(r"process\.env\.CDP\s*\|\|\s*'http://127\.0\.0\.1:9222'")
# chklogin.mjs: with no SESSF it refuses to test another account's newest session (only the owner's own runs get there)
_OK_GUARD = re.compile(r"!process\.env\.SESSF&&SF!=='session_base\.txt'")
_OK_SESS = re.compile(r"process\.env\.SESSF\s*\|\|\s*'session_base\.txt'")


def _code(text: str) -> str:
    """The code without its whole-line // comments (a // inside a line can be a URL)."""
    return "\n".join("" if line.lstrip().startswith("//") else line for line in text.splitlines())


def test_every_script_takes_its_chrome_and_session_from_the_account():
    bad = []
    for name in sorted(os.listdir(BOT)):
        if not name.endswith(".mjs") or name in HUMAN_ONLY:
            continue
        code = _code(open(os.path.join(BOT, name), encoding="utf-8").read())
        rest = _OK_GUARD.sub("", _OK_SESS.sub("", _OK_CDP.sub("", code)))
        if "9222" in rest:
            bad.append(f"{name}: a fixed port 9222")
        if "session_base.txt" in rest:
            bad.append(f"{name}: a fixed session_base.txt")
    assert bad == []


def test_a_human_only_script_is_not_reachable_by_the_worker():
    places = [os.path.join(ROOT, d) for d in ("worker/autopilot_worker", "tools/batch", "tools/step2", "playbook")]
    hits = []
    for base in places:
        for dirpath, _dirs, files in os.walk(base):
            for f in files:
                if not f.endswith((".py", ".md", ".sh", ".mjs", ".json")):
                    continue
                text = open(os.path.join(dirpath, f), encoding="utf-8", errors="ignore").read()
                hits += [f"{f}: {n}" for n, ok in HUMAN_ONLY.items() if n in text and f not in ok]
    assert hits == []
    from autopilot_worker import agent

    denied = " ".join(agent.deny())
    assert all(n.split(".")[0] in denied for n in HUMAN_ONLY)


def _mrm(env: dict, tmp_path) -> subprocess.CompletedProcess:
    code = ("import sys; sys.path.insert(0, %r); import mrm; print(mrm.ACC, mrm.SESSF, mrm.CDP, mrm.AUTO_ACCOUNTS)"
            % os.path.join(ROOT, "tools", "batch"))
    e = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), **env}
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=e, timeout=30)


def test_mrm_auto_account_uses_its_own_session_and_window(tmp_path):
    acc = "a" + "0" * 32
    r = _mrm({"MRM_WORKER": "1", "MRM_ACCOUNT": acc, "MRM_CDP": "http://127.0.0.1:51234", "MRM_CDP_BROWSER": "/devtools/browser/X"}, tmp_path)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == [acc, f"session_{acc}.txt", "http://127.0.0.1:51234", "1"]
    pid = [f for f in os.listdir(tmp_path / "mrm-bot" / "state" / "run") if f.isdigit()]
    assert pid  # the run's own pid file (it holds "<account> <pid>")


def test_mrm_worker_never_falls_back_to_the_owner(tmp_path):
    r = _mrm({"MRM_WORKER": "1", "MRM_ACCOUNT": "a" + "1" * 32}, tmp_path)  # no MRM_CDP
    assert r.returncode != 0 and "MRM_CDP" in r.stderr
    r = _mrm({"MRM_WORKER": "1"}, tmp_path)  # no account
    assert r.returncode != 0 and "MRM_ACCOUNT" in r.stderr
    r = _mrm({"MRM_WORKER": "1", "MRM_ACCOUNT": "NVISSAC"}, tmp_path)  # a legacy account keeps its own table entry
    assert r.returncode == 0 and r.stdout.split()[:3] == ["NVISSAC", "session_nv.txt", "http://127.0.0.1:9223"]
    r = _mrm({"MRM_WORKER": "1", "MRM_ACCOUNT": "FOO", "MRM_CDP": "http://127.0.0.1:9323"}, tmp_path)  # any other name: its own file
    assert r.returncode == 0 and r.stdout.split()[:3] == ["FOO", "session_FOO.txt", "http://127.0.0.1:9323"]


def test_mrm_stops_when_another_chrome_answers_on_the_port(tmp_path):
    """Review r1 (PR #255): an auto port is the OS's to give again. With the browser id the worker proved, mrm.py stops (exit 76)
    before any script, and never copies a session out of a Chrome that is not this account's own."""
    import http.server
    import json as _json
    import subprocess as sp
    import sys
    import threading
    from pathlib import Path

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            ver = {"webSocketDebuggerUrl": f"ws://127.0.0.1:{self.server.server_port}/devtools/browser/OTHER"}
            body = _json.dumps(ver if self.path.startswith("/json/version") else []).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    batch = Path(__file__).resolve().parents[2] / "tools" / "batch"
    acc = "a" + "1" * 32
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "MRM_ACCOUNT": acc, "MRM_WORKER": "1",
           "MRM_CDP": f"http://127.0.0.1:{srv.server_port}"}
    code = "import sys; sys.path.insert(0, %r); import mrm; mrm.sync_session(); print('went on')" % str(batch)
    try:
        bad = sp.run([sys.executable, "-c", code], env={**env, "MRM_CDP_BROWSER": "/devtools/browser/MINE"}, capture_output=True, text=True, timeout=30)
        good = sp.run([sys.executable, "-c", code], env={**env, "MRM_CDP_BROWSER": "/devtools/browser/OTHER"}, capture_output=True, text=True, timeout=30)
        old = sp.run([sys.executable, "-c", code], env={**env, "MRM_ACCOUNT": "FOO"}, capture_output=True, text=True, timeout=30)
        port = srv.server_port
    finally:
        srv.shutdown()
        srv.server_close()
    gone = sp.run([sys.executable, "-c", code], env={**env, "MRM_CDP": f"http://127.0.0.1:{port}", "MRM_CDP_BROWSER": "/devtools/browser/MINE"},
                  capture_output=True, text=True, timeout=30)
    assert gone.returncode == 76 and "went on" not in gone.stdout  # nothing listens any more: the Chrome is gone
    assert bad.returncode == 76 and "CHROMECHANGED" in bad.stdout and "went on" not in bad.stdout
    assert good.returncode == 0 and "went on" in good.stdout
    assert old.returncode == 0 and "went on" in old.stdout  # no browser id (a static Chrome's account): as before


def test_mrm_fails_closed_when_the_chrome_never_proves_itself(tmp_path):
    """Plan review (Rev 8): no answer that proves the same browser id (here only errors) means no session copy and no script."""
    import http.server
    import subprocess as sp
    import sys
    import threading
    from pathlib import Path

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(500)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    batch = Path(__file__).resolve().parents[2] / "tools" / "batch"
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "MRM_ACCOUNT": "a" + "1" * 32, "MRM_WORKER": "1",
           "MRM_CDP": f"http://127.0.0.1:{srv.server_port}", "MRM_CDP_BROWSER": "/devtools/browser/MINE"}
    code = "import sys; sys.path.insert(0, %r); import mrm; mrm.sync_session(); print('went on')" % str(batch)
    try:
        r = sp.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    finally:
        srv.shutdown()
        srv.server_close()
    assert r.returncode == 76 and "went on" not in r.stdout


def test_mrm_refuses_an_auto_account_without_a_proven_browser(tmp_path):
    """Plan invariant 7 is enforced in mrm.py itself: a worker run of an auto account (`a` + 32 hex) that comes without
    MRM_CDP_BROWSER exits before any script runs. Control: the same run with the browser id gets past the start."""
    import subprocess as sp
    import sys
    from pathlib import Path

    batch = Path(__file__).resolve().parents[2] / "tools" / "batch"
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "MRM_ACCOUNT": "a" + "2" * 32, "MRM_WORKER": "1",
           "MRM_CDP": "http://127.0.0.1:1"}
    code = "import sys; sys.path.insert(0, %r); import mrm; print('loaded')" % str(batch)
    r = sp.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "loaded" not in r.stdout and "MRM_CDP_BROWSER" in r.stderr
    ok = sp.run([sys.executable, "-c", code], env={**env, "MRM_CDP_BROWSER": "/devtools/browser/X"}, capture_output=True,
                text=True, timeout=60)
    assert ok.returncode == 0 and "loaded" in ok.stdout
    # by hand (no MRM_WORKER), and without MRM_CDP: refused too, never TC0607's session file or window 9222
    hand = {k: v for k, v in env.items() if k not in ("MRM_WORKER", "MRM_CDP")}
    r = sp.run([sys.executable, "-c", code], env=hand, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "loaded" not in r.stdout and "MRM_CDP" in r.stderr
    r = sp.run([sys.executable, "-c", code], env={**hand, "MRM_CDP_BROWSER": "/devtools/browser/X"}, capture_output=True,
               text=True, timeout=60)
    assert r.returncode != 0 and "loaded" not in r.stdout
