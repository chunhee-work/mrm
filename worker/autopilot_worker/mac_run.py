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

_STOP = [
    re.compile(r"\bSTOP\b"),
    re.compile(r"not in the worklist"),
    re.compile(r"<-- MISSING"),
    re.compile(r"NEEDS A NAME"),
    re.compile(r"Traceback \(most recent call last\)"),
    # the photo scripts (photos.py, phase_b.py) never guess: a list they could not match is left for a hand fix (playbook 06)
    re.compile(r"NOT (re-)?uploaded|NOT relabelled|NOT re-sent|by hand \(.*playbook"),
    re.compile(r"not in photoplan\.json|NO head-start catalogue"),
    re.compile(r"photos still short|hand fix \(playbook"),
]
# owner 2026-12-06 14:40 MYT ("never stop at a step, all automated, try for 1 time only, if can't then just pass"): what Step 2
# tried once and could not do is a NOTE on the "ready to submit" event, never a case stop
# finish.py: a planned / Thatcham delete still on the page after the automatic second delrow; apply_plan.py: a planned part with no
# catalogue name (left out), Thatcham labour Merimen kept ticked, a misc Merimen does not keep / list (review round 11)
_NOTE = [re.compile(r"PRICES NOT WRITTEN|NOT DELETED|AUTO MANUAL ROW NOT ADDED|AUTO MANUAL ROWS \(|THATCHAM LABOUR STILL TICKED|no row for:|MISC NOT TICKED|PAINT NOT SET|QTY NOT SET|comment NOT SET|comment not checked|ESTIMATE DETAILS NOT SET|draft plan failed|naming page build failed|REPORT FIELD GUESSED|CATALOGUE PRICES STILL OFF|CATALOGUE PRICES NOT CHECKED")]
# notes of the apply stage (Select Parts, manual rows, estimate details): a finish-only run of the same names does not run that
# stage again, so these carry over to its ready event; every other note (final checks, NOT DELETED, ADD?) comes from finish.py,
# which runs again and says it afresh (review round 12)
_APPLY_NOTE = re.compile(r"did not fully land|not confirmed twice|AUTO MANUAL ROW NOT ADDED|AUTO MANUAL ROWS \(|THATCHAM LABOUR STILL TICKED|"
                         r"no row for:|MISC NOT TICKED|PAINT NOT SET|QTY NOT SET|APPLY comment NOT SET|APPLY comment not checked|ESTIMATE DETAILS NOT SET|Select Parts ticking printed nothing|the manual rows printed nothing|"
                         r"the estimate details \(conditions, misc, paint\) printed nothing")
# naming.py prints these without the plate (one case = one batch, so they are this case's): the photo list was not built
_PRICE_STOP = re.compile(r"^(?:PRICE|HINGE) STOP (\S+) (.+)$")  # tools/step2/manual_prices.py, finish.py (plan #246)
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
    narratives_ok: bool | None = None  # phase A: narrpar printed VERIFY with every slot ✓ and text
    undone: bool = False  # phase B: 完成 was taken back (or a name changed) during the run: nothing further was written
    logged_out: bool = False  # Merimen logged out during the run (tools/batch/mrm.py wait_login with MRM_WORKER=1: exit 75)
    photo_stage: bool = False  # phase B: the run ended inside phase_b.py after its photo writes began (playbook 06)
    chrome_changed: bool = False  # the account's own auto Chrome went away under the run (exit 76): put back, plan #254
    again_why: str = ""   # review round 16: the requeue event's cause when it is not a Select Parts save / page (CP not in catalogue)
    notes: list[str] = field(default_factory=list)  # phase B: what Step 2 tried once and could not do (owner 2026-12-06): shown, no stop
    again: bool = False  # phase B: a Select Parts save was not confirmed the first time: the job runs once more by itself
    hard: list[str] = field(default_factory=list)  # stops that stay stops in phase B (money: PRICE / HINGE STOP)

    @property
    def ok(self) -> bool:
        return (self.code == 0 and not self.stops and self.narratives_ok is not False and not self.logged_out and not self.undone
                and not self.chrome_changed)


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
    narr_step = False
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
        mine = plate in line or line.startswith("==") or line.startswith("STOP") or line.startswith("Traceback")
        if mine:
            run.lines.append(line[:400])
        if line.startswith("LOGGEDOUT"):
            run.logged_out = True
            continue
        if line.startswith("CHROMECHANGED"):
            run.chrome_changed = True
            continue
        if line.startswith("== 7 narratives"):
            narr_step = True
        worklist = "not in the worklist" in line
        ps = _PRICE_STOP.match(line)
        if ps and ps.group(1) == plate:
            # plan #246 (manual price / door hinge comment a person must check): the case line shows the sentence, not the tag
            if f"{plate}: {ps.group(2)}"[:400] not in run.stops:
                run.stops.append(f"{plate}: {ps.group(2)}"[:400])
                run.hard.append(f"{plate}: {ps.group(2)}"[:400])
        elif any(rx.search(line) for rx in _NOTE) and plate in line:
            run.notes.append(line[:400])
        elif any(rx.search(line) for rx in _STOP) and (plate in line or line.startswith(("STOP", "Traceback"))) and not (test and worklist):
            run.stops.append(line[:400])  # TEST makes no case, so a new case is never in the worklist
        elif _ERR.search(line) and plate in line:
            run.stops.append(line[:400])
        elif _SOFT_PHOTOS.search(line) or (any(rx.search(line) for rx in _SOFT) and not _SOFT_OK.search(line)):
            run.stops.append(f"{plate}: {line}"[:400])
            run.lines.append(line[:400])
        m = _NARR.search(line)
        if m and plate in line:
            slots = re.findall(r"(\d{3}):(\S)(\S)", m.group(1))
            run.narratives_ok = bool(slots) and all(c == "✓" and t == "T" for _, c, t in slots)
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
    if phase == "A" and not test and narr_step and run.narratives_ok is None and not run.stops:
        run.narratives_ok = False  # a live run reached the narratives and printed no VERIFY for this case
    if phase == "A" and run.narratives_ok is False and not any("narrative" in s.lower() for s in run.stops):
        run.stops.append(f"{plate}: narratives did not verify (500-540)")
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


