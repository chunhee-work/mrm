"""One Chrome per website org, chosen and started by the worker itself (plan #254, WORKER_CHROME_AUTO=on).

Off (the default) nothing here changes what the worker does: `current()` is the static map of WORKER_ACCOUNTS / WORKER_ORG_ACCOUNTS
/ MRM_PORT_ACCOUNTS, as before.

On:
- an org that is not in WORKER_ORG_ACCOUNTS is an "auto org". Its account key is `a` + 32 hex of sha256(org id) (key_for): the
  profile folder `<WORKER_STATE>/chrome/<key>`, the scripts' account name and their session file `session_<key>.txt` all use it.
  Nothing on disk maps a key back to an org.
- its Chrome starts with `--remote-debugging-port=0`: Chrome picks a free port and writes it to `<profile>/DevToolsActivePort`.
  No port range and no record file: what runs is read again every tick from the process list (running_profiles) and proven with
  the DevTools handshake (prove).
- a Chrome starts only for work (a queued Phase A, a queued Phase B whose photos are done, or a running Merimen step), at most
  WORKER_CHROME_MAX at once on the machine. It is closed after WORKER_CHROME_IDLE_MIN minutes without work.
- every tick builds one immutable PortMap and swaps it in (publish); readers take current() once per operation.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Callable, Mapping

KEY_RE = re.compile(r"^a[0-9a-f]{32}$")
LEGACY_SCRIPT_ACCOUNTS = ("TC0607", "NVISSAC", "YUSTRI", "CHONGAIAI")  # tools/batch/mrm.py ACCOUNTS
LAUNCH_LIMIT = 30.0  # seconds a started Chrome has to write DevToolsActivePort and answer
BACKOFF = (60.0, 300.0, 900.0)  # wait before the next start after 1, 2, 3+ failed starts in a row
MAIL_AFTER = 3  # failed starts in a row before the owner gets one mail
CLOSE_WAIT = 10.0  # seconds after Browser.close before SIGTERM
RETENTION_DAYS = 30


def auto_on(env=None) -> bool:
    e = os.environ if env is None else env
    return (e.get("WORKER_CHROME_AUTO") or "").strip().lower() == "on"


def chrome_max(env=None) -> int:
    e = os.environ if env is None else env
    try:
        return max(0, int((e.get("WORKER_CHROME_MAX") or "2").strip()))
    except ValueError:
        return 2


def idle_seconds(env=None) -> float:
    e = os.environ if env is None else env
    try:
        return max(1.0, float((e.get("WORKER_CHROME_IDLE_MIN") or "20").strip())) * 60.0
    except ValueError:
        return 20 * 60.0


def key_for(org_id: str) -> str:
    return "a" + hashlib.sha256(str(org_id).encode()).hexdigest()[:32]


def profile_for(state_dir: str, key: str) -> str:
    if not KEY_RE.match(key):
        raise ValueError("key")
    return os.path.normpath(os.path.join(state_dir, "chrome", key))


# ---------------------------------------------------------------------------------------------------------------- the snapshot


@dataclass(frozen=True)
class PortMap:
    """accounts: account key -> port (static profiles and running, proven auto Chromes); org_accounts: org -> key (static map plus
    every auto org seen this tick); scripts: port (str) -> the scripts' account name; auto: the auto keys; on: WORKER_CHROME_AUTO."""

    accounts: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))
    org_accounts: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    scripts: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    auto: frozenset = frozenset()
    on: bool = False

    def account(self, org_id: str) -> str | None:
        from .config import account_for

        return account_for(org_id, dict(self.accounts), dict(self.org_accounts), single_fallback=not self.on)

    def port(self, org_id: str) -> int | None:
        acc = self.account(org_id)
        return self.accounts.get(acc) if acc else None

    def script_account(self, port) -> str | None:
        return self.scripts.get(str(port)) if port else None

    def port_of_script_account(self, account: str) -> int | None:
        for p, a in self.scripts.items():
            if a == account and str(p).isdigit():
                return int(p)
        return None

    def is_auto(self, org_id: str) -> bool:
        return self.on and self.org_accounts.get(org_id) in self.auto


def make_map(accounts: Mapping[str, int], org_accounts: Mapping[str, str], scripts: Mapping[str, str], auto=(), on=False) -> PortMap:
    return PortMap(MappingProxyType(dict(accounts)), MappingProxyType(dict(org_accounts)), MappingProxyType({str(k): v for k, v in scripts.items()}),
                   frozenset(auto), bool(on))


