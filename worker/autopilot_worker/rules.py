"""The owner's rules checkout the batch scripts and the planner run from (owner brief 2026-11-30, step 1 "one rules checkout, no
copies").

RULES_DIR = a read-only clone of the owner's rules repo (CLAUDE.md, playbook/, memory/, tools/) on the worker host, e.g.
/opt/mrm-rules. Before a Phase A / Phase B job refresh() runs `git pull --ff-only` there and `bash tools/mrm-bot/sync.sh install`
when mac_phase._HostLock allows it (no other case's script running, or no pull tried for PULL_DUE; the first job after a start
always pulls; otherwise the job keeps the checked-out commit and says "not pulled")
(the .mjs scripts run from ~/mrm-bot), and the commit the job ran on goes on the case timeline.
RULES_DIR unset = this repo (the website repo's own copy of the scripts), as before: nothing changes until the host has the clone.
A pull that fails (network) keeps the checkout as it is and says so on the timeline (and the owner is mailed after 3 in a row);
a RULES_DIR that is not a git checkout, a checkout with local changes or off main, or a sync.sh that skips a script, stops the job; a git status timeout or a failed sync.sh install puts it back (review r21/r23). refresh() runs with the host's script-run lock held EXCLUSIVELY (mac_phase._HostLock: other cases'
scripts hold it shared), so a pulled job never mixes two commits (a "not pulled" job uses whatever ~/mrm-bot holds)."""

from __future__ import annotations

import os
import subprocess
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class RulesMissing(RuntimeError):
    def __init__(self, msg: str, transient: bool = False):
        super().__init__(msg)
        self.transient = transient  # review r21: a git status timeout or a failed sync clears by itself: the job is put back, not stopped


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


def sha(*, env=None, runner=subprocess.run) -> str:
    """The commit the checkout is on now ("" when unknown)."""
    return _sha(root(env), runner)


STARTED = {"sha": ""}  # the commit this worker process read its own code from ("" = not said: a test, a script)
_OWN_CODE = ("worker/autopilot_worker", "typesafe/photo_train")  # what the process keeps in memory


def mark_start(*, runner=subprocess.run) -> str:
    """Called once when the worker starts (__main__.main)."""
    STARTED["sha"] = _sha(REPO, runner)
    return STARTED["sha"]


