"""Run the owner's Mac batch scripts on one case's batch folder and read back what they did (egm-mac/design.md).

phase A: tools/batch/phase_a.py <batch> <PLATE>
         (model pick, create, Adjuster Report + pink check, rates + betterment, narratives, documents, photos, car-model report,
         Step 2 catalogue + draft plan)
phase B: tools/batch/phase_b.py <batch> <batch>/db <PLATE>  (final names, photo relabel / reorder or upload, new Step 2 draft)
         -> the Step 2 planner (mac_plan.py, prompt tools/step2/slim_brief.py) writes ~/mrm-bot/s2/final_plan_<PLATE>.json
         -> tools/step2/apply_plan.py <PLATE> (tick, misc, manual rows, estimate details, qty / comments; ends with finish.py)

The scripts are run as they are, from the repo. Everything they print is kept for the case timeline. `stops` are the lines that mean
the case must not go on (a STOP line, a create that did not land in the worklist); what is only wrong in Merimen after the second run
is a note (egm-mac/design.md, "What stops a case"). Nothing here submits to the insurer (owner 2026-11-28): apply_plan / finish end
before it."""

from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import signal
import threading
import subprocess
import sys
import time
from dataclasses import dataclass, field

from . import progress, rules

REPO = rules.REPO


START_GAP = 0.5  # owner 2026-11-30: 6 scripts started in the same instant logged the account out; 0.5 s apart, 96 at once were fine