_LOCK = threading.Lock()
_CURRENT: list[PortMap | None] = [None]


def static_map(cfg) -> PortMap:
    from . import mac_run

    return make_map(cfg.accounts or {}, cfg.org_accounts or {}, mac_run.ACCOUNT_OF_PORT, on=auto_on())


def current(cfg=None) -> PortMap:
    """The map every reader uses: one object, read once per operation. Before the first publish (or with no worker running) the
    static map of the config (or of the scripts' table alone)."""
    with _LOCK:
        cur = _CURRENT[0]
    if cur is not None:
        return cur
    if cfg is not None:
        return static_map(cfg)
    from . import mac_run

    return make_map({}, {}, mac_run.ACCOUNT_OF_PORT, on=auto_on())


def publish(pm: PortMap) -> None:
    with _LOCK:
        _CURRENT[0] = pm


def reset() -> None:  # tests
    with _LOCK:
        _CURRENT[0] = None
    STATE.clear()


# ---------------------------------------------------------------------------------------------------- which Chromes run (host-wide)

_PROFILE_ARG = re.compile(r"--user-data-dir=(.+?/chrome/a[0-9a-f]{32})(?=\s+--|\s*$)")


def parse_ps(text: str) -> dict[str, int]:
    """`ps -axww -o pid=,command=` -> {normalised profile path: main pid} for Chrome main processes (no --type= helper) of auto
    profiles. A path may hold spaces: it runs to the next ` --` argument or the end."""
    out: dict[str, int] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        pid, _, cmd = line.partition(" ")
        if not pid.isdigit() or " --type=" in f" {cmd}":
            continue
        m = _PROFILE_ARG.search(cmd)
        if m:
            out.setdefault(os.path.normpath(m.group(1)), int(pid))
    return out


def _ps() -> str:
    try:
        return subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True, timeout=10).stdout
    except Exception:  # noqa: BLE001
        return ""


def running_profiles(ps: Callable[[], str] = _ps) -> dict[str, int]:
    return parse_ps(ps())


def read_active_port(profile: str) -> tuple[int, str, float] | None:
    """(port, browser path, mtime) from <profile>/DevToolsActivePort, or None."""
    path = os.path.join(profile, "DevToolsActivePort")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        mtime = os.stat(path).st_mtime
    except OSError:
        return None
    if len(lines) < 2 or not lines[0].strip().isdigit():
        return None
    port = int(lines[0].strip())
    if not 1 <= port <= 65535 or not lines[1].startswith("/devtools/browser/"):
        return None
    return port, lines[1].strip(), mtime


def _version(port: int):
    from urllib.request import urlopen

    with urlopen(f"http://127.0.0.1:{int(port)}/json/version", timeout=3) as r:
        return json.loads(r.read() or b"{}")


def _started_at(pid: int) -> float | None:
    """Start time of a process (epoch seconds), or None when not known."""
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(int(pid))], capture_output=True, text=True, timeout=5).stdout.strip()
        return time.mktime(time.strptime(out, "%a %b %d %H:%M:%S %Y")) if out else None
    except Exception:  # noqa: BLE001
        return None


def prove(profile: str, pid: int | None, *, version=_version, started_at=_started_at) -> int | None:
    """The port of this profile's own Chrome, or None: its main process runs (pid from the process list), DevToolsActivePort was
    written by it (not older than the process) and the browser id there is the one the port answers with (the DevTools handshake).
    Nothing is typed or opened on a Chrome that fails this."""
    if not pid:
        return None
    got = read_active_port(profile)
    if not got:
        return None
    port, path, mtime = got
    t0 = started_at(pid)
    if t0 is not None and mtime + 2 < t0:  # a file left by an earlier run of this profile (ps start times are to the second)
        return None
    try:
        ws = str((version(port) or {}).get("webSocketDebuggerUrl") or "")
    except Exception:  # noqa: BLE001
        return None
    m = re.match(r"^wss?://[^/]+(/devtools/browser/[^?#]+)$", ws)
    return port if m and m.group(1) == path else None