def _checks_a(plate: str, out: str) -> list[str]:
    """A live Phase A must show the Adjuster Report saved (reportpar: "PLATE: dsp_… ✅") and an empty pink-box list (pinkchk:
    'PLATE {"pink": []…}'). A check that printed nothing did not run: that is a stop too, never a pass."""
    p = re.escape(plate)
    stops = []
    rep = re.findall(rf"^\s*{p}: (dsp_\w+ (?:✅|⛔))", out, re.M)
    if not rep or not rep[-1].endswith("✅"):
        stops.append(f"{plate}: Adjuster Report not saved ({rep[-1] if rep else 'no save line'})")
    # reportpar picks the Manager and Adjuster by the exact names the user saved; 0 = Merimen's list has no such name (owner
    # 2026-11-30: never carry on with the wrong or no person).
    names = re.findall(rf"^\s*{p}: names mgr=(\d) adj=(\d)", out, re.M)
    if not names and rep and rep[-1].endswith("✅"):
        # a report saved by a copy that does not say whom it picked: the old script takes the first near match, never judged here
        stops.append(f"{plate}: reportpar.mjs in ~/mrm-bot is an old copy (no names line): FORCE=1 bash tools/mrm-bot/sync.sh install")
    if names:
        miss = [w for w, v in zip(("Manager", "Adjuster"), names[-1]) if v == "0"]
        if miss:
            # first: the case's line shows the first stop, and this is the one the user can mend (a report Merimen refused to save
            # for want of the person would otherwise hide it)
            stops.insert(0, f"{plate}: Merimen's list has no {' or '.join(miss)} with the name saved on the Details page: "
                         "correct the name there, then run the case again")
    rates = re.findall(rf"^\s*{p}: PD=(\S*) SP=(\S*) L=(\S*)", out, re.M)
    if not rates or any(not v or "?" in v for v in rates[-1]):
        stops.append(f"{plate}: discount and labour rates not read back (" + (" ".join(rates[-1]) if rates else "no rates line") + ")")
    pink = re.findall(rf"^\s*{p} (\{{.*\}})\s*$", out, re.M)
    try:
        left = json.loads(pink[-1]).get("pink") if pink else None
    except ValueError:
        left = None
    if left is None:
        stops.append(f"{plate}: the pink-box check did not run")
    else:
        from .merimen_report import NEVER_SAVES  # playbook 04: these stay pink whatever is saved

        left = [f for f in left if f not in NEVER_SAVES]
        if re.search(rf"^\s*{p} REPORT FIELD GUESSED: slePOLICEDCODE", out, re.M):  # 2026-12-26: a station with no known IPD code stays empty: a note, no stop
            left = [f for f in left if f != "slePOLICEDCODE"]
    if left:
        stops.append(f"{plate}: Adjuster Report fields still pink: {', '.join(map(str, left))[:200]}")
    return stops