def _gap(*, clock=time.time, sleep=time.sleep, gap: float = START_GAP) -> None:
    """Wait until START_GAP has passed since the last batch-script start on this host (every worker process and slot shares one
    lock file), then mark this start. This spaces the worker's own starts of phase_a.py / phase_b.py / apply_plan.py / finish.py
only. The .mjs starts inside a batch are spaced by tools/batch/mrm.py `_stagger` (/tmp/mrm-start-<uid>-<account>: the same 0.5 s across every case of that account
    of the worker and the owner's own runs); this gap only keeps the Python starts apart."""
    import fcntl
    import tempfile

    d = os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir()
    os.makedirs(d, mode=0o700, exist_ok=True)
    with open(os.path.join(d, f"mrm-script-start-{os.getuid()}.lock"), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            last = float(f.read().strip() or 0)
        except ValueError:
            last = 0.0
        wait = last + gap - clock()
        if 0 < wait <= gap:
            sleep(wait)
        f.seek(0)
        f.truncate()
        f.write(repr(clock()))
        f.flush()


# the scripts come from the rules checkout (RULES_DIR, else this repo), looked up at run time
def _script(*p: str) -> str:
    return rules.path("tools", *p)

# the account each Chrome debug port serves in the scripts (tools/batch/mrm.py ACCOUNTS)
ACCOUNT_OF_PORT = {"9222": "TC0607", "9223": "NVISSAC", "9224": "YUSTRI", "9225": "CHONGAIAI"}


def _extra_ports(raw: str) -> dict[str, str]:
    """MRM_PORT_ACCOUNTS="9322:TC0607,9323:NVISSAC": the worker's own Chrome on another port serves that account (2026-12-02, the
    mrm-bot Mac: the owner's Chrome keeps 9222-9225). The scripts then get MRM_CDP for it (tools/batch/mrm.py)."""
    out = {}
    for part in (raw or "").split(","):
        port, _, acc = part.strip().partition(":")
        if port.strip().isdigit() and acc.strip():
            out[port.strip()] = acc.strip()
    return out


EXTRA_PORTS = _extra_ports(os.environ.get("MRM_PORT_ACCOUNTS", ""))
ACCOUNT_OF_PORT.update(EXTRA_PORTS)

# photos.py / phase_b.py: photos it did not guess about (playbook 06). In Phase B the photo list Merimen shows at the end decides, not
# these lines on the way there (_photos_off)
_PHOTO_OFF = re.compile(r"NOT (?:re-)?uploaded|NOT re-sent|the rest NOT sent|photos still short|\(.*playbook 06\)")
PHOTO_START = "3 photos: start"  # phase_b.py prints it right before its first write to Merimen
_STOP = [
    re.compile(r"\bSTOP:|: STOP no |said STOP\)"),  # as the scripts write it: a photo name typed in capitals ("STOP LAMP") is no stop
    re.compile(r"not in the worklist"),
    re.compile(r"Traceback \(most recent call last\)"),
    _PHOTO_OFF,
    re.compile(r"by hand \(.*playbook"),
    re.compile(r"not in photoplan\.json|NO head-start catalogue"),
]
# owner 2026-12-06 14:40 MYT ("never stop at a step, all automated, try for 1 time only, if can't then just pass"): what Step 2
# tried once and could not do is a NOTE on the "ready to submit" event, never a case stop
# finish.py: a planned / Thatcham delete still on the page after the automatic second delrow; apply_plan.py: what only the photo names
# before a change needed and could not be taken off (or the new names leave no part at all: nothing is taken off), a planned part with no
# catalogue name (left out), Thatcham labour Merimen kept ticked, a misc Merimen does not keep / list (review round 11); naming.py: a
# typed photo name our rules never use, kept as typed (a stop until 2026-12-22). A script's line `NOTE <plate> …` is a note by itself; a
# failure inside our own work (the draft plan, the naming page) is printed without the tag: nobody can check it in Merimen
_NOTE = [re.compile(r"^NOTE |PRICES NOT WRITTEN|NOT DELETED|NOT TAKEN OFF|EMPTY PLAN|AUTO MANUAL ROW NOT ADDED|AUTO MANUAL ROWS \(|THATCHAM LABOUR STILL TICKED|no row for:|MISC NOT TICKED|MISC PRICE NOT SET|MANUAL PRICE NOT SET|PAINT NOT SET|QTY NOT SET|quantity NOT SET|comment NOT SET|comment not checked|ESTIMATE DETAILS NOT SET|NEEDS A NAME|REPORT FIELD GUESSED|MODEL NOT IN MERIMEN|CATALOGUE PRICES STILL OFF|CATALOGUE PRICES NOT CHECKED")]
# notes of the apply stage (Select Parts, manual rows, estimate details): a finish-only run of the same names does not run that
# stage again, so these carry over to its ready event; every other note (final checks, NOT DELETED, ADD?) comes from finish.py,
# which runs again and says it afresh (review round 12)
_APPLY_NOTE = re.compile(r"^NOTE |did not fully land|not confirmed twice|NOT TAKEN OFF|EMPTY PLAN|AUTO MANUAL ROW NOT ADDED|AUTO MANUAL ROWS \(|THATCHAM LABOUR STILL TICKED|"
                         r"no row for:|MISC NOT TICKED|MISC PRICE NOT SET|MANUAL PRICE NOT SET|PAINT NOT SET|QTY NOT SET|APPLY comment NOT SET|APPLY comment not checked|ESTIMATE DETAILS NOT SET|Select Parts ticking printed nothing|the manual rows printed nothing|"
                         r"the estimate details \(conditions, misc, paint\) printed nothing|the manual row is not on the estimate: add it")
# planned labour Merimen took off or does not list (apply_plan.py): a timeline line the website shows as a note, kept for such a run too
_LABOUR = re.compile(r" (?:LABOUR NOT TICKED \(|planned but not on the page: )")
# a price / door hinge comment a person should look at before submitting (tools/step2/manual_prices.py, finish.py, apply_plan.py,
# plan #246; a stop until 2026-12-22): a note, without the tag
_CHECK = re.compile(r"^(?:PRICE|HINGE) CHECK (\S+) (.+)$")
_FINISH_OFF = "the final checks were switched off (FINISH=0): check the estimate before submitting"
# Phase A's steps on a case Merimen has already. What did not go through is done once more at once (phase_a.py with REDO = only these
# steps), then it is a note and the case goes on (owner 2026-12-06 14:40 "try for 1 time only, if can't then just pass", 2026-12-22 "it
# all should be automatic, should never stop and ask user"). The rates step (6) and the documents step (8) have their own second try; a
# report that was not saved leaves no catalogue (12). _checks_a says each of them in words.
_REDO_A = {"report": ("5", "6", "12", "7"), "fields": ("5", "6", "7"), "rates": (), "betterment": ("6", "7"), "narratives": ("7",), "photos": ("10",), "documents": ()}
_STEPS_A = ("5", "6", "12", "7", "10")  # the order they are done in
_SOFT_A = re.compile(r": ERR |STOP no betterment read")  # a page that broke in one of these steps
_RATES_OK = re.compile(r"10(\.0+)? 0(\.0+)? 30(\.0+)?(/30(\.0+)?){3}")  # playbook 05: Part Discount 10, Special 0, labour 30 x 4
# naming.py prints these without the plate (one case = one batch, so they are this case's): the photo list was not built
_SOFT_PHOTOS = re.compile(r"original photos not found|run `final` first")
LOGGED_OUT = 75  # tools/batch/mrm.py wait_login under MRM_WORKER=1
CHROME_CHANGED = 76  # tools/batch/mrm.py same_chrome: the account's auto Chrome went away under the run (plan #254)
_NARR = re.compile(r"VERIFY:\s*(.*)")
_ERR = re.compile(r": ERR ")  # narrpar / reportpar: the page broke for this case
# one case = one batch, so these lines (they name no plate) are this case's: apply_plan's manual rows or estimate details did not
# land, or finish.py found a photo item that is not on the estimate (playbook 09: every ADD? line is resolved before the case is done)
_SOFT = [re.compile(r"^manual \[\]$"), re.compile(r"^est \[\]$"), re.compile(r"^\S+ tick \[\]$"), re.compile(r"ADD\?")]
_SOFT_OK = re.compile(r"Chassis Number|Engine Number|Tyre (Size|Brand)")  # finish.py skips these ADD? lines itself


@dataclass
class MacRun:
    phase: str
    code: int
    plate: str = ""
    lines: list[str] = field(default_factory=list)  # every printed line that names this case or is a step header, in order
    stops: list[str] = field(default_factory=list)
    case_id: str | None = None
    ext_id: str | None = None
    timing: dict = field(default_factory=dict)
    left: list[str] = field(default_factory=list)  # phase A: what did not go through in two tries, in words (told again on the ready event)
    undone: bool = False  # phase B: 完成 was taken back (or a name changed) during the run: nothing further was written
    logged_out: bool = False  # Merimen logged out during the run (tools/batch/mrm.py wait_login with MRM_WORKER=1: exit 75)
    chrome_changed: bool = False  # the account's own auto Chrome went away under the run (exit 76): put back, plan #254
    again_why: str = ""   # review round 16: the requeue event's cause when it is not a Select Parts save / page (CP not in catalogue)
    notes: list[str] = field(default_factory=list)  # phase B: what Step 2 tried once and could not do (owner 2026-12-06): shown, no stop
    again: bool = False  # phase B: a Select Parts save was not confirmed the first time: the job runs once more by itself

    @property
    def ok(self) -> bool:
        return self.code == 0 and not self.stops and not self.undone and not self.cut

    @property
    def cut(self) -> bool:
        """cut off half way (a logout, the account's Chrome gone, killed from outside): put back, nothing to judge"""
        return self.logged_out or self.chrome_changed or self.code < 0


# The worker's own keys, which no batch script reads (the scripts use the Chrome debug port, ~/mrm-bot sessions and TYPESAFE_API_KEY):
# an owner script, or anything it starts, never sees them.
WORKER_ONLY = ("MERIMEN_CRED_KEY", "DATABASE_URL", "DATABASE_URL_UNPOOLED", "BLOB_READ_WRITE_TOKEN", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "RESEND_API_KEY", "HF_TOKEN",
               "CHROME_ENV_PASS")


def script_env(env=None) -> dict:
    e = env if env is not None else os.environ
    return {k: v for k, v in e.items() if k not in WORKER_ONLY and not k.startswith(("PG", "DATABASE_"))}


def _env(*, batch: str, account: str, test: bool, done: bool, plate: str, manager: str, adjuster: str, port: int | None = None) -> dict:
    e = {**script_env(), "BATCH_DIR": batch, "MRM_ACCOUNT": account, "PAR": "1", "PYTHONUNBUFFERED": "1", "MRM_WORKER": "1"}
    from . import chrome_ports

    pm = chrome_ports.current() if chrome_ports.auto_on() else None
    if not port:  # without the job's own port: the worker's own static Chrome first (never the owner's 9222 by account name)
        port = next((p for p, a in EXTRA_PORTS.items() if a == account), None) or (pm.port_of_script_account(account) if pm else None)
    e.pop("MRM_CDP_BROWSER", None)
    if pm and port and pm.is_auto_key(account):
        # the browser id this snapshot proved for the account's own Chrome; another Chrome on the port (or none) stops the run
        e["MRM_CDP_BROWSER"] = pm.browsers.get(str(port), "gone") if pm.script_account(port) == account else "gone"
    if port:
        e["MRM_CDP"] = f"http://127.0.0.1:{port}"   # this account's window is the worker's own Chrome on that port
    else:
        e.pop("MRM_CDP", None)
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


_STEP = re.compile(r"^== (\d+) ")


_VENDOR = re.compile(r"\bClaude(?: Code)?(?: CLI)?\b|\bAnthropic\b", re.I)


def no_vendor(text: str) -> str:
    """A planner note as the case page shows it: the agent's own error lines can name Claude or Anthropic, which users never see
    (owner 2026-12-01). The worker's log keeps the full text."""
    t = re.sub(r"\s*\(claude\)", "", text or "", flags=re.I)
    return re.sub(r"\s{2,}", " ", _VENDOR.sub("planner", t)).replace("planner planner", "planner")


DOUBT_LINES = 10   # one plan's doubts on the case page
DOUBT_LEN = 120    # one short line each (slim_brief.py asks for at most 12 words)


def _plan_doubts(plan_file: str) -> list[str]:
    """What the planner was not sure of (`flags` in its plan file), one line each for the case page: its reply is only a line of
    counts, so without these the person who submits never sees them (review 2026-12-22)."""
    try:
        with open(plan_file, encoding="utf-8") as f:
            flags = json.load(f).get("flags")
    except (OSError, ValueError, AttributeError):
        return []
    said = [no_vendor(" ".join(x.split())) for x in ([flags] if isinstance(flags, str) else flags if isinstance(flags, list) else []) if isinstance(x, str)]
    said = [x for x in dict.fromkeys(said) if x and not re.fullmatch(r"(none|no|n/?a|-)\.?|misc: .* combined\.?", x, re.I)]   # "combined" is what it did, no doubt
    if len(said) > DOUBT_LINES:
        said[DOUBT_LINES - 1:] = [f"{len(said) - DOUBT_LINES + 1} more doubts"]
    lines = ["Step 2 plan to check: " + x for x in said]
    return [x if len(x) <= DOUBT_LEN else x[:DOUBT_LEN - 1].rstrip() + "…" for x in lines]


def _past_create(line: str) -> bool:
    """phase_a.py started a step after "4 ids" (its step headers are "== <n> <name>"): this case's create in Merimen is over (made,
    or stopped). Used only when creates are one at a time (the worker's own create step, __main__._creates_one_at_a_time); on
    this Mac-script path creates run side by side (owner 2026-12-05), so the mark changes nothing there (egm-mac r9)."""
    m = _STEP.match(line)
    return bool(m) and int(m.group(1)) >= 5


def _run(cmd: list[str], env: dict, timeout: int, cwd: str | None = None) -> tuple[int, str]:
    """The script in its own process group: on a timeout the node scripts it started are stopped too (a create left running
    could still submit after the job ended)."""
    if STOPPING:  # the worker is stopping: a script started now would outlive it and write to Merimen beside the job's next run
        return -signal.SIGTERM, NOT_STARTED
    _gap()
    job = progress.current()
    progress.tick(job)
    p = subprocess.Popen(cmd, cwd=cwd or rules.root(), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", start_new_session=True)
    track(p.pid)
    out: list[str] = []
    from . import pool

    slot_job = getattr(pool._CURRENT, "job", None)  # this slot's claimed job (None outside a slot thread)

    def pump():  # every printed line is a sign of life for the stuck-job alert (progress.py)
        for line in p.stdout:
            out.append(line)
            progress.tick(job)
            if slot_job is not None and _past_create(line):
                slot_job["create_done"] = True  # pool.create_done() from this thread: the claim may take the next new case now

    t = threading.Thread(target=pump, daemon=True)
    t.start()
    try:
        p.wait(timeout=timeout)
        if p.returncode < 0 or p.returncode in (LOGGED_OUT, CHROME_CHANGED):
            # killed from outside, or it stopped itself half way (a logout, or its Chrome went away while other threads of the batch
            # ran node scripts): nothing it started may go on without it (the job runs again beside them otherwise)
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
        t.join(30)
        return p.returncode, "".join(out)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
        t.join(30)
        return 124, "".join(out) + f"\nSTOP: {os.path.basename(cmd[1])} ran over {timeout} s"
    finally:
        untrack(p.pid)


# process groups of the batch scripts running now: a worker stop ends them with it (the job is given back and runs again)
RUNNING: set[int] = set()


def _running_dir() -> str:
    import tempfile

    return os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir()


def _running_file(owner: int | None = None) -> str:
    """One file per process (the worker, a head-start process), so one never overwrites the other's list."""
    owner = os.getpid() if owner is None else owner
    return os.path.join(_running_dir(), f"mrm-running-{os.getuid()}-{owner}.json")


def _started(pid: int) -> str:
    """The process's start time, fixed as long as it runs: with the pid it names one process, so a pid reused after a reboot or
    by another program is never taken for ours. "" when unknown. Linux: /proc/<pid>/stat field 22 (clock ticks since boot).
    macOS (2026-12-02, the mrm-bot Mac: no /proc) falls back to `ps`'s own start-time column, same purpose."""
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        line = out.stdout.strip()
        return line if out.returncode == 0 and line else ""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return ""


_RUN_LOCK = threading.Lock()


def _save_running() -> None:
    try:
        tmp = _running_file() + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"owner": _started(os.getpid()), "groups": {str(p): _started(p) for p in RUNNING}}, f)
        os.replace(tmp, _running_file())
    except OSError:
        pass


