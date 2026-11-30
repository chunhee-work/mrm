"""The owner's rules checkout the batch scripts and the planner run from (owner brief 2026-11-30, step 1 "one rules checkout, no
copies").

RULES_DIR = a read-only clone of the owner's rules repo (CLAUDE.md, playbook/, memory/, tools/) on the worker host, e.g.
/opt/mrm-rules. Before every Phase A / Phase B job refresh() runs `git pull --ff-only` there and `bash tools/mrm-bot/sync.sh install`
(the .mjs scripts run from ~/mrm-bot), and the commit the job ran on goes on the case timeline.
RULES_DIR unset = this repo (the website repo's own copy of the scripts), as before: nothing changes until the host has the clone.
A pull that fails (network) keeps the checkout as it is and says so on the timeline; a RULES_DIR that is not there stops the job."""

from __future__ import annotations

import fcntl
import os
import subprocess
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class RulesMissing(RuntimeError):
    pass


def root(env=None) -> str:
    e = env if env is not None else os.environ
    return os.path.abspath(os.path.expanduser(e.get("RULES_DIR") or REPO))


def path(*parts: str, env=None) -> str:
    return os.path.join(root(env), *parts)


def _sha(d: str, runner) -> str:
    try:
        r = runner(["git", "-C", d, "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True, timeout=20)
        return (r.stdout or "").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _tail(r) -> str:
    t = ((r.stderr or "") + (r.stdout or "")).strip().splitlines()
    return t[-1][:160] if t else f"exit {r.returncode}"


def refresh(*, env=None, runner=subprocess.run) -> str:
    """Bring the rules checkout up to date before a job. -> one timeline line naming the commit. Raises RulesMissing."""
    e = env if env is not None else os.environ
    d = root(e)
    if not e.get("RULES_DIR"):
        return f"Rules: website repo copy {_sha(d, runner) or '?'} (RULES_DIR not set)"
    if not os.path.isfile(os.path.join(d, "CLAUDE.md")) or not os.path.isdir(os.path.join(d, "tools")):
        raise RulesMissing(f"RULES_DIR {d} is not a rules checkout (no CLAUDE.md / tools)")
    with open(os.path.join(tempfile.gettempdir(), "mrm-rules.lock"), "w") as lk:  # two jobs at once: one pull at a time
        fcntl.flock(lk, fcntl.LOCK_EX)
        return _refresh(d, runner)


def _refresh(d: str, runner) -> str:
    notes = []
    try:
        r = runner(["git", "-C", d, "pull", "--ff-only", "-q"], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            notes.append(f"pull failed, kept the last commit: {_tail(r)}")
    except (OSError, subprocess.SubprocessError) as x:
        notes.append(f"pull failed, kept the last commit: {type(x).__name__}")
    sync = os.path.join(d, "tools", "mrm-bot", "sync.sh")
    if os.path.isfile(sync):
        try:
            r = runner(["bash", sync, "install"], capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                notes.append(f"sync.sh install failed: {_tail(r)}")
        except (OSError, subprocess.SubprocessError) as x:
            notes.append(f"sync.sh install failed: {type(x).__name__}")
    return f"Rules: {_sha(d, runner) or '?'}" + (f" ({'; '.join(notes)})" if notes else "")
