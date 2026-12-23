"""One way to start Claude Code headless on the worker (owner brief 2026-11-30, steps 2 + 6): the same agent as on the owner's Mac,
with the model named, the rules checkout as its folder, and a safety list it cannot get around.

  WORKER_AGENT_MODEL   default claude-opus-5-5 (the Mac's model)
  WORKER_AGENT_EFFORT  e.g. high; unset = the CLI default (set it to the Mac's effort)
  WORKER_PLANNER_CMD   the CLI (default "claude")

Every run gets --settings with a deny list (relogin / login.mjs, dsp_docmanage / act_docinfo / dsp_getfile URLs, session_base.txt,
.env files) and a PreToolUse hook (agent_guard.py) that blocks a Bash command that would print a session, a key or the
environment, plus no edits inside the rules checkout or ~/mrm-bot scripts. --permission-mode acceptEdits, never bypassPermissions.
The agent's environment has the worker's own keys removed (agent_env): only the CLI's own login stays.
--output-format json, so the cost of each run can go on the case timeline."""

from __future__ import annotations

import json
import os
import dataclasses
import re
import time
import shlex
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass

from . import rules

MODEL = "claude-opus-5-5"
# API overload / rate limit / server error: tried again after these waits (owner 2026-11-30 "retry on API 429/5xx")
RETRY_WAITS = (30, 90)
# egm r4: only these answers are retried; a plain "API Error: 400" (a bad request) is not, it would fail the same way again
_RETRY = re.compile(r"\b(429|500|502|503|504|529)\b|overloaded|rate.?limit|internal server error", re.I)
# only the CLI's out-of-credit / plan-limit answers raise the credit mail (not any text that says "quota" or "billing")
_BILLING = re.compile(r"credit balance is too low|insufficient credit|out of credits|usage limit reached", re.I)
BILLING_SEEN = [0.0]  # when a run last said the account is out of credit / over its limit (alerts.py mails the owner)
GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_guard.py")
DENY = [
    "Bash(node relogin*)", "Bash(node login.mjs*)", "Bash(*relogin*.mjs*)", "Bash(*login.mjs*)", "Bash(*tilewin*)",
    "Bash(*dsp_docmanage*)", "Bash(*act_docinfo*)", "Bash(*dsp_getfile*)",
    "Read(**/session_base.txt)", "Edit(**/session_base.txt)", "Write(**/session_base.txt)",
    "Read(**/.env)", "Read(**/.env.*)", "Bash(printenv*)", "Bash(env)", "Bash(env *)",
    "Read(**/session_*.txt)", "Edit(**/session_*.txt)", "Write(**/session_*.txt)", "Read(//proc/**)",
    "Read(//System/Volumes/**)",   # macOS: the same files once more, under /System/Volumes/Data/Users/... (review 2026-12-23)
    "Read(~/.config/gh/**)", "Read(**/.git-credentials)", "Read(**/.netrc)",
    # egm r3: the logged-in Chrome profiles (cookie and login stores), the CLI's own login, SSH keys, the worker's env file
    "Read(**/Cookies)", "Read(**/Cookies-journal)", "Read(**/Login Data)", "Read(**/Login Data-journal)", "Read(**/Local State)",
    "Read(~/.config/google-chrome/**)", "Read(~/.config/chromium/**)", "Read(~/.claude/.credentials.json)", "Read(~/.ssh/**)",
    "Read(//etc/mrm-worker.env)", "Read(**/*.env)",
    # egm r4: a rule without // or ~/ is read against the agent's working folder only, so every secret store outside the rules
    # checkout is named again by its absolute path (the session files, the worker's own Chrome profiles, the old start script)
    "Read(~/mrm-bot/session_*.txt)", "Edit(~/mrm-bot/session_*.txt)", "Write(~/mrm-bot/session_*.txt)",
    "Read(//**/session_base.txt)", "Read(//**/session_*.txt)", "Read(//**/Cookies)", "Read(//**/Login Data)",
    "Read(//**/.env)", "Read(//**/*.env)", "Read(//workspace/apc/tools/start-worker.sh)", "Read(//var/lib/autopilot-worker/**)",
    # egm r6: acceptEdits also lets some file-system commands run without asking; none of them may copy a file over an allowed
    # script and so turn the one allowed command into a general code runner
    "Bash(cp *)", "Bash(mv *)", "Bash(ln *)", "Bash(rm *)", "Bash(install *)", "Bash(tee *)", "Bash(sed *)", "Bash(dd *)",
    "Bash(rsync *)", "Bash(chmod *)", "Bash(touch *)", "Bash(mkdir *)",
    # egm r8: the deny list is a blocklist, so every hidden file and folder in the home folder (shell history, .npmrc, .aws,
    # .docker, .config ...) and every .env.<name> on the host is closed too; no run reads anything there
    "Read(~/.*)", "Read(~/.*/**)", "Read(//**/.env.*)",
]