def track(pid: int) -> None:
    """egm r9: the process groups are also kept in <lock dir>/mrm-running-<uid>.json, so a worker that crashed (no SIGTERM, its
    children live on under KillMode=process) has them ended by the next worker before it takes a job (reap_leftovers)."""
    with _RUN_LOCK:
        RUNNING.add(pid)
        _save_running()


def untrack(pid: int) -> None:
    with _RUN_LOCK:
        RUNNING.discard(pid)
        _save_running()


def reap_leftovers(*, sleep=time.sleep) -> int:
    """At worker start, before any claim: end the process groups that a process which no longer runs (a crashed worker, or a
    head-start process that died) left running, each checked to be still the same process (pid and start time), so no orphaned
    script or planner writes beside the job's next run. A live head-start process's groups are left alone. -> how many ended."""
    import glob

    left, files = [], []
    for path in glob.glob(os.path.join(_running_dir(), f"mrm-running-{os.getuid()}-*.json")):
        try:
            owner = int(path.rsplit("-", 1)[1].split(".")[0])
            with open(path) as f:
                old = json.load(f)
        except (OSError, ValueError, IndexError):
            continue
        if owner == os.getpid() or (old.get("owner") and _started(owner) == old.get("owner")):
            continue  # this process, or one that still runs
        files.append(path)
        left += [int(p) for p, st in (old.get("groups") or {}).items() if st and _started(int(p)) == st]
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in left:
            try:
                os.killpg(pid, sig)
            except OSError:
                pass
        if left and sig == signal.SIGTERM:
            sleep(2)
    for path in files:
        try:
            os.remove(path)
        except OSError:
            pass
    return len(left)


STOPPING = False  # set by stop_scripts(): no batch script is started any more in this process
NOT_STARTED = "NOT STARTED: the worker is stopping"


def stop_scripts() -> int:
    """SIGTERM, then SIGKILL, every running batch script's process group (its node scripts too). -> how many."""
    import time as _t

    global STOPPING
    STOPPING = True
    left = list(RUNNING)
    for pid in left:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            pass
    _t.sleep(2)
    for pid in left:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    return len(left)


def parse(phase: str, plate: str, code: int, out: str, batch: str, *, test: bool = False, script: str = "") -> MacRun:
    run = MacRun(phase=phase, code=code, plate=plate)
    _keep_log(batch, phase, script, out)
    in_tb = False
    for raw in out.splitlines():
        line = raw.strip()
        if not line:
            continue
        # a Python traceback: keep its frames and the error line, so the case timeline says what broke (2026-11-30 NCH5773 showed only "Traceback")
        if line.startswith("Traceback"):
            in_tb = True
        elif in_tb:
            if raw[:1].isspace():
                run.lines.append(line[:400])
                continue
            in_tb = False
            run.lines.append(line[:400])
            run.stops.append(f"{plate}: {script or 'script'} crashed: {line}"[:400])
            continue
        if (chk := _CHECK.match(line)):   # said as a note, so not a second time as the script's own line
            if chk.group(1) == plate and (note := f"{plate}: {chk.group(2)}"[:400]) not in run.notes:
                run.notes.append(note)
            continue
        mine = plate in line or line.startswith("==") or line.startswith("STOP") or line.startswith("Traceback")
        if mine:
            run.lines.append(line[:400])
        if line.startswith("LOGGEDOUT"):
            run.logged_out = True
            continue
        if line.startswith("CHROMECHANGED"):
            run.chrome_changed = True
            continue
        worklist = "not in the worklist" in line
        if any(rx.search(line) for rx in _NOTE) and plate in line:
            run.notes.append(line[:400])
        elif any(rx.search(line) for rx in _STOP) and (plate in line or line.startswith(("STOP", "Traceback"))) and not (test and worklist):
            run.stops.append(line[:400])  # TEST makes no case, so a new case is never in the worklist
        elif _ERR.search(line) and plate in line:
            run.stops.append(line[:400])
        elif _SOFT_PHOTOS.search(line) or (any(rx.search(line) for rx in _SOFT) and not _SOFT_OK.search(line)):
            run.stops.append(f"{plate}: {line}"[:400])
            run.lines.append(line[:400])
    if any(" crashed: " in x for x in run.stops):  # the error line says more than the bare "Traceback" header
        run.stops = [x for x in run.stops if not x.startswith("Traceback")]
    if code == LOGGED_OUT:
        run.logged_out = True
    if code == CHROME_CHANGED:
        run.chrome_changed = True
    if run.logged_out or run.chrome_changed:
        return _ids_timing(run, phase, batch)  # not a stop for a person: the worker logs in again and puts the job back
    if code not in (0,) and not run.stops:
        run.stops.append(f"{script or ('phase_a.py' if phase == 'A' else 'phase_b.py')} ended with code {code}")
    return _ids_timing(run, phase, batch)


