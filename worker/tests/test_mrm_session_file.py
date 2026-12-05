"""tools/batch/mrm.py: the worker's own Chrome window (MRM_CDP on another port) gets its own session file, so it and the owner's
9222 window never overwrite each other's saved session (review 2026-12-05)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _sessf(tmp_path, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("MRM_")}
    e.update(HOME=str(tmp_path), **env)
    code = "import sys; sys.path.insert(0, 'tools/batch'); import mrm; print(mrm.SESSF, mrm.CDP)"
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=e, capture_output=True, text=True, check=True).stdout.split()


def test_owner_window_keeps_the_account_file(tmp_path):
    assert _sessf(tmp_path) == ["session_base.txt", "http://127.0.0.1:9222"]
    assert _sessf(tmp_path, MRM_ACCOUNT="NVISSAC") == ["session_nv.txt", "http://127.0.0.1:9223"]
    # MRM_CDP naming the account's own window changes nothing
    assert _sessf(tmp_path, MRM_CDP="http://127.0.0.1:9222") == ["session_base.txt", "http://127.0.0.1:9222"]


def test_worker_window_gets_its_own_file(tmp_path):
    assert _sessf(tmp_path, MRM_CDP="http://127.0.0.1:9322") == ["session_base_9322.txt", "http://127.0.0.1:9322"]
    assert _sessf(tmp_path, MRM_ACCOUNT="NVISSAC", MRM_CDP="http://127.0.0.1:9323/") == ["session_nv_9323.txt", "http://127.0.0.1:9323/"]