def model(env=None) -> str:
    return (env if env is not None else os.environ).get("WORKER_AGENT_MODEL") or MODEL


def _abs(p: str) -> str:
    """Claude Code permission rules take an absolute path as //abs/path."""
    return "/" + os.path.abspath(p)


def deny(root: str | None = None) -> list[str]:
    """DENY plus: no edits inside the rules checkout or to the owner's Merimen scripts (an agent that rewrote tools/x.py could then
    run it with its allowed Bash; it would also block the next git pull)."""
    r = _abs(root or rules.root())
    bot = _abs(os.path.expanduser("~/mrm-bot"))
    state = os.environ.get("WORKER_STATE")  # the worker's Chrome profiles live in <state>/chrome/<account> (chrome.profile_dir)
    return DENY + ([f"Read({_abs(state)}/**)"] if state else []) + [f"Edit({r}/**)", f"Write({r}/**)", f"Edit({bot}/*.mjs)", f"Write({bot}/*.mjs)",
                   f"Edit({bot}/*.py)", f"Write({bot}/*.py)"]


def home_deny(*keep: str) -> list[str]:
    """No reading in the login user's real home, nor in the other homes beside it, except in the folders `keep`. The worker's HOME is a
    folder of its own inside that home, so the ~/ rules of DENY do not reach the rest: the owner's documents, their own ~/mrm-bot, the
    service file with the worker's settings (review 2026-12-18: hidden files only; 2026-12-23: all of it). The runs read text of
    customers' documents, and what they answer is shown on that customer's case page. The list is made when the run starts."""
    try:
        import pwd

        real = os.path.abspath(pwd.getpwuid(os.getuid()).pw_dir)
    except (ImportError, KeyError, OSError):
        return []
    if real == os.path.abspath(os.path.expanduser("~")):
        return []
    kept = {f(k) for k in keep for f in (os.path.abspath, os.path.realpath)}
    out = [f"Read({_abs(real)}/.*)", f"Read({_abs(real)}/.*/**)"]
    look = [real if os.path.dirname(real) == "/" else os.path.dirname(real)]
    while look:
        top = look.pop()
        try:
            names = sorted(os.listdir(top))
        except OSError:
            continue  # what the worker cannot list, a run of it cannot read
        for path in (os.path.join(top, n) for n in names):
            if path in kept:
                continue
            if any(k.startswith(path + "/") for k in kept):
                look.append(path)
                continue
            rule = "/" + re.sub(r"[][\\*?!#(){}]", "?", path)  # the rules are patterns: a name's own special signs match any one character
            out += [f"Read({rule})", f"Read({rule}/**)"]
    return out


# Environment names the agent never gets (the worker's own keys: Merimen login key, database, mail, blob, GitHub ...). The CLI's own
# login (ANTHROPIC_API_KEY / CLAUDE_CODE_OAUTH_TOKEN / ANTHROPIC_AUTH_TOKEN) stays, or it could not start.
_SECRET = re.compile(r"KEY|SECRET|TOKEN|PASS|CRED|COOKIE|DATABASE|^PG|DSN|SESSION|AUTH", re.I)
_KEEP = {"ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN"}


def agent_env(env=None) -> dict:
    """The environment of an agent run: without the worker's keys, and with the CLI's transcript off. A transcript under ~/.claude holds
    the prompt and every file the run read, and a case's customer files leave this host when the case is done (owner 2026-12-05)."""
    e = env if env is not None else os.environ
    return {**{k: v for k, v in e.items() if k in _KEEP or not _SECRET.search(k)}, "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1"}