def running_ports(state_dir: str, *, ps=_ps, version=_version, started_at=_started_at) -> list[int]:
    """The proven ports of every auto Chrome of this state folder that runs now (no org needed: the profile proves itself)."""
    root = os.path.normpath(os.path.join(state_dir, "chrome"))
    out = []
    for prof, pid in running_profiles(ps).items():
        if os.path.dirname(prof) == root:
            port = prove(prof, pid, version=version, started_at=started_at)
            if port:
                out.append(port)
    return sorted(set(out))


# ------------------------------------------------------------------------------------------------------------- per-tick decisions


@dataclass
class _Auto:
    launched_at: dict = field(default_factory=dict)  # key -> monotonic time of the last start
    fails: dict = field(default_factory=dict)  # key -> failed starts in a row
    retry_at: dict = field(default_factory=dict)  # key -> monotonic time before which no new start is tried
    mailed: set = field(default_factory=set)  # keys whose owner got the "will not start" mail for the current run of failures
    wait_since: dict = field(default_factory=dict)  # org -> monotonic time it started waiting for a free Chrome (fairness)
    children: dict = field(default_factory=dict)  # key -> Popen of a Chrome this process started (polled, so it is reaped)
    warned: bool = False
    last_busy: dict = field(default_factory=dict)  # key -> monotonic time it last had work
    closing: dict = field(default_factory=dict)  # key -> monotonic time Browser.close was sent
    status: dict = field(default_factory=dict)  # org -> (status, detail) for an auto org without a proven Chrome
    deleted_at: float = 0.0

    def clear(self):
        self.__init__()


STATE = _Auto()


def _argv(cfg, profile: str) -> list[str]:
    from .chrome import chrome_argv

    return chrome_argv(cfg.chrome_bin, 0, profile)


def _cmdline(pid: int) -> str:
    try:
        return subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(int(pid))], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return ""


def script_keys(run_dir: str, *, cmdline=_cmdline, alive=None) -> set[str]:
    """Accounts with a live batch script: tools/batch/mrm.py writes `<MRM_ACCOUNT> <pid>` into ~/mrm-bot/state/run/<pid>. A file
    counts when its name and second field are the same live pid of a python tools/batch/ script; malformed files are ignored and
    files of dead pids removed. A reused pid can only keep a Chrome open longer (the safe side)."""
    out: set[str] = set()
    try:
        names = os.listdir(run_dir)
    except OSError:
        return out
    live = alive or _alive
    for n in names:
        if not n.isdigit():
            continue
        path = os.path.join(run_dir, n)
        try:
            with open(path, encoding="utf-8") as f:
                parts = f.read().split()
        except OSError:
            continue
        if not live(int(n)):
            try:
                os.remove(path)
            except OSError:
                pass
            continue
        if len(parts) != 2 or parts[1] != n:
            continue
        cmd = cmdline(int(n))
        if "python" in cmd and "tools/batch/" in cmd:
            out.add(parts[0])
    return out


def scripts_support_auto(path: str | None = None) -> bool:
    """The tools/batch/mrm.py in use has the marker line `AUTO_ACCOUNTS = 1` (plan #254): an older one would send an auto account
    to TC0607's session file."""
    if path is None:
        try:
            from . import rules

            path = rules.path("tools", "batch", "mrm.py")
        except Exception:  # noqa: BLE001
            return False
    try:
        with open(path, encoding="utf-8") as f:
            return any(line.strip() == "AUTO_ACCOUNTS = 1" for line in f)
    except OSError:
        return False


def _tabs_busy(port: int, step_tabs: set) -> bool:
    if not step_tabs:
        return False
    from urllib.request import urlopen

    try:
        with urlopen(f"http://127.0.0.1:{int(port)}/json/list", timeout=3) as r:
            ids = {str(t.get("id")) for t in json.loads(r.read() or b"[]") if isinstance(t, dict)}
    except Exception:  # noqa: BLE001  (not known: count it busy, a Chrome is never closed on a guess)
        return True
    return bool(ids & step_tabs)


def close_chrome(port: int, pid: int, *, cdp_close=None, alive=None, sleep=time.sleep, kill=os.kill) -> None:
    """A real CDP Browser.close (Playwright's browser.close() on a CDP-attached browser only disconnects), then SIGTERM if the
    main process is still there after CLOSE_WAIT seconds. The profile folder is kept."""
    try:
        (cdp_close or _cdp_close)(port)
    except Exception:  # noqa: BLE001
        pass
    still = alive or _alive
    waited = 0.0
    while still(pid) and waited < CLOSE_WAIT:
        sleep(0.5)
        waited += 0.5
    if still(pid):
        try:
            kill(int(pid), signal.SIGTERM)
        except OSError:
            pass