def _keep_log(batch: str, phase: str, script: str, out: str) -> None:
    """The script's whole output in <batch>/logs/, newest 20 kept: the timeline holds only this case's lines."""
    if not batch or not os.path.isdir(batch):
        return
    try:
        d = os.path.join(batch, "logs")
        os.makedirs(d, exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{time.strftime('%Y%m%d-%H%M%S')}_{phase}_{script or 'phase'}.log")
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(out)
        for old in sorted(os.listdir(d))[:-20]:
            os.remove(os.path.join(d, old))
    except OSError:
        pass  # a log that cannot be written never fails the run


def _ids_timing(run: MacRun, phase: str, batch: str) -> MacRun:
    plate = run.plate
    ids = os.path.join(batch, "ids.txt")
    if os.path.exists(ids):
        with open(ids, encoding="utf-8") as fh:  # review r25: closed, not left to the garbage collector
            for l in fh:
                x = l.split()
                if len(x) == 3 and x[0] == plate:
                    run.case_id, run.ext_id = x[1], x[2]
    t = os.path.join(batch, "phase_a_timing.json")
    if phase == "A" and os.path.exists(t):
        try:
            with open(t, encoding="utf-8") as fh:
                run.timing = json.load(fh)
        except ValueError:
            run.timing = {}
    return run


def _read(path: str) -> str:
    try:
        return open(path, encoding="utf-8").read().strip()
    except OSError:
        return ""


def _names_hash(batch: str, plate: str) -> str:
    """The final names and Space extras Phase B planned from (report/final_<P>.json, extras_<P>.json), as one hash."""
    import hashlib

    fin, ext = (_read(os.path.join(batch, "report", f"{k}_{plate}.json")) for k in ("final", "extras"))
    if not fin and not ext:
        return ""
    try:  # the parts follow the names, not the photo order: a reorder alone is the same plan
        rows = json.loads(fin) if fin else []
        fin = json.dumps(sorted(str(r.get("name") or "") for r in rows if isinstance(r, dict)), ensure_ascii=False)
    except ValueError:
        pass
    return hashlib.sha256((fin + ext).encode()).hexdigest()


def test_photoplan(batch: str) -> str:
    """<batch>/photoplan_test.json: the real ~/mrm-bot/photoplan.json as it is now (phase_b.py reads the old plan from it)."""
    real, path = os.path.join(os.path.expanduser("~/mrm-bot"), "photoplan.json"), os.path.join(batch, "photoplan_test.json")
    try:
        raw = open(real, encoding="utf-8").read()
        json.loads(raw)
    except (OSError, ValueError):
        raw = "{}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(raw)
    return path


def _checks_a(plate: str, out: str) -> tuple[list[str], dict[str, str]]:
    """What a live Phase A must show for the case: the Adjuster Report saved (reportpar: "PLATE: dsp_… ✅") by a copy of the script that says
    whom it picked, an empty pink-box list (pinkchk: 'PLATE {"pink": []…}'), the rates of playbook 05 on reload and every narrative ticked
    with its text (narrpar: "PLATE VERIFY: 500:✓T …"), and every PDF in Merimen's list (phase_a.py: "PLATE: PDF rows in Merimen = 3 of 3").
    A check that printed nothing did not run: never a pass. `out` may hold the run and its second try: the last line of each counts, and a
    report that was saved once stays saved (a second save that Merimen refused changes nothing in it).
    -> (the stops, {a key of _REDO_A: what did not go through, in words})."""
    p = re.escape(plate)
    stops, left = [], {}
    # one run of reportpar.mjs = where its Save ended ("dsp_selection ✅", "dsp_estmain ⛔", "undefined ⛔"), then whom it picked
    reports: list[list] = []  # [saved, (Manager, Adjuster) or None]
    for m in re.finditer(rf"^\s*{p}: (?:(?:dsp_\w+|undefined) (✅|⛔)|names mgr=([\d?]) adj=([\d?]))", out, re.M):
        if m[1]:
            reports.append([m[1] == "✅", None])
        elif reports and reports[-1][1] is None:
            reports[-1][1] = (m[2], m[3])
        else:
            reports.append([False, (m[2], m[3])])
    done = [r for r in reports if r[0]]
    saved = bool(done)
    who = (done or reports or [[False, None]])[-1][1]
    # The Manager and Adjuster are picked by the exact names the user saved; 0 = Merimen's list has no such name (owner 2026-11-30: never
    # carry on with the wrong or no person): the one thing here the user can mend, so it stops the case at once. ? = the list itself did
    # not load: nobody's wrong name, the report is done once more
    if who and (miss := [w for w, v in zip(("Manager", "Adjuster"), who) if v == "0"]):
        stops.append(f"{plate}: Merimen's list has no {' or '.join(miss)} with the name saved on the Details page: "
                     "correct the name there, then run the case again")
    elif saved and not who:
        # a report saved by a copy that does not say whom it picked: the old script takes the first near match, never judged here
        stops.append(f"{plate}: reportpar.mjs in ~/mrm-bot is an old copy (no names line): FORCE=1 bash tools/mrm-bot/sync.sh install")
    if not saved:
        said = re.findall(r"\[\d+\] (.*?) ->", (re.findall(rf"^\s*{p}: Merimen said: (.+)$", out, re.M) or [""])[-1])
        left["report"] = "the Adjuster Report was not saved" + (f" (Merimen said: {said[-1][:140]})" if said else "")
    elif who and "?" in who:
        left["report"] = "the Adjuster Report was saved without its Manager and Adjuster (their list did not load)"
    else:
        pink = re.findall(rf"^\s*{p} (\{{.*\}})\s*$", out, re.M)
        try:
            empty = json.loads(pink[-1]).get("pink") if pink else None
        except ValueError:
            empty = None
        if empty is None:
            left["fields"] = "the check for empty Adjuster Report fields did not run"
        else:
            from .merimen_report import NEVER_SAVES  # playbook 04: these stay pink whatever is saved

            if (empty := [f for f in empty if f not in NEVER_SAVES]):
                left["fields"] = f"Adjuster Report fields are still empty ({', '.join(map(str, empty))[:200]})"
    rates = re.findall(rf"^\s*{p}: PD=(\S*) SP=(\S*) L=(\S*)", out, re.M)
    if not rates or not _RATES_OK.fullmatch(" ".join(rates[-1])):
        left["rates"] = "the discount and labour rates were not confirmed" + (" (Merimen shows PD={} SP={} L={})".format(*rates[-1]) if rates else "")
    seen = [m.group(1) for l in out.splitlines() if plate in l and (m := _NARR.search(l))]
    slots = re.findall(r"(\d{3}):(\S)(\S)", seen[-1]) if seen else []
    if not slots or not all(c == "✓" and t == "T" for _, c, t in slots):
        if re.search(rf"^\s*{p}: STOP no betterment read", out, re.M) and not seen:
            left["betterment"] = "the narratives (500-540) were not saved, Merimen showed no betterment"
        else:
            left["narratives"] = "the narratives (500-540) were not confirmed"
    docs = re.findall(rf"^\s*{p}: PDF rows in Merimen = (\d+|\?) of (\d+)(?:, missing (.+?))?(?:\s+\[.*)?$", out, re.M)
    if not docs or docs[-1][0] == "?":
        left["documents"] = "Merimen's list of documents could not be read"
    elif int(docs[-1][0]) < int(docs[-1][1]):
        n, m, miss = docs[-1]
        left["documents"] = f"only {n} of {m} PDF documents are in Merimen" + (f" (missing {miss})" if miss else "")
    elif int(docs[-1][0]) > int(docs[-1][1]) or docs[-1][2]:   # as many rows as files, but one file is there twice and another one is not
        n, m, miss = docs[-1]
        left["documents"] = f"{n} PDF documents are in Merimen, this case has {m}: one may be there twice" + (f" (missing {miss})" if miss else "")
    return stops, left


def _photos_off(run: MacRun, out: str) -> str | None:
    """What is still wrong with the case's photos in Merimen after phase_b.py, in words for the case page ("" = nothing). None = the run
    did not end over its photos (a logout, a kill, a script that broke before the photo work, another stop beside them): it is judged like
    any other run. The last "PLATE photos N plan N mismatch N" line (chkorder.mjs) decides."""
    if run.cut or run.code == 124 or (run.code and PHOTO_START not in out):
        return None
    broke = [s for s in run.stops if " crashed: " in s or "ended with code" in s]
    if [s for s in run.stops if s not in broke and not _PHOTO_OFF.search(s)]:
        return None
    if run.code:
        return "the photos in Merimen could not be finished, check them before submitting"
    got = re.findall(rf"{re.escape(run.plate)} photos (\d+) plan (\d+) mismatch (\d+)", out)
    if not got:
        return "the photo list in Merimen could not be checked, check the photos before submitting"
    n, plan, bad = map(int, got[-1])
    if n < plan:
        return f"only {n} of {plan} photos are in Merimen, check the photos before submitting"
    if n > plan:
        return f"{n} photos in Merimen for {plan} files (some are there twice), check the photos before submitting"
    return f"{bad} of {n} photos in Merimen differ from the naming page (name or order), check them before submitting" if bad else ""


_PLAIN = [(re.compile(r"(?:^|: )\S+ tick \[\]$"), "Select Parts ticking printed nothing (tickall)"),
          (re.compile(r"(?:^|: )est \[\]$"), "the estimate details (conditions, misc, paint) printed nothing (estfill)"),
          (re.compile(r"(?:^|: )manual \[\]$"), "the manual rows printed nothing (addparts)")]


def _plain(note: str) -> str:
    """A raw soft line ("<P>: <P> tick []") said in words for the ready event (review round 11)."""
    for rx, words in _PLAIN:
        if rx.search(note):
            return note.split(":", 1)[0] + ": " + words
    return note


def _checks_b_finish(plate: str, out: str) -> list[str]:
    """finish.py's checks (checkall.py, sync_check.py) each print "PLATE: OK" when clean. Everything else they find, and a check that
    printed nothing (it broke), is said to the person who submits: one line per finding, which the website puts in plain words by its
    first words (web/src/lib/case-notes.ts)."""
    p = re.escape(plate)
    L = out.splitlines(); said = []; ran = len(re.findall(rf"^\s*{p}: OK\b", out, re.M))
    for i, l in enumerate(L):
        m = re.match(rf"^\s*{p}:(?:\s{{2,}}(\S.*)|( \d+ to check.*))$", l)
        if not m: continue
        ran += 1
        if m[1]:  # checkall.py: "PLATE:   NO PRICE a, b | DUP ROW c | TOTAL RM9,000"; the total is a finding only when it is too low ("!")
            found = [x for x in m[1].split(" | ") if not x.startswith("TOTAL RM") or "!" in x]
        else:     # sync_check.py: "PLATE: 2 to check", then one line each (REMOVE? / ADD? ...)
            found = list(itertools.takewhile(lambda x: re.match(r"^\s+\S", x) and not re.match(rf"^\s*{p}:", x), L[i + 1:]))
        said += [f"{plate}: final check: {x.strip()}"[:400] for x in found or [m[1] or m[2]] if "ADD?" not in x]   # parse() has made a note of each ADD? line
    if ran < 2:   # also beside findings: checkall.py broke while sync_check.py had some (review 2026-12-22)
        why = re.search(rf"^FINAL CHECK {p}: DID NOT RUN \((.+)\)$", out, re.M)
        said.append(f"{plate}: the final checks did not run ({why[1] if why else 'finish.py'})")
    # the full photo-vs-estimate check (FULL=1 sync_check): its ADD? lines are read in parse(); its header must be there
    if "PHOTO ITEMS NOT ON THE ESTIMATE" not in out or f"FULL CHECK {plate}: ran" not in out:
        said.append(f"{plate}: the photo-vs-estimate check did not run (finish.py)")
    return said


def _left_a(run: MacRun, out: str) -> dict[str, str]:
    """_checks_a and the photo lines of a live Phase A: what it finds of _REDO_A comes back in words and is no stop, the stops stay."""
    stops, left = _checks_a(run.plate, out)
    if any(_PHOTO_OFF.search(x) for x in run.stops):
        left["photos"] = "the photo list in Merimen is not finished"
    soft = [x for x in run.stops if _PHOTO_OFF.search(x) or _SOFT_A.search(x)]
    hard = [x for x in run.stops if x not in soft]
    run.stops = stops + hard + (soft if hard or run.code else [])
    return left


def phase_a(batch: str, plate: str, *, account: str = "TC0607", port: int | None = None, test: bool = False, done: bool = False, manager: str = "",
            adjuster: str = "", timeout: int = 7200, runner=_run) -> MacRun:
    """phase_a.py; then once more only the steps that did not go through on a case that is in Merimen (_REDO_A), then the case goes on with
    a note for each that still did not. A run that stopped before those steps, broke or was cut off is judged by mac_phase."""
    env = _env(batch=batch, account=account, test=test, done=done, plate=plate, manager=manager, adjuster=adjuster, port=port)
    cmd = [sys.executable, _script("batch", "phase_a.py"), batch, plate]
    code, out = runner(cmd, env, timeout)
    run = parse("A", plate, code, out, batch, test=test)
    if test or run.cut:
        return run
    left = _left_a(run, out)
    if not run.ok:
        return run
    if (steps := [n for n in _STEPS_A if any(n in _REDO_A[k] for k in left)]):
        code, more = runner(cmd, {**env, "REDO": ",".join(steps)}, timeout)
        again = parse("A", plate, code, more, batch)
        again.lines = run.lines + [f"{plate}: {w}: the worker does it once more" for k, w in left.items() if _REDO_A[k]] + again.lines
        again.notes = run.notes + [n for n in again.notes if n not in run.notes]
        both = [float(t.get("TOTAL") or 0) for t in (run.timing, again.timing)]
        again.timing = {**run.timing, **again.timing, "TOTAL": round(sum(both), 1)}  # the browser minutes of both runs
        run = again
        if run.cut:
            return run
        left = _left_a(run, out + "\n" + more)
        # what broke while a step was done once more stops nothing: the case has it from the first run, or it is in `left`
        run.code, run.stops = 0, [x for x in run.stops if "Merimen's list has no " in x]
    if run.ok:
        for k, words in left.items():
            if k == "photos":  # nobody has to look: phase_b.py finishes them and says what is still off then
                run.lines.append(f"{plate}: {words}: Phase B finishes it after 完成")
            else:
                run.left.append(f"{plate}: {words}: check this in Merimen before submitting"[:400])
    return run


def _norm_row(t: str) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip()[:45].strip().lower()  # rows.mjs cuts at 45 (a cut can end in a space)


def _apply_clean(plate: str, out: str, plan: dict | None = None, rows: list | None = None) -> bool:
    """apply_plan.py exits 0 even when a step did not land. Checked against the case's plan:
    - tickall: `ticked p|n|r|m`, where p counts the plan's part boxes FOUND (checked or not) -> p must equal the plan's CP count
      (a page that was not ready finds none); n/r/m count only new clicks, so they may be 0 on a second apply;
    - manual rows: every plan manual description is on the estimate (state/rows_<P>_now.json, read after the run), because addparts'
      `existing` counts every part row, not the skipped manual ones;
    - estfill: `PDC filled=k empty=0`, with k > 0 unless the plan has no part at all."""
    plan = plan or {}
    lines = [ln.strip() for ln in (out or "").splitlines()]
    manual = [_norm_row(m[1]) for m in plan.get("manual") or [] if isinstance(m, (list, tuple)) and len(m) > 1]
    # guard for an OLDER apply_plan.py (the rules repo can lag behind this repo): it printed a planned part (CP) / misc (CM) that
    # Select Parts does not show on this line. The current apply_plan.py never does (parts become manual rows, misc a MISC NOT
    # TICKED line, owner 2026-12-06), so this only stops an old copy's output from counting as landed
    for ln in lines:
        if ln.startswith(f"{plate} planned but not on the page:"):
            try:
                gone = json.loads(ln.split(":", 1)[1])
            except ValueError:
                return False
            if any(str(g).startswith(("CP ", "CM ")) for g in gone or []):
                return False
    if any(ln.startswith(f"{plate} applyall done") for ln in lines):
        # APPLYALL=1 (2026-12-06): applyall.mjs printed "done" after its read-back (a part still off is cpStill -> an auto manual
        # row, a misc still off a MISC NOT TICKED note), every manual row saved, no empty condition and the qty / comments saved;
        # it prints no tick / est / fillempty lines.
        # The manual rows are still checked here against the rows read after the run.
        on = {_norm_row(r[0]) for r in rows or [] if isinstance(r, (list, tuple)) and r}
        return not manual or (bool(rows) and all(d in on for d in manual))
    tick = [m for ln in lines if ln.startswith(f"{plate} tick ") for m in [re.search(r"ticked (\d+)\|(\d+)\|(\d+)\|(\d+)", ln)]]
    if not tick or not all(tick) or any(int(m.group(1)) != len(set(plan.get("CP") or [])) for m in tick):
        return False
    if manual:
        on = {_norm_row(r[0]) for r in rows or [] if isinstance(r, (list, tuple)) and r}
        if not rows or any(d not in on for d in manual):
            return False
    est = [ln for ln in lines if ln.startswith("est ")]
    pdc = [re.search(r"PDC filled=(\d+) empty=(\d+)", ln) for ln in est]
    some = bool(plan.get("CP") or manual)
    # estfill's own count is taken before fillempty.mjs fills the rows a save brought in, and counts locked rows as empty: the
    # state that counts is fillempty's "empty left N" (locked rows not counted), printed by apply_plan.py under the worker
    left = [re.search(r"empty left (\d+)", ln) for ln in lines if ln.startswith("fillempty ")]
    return bool(est) and all(m and (int(m.group(1)) > 0 or not some) for m in pdc) and bool(left and left[-1]) and left[-1].group(1) == "0"


def _control_files(batch: str, plate: str, made: str, *, done: str) -> list[str]:
    """The batch files the planner must not change (it may not write in the batch folder at all; this checks it): ids.txt,
    meta.json, this case's plan marks, data file, final names, Space parts, head-start snapshot and names, and what the worker ticked."""
    return [os.path.join(batch, "ids.txt"), os.path.join(batch, "meta.json"), made, done, applied_mark(batch, plate),
            os.path.join(batch, "data", f"{plate}.json"), os.path.join(batch, "report", f"final_{plate}.json"),
            os.path.join(batch, "report", f"extras_{plate}.json"), os.path.join(batch, f"headstart_snap_{plate}.json"),
            os.path.join(batch, f"headstart_names_{plate}.json"), os.path.join(batch, f"ticked_{plate}.json")]


def _bytes(path: str) -> bytes | None:
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def _put_back(path: str, data: bytes | None) -> None:
    if data is None:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path, "wb") as f:
        f.write(data)


