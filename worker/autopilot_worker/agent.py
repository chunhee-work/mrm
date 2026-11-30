"""One way to start Claude Code headless on the worker (owner brief 2026-11-30, steps 2 + 6): the same agent as on the owner's Mac,
with the model named, the rules checkout as its folder, and a safety list it cannot get around.

  WORKER_AGENT_MODEL   default claude-opus-5-5 (the Mac's model)
  WORKER_AGENT_EFFORT  e.g. high; unset = the CLI default (set it to the Mac's effort)
  WORKER_PLANNER_CMD   the CLI (default "claude")

Every run gets --settings with a deny list (relogin / login.mjs, dsp_docmanage / act_docinfo / dsp_getfile URLs, session_base.txt,
.env files) and a PreToolUse hook (agent_guard.py) that blocks a Bash command that would print a session, a key or the
environment. --permission-mode acceptEdits, never bypassPermissions. The key lives only in the worker's environment.
--output-format json, so the cost of each run can go on the case timeline."""

from __future__ import annotations

import json
import os
import re
import time
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass

from . import rules

MODEL = "claude-opus-5-5"
# API overload / rate limit / server error: tried again after these waits (owner 2026-11-30 "retry on API 429/5xx")
RETRY_WAITS = (30, 90)
_RETRY = re.compile(r"\b(429|500|502|503|504|529)\b|overloaded|rate.?limit|internal server error|api error", re.I)
_BILLING = re.compile(r"credit balance|insufficient credit|billing|usage limit|out of credits|quota", re.I)
BILLING_SEEN = [0.0]  # when a run last said the account is out of credit / over its limit (alerts.py mails the owner)
GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_guard.py")
DENY = [
    "Bash(node relogin*)", "Bash(node login.mjs*)", "Bash(*relogin*.mjs*)", "Bash(*login.mjs*)",
    "Bash(*dsp_docmanage*)", "Bash(*act_docinfo*)", "Bash(*dsp_getfile*)",
    "Read(**/session_base.txt)", "Edit(**/session_base.txt)", "Write(**/session_base.txt)",
    "Read(**/.env)", "Read(**/.env.*)", "Bash(printenv*)", "Bash(env)", "Bash(env *)",
]


def model(env=None) -> str:
    return (env if env is not None else os.environ).get("WORKER_AGENT_MODEL") or MODEL


def settings() -> dict:
    return {"permissions": {"deny": DENY},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": f"{shlex.quote(sys.executable)} {shlex.quote(GUARD)}"}]}]}}


def settings_file() -> str:
    """The settings written once per process to a private temp file (the hook needs this host's absolute paths)."""
    p = os.path.join(tempfile.gettempdir(), f"mrm-agent-settings-{os.getuid()}.json")
    want = json.dumps(settings(), indent=1)
    try:
        if open(p, encoding="utf-8").read() == want:
            return p
    except OSError:
        pass
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(want)
    return p


def cmd(task: str, *, tools: str, add_dirs=(), env=None) -> list[str]:
    e = env if env is not None else os.environ
    c = shlex.split(e.get("WORKER_PLANNER_CMD") or "claude") + ["-p", task, "--model", model(e)]
    if e.get("WORKER_AGENT_EFFORT"):
        c += ["--effort", e["WORKER_AGENT_EFFORT"]]
    c += ["--settings", settings_file(), "--permission-mode", "acceptEdits", "--allowedTools", tools, "--output-format", "json"]
    for d in add_dirs:
        c += ["--add-dir", d]
    return c


@dataclass
class Result:
    code: int
    text: str           # the agent's final reply (or the CLI's own message when it failed)
    cost_usd: float | None = None
    error: str = ""     # stderr's last line


def parse(code: int, stdout: str, stderr: str = "") -> Result:
    """--output-format json prints one object {"result", "total_cost_usd", "is_error", ...}; an old CLI or a failure prints text."""
    out = (stdout or "").strip()
    err = ((stderr or "").strip().splitlines() or [""])[-1][:300]
    try:
        j = json.loads(out)
    except ValueError:
        j = None
    if isinstance(j, dict):
        text = str(j.get("result") or "").strip()
        cost = j.get("total_cost_usd")
        if j.get("is_error") and code == 0:
            code = 1
        return Result(code, text, float(cost) if isinstance(cost, (int, float)) else None, err)
    return Result(code, out, None, err)


def run(task: str, *, tools: str, add_dirs=(), cwd: str | None = None, timeout: int = 900, runner=subprocess.run,
        sleep=time.sleep) -> Result:
    """Run the agent. A missing CLI or a time-out comes back as a Result with a plain reason (code 127 / 124). An overloaded or
    rate-limited API is tried again after RETRY_WAITS; an empty account is marked for the owner's alert."""
    for wait in (*RETRY_WAITS, None):
        try:
            r = runner(cmd(task, tools=tools, add_dirs=add_dirs), cwd=cwd or rules.root(), capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:
            return Result(127, "", None, "the Claude Code CLI (claude) is not installed on the worker host")
        except subprocess.TimeoutExpired:
            return Result(124, "", None, "the agent ran over its time")
        res = parse(r.returncode, getattr(r, "stdout", "") or "", getattr(r, "stderr", "") or "")
        if res.code == 0:
            return res
        why = f"{res.text[-300:]} {res.error}"
        if _BILLING.search(why):
            BILLING_SEEN[0] = time.time()
            return res
        if wait is None or not _RETRY.search(why):
            return res
        sleep(wait)
    return res


def cost_note(res: Result) -> str:
    return f" (agent cost US${res.cost_usd:.2f})" if res.cost_usd is not None else ""