def _checks_b_photos(plate: str, out: str) -> list[str]:
    """After phase_b.py the photos in Merimen must be the final plan: the last "PLATE photos N plan N mismatch 0" (chkorder)."""
    got = re.findall(rf"{re.escape(plate)} photos (\d+) plan (\d+)(?: mismatch (\d+))?", out)
    if not got:
        return [f"{plate}: the photo list in Merimen could not be checked after the final names"]
    n, plan, bad = got[-1]
    if n != plan or int(bad or 0):
        msg = f"{plate}: photos in Merimen do not match the final names ({n} of {plan}, {bad or 0} out of place)"
        if re.search(rf"HEALABLE {re.escape(plate)}\b", out):
            return [msg + ": press 完成 twice (取消完成, then 完成) and the order is fixed by photo name on its own"]
        return [msg + ": fix by hand in Merimen, then press 完成 again"]
    return []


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
    """finish.py's checks (checkall.py, sync_check.py) each print "PLATE: OK" when clean; problems, "N to check", or a check that
    printed nothing (it broke) stop the case: a person looks before it is submitted."""
    p = re.escape(plate)
    L = out.splitlines(); stops = []
    for i, l in enumerate(L):
        if not re.match(rf"^\s*{p}:(\s{{2,}}\S| \d+ to check)", l): continue
        what = []   # "N to check" says what on the lines under it (REMOVE? / ADD? ...): the person must read which
        if re.search(r" \d+ to check\s*$", l):
            for m in L[i + 1:i + 9]:
                if not re.match(r"^\s+\S", m) or re.match(rf"^\s*{p}:", m): break
                what.append(m.strip())
        stops.append((f"{plate}: final check: {l.strip()}" + (": " + "; ".join(what) if what else ""))[:400])
    if not stops and len(re.findall(rf"^\s*{p}: OK\b", out, re.M)) < 2:
        stops.append(f"{plate}: the final checks did not run (finish.py)")
    # the full photo-vs-estimate check (FULL=1 sync_check): its ADD? lines stop in parse(); its header must be there
    if "PHOTO ITEMS NOT ON THE ESTIMATE" not in out or f"FULL CHECK {plate}: ran" not in out:
        stops.append(f"{plate}: the photo-vs-estimate check did not run (finish.py)")
    return stops


def phase_a(batch: str, plate: str, *, account: str = "TC0607", port: int | None = None, test: bool = False, done: bool = False, manager: str = "",
            adjuster: str = "", timeout: int = 7200, runner=_run) -> MacRun:
    env = _env(batch=batch, account=account, test=test, done=done, plate=plate, manager=manager, adjuster=adjuster, port=port)
    code, out = runner([sys.executable, _script("batch", "phase_a.py"), batch, plate], env, timeout)
    run = parse("A", plate, code, out, batch, test=test)
    if not test and run.ok:
        run.stops += _checks_a(plate, out)
    elif not test and (names := [x for x in _checks_a(plate, out) if "Merimen's list has no" in x]):
        run.stops = names + run.stops  # the stop the user can mend shows first, whatever else stopped the run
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
    return bool(est) and all(m and (int(m.group(1)) > 0 or not some) for m in pdc) and bool(left) and all(m and m.group(1) == "0" for m in left)


def _control_files(batch: str, plate: str, made: str, *, done: str) -> list[str]:
    """The batch files the planner must not change (it may not write in the batch folder at all; this checks it): ids.txt,
    meta.json, this case's plan marks, data file, final names, Space parts and head-start snapshot and names."""
    return [os.path.join(batch, "ids.txt"), os.path.join(batch, "meta.json"), made, done, applied_mark(batch, plate),
            os.path.join(batch, "data", f"{plate}.json"), os.path.join(batch, "report", f"final_{plate}.json"),
            os.path.join(batch, "report", f"extras_{plate}.json"), os.path.join(batch, f"headstart_snap_{plate}.json"),
            os.path.join(batch, f"headstart_names_{plate}.json")]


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
    """The names hash apply_plan.py last ran with, or that a person was asked to fix the estimate for (the stop below)."""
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