def applied_mark(batch: str, plate: str) -> str:
    """The names hash apply_plan.py last ran with."""
    return os.path.join(batch, f"plan_applied_{plate}.txt")


def old_select_parts_copies(home: str | None = None) -> list:
    """The Select Parts scripts in ~/mrm-bot that predate the wait-polling STOP / "at" contract (review round 22). A file that is
    absent is not judged here (apply_plan.py fails on its own then)."""
    h = home or os.path.expanduser("~/mrm-bot")
    marks = {"waitready.mjs": "PRESS_AS", "tickall.mjs": "PRESS_AS", "gonext.mjs": "PRESS_AS"}
    old = [f for f, m in marks.items() if os.path.exists(os.path.join(h, f)) and m not in _read(os.path.join(h, f))]
    # PR 260 round 2 (same as tools/batch/mrm.py): an installed folder without the read-back script (or applyall.mjs with
    # APPLYALL on) would turn every case into a "Save not confirmed" stop -> the same check stop as an old copy
    if os.path.exists(os.path.join(h, "tickall.mjs")):
        need = ["selcheck.mjs"] + (["applyall.mjs"] if os.environ.get("APPLYALL", "0").strip() in ("1", "on", "yes") else [])
        old += [f"{f} (missing)" for f in need if not os.path.exists(os.path.join(h, f))]
    return old


