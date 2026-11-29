"""Run the owner's Mac batch scripts on one case's batch folder and read back what they did (plan egm-mac §2-3).

phase A: tools/batch/phase_a.py <batch> <PLATE>
         (model pick, create, Adjuster Report + pink check, rates + betterment, narratives, documents, photos, car-model report,
         Step 2 catalogue + draft plan)
phase B: tools/batch/phase_b.py <batch> <batch>/db <PLATE>  (final names, photo relabel / reorder or upload, new Step 2 draft)
         -> the Step 2 planner (tools/step2/brief.md, `planner`) writes ~/mrm-bot/s2/final_plan_<PLATE>.json
         -> tools/step2/apply_plan.py <PLATE> (tick, misc, manual rows, estimate details, qty / comments; ends with finish.py)

The scripts are run as they are, from the repo. Everything they print is kept for the case timeline; `stops` are the lines that
mean the case must not go on (a STOP line, a create that did not land in the worklist, a document missing after the upload, a
narrative that did not verify). Nothing here submits to the insurer (owner 2026-11-28): apply_plan / finish end before it."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PHASE_A = os.path.join(REPO, "tools", "batch", "phase_a.py")
PHASE_B = os.path.join(REPO, "tools", "batch", "phase_b.py")
APPLY = os.path.join(REPO, "tools", "step2", "apply_plan.py")

# the account each Chrome debug port serves in the scripts (tools/batch/mrm.py ACCOUNTS)
ACCOUNT_OF_PORT = {"9222": "TC0607", "9223": "NVISSAC", "9224": "YUSTRI", "9225": "CHONGAIAI"}

_STOP = [
    re.compile(r"\bSTOP\b"),
    re.compile(r"not in the worklist"),
    re.compile(r"<-- MISSING"),
    re.compile(r"NEEDS A NAME"),
    re.compile(r"Traceback \(most recent call last\)"),
    # the photo scripts (photos.py, phase_b.py) never guess: a list they could not match is left for a hand fix (playbook 06)
    re.compile(r"NOT (re-)?uploaded|NOT relabelled|NOT re-sent|by hand \(.*playbook"),
]
_NARR = re.compile(r"VERIFY:\s*(.*)")


@dataclass
class MacRun:
    phase: str
    code: int
    lines: list[str] = field(default_factory=list)  # every printed line that names this case or is a step header, in order
    stops: list[str] = field(default_factory=list)
    case_id: str | None = None
    ext_id: str | None = None
    timing: dict = field(default_factory=dict)
    narratives_ok: bool | None = None  # phase A: narrpar printed VERIFY with every slot ✓ and text

    @property
    def ok(self) -> bool:
        return self.code == 0 and not self.stops and self.narratives_ok is not False


def _env(*, batch: str, account: str, test: bool, done: bool, plate: str, manager: str, adjuster: str) -> dict:
    e = {**os.environ, "BATCH_DIR": batch, "MRM_ACCOUNT": account, "PAR": "1", "PYTHONUNBUFFERED": "1"}
    if test:
        e["TEST"] = "1"
    else:
        e.pop("TEST", None)
    e["DONE_PLATES"] = plate if done else ""
    if manager:
        e["MGR"] = manager
    if adjuster:
        e["ADJ"] = adjuster
    return e


def _run(cmd: list[str], env: dict, timeout: int, cwd: str = REPO) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return 124, out + f"\nSTOP: {os.path.basename(cmd[1])} ran over {timeout} s"


def parse(phase: str, plate: str, code: int, out: str, batch: str) -> MacRun:
    run = MacRun(phase=phase, code=code)
    for raw in out.splitlines():
        line = raw.strip()
        if not line:
            continue
        mine = plate in line or line.startswith("==") or line.startswith("STOP") or line.startswith("Traceback")
        if mine:
            run.lines.append(line[:400])
        if any(rx.search(line) for rx in _STOP) and (plate in line or line.startswith(("STOP", "Traceback"))):
            run.stops.append(line[:400])
        m = _NARR.search(line)
        if m and plate in line:
            slots = re.findall(r"(\d{3}):(\S)(\S)", m.group(1))
            run.narratives_ok = bool(slots) and all(c == "✓" and t == "T" for _, c, t in slots)
    if code not in (0,) and not run.stops:
        run.stops.append(f"{os.path.basename(PHASE_A if phase == 'A' else PHASE_B)} ended with code {code}")
    if phase == "A" and run.narratives_ok is False and not any("narrative" in s.lower() for s in run.stops):
        run.stops.append(f"{plate}: narratives did not verify (500-540)")
    ids = os.path.join(batch, "ids.txt")
    if os.path.exists(ids):
        for l in open(ids, encoding="utf-8"):
            x = l.split()
            if len(x) == 3 and x[0] == plate:
                run.case_id, run.ext_id = x[1], x[2]
    t = os.path.join(batch, "phase_a_timing.json")
    if phase == "A" and os.path.exists(t):
        try:
            run.timing = json.load(open(t, encoding="utf-8"))
        except ValueError:
            run.timing = {}
    return run


def phase_a(batch: str, plate: str, *, account: str = "TC0607", test: bool = False, done: bool = False, manager: str = "",
            adjuster: str = "", timeout: int = 3600, runner=_run) -> MacRun:
    env = _env(batch=batch, account=account, test=test, done=done, plate=plate, manager=manager, adjuster=adjuster)
    code, out = runner([sys.executable, PHASE_A, batch, plate], env, timeout)
    return parse("A", plate, code, out, batch)


def phase_b(batch: str, plate: str, *, planner, account: str = "TC0607", test: bool = False, manager: str = "", adjuster: str = "",
            timeout: int = 3600, runner=_run) -> MacRun:
    """phase_b.py, then the planner (REVISE on the changed names, or the full plan when Phase A wrote none), then apply_plan.py.
    `planner(batch, plate, phase_b_output) -> (ok, note)` writes ~/mrm-bot/s2/final_plan_<PLATE>.json."""
    env = _env(batch=batch, account=account, test=test, done=True, plate=plate, manager=manager, adjuster=adjuster)
    env["NAMES_DIR"] = os.path.join(batch, "db", "names")
    code, out = runner([sys.executable, PHASE_B, batch, os.path.join(batch, "db"), plate], env, timeout)
    run = parse("B", plate, code, out, batch)
    if not run.ok:
        return run
    ok, note = planner(batch, plate, out)
    run.lines.append(f"Step 2 plan: {note}"[:400])
    if not ok:
        run.stops.append(f"{plate}: Step 2 plan not written ({note})"[:400])
        return run
    if test:
        run.lines.append("TEST: the plan is not applied in Merimen")
        return run
    code, out = runner([sys.executable, APPLY, plate], env, timeout)
    applied = parse("B", plate, code, out, batch)
    run.code = applied.code
    run.lines += applied.lines
    run.stops += applied.stops
    return run


__all__ = ["ACCOUNT_OF_PORT", "MacRun", "parse", "phase_a", "phase_b"]
