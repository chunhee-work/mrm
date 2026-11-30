"""The Step 2 planning agent of the Mac flow, run on the worker host (plan egm-mac §3).

On the Mac, Claude starts a planning agent with tools/step2/brief.md for each case; it reads the catalogue, the draft plan and the
final photo names and writes ~/mrm-bot/s2/final_plan_<PLATE>.json, which apply_plan.py then applies. Here the same brief is handed
to a headless Claude Code (`claude -p`, the same agent with the same tools) in the repo folder. The brief's Mac paths are given as
this host's paths. The agent only plans: it never runs a .mjs script or touches Merimen (the brief says so; the allowed tools
leave no way to).

WORKER_PLANNER_CMD (default "claude") is the command; WORKER_PLANNER_TIMEOUT seconds (default 900)."""

from __future__ import annotations

import os
import shlex
import subprocess
import time

from .mac_run import REPO

BRIEF = os.path.join(REPO, "tools", "step2", "brief.md")
MRM_BOT = os.path.expanduser("~/mrm-bot")
TOOLS = "Read,Write,Glob,Grep,WebSearch,Bash(python3 tools/price_lookup.py:*)"


def _brief(batch: str) -> str:
    brief = open(BRIEF, encoding="utf-8").read()
    mac = "/Users/chunhee/Documents/VS Code/gacha-smm-playbook/mrm"
    return brief.replace(mac, REPO).replace("~/mrm-bot", MRM_BOT).replace("<BATCH_DIR>", batch)


def prompt(batch: str, plate: str, out: str | None = None, *, head_start: bool = False) -> str:
    """The brief with this host's paths, for one case, in full-plan mode (Phase B runs once, after the user's 「完成」). head_start:
    right after Phase A, on the names the desk has now (mostly the model's), while the user is still naming (playbook 07 head start)."""
    brief = _brief(batch)
    who = ("The user is still naming the photos (playbook 07 Step 2 head start): B/headstart_names_{p}.json holds the names the "
           "desk had after Phase A (mostly the model's); use it in place of B/report/final_{p}.json, which may change while you work, "
           if head_start else "The user has pressed 完成: B/report/final_{p}.json holds the user's final names").format(p=plate)
    return (
        f"{brief}\n\n---\nCase: {plate}. B = {batch}. {who} "
        f"and B/report/extras_{plate}.json the parts added with Space. Plan this case IN FULL (not REVISE: there is no earlier "
        f"final plan on this host) and write {out or plan_path(plate)} in the format apply_plan.py reads "
        f"(CP, N, R, CM, manual, qty, cmt, delete, after, flags, coverage); write no other final_plan file. Then reply with one line: the number of parts, labour "
        f"and manual rows, and every flag."
    )


def plan_path(plate: str, test: bool = False) -> str:
    """TEST writes final_plan_<PLATE>_test.json, so a test never replaces the plan apply_plan.py reads."""
    return os.path.join(MRM_BOT, "s2", f"final_plan_{plate}{'_test' if test else ''}.json")


def plan(batch: str, plate: str, _phase_b_out: str = "", *, test: bool = False, runner=subprocess.run, now=time.time,
         out: str | None = None, text: str | None = None) -> tuple[bool, str]:
    """(ok, one line). ok only when the agent finished and the plan file was (re)written by this run. `out` / `text`: another plan
    file and prompt (the head start and REVISE runs, mac_headstart)."""
    out = out or plan_path(plate, test)
    t0 = now()
    cmd = shlex.split(os.environ.get("WORKER_PLANNER_CMD") or "claude") + [
        "-p", text or prompt(batch, plate, out), "--add-dir", MRM_BOT, "--add-dir", batch, "--allowedTools", TOOLS, "--permission-mode", "acceptEdits", "--output-format", "text"]
    try:
        r = runner(cmd, cwd=REPO, capture_output=True, text=True, timeout=int(os.environ.get("WORKER_PLANNER_TIMEOUT") or 900))
    except FileNotFoundError:
        return False, "the planning agent (claude) is not installed on the worker host"
    except subprocess.TimeoutExpired:
        return False, "the planning agent ran over its time"
    last = ((r.stdout or "").strip().splitlines() or [""])[-1][:300]
    if r.returncode != 0:
        # claude -p prints its own failures (not signed in, usage limit) on stdout, so fall back to it when stderr is empty
        why = ((r.stderr or "").strip().splitlines() or [""])[-1] or last
        return False, f"the planning agent ended with code {r.returncode}: {why[:200]}"
    if not os.path.exists(out) or os.path.getmtime(out) < t0 - 2:  # 2 s: a file time can read a few ms older than the clock that took t0
        return False, "the planning agent wrote no final plan"
    return True, last or "plan written"


__all__ = ["plan", "prompt"]