def _alive(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _cdp_close(port: int) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{int(port)}", timeout=10_000)
        try:
            b.new_browser_cdp_session().send("Browser.close")
        except Exception:  # noqa: BLE001  (the browser goes away while answering)
            pass


@dataclass
class Tick:
    """What refresh() decided this tick, for sync_sessions: the map to use; for auto orgs without a proven Chrome the session row
    to write instead of today's launch / inspect path; the auto orgs with a live batch script (no login is booked for them)."""

    pm: PortMap
    waiting: dict  # org -> (status, detail)
    scripts: frozenset = frozenset()


def _note(line: str) -> None:
    import sys

    print(line, file=sys.stderr, flush=True)


def refresh(cfg, repo, rows: list[dict], *, launch, now=time.monotonic, ps=_ps, version=_version, started_at=_started_at,
            step_tabs: set | None = None, run_dir: str | None = None, held=lambda _org: False, mail=None, close=None,
            cmdline=_cmdline, alive=None, supports=None, env=None) -> Tick:
    """One tick of auto mode (main thread, from sync_sessions). A DB error: no start, no close, no delete this tick; the map still
    shows the Chromes that are proven (that needs no DB)."""
    from . import mac_run

    t = now()
    static = cfg.org_accounts or {}
    st = cfg.state_dir
    run_dir = run_dir if run_dir is not None else os.path.join(os.path.expanduser("~/mrm-bot"), "state", "run")
    procs = running_profiles(ps)
    for key, child in list(STATE.children.items()):  # reap the Chromes this process started that have exited
        try:
            if child.poll() is not None:
                STATE.children.pop(key, None)
        except Exception:  # noqa: BLE001
            STATE.children.pop(key, None)
    try:
        work = repo.chrome_work()
    except Exception:  # noqa: BLE001  (no start, close or delete this tick)
        work = None
    orgs = sorted({r["org_id"] for r in rows if r.get("org_id")} | set(work or ()))
    orgs = [o for o in orgs if o not in static]
    keys = {o: key_for(o) for o in orgs}
    proven: dict[str, int] = {}
    for org, key in keys.items():
        prof = profile_for(st, key)
        port = prove(prof, procs.get(prof), version=version, started_at=started_at)
        if port:
            proven[key] = port
    pm = make_map({**(cfg.accounts or {}), **proven}, {**static, **keys},
                  {**mac_run.ACCOUNT_OF_PORT, **{str(p): k for k, p in proven.items()}}, auto=keys.values(), on=True)
    publish(pm)
    scripts = script_keys(run_dir, cmdline=cmdline, alive=alive)
    script_orgs = frozenset(o for o, k in keys.items() if k in scripts)
    if work is None:
        return Tick(pm, {o: STATE.status.get(o, ("waiting_chrome", "chrome_not_known")) for o in orgs if keys[o] not in proven},
                    script_orgs)
    ok_scripts = scripts_support_auto() if supports is None else supports
    if not ok_scripts and not STATE.warned:
        STATE.warned = True
        _note("auto Chrome off: the batch scripts in use do not support auto accounts (tools/batch/mrm.py has no AUTO_ACCOUNTS = 1)")
    # 1. starts that did not come up in time
    for org, key in keys.items():
        at = STATE.launched_at.get(key)
        if at is None:
            continue
        if key in proven:
            STATE.launched_at.pop(key, None)
            STATE.fails.pop(key, None)
            STATE.retry_at.pop(key, None)
            STATE.mailed.discard(key)
            continue
        if t - at < LAUNCH_LIMIT:
            continue
        STATE.launched_at.pop(key, None)
        n = STATE.fails.get(key, 0) + 1
        STATE.fails[key] = n
        STATE.retry_at[key] = t + BACKOFF[min(n, len(BACKOFF)) - 1]
        _note(f"chrome {key} did not start in {int(LAUNCH_LIMIT)} s (try {n})")
        pid = procs.get(profile_for(st, key))
        if pid and key not in scripts:  # it runs but never answered: stopped, so it does not hold a slot for ever
            try:
                os.kill(int(pid), signal.SIGTERM)
            except OSError:
                pass
        if n >= MAIL_AFTER and key not in STATE.mailed and mail:
            STATE.mailed.add(key)
            try:
                mail(org)
            except Exception:  # noqa: BLE001
                pass
    # 2. idle close: no work, no hold, no live script, no step tab, for the whole idle time
    for org, key in keys.items():
        port = proven.get(key)
        if not port:
            continue
        busy = org in work or held(org) or key in scripts or _tabs_busy(port, set(step_tabs or ()))
        if busy or key not in STATE.last_busy:
            STATE.last_busy[key] = t
            continue
        if t - STATE.last_busy[key] >= idle_seconds(env) and key not in STATE.closing:
            STATE.closing[key] = t
            _note(f"chrome {key} idle for {int(idle_seconds(env) // 60)} min: closed")
            try:
                (close or close_chrome)(port, procs.get(profile_for(st, key)))
            except Exception:  # noqa: BLE001
                pass
    for key in list(STATE.closing):
        if profile_for(st, key) not in procs:
            STATE.closing.pop(key, None)
            STATE.last_busy.pop(key, None)
    # 3. starts: longest waiting first, then the oldest work, then org id. The count is every auto Chrome on this machine plus the
    # starts of this tick (a Chrome of another state folder or of an earlier worker counts too)
    slots = chrome_max(env) - len(procs)
    waiting: dict[str, tuple[str, str]] = {}
    for org in orgs:
        if org not in work:
            STATE.wait_since.pop(org, None)
    cand = [o for o in orgs if o in work and keys[o] not in proven]
    for org in sorted(cand, key=lambda o: (STATE.wait_since.get(o, float("inf")), str(work[o]), o)):
        key = keys[org]
        prof = profile_for(st, key)
        if prof in procs or key in STATE.launched_at or key in scripts:
            # starting, or not proven yet, or a script of it still runs (a Chrome is never started under a live script)
            waiting[org] = ("waiting_login", "chrome_starting")
            continue
        if t < STATE.retry_at.get(key, 0.0):
            waiting[org] = ("waiting_chrome", "chrome_start_failed")
            continue
        if slots <= 0 or not ok_scripts:
            STATE.wait_since.setdefault(org, t)
            waiting[org] = ("waiting_chrome", "chrome_full")
            continue
        os.makedirs(prof, mode=0o700, exist_ok=True)
        try:
            os.chmod(prof, 0o700)
        except OSError:
            pass
        try:
            os.remove(os.path.join(prof, "DevToolsActivePort"))  # an old file must never be read as this start's port
        except OSError:
            pass
        STATE.launched_at[key] = t
        STATE.wait_since.pop(org, None)
        slots -= 1
        child = launch(_argv(cfg, prof))
        if child is not None and hasattr(child, "poll"):
            STATE.children[key] = child
        waiting[org] = ("waiting_login", "chrome_starting")
    for org in orgs:
        if keys[org] not in proven and org not in waiting:
            waiting[org] = ("idle", "no_work")
    STATE.status = dict(waiting)
    _cleanup(cfg, repo, procs, work, scripts, held)
    return Tick(pm, waiting, script_orgs)


def _cleanup(cfg, repo, procs: dict, work: dict, scripts: set, held) -> None:
    """At most one profile folder (and its session file) deleted per tick: its org has no merimen_credentials row, or no Merimen
    job for RETENTION_DAYS; its Chrome is not running; no work. Only after a credentials read that returned rows."""
    root = os.path.normpath(os.path.join(cfg.state_dir, "chrome"))
    try:
        folders = sorted(n for n in os.listdir(root) if KEY_RE.match(n))
    except OSError:
        return
    if not folders:
        return
    try:
        creds = repo.credential_orgs()  # every org with a merimen_credentials row (blocked or not)
        last = repo.last_job_at()  # org -> newest jobs.created_at of any step (epoch seconds)
    except Exception:  # noqa: BLE001
        return
    if not creds:
        return  # an empty answer while profiles exist is never believed (wrong database, wrong role)
    by_key = {key_for(o): o for o in creds}
    work_keys = {key_for(o) for o in work}
    wall = time.time()
    for name in folders:
        prof = os.path.join(root, name)
        org = by_key.get(name)
        if prof in procs or name in work_keys or name in STATE.launched_at or name in scripts or (org is not None and held(org)):
            continue
        if org is not None:
            newest = last.get(org)
            if newest is None:
                try:
                    newest = os.stat(prof).st_mtime
                except OSError:
                    continue
            if wall - float(newest) < RETENTION_DAYS * 86400:
                continue
        _delete_profile(prof, name)
        return


def _delete_profile(prof: str, key: str) -> None:
    import sys

    shutil.rmtree(prof, ignore_errors=True)
    try:
        os.remove(os.path.join(os.path.expanduser("~/mrm-bot"), f"session_{key}.txt"))
    except OSError:
        pass
    print(f"chrome profile {key} deleted (no saved login, or no Merimen job for {RETENTION_DAYS} days)", file=sys.stderr, flush=True)


def start_check(cfg, repo) -> str | None:
    """None, or why the worker must not start in auto mode: an org whose session sits on a static Chrome is not mapped to it (it
    would move to a new, empty profile by surprise)."""
    ports = sorted(set((cfg.accounts or {}).values()))
    if not ports:
        return None
    try:
        orgs = repo.orgs_on_ports(ports)
    except Exception as e:  # noqa: BLE001
        return f"cannot read worker_sessions ({type(e).__name__})"
    missing = [o for o in orgs if o not in (cfg.org_accounts or {})]
    if missing:
        return (f"WORKER_CHROME_AUTO=on: {len(missing)} org(s) use a static Chrome ({', '.join(map(str, ports))}) but are not in "
                "WORKER_ORG_ACCOUNTS: map them first (e.g. WORKER_ORG_ACCOUNTS=<org>:<account>)")
    return None


def chrome_gone(port_at_start: int | None, org_id: str) -> bool:
    """The org's Chrome is gone or was started again (a new port) since a script got its port."""
    if not port_at_start:
        return False
    return current().port(org_id) != port_at_start


def selftest(chrome_bin: str | None = None, *, base: str | None = None, launch=None, ps=_ps, version=_version,
             started_at=_started_at, close=None, wait=LAUNCH_LIMIT, sleep=time.sleep) -> int:
    """Rollout gate (plan #254): start a throw-away auto profile with the real launch command, prove it (process list + DevTools
    handshake), close it with Browser.close, check its main process is gone, delete the folder. 0 = all passed."""
    import tempfile

    from .chrome import chrome_argv

    root = base or tempfile.mkdtemp(prefix="chrome-selftest-")
    prof = profile_for(root, key_for(f"selftest-{os.getpid()}-{time.time()}"))
    os.makedirs(prof, mode=0o700, exist_ok=True)
    binary = chrome_bin or os.environ.get("CHROME_BIN") or "google-chrome"
    child = (launch or _spawn)(chrome_argv(binary, 0, prof))
    try:
        port = pid = None
        waited = 0.0
        while waited < wait:
            pid = running_profiles(ps).get(prof)
            port = prove(prof, pid, version=version, started_at=started_at)
            if port:
                break
            sleep(0.5)
            waited += 0.5
        if not port:
            print("selftest FAILED: the Chrome did not pass the ownership proof", flush=True)
            return 1
        print(f"selftest: proven on port {port} (pid {pid})", flush=True)
        close_chrome(port, pid, cdp_close=close, sleep=sleep)
        gone = 0.0
        while running_profiles(ps).get(prof) and gone < CLOSE_WAIT + 5:
            sleep(0.5)
            gone += 0.5
        if running_profiles(ps).get(prof):
            print("selftest FAILED: the Chrome is still running after Browser.close", flush=True)
            return 1
        print("selftest OK: started, proven, closed", flush=True)
        return 0
    finally:
        try:
            if child is not None and hasattr(child, "poll") and child.poll() is None:
                child.terminate()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(root if base is None else prof, ignore_errors=True)


def _spawn(argv: list[str], log: str | None = None):
    """A Chrome in its own session (stopping or restarting the worker never kills it), stdin closed, output to a log file."""
    from .chrome import chrome_env

    out = open(log, "ab") if log else subprocess.DEVNULL
    try:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True, env=chrome_env(os.environ))
    finally:
        if log:
            out.close()


def spawn_logged(argv: list[str]):
    """_spawn with the log next to the profile folder: <WORKER_STATE>/chrome/<key>.log."""
    prof = next((a.split("=", 1)[1] for a in argv if a.startswith("--user-data-dir=")), "")
    return _spawn(argv, prof + ".log" if prof else None)


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] == ["selftest"]:
        raise SystemExit(selftest(sys.argv[2] if len(sys.argv) > 2 else None))
    print("usage: python -m autopilot_worker.chrome_ports selftest [chrome binary]")
    raise SystemExit(2)