def behind(*, runner=subprocess.run) -> str:
    """A pull brings new scripts at once, but the running worker keeps its own code until its next restart. Words for the case's `Rules:` line
    while that code is older than the checkout's, "" when it is not (or nobody can say). Design review 2026-12-23."""
    was = STARTED["sha"]
    if not was or os.path.realpath(root()) != os.path.realpath(REPO):
        return ""
    try:
        r = runner(["git", "-C", REPO, "diff", "--quiet", was, "HEAD", "--", *_OWN_CODE], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return f" [the worker's own code is still {was} until the worker is restarted]" if r.returncode == 1 else ""


def _tail(r) -> str:
    t = ((r.stderr or "") + (r.stdout or "")).strip().splitlines()
    return t[-1][:160] if t else f"exit {r.returncode}"


def refresh(*, env=None, runner=subprocess.run) -> str:
    """Bring the rules checkout up to date before a job. -> one timeline line naming the commit. Raises RulesMissing.
    The caller holds the host's script-run lock exclusively (mac_phase._HostLock), so no script runs while the checkout changes and a job
    never mixes two commits."""
    e = env if env is not None else os.environ
    d = root(e)
    if not e.get("RULES_DIR"):
        return f"Rules: website repo copy {_sha(d, runner) or '?'} (RULES_DIR not set)"
    if not all(os.path.exists(os.path.join(d, x)) for x in ("CLAUDE.md", "tools", ".git")):
        raise RulesMissing(f"RULES_DIR {d} is not a rules checkout (no CLAUDE.md / tools / .git)")
    return _refresh(d, runner)


def _refresh(d: str, runner) -> str:
    """Pull, then make ~/mrm-bot match the checkout (FORCE=1: the rules repo is the one source; a live file that differs is
    replaced and kept as .bak). A checkout with changes to tracked files stops before the pull and the sync (egm r6: nothing is
    copied into ~/mrm-bot from it). Untracked files are not checked: the scripts' own __pycache__ folders would stop every job."""
    notes = []
    try:
        r = runner(["git", "-C", d, "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True, timeout=20)
        bad, hiccup = (None if r.returncode == 0 else f"git status failed: {_tail(r)}"), False
    except (OSError, subprocess.SubprocessError) as x:
        r, bad, hiccup = None, f"git status failed: {type(x).__name__}", True  # review r22: only a timeout / no start is passing
    if bad:  # egm r7: a checkout that cannot be checked is not taken as clean
        raise RulesMissing(f"the rules checkout could not be checked for local changes. Rules: {_sha(d, runner) or '?'} ({bad})", transient=hiccup)
    if (r.stdout or "").strip():
        # egm r5: the commit on the timeline would not say what ran; the checkout is read-only by design, so a person looks
        raise RulesMissing("the rules checkout has local changes, so its commit would not say what ran. "
                           f"Rules: {_sha(d, runner) or '?'} (the checkout has local changes)")
    try:
        r = runner(["git", "-C", d, "pull", "--ff-only", "-q"], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            notes.append(f"pull failed, kept the last commit: {_tail(r)}")
    except (OSError, subprocess.SubprocessError) as x:
        notes.append(f"pull failed, kept the last commit: {type(x).__name__}")
    branch = _branch(d, runner)
    if branch != "main":  # egm r16: on another branch or a detached HEAD every pull "works" and no correction ever arrives
        raise RulesMissing(f"the rules checkout is not on main ({branch or 'detached HEAD'}), so the owner's rules would not arrive. "
                           f"Rules: {_sha(d, runner) or '?'} (not on main)")
    sync = os.path.join(d, "tools", "mrm-bot", "sync.sh")
    if not os.path.isfile(sync):
        notes.append("no tools/mrm-bot/sync.sh: ~/mrm-bot not updated")
    else:
        try:
            r = runner(["bash", sync, "install"], capture_output=True, text=True, timeout=300, env={**_script_env(), "FORCE": "1"})
            if r.returncode != 0:
                notes.append(f"sync.sh install failed: {_tail(r)}")
            elif "SKIPPED" in (r.stdout or ""):
                notes.append("sync.sh skipped a script: ~/mrm-bot differs from the checkout")
        except (OSError, subprocess.SubprocessError) as x:
            notes.append(f"sync.sh install failed: {type(x).__name__}")
    _mark(not any(n.startswith("pull failed") for n in notes))
    line = f"Rules: {_sha(d, runner) or '?'}" + (f" ({'; '.join(notes)})" if notes else "")
    if any(n.startswith(("sync.sh", "no tools/mrm-bot/sync.sh")) for n in notes):
        # egm r4: ~/mrm-bot/*.mjs would stay on the old commit while tools/*.py run from the new one: a job never runs on two
        # commits, so it stops (waiting_user, the line says why) and the next job tries the sync again.
        raise RulesMissing(f"~/mrm-bot could not be brought to the rules commit. {line}", transient=any(n.startswith("sync.sh install failed") for n in notes))
    return line


def _branch(d: str, runner) -> str:
    """The checked-out branch, "" on a detached HEAD. A runner that answers nothing (tests' fakes) counts as main."""
    try:
        r = runner(["git", "-C", d, "symbolic-ref", "--short", "-q", "HEAD"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return "main"  # not known: the pull note and its alert still show a checkout that does not move
    if r.returncode != 0:
        return ""
    return (r.stdout or "").strip() or "main"


def _script_env() -> dict:
    from .mac_run import script_env

    return script_env()


# when the last pull worked / how many failed in a row since (alerts.py mails the owner after PULL_FAILS_ALERT)
PULL_STATE = {"ok_at": 0.0, "fails": 0, "loaded": False}
PULL_FAILS_ALERT = 3


def _pull_file() -> str:
    return os.path.join(os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir(), f"mrm-pull-{os.getuid()}.json")


def _mark(ok: bool) -> None:
    """Kept in a small file too, so a restart loop still counts the failed pulls."""
    import json
    import time

    if not PULL_STATE.get("loaded"):
        try:
            PULL_STATE["fails"] = max(PULL_STATE["fails"], int(json.load(open(_pull_file(), encoding="utf-8")).get("fails") or 0))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        PULL_STATE["loaded"] = True
    if ok:
        PULL_STATE.update(ok_at=time.time(), fails=0)
    else:
        PULL_STATE["fails"] += 1
    try:
        with open(_pull_file(), "w", encoding="utf-8") as f:
            json.dump({"fails": PULL_STATE["fails"]}, f)
    except OSError:
        pass
