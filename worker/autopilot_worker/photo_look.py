"""A second look at the photos beside the planner (Mac 2026-12-26, playbook 07 "Second look at the photos"): bumper sensors, the second number
plate lamp, a part with an X that no photo is named for. The answer is <batch>/photo_check_<PLATE>.json; tools/step2/apply_plan.py merges what is
sure and prints the rest. It never stops a case: no answer = the plan as it is. WORKER_PHOTO_LOOK=off switches it off."""
from __future__ import annotations

import json
import os
import subprocess
import sys

from . import agent, mac_plan, rules

TIMEOUT = 120


def enabled() -> bool:
    return os.environ.get("WORKER_PHOTO_LOOK", "on").strip().lower() not in ("off", "0", "no")


def look(batch: str, plate: str, *, runner=None, call=subprocess.run) -> str:
    """One line for the case's log."""
    script = [sys.executable, rules.path("tools", "step2", "photo_check.py")]
    q = call([*script, "ask", batch, plate], capture_output=True, text=True, timeout=60)
    if q.returncode != 0:
        return "photo check: the contact sheets could not be made"
    q = json.loads(q.stdout)
    # only the picture folder is opened for it, with the planner's own denials (no other firm's case, no batch file)
    res = agent.run(q["task"], tools="Read", add_dirs=(q["dir"],), timeout=TIMEOUT, runner=runner, extra_deny=mac_plan._batch_deny(batch, plate))
    if res.code != 0:
        return "photo check: no answer" + agent.cost_note(res)
    s = call([*script, "save", batch, plate], input=res.text, capture_output=True, text=True, timeout=30)
    return ("photo check: done" if s.returncode == 0 else "photo check: no answer that can be read") + agent.cost_note(res)