def settings(extra_deny=()) -> dict:
    return {"permissions": {"deny": deny() + list(extra_deny)},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": f"{shlex.quote(sys.executable)} {shlex.quote(GUARD)}"}]}]}}


def settings_file(extra_deny=()) -> str:
    """The settings in a private file (the hook needs this host's absolute paths), named by its content so two runs with different
    deny lists never share one file. Written to a temp name and renamed, mode 600, in the worker's lock folder."""
    import hashlib

    want = json.dumps(settings(extra_deny), indent=1)
    d = os.environ.get("WORKER_LOCK_DIR") or os.path.join(tempfile.gettempdir(), f"mrm-agent-{os.getuid()}")
    os.makedirs(d, mode=0o700, exist_ok=True)
    p = os.path.join(d, f"settings-{hashlib.sha256(want.encode()).hexdigest()[:12]}.json")
    if os.path.isfile(p) and not os.path.islink(p):
        return p
    # pid + thread + random: two slots of one process write the same settings at the same moment, and a .tmp left by a crash of an
    # older process with this pid must not block for ever
    tmp = f"{p}.{os.getpid()}.{threading.get_ident()}.{os.urandom(4).hex()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(want)
    os.replace(tmp, p)
    return p


# Built-in tools a run may hold. --allowedTools only pre-approves; a tool it leaves out is still there and stopped only by -p's
# refusal of an unapproved ask. So every built-in the run does not name is taken away with --disallowedTools (egm r17).
BUILTIN = ("Bash", "Edit", "MultiEdit", "Write", "NotebookEdit", "Read", "Glob", "Grep", "LS", "WebFetch", "WebSearch", "Task",
           "Agent", "TodoWrite", "KillShell", "BashOutput", "SlashCommand", "Skill")


def removed(tools: str, writes: bool = False) -> str:
    """The built-ins not named in `tools` (a `Bash(...)` rule keeps Bash). `writes`: the run writes a file in its --add-dir folder
    (the planner's plan), so Write and Edit stay."""
    keep = {t.strip().split("(", 1)[0] for t in tools.split(",") if t.strip()}
    if writes:
        keep |= {"Write", "Edit"}
    return ",".join(t for t in BUILTIN if t not in keep)


def cmd(task: str, *, tools: str, add_dirs=(), env=None, extra_deny=(), writes: bool = False) -> list[str]:
    e = env if env is not None else os.environ
    c = shlex.split(e.get("WORKER_PLANNER_CMD") or "claude") + ["-p", task, "--model", model(e)]
    if e.get("WORKER_AGENT_EFFORT"):
        c += ["--effort", e["WORKER_AGENT_EFFORT"]]
    # Settings come from the rules checkout (as on the Mac) and this file only: not the host user's ~/.claude or a local file, and
    # no MCP server (egm r18). Deny rules win over the checkout's allow rules.
    c += ["--setting-sources", "project", "--strict-mcp-config"]
    c += ["--settings", settings_file(extra_deny), "--permission-mode", "acceptEdits", "--allowedTools", tools,
          "--disallowedTools", removed(tools, writes), "--output-format", "json"]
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


def _spawn(argv, *, cwd=None, timeout=None, env=None, **_k):
    """subprocess.run for the agent, in its own process group that the worker tracks with its batch scripts (mac_run.RUNNING): a
    worker stop ends a planner run with it (egm r5: under KillMode=process an orphaned planner kept writing the live plan file),
    and a time-out ends the CLI and every child it started."""
    import signal

    from . import mac_run

    if mac_run.STOPPING:
        return subprocess.CompletedProcess(argv, 1, "", "the worker is stopping")
    p = subprocess.Popen(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    mac_run.track(p.pid)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.communicate()
        raise
    finally:
        mac_run.untrack(p.pid)
    return subprocess.CompletedProcess(argv, p.returncode, out, err)


def run(task: str, *, tools: str, add_dirs=(), cwd: str | None = None, timeout: int = 900, runner=None,
        sleep=time.sleep, extra_deny=(), writes: bool = False) -> Result:
    """Run the agent. A missing CLI or a time-out comes back as a Result with a plain reason (code 127 / 124). An overloaded or
    rate-limited API is tried again after RETRY_WAITS; an empty account is marked for the owner's alert."""
    from . import progress

    runner = runner or _spawn  # every caller's default (None) is _spawn: own process group, ended by a worker stop (egm r6)
    spent: list[float] = []  # every try is billed: the cost given back is the sum of all tries (egm r12)

    def total(res: Result) -> Result:
        if spent:
            return dataclasses.replace(res, cost_usd=round(sum(spent), 4))
        return res
    for wait in (*RETRY_WAITS, None):
        progress.tick()
        alive = threading.Event()

        def beat():  # a run can take minutes with no output: a sign of life each minute; a hung CLI ends at `timeout`
            while not alive.wait(60):
                progress.tick(job)
        job = progress.current()
        threading.Thread(target=beat, daemon=True).start()
        try:
            r = runner(cmd(task, tools=tools, add_dirs=add_dirs, extra_deny=extra_deny, writes=writes), cwd=cwd or rules.root(), capture_output=True, text=True, timeout=timeout,
                       env=agent_env())
        except FileNotFoundError:
            alive.set()
            return Result(127, "", None, "the Claude Code CLI (claude) is not installed on the worker host")
        except OSError as x:  # the settings file could not be written
            alive.set()
            return Result(126, "", None, f"the agent could not start: {type(x).__name__}")
        except subprocess.TimeoutExpired:
            alive.set()
            return total(Result(124, "", None, "the agent ran over its time"))
        alive.set()
        progress.tick()
        res = parse(r.returncode, getattr(r, "stdout", "") or "", getattr(r, "stderr", "") or "")
        if res.cost_usd is not None:
            spent.append(res.cost_usd)
        if res.code == 0:
            return total(res)
        why = f"{res.text[-300:]} {res.error}"
        if _BILLING.search(why):
            BILLING_SEEN[0] = time.time()
            return total(res)
        if wait is None or not _RETRY.search(why):
            return total(res)
        sleep(wait)
    return total(res)


def cost_note(res: Result) -> str:
    return f" (agent cost US${res.cost_usd:.2f})" if res.cost_usd is not None else ""