class _PlanBeside:
    """2026-12-11 (playbook 07, Mac TBH3142 2026-11-11: "Launch the planning agent the MOMENT its inputs exist"): with NO head start
    for this case (none started, LIVE_MAX reached, an earlier failure), Phase B planned only after phase_b.py's photo work (upload
    with the final names / relabel + reorder: 2-5 min). This starts the same planner beside the photo work, the moment phase_b.py says
    that everything the planner reads is written (db/names_ready_<PLATE>: final names, Space parts, photo plan, Step 2 draft). Only on a
    case's first Phase B (no plan made, nothing ticked yet). Its plan is used only when the names are still the same after phase_b.py and
    no guarded batch file changed while it planned; else it is thrown away and the plan runs as before. Always joined before Phase B
    goes on (a late write must never land on a later plan). WORKER_PLAN_BESIDE_PHOTOS=off = the old order."""

    def __init__(self, batch: str, plate: str, planner, mark: str, done: str):
        self.batch, self.plate, self.planner, self.mark, self.done = batch, plate, planner, mark, done
        self.result: tuple[bool, str] | None = None
        self.names = ""
        self.clean = False
        self.tampered: list[str] = []
        self.stop = threading.Event()
        self.t0 = time.time()
        self.th = threading.Thread(target=self._go, name=f"plan-beside-{plate}", daemon=True)

    @staticmethod
    def wanted(batch: str, plate: str, mark: str, test: bool) -> bool:
        if test or os.environ.get("WORKER_PLAN_BESIDE_PHOTOS", "on").lower() in ("off", "0", "no"):
            return False
        if os.path.exists(os.path.join(batch, f"headstart_snap_{plate}.json")):
            return False  # mac_headstart.plan uses (or waits for) the head start
        return not (_read(mark) or _read(applied_mark(batch, plate)) or _read(os.path.join(batch, f"plan_done_{plate}.txt")))

    def _names_ready(self) -> bool:
        try:
            return os.path.getmtime(os.path.join(self.batch, "db", f"names_ready_{self.plate}")) > self.t0  # written by THIS run's phase_b.py
        except OSError:
            return False

    def _go(self) -> None:
        while not self.stop.is_set() and not self._names_ready():
            self.stop.wait(0.5)
        if self.stop.is_set():  # r9: phase_b.py already ended (a stop, a logout): no planner run is started and thrown away
            return
        self.names = _names_hash(self.batch, self.plate)
        kept = {f: _bytes(f) for f in _control_files(self.batch, self.plate, self.mark, done=self.done)}
        try:
            self.result = self.planner(self.batch, self.plate, "", test=False)
        except Exception as e:  # noqa: BLE001  (the plan then runs as before)
            self.result = (False, f"plan beside the photos failed: {type(e).__name__}")
        # the same last guard as the plan below (egm r11): a guarded batch file the planner changed is put back, and the plan is made again
        self.tampered = [os.path.basename(f) for f, b in kept.items() if _bytes(f) != b]
        for f, b in kept.items():
            if _bytes(f) != b:
                _put_back(f, b)
        self.clean = not self.tampered

    def start(self) -> "_PlanBeside":
        self.th.start()
        return self

    def finish(self) -> None:
        """phase_b.py has ended: a planner not started yet is not started any more; a running one is waited for."""
        self.stop.set()
        self.th.join()

    def usable(self, names: str) -> tuple[bool, str] | None:
        if self.result and self.result[0] and self.clean and names and self.names == names:
            return self.result[0], self.result[1] + " (planned beside the photo work)"
        return None


