"""vmodel.mjs / pinkchk.mjs / adjtotal.mjs open one tab per case, all at once (2026-12-09). Against the stand-in Merimen
(fake_merimen.py): the output keeps the ids-file order, one case that fails does not stop the others (it prints `<PLATE> ?` /
`<PLATE> ERROR ...`), and no tab is left open. Skipped where node's playwright-core or Chromium is missing."""
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import fake_merimen  # noqa: E402

# the output order must be the ids file's, whatever page answers first (the fake answers in order, so this checks the format and the failure line, not a race)
IDS = "AAA1 770001 1\nBBB2 779999 1\nCCC3 770003 1\nDDD4 779998 1\nEEE5 770005 1\n"


def _pw_core():
    for d in (ROOT / "tools/mrm-bot/node_modules/playwright-core", Path("/opt/node-tools/node_modules/playwright-core"),
              Path(os.environ.get("PW_CORE_DIR", "/nonexistent"))):
        if d.is_dir():
            return d
    return None


@pytest.fixture
def env(tmp_path):
    core = _pw_core()
    if not core or not shutil.which("node") or not shutil.which("openssl"):
        pytest.skip("node playwright-core / openssl not available")
    sync_api = pytest.importorskip("playwright.sync_api")
    srv, port = fake_merimen.serve(str(tmp_path))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); cdp = s.getsockname()[1]; s.close()
    pw = sync_api.sync_playwright().start()
    args = ["--no-sandbox", "--no-proxy-server", f"--remote-debugging-port={cdp}", "--ignore-certificate-errors",
            f"--host-resolver-rules=MAP www.merimen.com.my:443 127.0.0.1:{port}"]
    b = None
    for exe in (None, os.environ.get("CHROME_BIN"), "/opt/pw-browsers/chromium"):
        try:
            b = pw.chromium.launch(args=args, **({"executable_path": exe} if exe and os.path.exists(exe) else {}))
            break
        except Exception:  # noqa: BLE001
            continue
    if b is None:
        pw.stop(); srv.shutdown(); pytest.skip("no chromium")
    b.new_context().new_page()
    bot = tmp_path / "bot"; bot.mkdir()
    for f in ("vmodel.mjs", "pinkchk.mjs", "adjtotal.mjs"):
        shutil.copy(ROOT / "tools/mrm-bot" / f, bot / f)
    (bot / "node_modules").mkdir(); os.symlink(core, bot / "node_modules" / "playwright-core")
    (bot / "session_base.txt").write_text("CFID=1&CFTOKEN=2")
    (bot / "ids.txt").write_text(IDS)
    yield {"bot": bot, "cdp": f"http://127.0.0.1:{cdp}", "browser": b}
    b.close(); pw.stop(); srv.shutdown()


def _node(env, script, ids="ids.txt"):
    r = subprocess.run(["node", script, ids], cwd=str(env["bot"]), env={**os.environ, "CDP": env["cdp"]},
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return r.stdout


IDS_ORDER = ["AAA1", "BBB2", "CCC3", "DDD4", "EEE5"]


def test_adjtotal_keeps_order_a_failure_says_why_and_a_logout_is_marked(env):
    lines = _node(env, "adjtotal.mjs").splitlines()
    assert [l.split()[0] for l in lines] == IDS_ORDER
    assert lines[0].startswith("AAA1 1,234.56 ") and lines[2].startswith("CCC3 3,234.56 ") and lines[4].startswith("EEE5 5,234.56 ")
    assert "CFTOKEN" not in lines[1] and "CFID" not in lines[1]  # the reason never carries the session URL
    assert lines[1].startswith("BBB2 ? (")  # a dropped connection: '?' + the reason (checkall reads word 2, final_report skips it)
    assert lines[3].startswith("DDD4 LOGGEDOUT")  # mrm.py's LOGOUT list: safe() waits for the login and runs it again


def test_vmodel_json_keeps_order_failure_is_question_mark_logout_is_marked(env):
    out = json.loads(_node(env, "vmodel.mjs"))
    assert list(out) == IDS_ORDER
    assert out["AAA1"] == "MODEL-770001 [2015-2019]" and out["EEE5"] == "MODEL-770005 [2015-2019]"
    assert out["BBB2"] == "?" and out["DDD4"] == "LOGGEDOUT"


def test_pinkchk_keeps_order_error_for_a_failed_case_and_logout_marker(env):
    lines = _node(env, "pinkchk.mjs").splitlines()
    assert [l.split()[0] for l in lines] == IDS_ORDER
    assert lines[1].startswith("BBB2 ERROR ") and "CFTOKEN" not in lines[1]
    assert lines[3] == "DDD4 LOGGEDOUT"  # never read as "no pink fields"
    r = json.loads(lines[0].split(" ", 1)[1])
    assert r["pink"] == ["pinkone"] and r["station"] == "PS-770001"  # the same JSON shape mac_run._checks_a reads


def test_a_page_that_never_shows_its_content_is_not_a_clean_read(env):
    (env["bot"] / "blank.txt").write_text("FFF6 779997 1\n")
    pink = _node(env, "pinkchk.mjs", "blank.txt").strip()
    assert pink == "FFF6 ERROR page not loaded (12 s)"  # an empty pink list would pass the check
    tot = _node(env, "adjtotal.mjs", "blank.txt").strip()
    assert tot.startswith("FFF6 ? (no RM total on the page)")


def test_no_tab_is_left_open(env):
    def n_tabs():  # what Chrome itself lists (the scripts' tabs belong to another client, so Playwright's own page list misses them)
        with urllib.request.urlopen(env["cdp"] + "/json/list", timeout=10) as r:
            return sum(1 for t in json.load(r) if t.get("type") == "page")

    before = n_tabs()
    for s in ("adjtotal.mjs", "vmodel.mjs", "pinkchk.mjs"):
        _node(env, s)
    assert n_tabs() == before