def _fresh_draft(batch: str, plate: str) -> bool:
    """The Step 2 draft (s2/tick_<P>.json, miss_<P>.json) made again on this run's final names, exactly as phase_b.py's step 4
    does after the photo work. The planner beside the photos starts before that step, so without this its DRAFT and its list of
    names with no catalogue item still came from the model's names (review 2026-12-18). No catalogue = nothing to draft from.
    False = the draft could not be made: the plan then runs in the normal order."""
    t0 = time.time()
    h = os.path.expanduser("~/mrm-bot")
    if not os.path.exists(os.path.join(h, "s2", f"cat_{plate}.json")):
        return True
    try:
        with open(os.path.join(batch, "data", plate + ".json"), encoding="utf-8") as f:
            d = json.load(f)
        imp = (d.get("report") or {}).get("impact") or ((d.get("case") or {}).get("acc") or {}).get("impact") or "front"
        veh = ((d.get("case") or {}).get("veh") or {}).get("modelText") or ""
        r = subprocess.run([sys.executable, os.path.join(rules.root(), "typesafe", "step2_plan.py"), f"s2/cat_{plate}.json",
                            os.path.join(batch, "report", f"final_{plate}.json"), imp, f"s2/tick_{plate}.json", f"s2/miss_{plate}.json"],
                           cwd=h, capture_output=True, text=True, timeout=120, env={**script_env(), "VEHICLE": veh})  # never the worker's own keys (review r4)
        if r.returncode == 0:
            return True
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    for n in (f"tick_{plate}.json", f"miss_{plate}.json"):  # review r16: never an older draft left as if made on these names
        try:
            f = os.path.join(h, "s2", n)
            if os.path.getmtime(f) < t0:  # r17: a draft phase_b.py wrote meanwhile stays
                os.remove(f)
        except OSError:
            pass
    return False


class _PlanBeside:
    """2026-12-11 (playbook 07, Mac TBH3142 2026-11-11: "Launch the planning agent the MOMENT its inputs exist"): with NO head start
    for this case (none started, LIVE_MAX reached, an earlier failure), Phase B planned only after phase_b.py's photo work (upload
    with the final names / relabel + reorder: 2-5 min). This starts the same planner the moment phase_b.py has written this run's
    final names, beside the photo work. Only on a case's first Phase B (no plan made, nothing ticked yet). Its plan is used only when
    the names are still the same after phase_b.py and no guarded batch file changed while it planned; else it is thrown away and the
    plan runs as before. Always joined before Phase B goes on (a late write must never land on a later plan).
    WORKER_PLAN_BESIDE_PHOTOS=off = the old order."""

    def __init__(self, batch: str, plate: str, planner, mark: str, done: str, drafter=None):
        self.batch, self.plate, self.planner, self.mark, self.done = batch, plate, planner, mark, done
        self.drafter = drafter or _fresh_draft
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
        fin = os.path.join(self.batch, "report", f"final_{self.plate}.json")
        try:
            return os.path.getmtime(fin) > self.t0 and bool(_names_hash(self.batch, self.plate))  # written by THIS run's phase_b.py
        except OSError:
            return False

    def _go(self) -> None:
        while not self.stop.is_set() and not self._names_ready():
            self.stop.wait(0.5)
        if self.stop.is_set() and not self._names_ready():
            return
        time.sleep(1)  # phase_b.py writes final + extras one after the other: let both land
        if self.stop.is_set():  # r9: phase_b.py already ended (a stop, a logout): no planner run is started and thrown away
            return
        self.names = _names_hash(self.batch, self.plate)
        kept = {f: _bytes(f) for f in _control_files(self.batch, self.plate, self.mark, done=self.done)}
        try:
            if not self.drafter(self.batch, self.plate):
                self.result = (False, "the draft on the final names could not be made")
                return
            self.result = self.planner(self.batch, self.plate, "", test=False)
        except Exception as e:  # noqa: BLE001  (the plan then runs as before)
            self.result = (False, f"plan beside the photos failed: {type(e).__name__}")
        # the same last guard as the plan below (egm r11): a guarded batch file the planner changed is put back, and Phase B stops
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


class _LookBeside:
    """photo_look.look beside the photo work, on the final names this run's phase_b.py writes. Its trouble never reaches the case."""
    WAIT = 60

    def __init__(self, batch: str, plate: str, looker):
        self.batch, self.plate, self.looker, self.note, self.t0, self.ended = batch, plate, looker, "", time.time(), threading.Event()
        self.th = threading.Thread(target=self._go, name=f"photo-look-{plate}", daemon=True)
        self.th.start()

    def _go(self) -> None:
        fin = os.path.join(self.batch, "report", f"final_{self.plate}.json")

        def fresh():
            try:
                return os.path.getmtime(fin) > self.t0 and bool(_names_hash(self.batch, self.plate))
            except OSError:
                return False
        while not fresh():
            if self.ended.wait(0.5) and not fresh():
                return
        try:
            self.note = self.looker(self.batch, self.plate)
        except Exception as e:  # noqa: BLE001
            self.note = f"photo check did not run: {type(e).__name__}"

    def finish(self) -> str:
        self.ended.set()
        self.th.join(self.WAIT)
        return self.note or ("photo check: not ready in time" if self.th.is_alive() else "")