def phase_b(batch: str, plate: str, *, planner, account: str = "TC0607", port: int | None = None, test: bool = False, manager: str = "", adjuster: str = "",
            timeout: int = 7200, runner=_run, guard=lambda: True) -> MacRun:
    """phase_b.py, then the planner (REVISE on the changed names, or the full plan when Phase A wrote none), then apply_plan.py.
    `planner(batch, plate, phase_b_output) -> (ok, note)` writes ~/mrm-bot/s2/final_plan_<PLATE>.json."""
    env = _env(batch=batch, account=account, test=test, done=True, plate=plate, manager=manager, adjuster=adjuster, port=port)
    env["NAMES_DIR"] = os.path.join(batch, "db", "names")
    if test:  # TEST never changes the real photo plan: a copy in the batch folder (phase_b.py and naming.py read PHOTOPLAN)
        env["PHOTOPLAN"] = test_photoplan(batch)
    # `guard()` is False once the user took 完成 back or changed a name (the website cancels only a job still queued and counts on
    # the running one to ask). Asked before each of the three parts that write to Merimen: the photo work, the plan, the ticking.
    def _undone(at: str) -> MacRun | None:
        if test or guard():
            return None
        r = MacRun("B", 0, plate, undone=True)
        r.lines.append(f"完成 was taken back or a photo name changed: stopped before {at}")
        return r

    if (early := _undone("the photos")):
        return early
    mark = os.path.join(batch, f"plan_made_{plate}.txt")
    beside = _PlanBeside(batch, plate, planner, mark, os.path.join(batch, f"plan_done_{plate}.txt")).start() \
        if _PlanBeside.wanted(batch, plate, mark, test) else None
    photos = [sys.executable, _script("batch", "phase_b.py"), batch, os.path.join(batch, "db"), plate]
    try:
        code, out = runner(photos, env, timeout)
    finally:
        if beside:
            beside.finish()  # joined on every path: its plan file never lands after Phase B went on
    run = parse("B", plate, code, out, batch, test=test)
    off = None if test else _photos_off(run, out)
    if off:
        # owner 2026-12-06 and 2026-12-22 ("never stop and ask user"): once more by itself, then a note. phase_b.py goes on from the list
        # Merimen shows, so a second run repeats nothing that is there
        if (early := _undone("the photos were done once more")):
            early.lines = run.lines + early.lines
            return early
        said = run.lines + [f"{plate}: {off.split(', check')[0]}: the worker does the photos once more"]
        code, again = runner(photos, env, timeout)
        run = parse("B", plate, code, again, batch)
        run.lines = said + run.lines
        off = _photos_off(run, again)
    if off is not None:  # the photo lines on the way there (and a script that broke in the photo work twice) stop nothing
        run.code, run.stops = 0, []
        if off:
            run.notes.insert(0, f"{plate}: {off}")
    if not run.ok:
        return run
    names = _names_hash(batch, plate)
    if not test and not names:  # every guard below is per names: without them a second plan would be ticked on top of the first
        run.stops.append(f"{plate}: phase_b.py wrote no final photo names (report/final_{plate}.json): Step 2 not started")
        return run
    s2 = os.path.join(os.path.expanduser("~/mrm-bot"), "s2")
    live = os.path.join(s2, f"final_plan_{plate}.json")
    copy = os.path.join(batch, f"final_plan_{plate}.json")  # this case's own plan: ~/mrm-bot/s2 is keyed by plate only
    ticked = os.path.join(batch, f"ticked_{plate}.json")  # apply_plan.py's record of what it ticked
    no_record = os.path.join(batch, f"plan_norecord_{plate}.txt")  # a version before that record ticked parts for other names
    if not test and os.path.exists(copy) and names and _read(mark) == names:
        # a put-back of the same Phase B (same final names): the plan already applied is used again, never a new one on top of it
        # (ticking only adds ticks and a manual row is skipped only on the same wording, so a second plan would add to the first).
        # Put back first: another case of the plate (or a planner run that failed half way) may have written the plate's file since
        shutil.copyfile(copy, live)
        run.lines.append("Step 2 plan: the plan made for these names is used again")
    elif (early := _undone("the Step 2 plan")):
        early.lines = run.lines + early.lines
        return early
    else:
        # the batch is not a working folder of the planner and its files are denied by name (egm r12); as a last guard the files the next scripts trust (ids.txt picks the Merimen case
        # apply_plan.py ticks, the marks decide what runs) are kept as they were and checked after it (egm r11). A plan of an agent that changed one of
        # them is never used: it is made once more, then the job runs again by itself (a failure on our side)
        if not test and names and _read(applied_mark(batch, plate)) not in ("", names):
            # the parts were already ticked for OTHER names (完成 taken back, a name changed, 完成 again). Until 2026-12-22 a person had to
            # remove what the old names needed; now apply_plan.py takes it off itself (tools/step2/replan.py), what a person added stays
            run.lines.append("Step 2 plan: made again for the changed photo names" + (", what only the earlier names needed is taken off" if os.path.exists(ticked) else ""))
        changed, ready = beside.tampered if beside else [], beside.usable(names) if beside else None
        for _ in range(1 if changed else 2):
            if changed:
                run.lines.append(f"Step 2 plan: made again (the first one changed {', '.join(changed)}, put back)"[:400])
            kept = {f: _bytes(f) for f in _control_files(batch, plate, mark, done=os.path.join(batch, f"plan_done_{plate}.txt"))}
            ok, note = ready or planner(batch, plate, out, test=test)
            note = no_vendor(note)  # these lines go on the case page: never "Claude" there (owner 2026-12-01)
            changed = [os.path.basename(f) for f, b in kept.items() if _bytes(f) != b]
            for f, b in kept.items():
                if _bytes(f) != b:
                    _put_back(f, b)
            if not changed or STOPPING:
                break
        run.lines.append(f"Step 2 plan: {note}"[:400])
        if changed or not ok:
            run.stops.append((f"{plate}: the planning agent changed {', '.join(changed)} twice (put back): Step 2 not applied" if changed
                              else f"{plate}: Step 2 plan not written ({note})")[:400])
            if STOPPING and run.code >= 0:
                # the worker is stopping (a deploy restart) and killed the planner: this is a cut-off run, put back by
                # mac_phase._failed without using a try (review 2026-12-18)
                run.code = -signal.SIGTERM
            return run
        if not test and names:
            shutil.copyfile(live, copy)
            with open(mark, "w", encoding="utf-8") as f:
                f.write(names)
    if test:
        run.lines.append("TEST: the plan is not applied in Merimen")
        return run
    run.lines += _plan_doubts(live)   # also when the plan was used again: the website shows the lines of the run that finished the case
    if (early := _undone("the parts and labour")):  # the plan took minutes: asked again before anything is ticked
        early.lines = run.lines + early.lines
        return early
    done_mark = os.path.join(batch, f"plan_done_{plate}.txt")
    done_branch = bool(names and _read(done_mark) == names)
    if done_branch:
        # apply_plan.py already ran to its end for these names: a new 完成 after a person fixed the estimate by hand runs only the
        # final auto-fix + checks (finish.py) - ticking the whole plan again would undo the hand fix (a removed part ticked again)
        run.lines.append("Step 2: the plan is already in Merimen for these names, only the final checks run again")
        if os.environ.get("FINISH", "1") != "1":
            run.notes.append(f"{plate}: {_FINISH_OFF}")
            return run
        code, out = runner([sys.executable, _script("step2", "finish.py"), plate], env, timeout)
    else:
        if (old := old_select_parts_copies()):
            # review round 22: apply_plan.py runs from the rules checkout but its node scripts from ~/mrm-bot; an old copy there has no
            # STOP / "at" contract, so every save would read as "not confirmed" (or an old one pass unchecked): nothing is ticked
            run.stops.append(f"{plate}: the Merimen scripts in ~/mrm-bot are old copies ({', '.join(old)}): the rules refresh "
                             "installs them on a pull, so check that RULES_DIR is set and sync.sh on the Mac mini (nothing was ticked)")
            return run
        if names and not os.path.exists(ticked):
            # nothing ticked yet: an empty record. Ticked for other names by a version before 2026-12-22: what only those names needed
            # cannot be told, so it stays and every run that finishes this case says so (below)
            with open(ticked if _read(applied_mark(batch, plate)) in ("", names) else no_record, "w", encoding="utf-8") as f:
                f.write("{}")
        if names:  # before the run: a run cut off half way has ticked some parts too
            with open(applied_mark(batch, plate), "w", encoding="utf-8") as f:
                f.write(names)
            # and what an earlier run finished is no longer what the estimate shows (review 2026-12-22: names changed, that run was cut
            # off, names changed back: only the final checks ran, and the case kept the parts of the names in between)
            _put_back(done_mark, None)
        if names and _read(os.path.join(batch, f"plan_cpcat_{plate}.txt")) == names:
            env["CP_LEAVE_OUT"] = "1"   # the plan was made again once for these names: a code the catalogue lacks is left out and said
        t_apply = time.time() - 1
        code, out = runner([sys.executable, _script("step2", "apply_plan.py"), plate], env, timeout)
    applied = parse("B", plate, code, out, batch, test=test, script="finish.py" if done_branch else "apply_plan.py")
    finished = False   # finish.py ran here after a "not confirmed twice" pass
    cut = applied.logged_out or applied.chrome_changed  # a logout or the account's Chrome going away (exit 76): put back, nothing to say
    clean = True
    if done_branch is False:
        try:
            plan_now = json.load(open(live, encoding="utf-8"))
        except (OSError, ValueError):
            plan_now = None
        if not isinstance(plan_now, dict):
            plan_now = None
        rows_f = os.path.join(os.path.expanduser("~/mrm-bot"), "state", f"rows_{plate}_now.json")
        try:  # written at the end of this apply run (never an older one)
            rows_now = json.load(open(rows_f, encoding="utf-8")) if os.path.getmtime(rows_f) >= t_apply else None
        except (OSError, ValueError):
            rows_now = None
        def wrote(kind: str):
            """~/mrm-bot/s2/<kind>_<PLATE>.json, when this apply run wrote it (never an older one)."""
            try:
                f = os.path.join(s2, f"{kind}_{plate}.json")
                return json.load(open(f, encoding="utf-8")) if os.path.getmtime(f) >= t_apply else None
            except (OSError, ValueError):
                return None

        if plan_now is not None:
            # what apply_plan.py really worked with, not the plan: its pair rule (Perodua) adds partner parts, a part that did not stick
            # or is not on Select Parts becomes a manual row (owner 2026-12-06 "all automated"), and a manual row that no photo supports
            # or that a person deleted in Merimen is left out (review 2026-12-22: a false "did not fully land")
            sent, auto = wrote("apply") or {}, wrote("automan") or {}
            man = wrote("man")
            plan_now = {**plan_now, "CP": [v for v in sent.get("CP", plan_now.get("CP")) or [] if v not in (auto.get("gone") or [])],
                        "manual": (wrote("applyall") or {}).get("manual") or [] if man is None else man}
        clean = plan_now is not None and _apply_clean(plate, out, plan_now, rows_now)
    if os.path.exists(no_record):
        applied.notes.insert(0, f"{plate}: parts only the earlier photo names needed may still be on the estimate (no record of what was ticked for "
                                "them): check the estimate before submitting")
    # the stops below go FIRST: the case's event is its first stop, and a raw line (`P tick []`, a Traceback) tells a person nothing
    say = lambda msg: applied.stops.insert(0, f"{plate}: {msg}"[:400])  # noqa: E731
    cp_n = len(set((plan_now or {}).get("CP") or [])) if done_branch is False else 0
    # tickall found nothing at all (`tick []`, or 0|0|0|0 while the plan had part boxes): the page was not there. Retried ONCE per
    # names: a page that loads but never shows the plan's codes is a cause that repeats -> the "did not fully land" note below
    unloaded = bool(re.search(rf"^\s*{re.escape(plate)} tick \[\]\s*$", out or "", re.M)) or (
        cp_n > 0 and bool(re.search(rf"^\s*{re.escape(plate)} tick \['ticked 0\|0\|0\|0'\]", out or "", re.M)))
    if re.search(rf"^\s*{re.escape(plate)} planned but not on the page:", out or "", re.M):
        unloaded = False   # the read-back saw the page (its items are just not there): that is "did not fully land", below
    no_details = bool(re.search(rf"^\s*{re.escape(plate)} ESTIMATE DETAILS NOT SET:", out or "", re.M))

    def first(kind: str) -> bool:
        """The first time this happens for these names (a mark in the batch folder): the job runs once more by itself. The next time it is a
        note. Asked only where the job would be put back: a crash, a logout or a STOP line does not use it up (review round 11)."""
        mark_f = os.path.join(batch, f"plan_{kind}_{plate}.txt")
        if _read(mark_f) == names:
            return False
        with open(mark_f, "w", encoding="utf-8") as f:
            f.write(names)
        return True

    # any Select Parts STOP of apply_plan.py (tickall, the selcheck read-back, gonext: a save not confirmed, a crash): apply_plan.py wrote nothing after it on this
    # plate and finish.py did not run on it, so the next 完成 applies the plan again (no done mark). Every "<PLATE> STOP:" line of
    # apply_plan.py is one of these except "CP not in catalogue" (review rounds 6-10, 2026-12-05)
    # owner 2026-12-06 ("all automated"): a part box Merimen would not keep is never a stop: apply_plan.py adds it as a manual row (a misc: a printed line)
    no_next = done_branch is False and bool(
        re.search(rf"^\s*{re.escape(plate)} STOP: (?!CP not in catalogue)", out or "", re.M))
    if done_branch is False and code != 0 and not cut:
        say(f"apply_plan.py ended with code {code}")
    nn_mark = os.path.join(batch, f"plan_notconfirmed_{plate}.txt")
    stop_m = re.search(rf"^\s*{re.escape(plate)} (STOP: .*)$", out or "", re.M)
    stop_line = stop_m.group(1)[:160] if stop_m else ""
    if not no_next and done_branch is False and code == 0 and not cut and os.path.exists(nn_mark):
        os.remove(nn_mark)   # "a second time" means the next run of these names, nothing in between (review round 12)
    if no_next and code == 0 and not cut and names and _read(nn_mark) == names:
        # review round 11: the same names were not confirmed twice -> a cause that repeats; never a loop of re-applies. Nothing on
        # the estimate was written after Select Parts, and the done mark means only the final checks run next: say all of it
        # the fix comes first and the cause last, so the 400-character cap of say() can only cut the cause (review round 14)
        # owner 2026-12-06 14:40 ("never stop at a step ... try for 1 time only, if can't then just pass"): no hand fix is asked;
        # the worker goes on with the final auto-fix and checks (finish.py, which apply_plan.py skipped for this plate) and the
        # case ends "ready to submit" with this note on top
        applied.notes.insert(0, f"{plate}: a save on Select Parts was not confirmed twice (tried once more by itself), the worker "
                                f"went on: check the ticks, manual rows and estimate details in Merimen before submitting. Cause: {stop_line}"[:400])
        with open(done_mark, "w", encoding="utf-8") as f:
            f.write(names)
        for m in (nn_mark,):   # review round 21: a later forced re-apply (done mark deleted) starts again at "first time"
            if os.path.exists(m):
                os.remove(m)
        applied.stops = [x for x in applied.stops if not re.search(r"\bSTOP: ", x)]   # the not-confirmed STOP is the note above
        if os.environ.get("FINISH", "1") == "1":
            code2, out2 = runner([sys.executable, _script("step2", "finish.py"), plate], env, timeout)
            fin = parse("B", plate, code2, out2, batch, test=test, script="finish.py")
            applied.lines += fin.lines; applied.stops += fin.stops; applied.notes += fin.notes
            applied.code, applied.logged_out, applied.chrome_changed = fin.code, fin.logged_out, fin.chrome_changed
            out, finished = out2, True
    elif no_next and code == 0 and not cut:
        # owner 2026-12-06: the first time, the job runs once more by itself (what a person did by pressing Try again)
        if names:
            with open(nn_mark, "w", encoding="utf-8") as f:
                f.write(names)
        applied.again = True
        applied.stops = [x for x in applied.stops if not re.search(r"\bSTOP: ", x)]
        applied.lines.append(f"a save on Select Parts was not confirmed: Phase B runs once more by itself. Cause: {stop_line}"[:400])
    elif done_branch is False and code == 0 and not cut and not clean and unloaded and first("unloaded"):
        # the Select Parts page never loaded: nothing was ticked that a person could have removed. Owner 2026-12-06 ("try for 1 time
        # only"): the job runs once more by itself (a second time it is "did not fully land", a note below)
        applied.again = True
        applied.lines.append("the Select Parts page did not load, the parts were not ticked: Phase B runs once more by itself")
    elif done_branch is False and code == 0 and not cut and not clean and no_details and first("nodetails"):
        # review 2026-12-22: the done mark below would keep conditions, misc, paint and the total wrong for good over one slow page
        applied.again = True
        applied.again_why = "the estimate details page did not load (conditions, misc prices and paint are not written)"
        applied.lines.append(f"{applied.again_why}: Phase B runs once more by itself")
    elif done_branch is False and code == 0 and not cut and not clean and re.search(rf"^\s*{re.escape(plate)} STOP: CP not in catalogue", out or "", re.M):
        # nothing was ticked: no done mark (review round 11). Review round 15: a planner error that the same plan repeats on every
        # press -> the plan made for these names is dropped and the next run plans again, by itself (owner: try once). The mark tells
        # that run to leave such a code out (CP_LEAVE_OUT above), so a second time is a stop on our side (an apply_plan.py without it)
        # review round 16: the head start (mac_headstart.plan) would hand back the same plan: its snapshot goes too, so the next
        # run makes a full plan (mac_plan.plan)
        for f in (mark, os.path.join(batch, f"headstart_snap_{plate}.json")):
            if os.path.exists(f):
                os.remove(f)
        if names and "CP_LEAVE_OUT" not in env:
            with open(os.path.join(batch, f"plan_cpcat_{plate}.txt"), "w", encoding="utf-8") as f:
                f.write(names)
            applied.again = True
            applied.again_why = "the plan named a part code this case's catalogue does not have, so the plan is made again"
            applied.stops = [x for x in applied.stops if "CP not in catalogue" not in x]
            applied.lines.append("the plan named a part code this case's catalogue does not have: the plan is made again and "
                                 "Phase B runs once more by itself")
    elif done_branch is False and code == 0 and not cut and not clean:
        # never applied once more than that: a cause that repeats (a part code not on the page, a row Merimen stores in other words) would
        # tick back what a person removed and add the manual row once more on every press -> the next 完成 runs only the final checks
        applied.notes.insert(0, f"{plate}: Step 2 did not fully land in Merimen (ticks, manual rows, PDC, misc or paint), the worker "
                                "went on: check the estimate before submitting")
        if names:
            with open(done_mark, "w", encoding="utf-8") as f:
                f.write(names)
    if done_branch is False and not applied.again and os.environ.get("FINISH", "1") != "1":
        applied.notes.append(f"{plate}: {_FINISH_OFF}")
    if names and code == 0 and not cut and clean and done_branch is False and not no_next:
        # ran to its end and every apply step landed (a crash, a timeout, a logout or a step that came back empty applies again)
        with open(done_mark, "w", encoding="utf-8") as f:
            f.write(names)
    if (done_branch or finished) and applied.code != 0 and not (applied.logged_out or applied.chrome_changed) \
            and not any("ended with code" in x or " crashed: " in x for x in applied.stops):
        # review round 12: finish.py's own stop line (its time-out ...) is the cause; without this it went to the notes and the
        # stop read only "ended with code N"
        cause = applied.stops[0] if applied.stops else ""
        applied.stops.insert(0, f"{plate}: finish.py ended with code {applied.code}" + (f". Cause: {cause}" if cause else ""))
    # owner 2026-12-06 14:40, 2026-12-22 ("never stop and ask user"): everything Step 2 tried and could not do is a note on the "ready
    # to submit" event, never a stop. What stays is our own failure: a script that broke (a crash or an exit code: mac_phase puts the
    # job back) or nothing applied because of a part code the script was told to leave out
    keep = lambda x: " crashed: " in x or "ended with code" in x or "CP not in catalogue" in x  # noqa: E731
    # review round 11: the final checks are read whenever the run itself went through, also when a soft line (ADD?, est []) is
    # already there: those become notes too, so the check results must not be lost
    if ((finished and not (applied.logged_out or applied.chrome_changed)) or (applied.code == 0 and not cut and not applied.undone)) and not applied.again and not any(keep(x) for x in applied.stops) \
            and os.environ.get("FINISH", "1") == "1":
        applied.stops += _checks_b_finish(plate, out)
    applied.notes += [_plain(x) for x in applied.stops if not keep(x)]
    applied.notes = list(dict.fromkeys(applied.notes))   # review round 15: a line printed by both paths (det fallback) shows once
    applied.stops = [x for x in applied.stops if keep(x)]
    # review round 11: notes are kept per names (plan_notes_<P>.json): a finish-only run of the same names (after a put-back, a
    # price confirmed, a crash in the pass) shows them again
    nf = os.path.join(batch, f"plan_notes_{plate}.json")
    try:
        old = json.load(open(nf, encoding="utf-8"))
        old, labour = (old.get("notes") or [], old.get("lines") or []) if old.get("names") == names else ([], [])
    except (OSError, ValueError, AttributeError):
        old, labour = [], []
    if done_branch:
        # review round 12: only what the APPLY stage could not do carries over (it is not run again); the final checks and the
        # delete ran again just now, so their old notes are replaced by this run's (a problem fixed by hand clears)
        applied.notes = [n for n in old if _APPLY_NOTE.search(n) and n not in applied.notes] + applied.notes
        applied.lines = [x for x in labour if x not in applied.lines] + applied.lines
    try:  # review r18: Phase A's guessed report fields (mac_phase) are told on the ready event too, never stored with the plan notes
        pa = [str(n) for n in json.load(open(os.path.join(batch, f"phase_a_notes_{plate}.json"), encoding="utf-8")) or []]
    except (OSError, ValueError, TypeError):
        pa = []
    if names and not applied.again:
        with open(nf, "w", encoding="utf-8") as f:
            json.dump({"names": names, "notes": applied.notes, "lines": [x for x in applied.lines if _LABOUR.search(x)]}, f)
    applied.notes = applied.notes + [n for n in pa if n not in applied.notes]  # r19: after the Step 2 notes the code puts first
    run.code = applied.code
    run.lines += applied.lines
    run.stops += applied.stops
    run.logged_out = applied.logged_out
    run.chrome_changed = run.chrome_changed or applied.chrome_changed
    run.notes += applied.notes
    run.again = applied.again
    run.again_why = applied.again_why
    return run


__all__ = ["ACCOUNT_OF_PORT", "MacRun", "parse", "phase_a", "phase_b"]
