"""Review rounds 22-24: old Select Parts copies in ~/mrm-bot (no PRESS_AS) are named before anything is ticked, by the worker
(mac_run) and by the owner's scripts (tools/batch/mrm.py, used by apply_plan.py and add_missing.py)."""
import os
import re
import subprocess
import sys

from autopilot_worker import mac_run

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _old(tmp_path, **extra):
    e = {k: v for k, v in os.environ.items() if not k.startswith("MRM_") and k != "APPLYALL"}
    e.update(HOME=str(tmp_path), **extra)
    code = "import sys; sys.path.insert(0, 'tools/batch'); import mrm; print(','.join(mrm.old_select_parts_copies()))"
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=e, capture_output=True, text=True, check=True).stdout.strip()


def test_mrm_names_old_copies(tmp_path):
    assert _old(tmp_path) == ""  # no ~/mrm-bot: not judged
    h = tmp_path / "mrm-bot"
    h.mkdir(exist_ok=True)
    (h / "waitready.mjs").write_text("export const PRESS_AS = (n) => n")
    (h / "tickall.mjs").write_text("old tickall")
    assert _old(tmp_path) == "tickall.mjs,selcheck.mjs (missing)"   # an installed folder without the read-back script
    (h / "selcheck.mjs").write_text("x")
    assert _old(tmp_path) == "tickall.mjs"
    assert _old(tmp_path, APPLYALL="1") == "tickall.mjs,applyall.mjs (missing)"   # APPLYALL on: applyall.mjs is needed too


def test_the_two_lists_are_the_same():
    """mac_run cannot import mrm.py (it takes a pid lock), so the file list is kept twice: the two must not drift."""
    src = open(os.path.join(ROOT, "tools", "batch", "mrm.py"), encoding="utf-8").read()
    mrm_list = re.search(r'for f in \(([^)]*)\)\s*\n\s*if os.path.exists\(f"\{H\}', src).group(1)
    files = re.findall(r'"([\w.]+\.mjs)"', mrm_list)
    mac = re.search(r"marks = \{([^}]*)\}", open(mac_run.__file__, encoding="utf-8").read()).group(1)
    assert files and files == re.findall(r'"([\w.]+\.mjs)":', mac)


def test_owner_scripts_exit_before_ticking(tmp_path):
    h = tmp_path / "mrm-bot"
    h.mkdir(exist_ok=True)
    (h / "gonext.mjs").write_text("old gonext")
    (tmp_path / "ids.txt").write_text("XX1 1 2\n")
    e = {k: v for k, v in os.environ.items() if not k.startswith("MRM_")}
    e.update(HOME=str(tmp_path), BATCH_DIR=str(tmp_path))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "step2", "apply_plan.py"), "XX1"], cwd=ROOT, env=e,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 3, r.stdout + r.stderr
    assert "OLD COPIES: ~/mrm-bot has old copies of gonext.mjs" in r.stdout and "sync.sh diff" in r.stdout