def phase_b(batch: str, plate: str, *, planner, looker=None, account: str = "TC0607", port: int | None = None, test: bool = False, manager: str = "", adjuster: str = "",
            timeout: int = 7200, runner=_run, guard=lambda: True, pressed_at: float | None = None) -> MacRun:
    """phase_b.py, then the planner (REVISE on the changed names, or the full plan when Phase A wrote none), then apply_plan.py.
    `planner(batch, plate, phase_b_output) -> (ok, note)` writes ~/mrm-bot/s2/final_plan_<PLATE>.json."""
    env = _env(batch=batch, account=account, test=test, done=True, plate=plate, manager=manager, adjuster=adjuster, port=port)
    env["NAMES_DIR"] = os.path.join(batch, "db", "names")
    # DONE_PRESSED_AT = when a person last asked for this Phase B: the newer of 完成 and "Try again". A PRICE STOP shown after that
    # moment is not confirmed by this run (a Phase B that started by itself must not confirm a price nobody looked at); a Try again
    # pressed on the stop is newer than it, so it still confirms the page price (egm-mac r18).
    if pressed_at is not None:
        env["DONE_PRESSED_AT"] = repr(float(pressed_at))
    else:
        env.pop("DONE_PRESSED_AT", None)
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
    eyes = _LookBeside(batch, plate, looker) if looker and not test else None
    try:
        code, out = runner([sys.executable, _script("batch", "phase_b.py"), batch, os.path.join(batch, "db"), plate], env, timeout)
    finally:
        if eyes:
            eyes.ended.set()
        if beside:
            beside.finish()  # joined on every path: its plan file never lands after Phase B went on
    run = parse("B", plate, code, out, batch, test=test)
    if re.search(rf"HEALABLE {re.escape(plate)}\b", out):  # every photo is in with the final names: only the order is off, and the
        # stop from _checks_b_photos says the next 完成 fixes it, so photos.py's "do not match ... check by hand" would mislead
        run.stops = [s for s in run.stops if not ("do not match" in s and "check by hand" in s)]
    if not test and re.search(rf"HEALABLE {re.escape(plate)}\b", out):  # the 完成-twice advice first: the case event shows stops[0]
        run.stops = _checks_b_photos(plate, out) + run.stops
    elif not test and run.ok:
        run.stops += _checks_b_photos(plate, out)
    if beside and beside.tampered:
        run.stops.append(f"{plate}: the planning agent changed {', '.join(beside.tampered)} (put back): Step 2 not applied, check the "
                         f"plan by hand"[:400])
        return run
    if not run.ok:
        run.photo_stage = not test and "2 photoplan:" in out  # phase_b.py's last line before its first write to Merimen
        return run
    names = _names_hash(batch, plate)
    if not test and not names:  # every guard below is per names: without them a second plan would be ticked on top of the first
        run.stops.append(f"{plate}: phase_b.py wrote no final photo names (report/final_{plate}.json): Step 2 not started")
        return run
    live = os.path.join(os.path.expanduser("~/mrm-bot"), "s2", f"final_plan_{plate}.json")
    copy = os.path.join(batch, f"final_plan_{plate}.json")  # this case's own plan: ~/mrm-bot/s2 is keyed by plate only
    if not test and os.path.exists(copy) and names and _read(mark) == names:
        # a put-back of the same Phase B (same final names): the plan already applied is used again, never a new one on top of it
        # (ticking only adds ticks and a manual row is skipped only on the same wording, so a second plan would add to the first).
        # Put back first: another case of the plate (or a planner run that failed half way) may have written the plate's file since
        shutil.copyfile(copy, live)
        run.lines.append("Step 2 plan: the plan made for these names is used again")
    elif not test and names and _read(applied_mark(batch, plate)) not in ("", names):
        # the parts were already ticked for OTHER names (a second 完成 after a check stop, names changed during the run): ticking only
        # adds and a plan made in full again would leave what only the old names needed on the estimate -> a person fixes it
        run.stops.append(f"{plate}: the photo names changed after the parts were already ticked in Merimen: remove what the old names "
                         f"needed by hand, then press 完成 again (playbook 07)")
        with open(applied_mark(batch, plate), "w", encoding="utf-8") as f:
            f.write(names)  # the next 完成 (a new press, after that hand fix) plans and ticks these names
        return run
    elif (early := _undone("the Step 2 plan")):
        early.lines = run.lines + early.lines
        return early
    else:
        # the batch is not a working folder of the planner and its files are denied by name (egm r12); as a last guard the files the next scripts trust (ids.txt picks the Merimen case
        # apply_plan.py ticks, the marks decide what runs) are kept as they were and checked after it (egm r11)
        kept = {f: _bytes(f) for f in _control_files(batch, plate, mark, done=os.path.join(batch, f"plan_done_{plate}.txt"))}
        early_plan = beside.usable(names) if beside else None
        ok, note = early_plan or planner(batch, plate, out, test=test)
        note = no_vendor(note)  # these lines go on the case page: never "Claude" there (owner 2026-12-01)
        run.lines.append(f"Step 2 plan: {note}"[:400])
        changed = [os.path.basename(f) for f, b in kept.items() if _bytes(f) != b]
        if changed:
            for f, b in kept.items():
                _put_back(f, b)
            run.stops.append(f"{plate}: the planning agent changed {', '.join(changed)} (put back): Step 2 not applied, check the "
                             f"plan by hand"[:400])
            return run
        if not ok:
            run.stops.append(f"{plate}: Step 2 plan not written ({note})"[:400])
            if STOPPING and run.code >= 0:
                # the worker is stopping (a deploy restart) and killed the planner: this is a cut-off run, put back by
                # mac_phase._cut_off, not a stop for a person (review 2026-12-18)
                run.code = -signal.SIGTERM
            return run
        if not test and names:
            shutil.copyfile(live, copy)
            with open(mark, "w", encoding="utf-8") as f:
                f.write(names)
    if test:
        run.lines.append("TEST: the plan is not applied in Merimen")
        return run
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
            run.stops.append(f"{plate}: FINISH=0 and the plan is already applied: nothing to run, check the estimate by hand")
            return run
        code, out = runner([sys.executable, _script("step2", "finish.py"), plate], env, timeout)
    else:
        if (old := old_select_parts_copies()):
            # review round 22: apply_plan.py runs from the rules checkout but its node scripts from ~/mrm-bot; an old copy there has no
            # STOP / "at" contract, so every save would read as "not confirmed" (or an old one pass unchecked): nothing is ticked
            run.stops.append(f"{plate}: the Merimen scripts in ~/mrm-bot are old copies ({', '.join(old)}): the rules refresh "
                             "installs them on a pull, so check that RULES_DIR is set and sync.sh on the Mac mini, then press 取消完成 and 完成 again "
                             "(nothing was ticked)")
            return run
        if names:  # before the run: a run cut off half way has ticked some parts too
            with open(applied_mark(batch, plate), "w", encoding="utf-8") as f:
                f.write(names)
        if eyes and (said := eyes.finish()):
            run.lines.append(no_vendor(said)[:200])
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
        rows_f = os.path.join(os.path.expanduser("~/mrm-bot"), "state", f"rows_{plate}_now.json")
        try:  # written at the end of this apply run (never an older one)
            rows_now = json.load(open(rows_f, encoding="utf-8")) if os.path.getmtime(rows_f) >= t_apply else None
        except (OSError, ValueError):
            rows_now = None
        try:  # what tickall really got: apply_plan.py's pair rule (Perodua) adds partner parts to CP in apply_<P>.json, not to the plan
            af = os.path.join(os.path.expanduser("~/mrm-bot"), "s2", f"apply_{plate}.json")
            if plan_now is not None and os.path.getmtime(af) >= t_apply:
                plan_now = {**plan_now, "CP": json.load(open(af, encoding="utf-8")).get("CP") or []}
        except (OSError, ValueError, AttributeError):
            pass
        try:  # owner 2026-12-06 ("all automated"): parts that did not stick or are not on Select Parts became manual rows
            amf = os.path.join(os.path.expanduser("~/mrm-bot"), "s2", f"automan_{plate}.json")
            if plan_now is not None and os.path.getmtime(amf) >= t_apply:
                am = json.load(open(amf, encoding="utf-8"))
                gone = set(am.get("gone") or [])
                plan_now = {**plan_now, "CP": [v for v in plan_now.get("CP") or [] if v not in gone],
                            "manual": list(plan_now.get("manual") or []) + list(am.get("manual") or [])}
        except (OSError, ValueError, AttributeError, TypeError):
            pass
        clean = plan_now is not None and _apply_clean(plate, out, plan_now, rows_now)
    # the stops below go FIRST: the case's event is its first stop, and a raw line (`P tick []`, a Traceback) tells a person nothing
    say = lambda msg: applied.stops.insert(0, f"{plate}: {msg}"[:400])  # noqa: E731
    cp_n = len(set((plan_now or {}).get("CP") or [])) if done_branch is False else 0
    # tickall found nothing at all (`tick []`, or 0|0|0|0 while the plan had part boxes): the page was not there. Retried ONCE per
    # names: a page that loads but never shows the plan's codes is a cause that repeats -> the "did not fully land" note below
    unloaded = bool(re.search(rf"^\s*{re.escape(plate)} tick \[\]\s*$", out or "", re.M)) or (
        cp_n > 0 and bool(re.search(rf"^\s*{re.escape(plate)} tick \['ticked 0\|0\|0\|0'\]", out or "", re.M)))
    if re.search(rf"^\s*{re.escape(plate)} planned but not on the page:", out or "", re.M):
        unloaded = False   # the read-back saw the page (its items are just not there): that is "did not fully land", below
    unl_mark = os.path.join(batch, f"plan_unloaded_{plate}.txt")
    if unloaded and names and _read(unl_mark) == names:
        unloaded = False
    elif unloaded and names and code == 0 and not cut and not applied.hard and not re.search(rf"^\s*{re.escape(plate)} STOP: ", out or "", re.M):
        # a crash or a logout does not use up the one retry, nor a run that a STOP line puts back (review round 11)
        with open(unl_mark, "w", encoding="utf-8") as f:
            f.write(names)
    # any Select Parts STOP of apply_plan.py (tickall, the selcheck read-back, gonext: a save not confirmed, a crash): apply_plan.py wrote nothing after it on this
    # plate and finish.py did not run on it, so the next 完成 applies the plan again (no done mark). Every "<PLATE> STOP:" line of
    # apply_plan.py is one of these except "CP not in catalogue" (review rounds 6-10, 2026-12-05)
    # owner 2026-12-06 ("all automated"): a part box Merimen would not keep is never a stop: apply_plan.py adds it as a manual row (a misc: a printed line)
    no_next = done_branch is False and bool(
        re.search(rf"^\s*{re.escape(plate)} STOP: (?!CP not in catalogue)", out or "", re.M))
    if done_branch is False and code != 0 and not cut:
        say(f"apply_plan.py ended with code {code}: check the estimate; the next 完成 ticks the plan again (a part you unticked comes back)")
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
            applied.lines += fin.lines; applied.stops += fin.stops; applied.notes += fin.notes; applied.hard += fin.hard
            applied.code, applied.logged_out, applied.chrome_changed = fin.code, fin.logged_out, fin.chrome_changed
            out, finished = out2, True
    elif no_next and code == 0 and not cut and not applied.hard:
        # (a run that also stops for money - PRICE / HINGE STOP - is not put back: it stops, and the mark is not used up, so the
        # person's Try again after the price is still the "first time"; review round 12)
        # owner 2026-12-06: the first time, the job runs once more by itself (what a person did by pressing Try again)
        if names:
            with open(nn_mark, "w", encoding="utf-8") as f:
                f.write(names)
        applied.again = True
        applied.stops = [x for x in applied.stops if not re.search(r"\bSTOP: ", x)]
        applied.lines.append(f"a save on Select Parts was not confirmed: Phase B runs once more by itself. Cause: {stop_line}"[:400])
    elif no_next and applied.hard:
        pass   # review round 13: stops for the money; no done mark and no "did not fully land": Try again applies the plan again
    elif done_branch is False and code == 0 and not cut and not clean and unloaded and not applied.hard:
        # the Select Parts page never loaded: nothing was ticked that a person could have removed. Owner 2026-12-06 ("try for 1 time
        # only"): the job runs once more by itself (unl_mark: a second time it is "did not fully land", a note below)
        applied.again = True
        applied.lines.append("the Select Parts page did not load, the parts were not ticked: Phase B runs once more by itself")
    elif done_branch is False and code == 0 and not cut and not clean and re.search(rf"^\s*{re.escape(plate)} STOP: CP not in catalogue", out or "", re.M):
        # nothing was ticked: no done mark (review round 11). Review round 15: a planner error that the same plan repeats on every
        # press -> the plan made for these names is dropped, so the next run plans again; the first time that run is automatic
        # (owner: try once), a second time it stays a stop (its Try again plans once more)
        # review round 16: the head start (mac_headstart.plan) would hand back the same plan: its snapshot goes too, so the next
        # run makes a full plan (mac_plan.plan)
        for f in (mark, os.path.join(batch, f"headstart_snap_{plate}.json")):
            if os.path.exists(f):
                os.remove(f)
        cc_mark = os.path.join(batch, f"plan_cpcat_{plate}.txt")
        if names and _read(cc_mark) != names and not applied.hard:
            with open(cc_mark, "w", encoding="utf-8") as f:
                f.write(names)
            applied.again = True
            applied.again_why = "the plan named a part code this case's catalogue does not have, so the plan is made again"
            applied.stops = [x for x in applied.stops if "CP not in catalogue" not in x]
            applied.lines.append("the plan named a part code this case's catalogue does not have: the plan is made again and "
                                 "Phase B runs once more by itself")
    elif done_branch is False and code == 0 and not cut and not clean and not (unloaded and applied.hard):
        # (review 2026-12-18: a page that never loaded in a run that also stops for a price writes no done mark: design §9 item 1,
        # Try again after the price is still the first apply)
        # never applied again by itself: a cause that repeats (a part code not on the page, a row Merimen stores in other words) would
        # tick back what a person removed and add the manual row once more on every press -> the next 完成 runs only the final checks
        applied.notes.insert(0, f"{plate}: Step 2 did not fully land in Merimen (ticks, manual rows, PDC, misc or paint), the worker "
                                "went on: check the estimate before submitting")
        if names:
            with open(done_mark, "w", encoding="utf-8") as f:
                f.write(names)
    if done_branch is False and not applied.again and os.environ.get("FINISH", "1") != "1":
        applied.stops.append(f"{plate}: FINISH=0: the final auto-fix and checks did not run, check the estimate by hand")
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
    # owner 2026-12-06 14:40: everything Step 2 tried and could not do is a note on the "ready to submit" event, never a stop.
    # Stops that stay: money a person must confirm (PRICE / HINGE STOP), a crash (put back by mac_phase._cut_off) or an exit code,
    # FINISH=0, a plan that names a CP not in the catalogue (nothing was applied)
    keep = lambda x: x in applied.hard or " crashed: " in x or "ended with code" in x or "FINISH=0" in x or "CP not in catalogue" in x  # noqa: E731
    # review round 11: the final checks are read whenever the run itself went through, also when a soft line (ADD?, est []) is
    # already there: those become notes too, so the check results must not be lost
    if ((finished and not (applied.logged_out or applied.chrome_changed)) or (applied.code == 0 and not cut and not applied.undone)) and not applied.again and not any(keep(x) for x in applied.stops) \
            and os.environ.get("FINISH", "1") == "1":
        applied.stops += _checks_b_finish(plate, out)
    applied.notes += [_plain(x) for x in applied.stops if not keep(x)]
    applied.notes = list(dict.fromkeys(applied.notes))   # review round 15: a line printed by both paths (det fallback) shows once
    applied.stops = [x for x in applied.stops if keep(x)]
    # review round 11: notes are kept per names (plan_notes_<P>.json): a finish-only run of the same names (after a put-back, a
    # price confirmed, a crash in the pass) shows them again; every note also goes on the timeline
    nf = os.path.join(batch, f"plan_notes_{plate}.json")
    try:
        old = json.load(open(nf, encoding="utf-8"))
        old = old.get("notes") or [] if old.get("names") == names else []
    except (OSError, ValueError, AttributeError):
        old = []
    if done_branch:
        # review round 12: only what the APPLY stage could not do carries over (it is not run again); the final checks and the
        # delete ran again just now, so their old notes are replaced by this run's (a problem fixed by hand clears)
        applied.notes = [n for n in old if _APPLY_NOTE.search(n) and n not in applied.notes] + applied.notes
    try:  # review r18: Phase A's guessed report fields (mac_phase) are told on the ready event too, never stored with the plan notes
        pa = [str(n) for n in json.load(open(os.path.join(batch, f"phase_a_notes_{plate}.json"), encoding="utf-8")) or []]
    except (OSError, ValueError, TypeError):
        pa = []
    if names and not applied.again:
        with open(nf, "w", encoding="utf-8") as f:
            json.dump({"names": names, "notes": applied.notes}, f)
    applied.notes = applied.notes + [n for n in pa if n not in applied.notes]  # r19: after the Step 2 notes the code puts first
    applied.lines += [f"NOTE {n}"[:400] for n in applied.notes]
    run.code = applied.code
    run.lines += applied.lines
    run.stops += applied.stops
    run.logged_out = applied.logged_out
    run.chrome_changed = run.chrome_changed or applied.chrome_changed
    run.notes += applied.notes
    run.again = applied.again
    run.again_why = applied.again_why
    run.hard += applied.hard
    if not test and applied.hard:   # review r7: parse() rewrites "PRICE STOP" lines, so the money stops (hard) are the signal
        _stamp_price_stops(batch, plate)
    return run


def _stamp_price_stops(batch: str, plate: str, now=time.time) -> None:
    """The person sees a PRICE STOP only when this run ends, minutes after apply_plan priced the row: an unsettled stop's time is
    moved to now, so a 完成 pressed during the run (an automatic next Phase B) never counts as having seen it (review r6)."""
    f = os.path.join(batch, f"manual_prices_{plate}.json")
    try:
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
        hit = False
        for ent in (d.get("rows") or {}).values():
            if isinstance(ent, dict) and ent.get("stop") and not ent.get("settled"):
                ent["stop_at"] = now(); hit = True
        if hit:
            with open(f + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False, indent=1, sort_keys=True)
            os.replace(f + ".tmp", f)
    except (OSError, ValueError, AttributeError):
        pass   # no record: settle() then has no stop to confirm either


__all__ = ["ACCOUNT_OF_PORT", "MacRun", "parse", "phase_a", "phase_b"]
