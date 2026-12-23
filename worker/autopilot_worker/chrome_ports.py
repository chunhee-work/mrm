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
WAIT_IDLE = 120.0  # another org waits for a free Chrome: an idle one is closed after this long instead of WORKER_CHROME_IDLE_MIN
LOG_MAX = 5 * 1024 * 1024  # bytes of one auto Chrome's log before it is started again
ALIVE_EVERY = 60.0  # a proven Chrome is asked /json/version again once this long has passed
DEAD_AFTER = 180.0  # a proven Chrome silent this long is stopped once nothing of its org uses it (the close sequence)
KILL_AFTER = 60.0  # a closed Chrome still running this long after Browser.close + SIGTERM is killed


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
    browsers: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))  # port (str) -> /devtools/browser/<id> (auto)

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

    def is_auto_key(self, key: str) -> bool:
        return self.on and key in self.auto

    def is_auto(self, org_id: str) -> bool:
        return self.on and self.org_accounts.get(org_id) in self.auto


def make_map(accounts: Mapping[str, int], org_accounts: Mapping[str, str], scripts: Mapping[str, str], auto=(), on=False,
             browsers: Mapping | None = None) -> PortMap:
    return PortMap(MappingProxyType(dict(accounts)), MappingProxyType(dict(org_accounts)), MappingProxyType({str(k): v for k, v in scripts.items()}),
                   frozenset(auto), bool(on), MappingProxyType({str(k): v for k, v in (browsers or {}).items()}))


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


def _ps() -> str | None:
    """The process list, or None when it could not be read (a list always holds at least ps itself)."""
    try:
        r = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True, timeout=10)
    except Exception:  # noqa: BLE001
        return None
    # a ps that failed part way may print a partial list: a running Chrome would look gone, so it counts as a failed ps
    return r.stdout if r.returncode == 0 and r.stdout.strip() else None


def running_profiles(ps: Callable[[], str | None] = _ps) -> dict[str, int]:
    return parse_ps(ps() or "")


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

    with urlopen(f"http://127.0.0.1:{int(port)}/json/version", timeout=5) as r:  # as patient as mrm.py's same_chrome
        return json.loads(r.read() or b"{}")


def same_browser(port: int, version=None) -> bool:
    """Right before a login is typed into an auto Chrome: the browser answering on the port is still the one proven for it (the
    OS may have given a freed port to another org's new Chrome since the map was made). A static port has no browser id: True."""
    pm = current()
    want = pm.browsers.get(str(int(port)))
    if not want:  # only a static port has no browser id; any other port is not typed into (fail closed)
        # switch off, or no map published yet (first tick: no auto Chrome is handed out before one): as today
        return not pm.on or not pm.accounts or any(int(p) == int(port) and k not in pm.auto for k, p in pm.accounts.items())
    try:
        ws = str(((version or _version)(port) or {}).get("webSocketDebuggerUrl") or "")
    except Exception:  # noqa: BLE001  (no answer: nothing is typed now)
        return False
    m = re.match(r"^wss?://[^/]+(/devtools/browser/[^?#]+)$", ws)
    return bool(m) and m.group(1) == want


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
    scripts_mailed: bool = False
    last_busy: dict = field(default_factory=dict)  # key -> monotonic time it last had work
    closing: dict = field(default_factory=dict)  # key -> (monotonic time Browser.close was sent, main pid, SIGTERM sent)
    stopping: dict = field(default_factory=dict)  # profile -> (pid, monotonic time SIGTERM was sent) for a Chrome stopped unproven
    scripts: frozenset = frozenset()  # keys with a live batch script, as of the last tick (verify_once types no login into them)
    proof: dict = field(default_factory=dict)  # profile -> (pid, DevToolsActivePort mtime, port, browser path) of its last proof
    unproven: dict = field(default_factory=dict)  # profile -> (pid, first time seen running without a proof)
    alive: dict = field(default_factory=dict)  # profile -> (pid, last time asked, first time without an answer or None)
    killed: dict = field(default_factory=dict)  # profile -> pid already counted as a failed start (never counted again)
    status: dict = field(default_factory=dict)  # org -> (status, detail) for an auto org without a proven Chrome
    deleted_at: float = 0.0
    blind_since: dict = field(default_factory=dict)  # "ps" / "work" -> monotonic time this run of failed reads began
    blind_mailed: set = field(default_factory=set)  # the kinds already mailed for the current run of failures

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


def live_script_keys() -> set[str]:
    """script_keys of the scripts' own run folder, read now (verify_once: a script may have started since the last tick)."""
    try:
        return script_keys(os.path.join(os.path.expanduser("~/mrm-bot"), "state", "run"))
    except Exception:  # noqa: BLE001  (not known: treated as live by the caller)
        return {"*"}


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
        if "python" in cmd.lower() and ("tools/batch/" in cmd or "tools/step2/" in cmd):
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


def send_close(port: int, _pid=None, browser: str | None = None) -> None:
    """The tick's idle close: Browser.close is only sent (a thread of its own, never waited for), so a wedged Chrome never holds
    up the main loop; SIGTERM and SIGKILL follow on later ticks from STATE.closing."""
    import threading

    def safe():
        try:
            _cdp_close(port, wait=False, browser=browser)
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=safe, name="chrome-close", daemon=True).start()


def _cdp_close(port: int, wait: bool = True, browser: str | None = None) -> None:
    """Browser.close in a thread of its own: the main thread may already run Playwright's sync API (page_provider), and a second
    sync_playwright() in the same thread raises. Waits at most 15 s."""
    def run():
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            # by the proven browser id when known: a Chrome that took over the port is never the one closed
            url = f"ws://127.0.0.1:{int(port)}{browser}" if browser else f"http://127.0.0.1:{int(port)}"
            b = pw.chromium.connect_over_cdp(url, timeout=10_000)
            try:
                b.new_browser_cdp_session().send("Browser.close")
            except Exception:  # noqa: BLE001  (the browser goes away while answering)
                pass

    def safe():
        try:
            run()
        except Exception:  # noqa: BLE001  (SIGTERM follows anyway)
            pass

    import threading

    if not wait:
        run()
        return
    t = threading.Thread(target=safe, name="chrome-close", daemon=True)
    t.start()
    t.join(15)


@dataclass
class Tick:
    """What refresh() decided this tick, for sync_sessions: the map to use; for auto orgs without a proven Chrome the session row
    to write instead of today's launch / inspect path; the auto orgs with a live batch script (no login is booked for them)."""

    pm: PortMap
    waiting: dict  # org -> (status, detail)
    scripts: frozenset = frozenset()


BLIND_MAIL_AFTER = 300.0  # seconds of failed process-list or work reads in a row before the host address is told


def _blind(kind: str, failed: bool, t: float, mail, why: str = "") -> None:
    """Plan #254 A: a failed `ps` or work query decides nothing that tick. One that keeps failing is logged when it starts and
    ends, and mailed once (host address only) after BLIND_MAIL_AFTER, so auto Chromes never stay stopped without anyone told."""
    if not failed:
        if STATE.blind_since.pop(kind, None) is not None:
            _note(f"auto Chrome: the {kind} read works again")
        STATE.blind_mailed.discard(kind)
        return
    if kind not in STATE.blind_since:
        STATE.blind_since[kind] = t
        _note(f"auto Chrome: the {kind} read failed{(' (' + why + ')') if why else ''}: nothing is started or closed until it works")
    if t - STATE.blind_since[kind] >= BLIND_MAIL_AFTER and kind not in STATE.blind_mailed and mail:
        STATE.blind_mailed.add(kind)
        try:
            mail(None, "blind")
        except Exception:  # noqa: BLE001
            pass


def _note(line: str) -> None:
    import sys

    print(line, file=sys.stderr, flush=True)


def _proof(prof: str, pid: int, *, version, started_at, t: float = 0.0) -> tuple[int, str] | None:
    """(port, browser path) of this profile's own Chrome. A proof is kept while the same main process runs and its
    DevToolsActivePort is unchanged (a Chrome keeps its port for its whole life): one slow DevTools answer never drops it. It is
    asked again every ALIVE_EVERY: another browser id drops the proof at once. No answer is only recorded (STATE.alive): refresh stops a
    Chrome silent for DEAD_AFTER once no script, step tab or running step of it is left (a failed start of its org)."""
    got = read_active_port(prof)
    if not got:
        STATE.proof.pop(prof, None)
        return None
    c = STATE.proof.get(prof)
    if c and c == (pid, got[2], got[0], got[1]):
        last = STATE.alive.get(prof)
        if last is None or last[0] != pid:
            STATE.alive[prof] = (pid, t, None)
            return got[0], got[1]
        if t - last[1] < ALIVE_EVERY:
            return got[0], got[1]
        try:
            ws = str((version(got[0]) or {}).get("webSocketDebuggerUrl") or "")
        except Exception:  # noqa: BLE001  (no answer this time)
            ws = ""
        if ws and not ws.endswith(got[1]):  # another browser answers on the port: this proof no longer holds
            STATE.proof.pop(prof, None)
            STATE.alive.pop(prof, None)
            return None
        STATE.alive[prof] = (pid, t, None if ws else (last[2] if last[2] is not None else t))
        return got[0], got[1]  # silence alone never drops the proof: the idle-close loop stops a silent Chrome once nothing uses it
    port = prove(prof, pid, version=version, started_at=started_at)
    if port and port == got[0]:
        STATE.proof[prof] = (pid, got[2], got[0], got[1])
        STATE.alive[prof] = (pid, t, None)
        return port, got[1]
    STATE.proof.pop(prof, None)
    return None


def refresh(cfg, repo, rows: list[dict], *, launch, now=time.monotonic, ps=_ps, version=_version, started_at=_started_at,
            step_tabs: set | None = None, run_dir: str | None = None, held=lambda _org: False, mail=None, close=None,
            cmdline=_cmdline, alive=None, supports=None, env=None, kill=os.kill, stepping=lambda _org: False) -> Tick:
    """One tick of auto mode (main thread, from sync_sessions). A DB error: no start, no close, no delete this tick; the map still
    shows the Chromes that are proven (that needs no DB). A process list that could not be read: the last map stays and nothing
    is started, closed or deleted (a running Chrome would look gone)."""
    from . import mac_run

    t = now()
    static = cfg.org_accounts or {}
    st = cfg.state_dir
    root = os.path.normpath(os.path.join(st, "chrome"))
    run_dir = run_dir if run_dir is not None else os.path.join(os.path.expanduser("~/mrm-bot"), "state", "run")
    text = ps()
    for key, child in list(STATE.children.items()):  # reap the Chromes this process started that have exited
        try:
            if child.poll() is not None:
                STATE.children.pop(key, None)
        except Exception:  # noqa: BLE001
            STATE.children.pop(key, None)
    try:
        work = repo.chrome_work()
        _blind("work", False, t, mail)
    except Exception as e:  # noqa: BLE001  (no start, close or delete this tick)
        work = None
        _blind("work", True, t, mail, type(e).__name__)
    _blind("ps", text is None, t, mail)
    orgs = sorted({r["org_id"] for r in rows if r.get("org_id")} | set(work or ()))
    orgs = [o for o in orgs if o not in static]
    keys = {o: key_for(o) for o in orgs}
    if text is None:  # ps failed: keep the last map, decide nothing
        pm = current(cfg)
        return Tick(pm, {o: STATE.status.get(o, ("waiting_chrome", "chrome_not_known")) for o in orgs if pm.port(o) is None},
                    frozenset(o for o, k in keys.items() if k in STATE.scripts))  # the last known live scripts still hold
    procs = parse_ps(text)
    mine = {p: pid for p, pid in procs.items() if os.path.dirname(p) == root}  # this state folder's auto Chromes, with or without an org
    org_of = {k: o for o, k in keys.items()}
    running: dict[str, int] = {}  # key -> proven port, every auto Chrome of this folder
    paths: dict[str, str] = {}
    for prof, pid in mine.items():
        got = _proof(prof, pid, version=version, started_at=started_at, t=t)
        if got:
            running[os.path.basename(prof)], paths[os.path.basename(prof)] = got
    for prof in list(STATE.proof):
        if prof not in mine:
            STATE.proof.pop(prof, None)
    for prof in list(STATE.alive):
        if prof not in mine:
            STATE.alive.pop(prof, None)
    proven = {k: p for k, p in running.items() if k in org_of and k not in STATE.closing  # a Chrome being closed is never handed out
              and profile_for(st, k) not in STATE.stopping}  # nor one that was sent SIGTERM
    ok_scripts = scripts_support_auto() if supports is None else supports
    if not ok_scripts:  # old batch scripts: no auto Chrome is handed out (an old mrm.py would use TC0607's session file)
        proven = {}
    pm = make_map({**(cfg.accounts or {}), **proven}, {**static, **keys},
                  {**mac_run.ACCOUNT_OF_PORT, **{str(p): k for k, p in proven.items()}}, auto=keys.values(), on=True,
                  browsers={str(p): paths[k] for k, p in proven.items()})
    publish(pm)
    scripts = script_keys(run_dir, cmdline=cmdline, alive=alive)
    STATE.scripts = frozenset(scripts)
    script_orgs = frozenset(o for o, k in keys.items() if k in scripts)
    if work is None:
        return Tick(pm, {o: STATE.status.get(o, ("waiting_chrome", "chrome_not_known")) for o in orgs if keys[o] not in proven},
                    script_orgs)
    if not ok_scripts and not STATE.warned:
        STATE.warned = True
        _note("auto Chrome off: the batch scripts in use do not support auto accounts (tools/batch/mrm.py has no AUTO_ACCOUNTS = 1)")
    # 1. starts that did not come up in time
    for key in [k for k in STATE.launched_at if k not in keys.values()]:  # its org left the list during the launch: step 1b stops it
        STATE.launched_at.pop(key, None)
    for org, key in keys.items():
        at = STATE.launched_at.get(key)
        if at is None:
            continue
        if key in running:
            STATE.launched_at.pop(key, None)
            STATE.fails.pop(key, None)
            STATE.retry_at.pop(key, None)
            STATE.mailed.discard(key)
            continue
        if t - at < LAUNCH_LIMIT:
            continue
        STATE.launched_at.pop(key, None)
        _failed_start(org, key, t, mail)
        pid = mine.get(profile_for(st, key))
        if pid:
            STATE.killed[profile_for(st, key)] = pid  # counted once: stopping it later (1b, after its script) counts nothing more
        if pid and key not in scripts:  # it runs but never answered: stopped, so it does not hold a slot for ever
            _signal(kill, pid, signal.SIGTERM)
            STATE.stopping[profile_for(st, key)] = (pid, t)
            STATE.unproven.pop(profile_for(st, key), None)
    # 1b. an auto Chrome that runs but does not prove itself (started by an earlier worker, wedged, or under another state folder,
    # which this worker never hands out): stopped after the same time, so it never holds a slot for ever. The host lock means no
    # other worker uses it. Never under a live script of its account
    for prof, pid in procs.items():
        key = os.path.basename(prof)
        stop = STATE.stopping.get(prof)
        if stop and stop[0] == pid and key not in STATE.closing:
            # SIGTERM sent: a wedged Chrome may ignore it, so SIGKILL follows (never under a live script), also when it has
            # answered since (it is never handed out again: see `proven`)
            if t - stop[1] >= KILL_AFTER and key not in scripts:
                _note(f"chrome {key} did not stop: killed")
                _signal(kill, pid, signal.SIGKILL)
                STATE.stopping.pop(prof, None)
                STATE.killed[prof] = pid
            continue
        if prof in mine and (key in running or key in STATE.launched_at or key in STATE.closing):  # a closing one has its own end
            STATE.unproven.pop(prof, None)
            continue
        first = STATE.unproven.get(prof)
        if not first or first[0] != pid:
            STATE.unproven[prof] = (pid, t)
            continue
        if t - first[1] >= LAUNCH_LIMIT and key not in scripts:
            _note(f"chrome {key} runs but does not answer{'' if prof in mine else ' (another state folder)'}: stopped")
            _signal(kill, pid, signal.SIGTERM)
            STATE.stopping[prof] = (pid, t)
            STATE.unproven.pop(prof, None)
            if prof in mine and key in org_of and STATE.killed.get(prof) != pid:  # a failed start of its org: backoff, mail
                _failed_start(org_of[key], key, t, mail)  # after 3 (once per process: a survivor of SIGKILL is not counted again)
    for prof in list(STATE.unproven):
        if prof not in procs:
            STATE.unproven.pop(prof, None)
    for prof, (pid, _t0) in list(STATE.stopping.items()):
        if procs.get(prof) != pid:
            STATE.stopping.pop(prof, None)
    for prof, pid in list(STATE.killed.items()):
        if procs.get(prof) != pid:
            STATE.killed.pop(prof, None)
    # 2. idle close, over EVERY auto Chrome of this folder (an org that stopped or left the list too): no work, no live script, no
    # step tab, no re-login hold, for the idle time. While another org that is not held waits for a free Chrome the idle time is
    # WAIT_IDLE, and a held org's queued work and hold no longer keep its Chrome (a running step of it still does)
    # a held org waiting for a slot shortens nobody's idle time, nor does an org whose work ended since the last tick
    # (nor one in start backoff, or held at chrome_starting by a live script of its own key: neither can use a freed Chrome)
    # while the batch scripts are too old no Chrome can start for anyone, so nobody waits for a freed one
    someone_waits = ok_scripts and any(not held(o) for o in STATE.wait_since if o in work and keys.get(o) not in proven
                                       and t >= STATE.retry_at.get(keys.get(o), 0.0) and keys.get(o) not in scripts)
    limit = WAIT_IDLE if someone_waits else idle_seconds(env)
    tabs = set(step_tabs or ())
    for key, port in running.items():
        org = org_of.get(key)
        quiet = STATE.alive.get(profile_for(st, key))
        # (its own running step covers its step tabs; a silent Chrome's tab list cannot be read, so it is not asked)
        if (quiet and quiet[2] is not None and t - quiet[2] >= DEAD_AFTER and key not in STATE.closing and key not in scripts
                and not (org is not None and stepping(org))):
            # wedged: no DevTools answer for DEAD_AFTER and nothing of its org uses it now. Stopped by the close sequence at once
            # (SIGTERM now, SIGKILL after KILL_AFTER), and a failed start of its org (backoff, mail after 3). Queued work does not
            # keep it: a silent Chrome cannot run that work anyway
            pid = mine.get(profile_for(st, key))
            STATE.closing[key] = (t - CLOSE_WAIT, pid, False)
            _note(f"chrome {key} has not answered for {int(DEAD_AFTER // 60)} min: stopped")
            if org is not None:
                _failed_start(org, key, t, mail)
            continue
        stuck = org is not None and held(org)  # the org is paused (a logout waits for its re-login, loop.paused_orgs): none of its jobs can be claimed now
        if someone_waits and stuck:  # its slot goes to an org that can work: its queued jobs cannot be claimed during the hold
            busy = key in scripts or _tabs_busy(port, tabs) or stepping(org)  # a step that runs (e.g. its planner) keeps it
        else:
            busy = ((org is not None and (org in work or stepping(org))) or key in scripts or _tabs_busy(port, tabs) or stuck)
            # (a running step keeps its Chrome even when the work query no longer counts it, e.g. consent turned off mid-step)
        if busy or key not in STATE.last_busy:
            STATE.last_busy[key] = t
            continue
        if t - STATE.last_busy[key] >= limit and key not in STATE.closing:
            pid = mine.get(profile_for(st, key))
            STATE.closing[key] = (t, pid, False)
            _note(f"chrome {key} idle for {int(limit // 60) or 1} min: closed")
            try:
                (close or (lambda p, i, b=paths.get(key): send_close(p, i, b)))(port, pid)
            except Exception:  # noqa: BLE001
                pass
    for key, (t0, pid, termed) in list(STATE.closing.items()):
        now_pid = mine.get(profile_for(st, key))
        if now_pid is None or now_pid != pid:
            STATE.closing.pop(key, None)
            STATE.last_busy.pop(key, None)
        elif t - t0 >= CLOSE_WAIT + KILL_AFTER:  # Browser.close and SIGTERM did not end it
            _note(f"chrome {key} did not close: killed")
            _signal(kill, pid, signal.SIGKILL)
            STATE.killed[profile_for(st, key)] = pid  # a survivor is stopped again later, never a second failed start
            STATE.closing.pop(key, None)
            STATE.last_busy.pop(key, None)  # a process that survives the kill starts a new idle time, never a close every tick
            for prof in [p for p in STATE.proof if os.path.basename(p) == key]:
                STATE.proof.pop(prof, None)  # and is proven again (handshake) before it is handed out
        elif not termed and t - t0 >= CLOSE_WAIT:  # Browser.close did not end it
            _signal(kill, pid, signal.SIGTERM)
            STATE.closing[key] = (t0, pid, True)
    for key in list(STATE.last_busy):
        if key not in running:
            STATE.last_busy.pop(key, None)
    if STATE.closing:  # a Chrome closed this tick leaves the map now: its port is the OS's to give to the Chrome started below
        shut = set(STATE.closing)
        proven = {k: p for k, p in proven.items() if k not in shut}
        pm = make_map({**(cfg.accounts or {}), **proven}, {**static, **keys},
                      {**mac_run.ACCOUNT_OF_PORT, **{str(p): k for k, p in proven.items()}}, auto=keys.values(), on=True,
                      browsers={str(p): paths[k] for k, p in proven.items()})
        publish(pm)
    # 3. starts: longest waiting first, then the oldest work, then org id. The count is every auto Chrome on this machine plus the
    # starts of this tick (a Chrome of another state folder or of an earlier worker counts too)
    slots = chrome_max(env) - len(procs)
    waiting: dict[str, tuple[str, str]] = {}
    for org in list(STATE.wait_since):
        if org not in work or keys.get(org) in proven:
            STATE.wait_since.pop(org, None)
    cand = [o for o in orgs if o in work and keys[o] not in proven]
    for org in sorted(cand, key=lambda o: (bool(held(o)), STATE.wait_since.get(o, float("inf")), str(work[o]), o)):  # held last
        key = keys[org]
        prof = profile_for(st, key)
        if not ok_scripts:
            if not STATE.scripts_mailed and mail:
                STATE.scripts_mailed = True
                try:
                    mail(org, "scripts")
                except Exception:  # noqa: BLE001
                    pass
            waiting[org] = ("waiting_chrome", "chrome_scripts_old")
            continue
        if prof in procs or key in STATE.launched_at or key in scripts:
            # starting, or not proven yet, or a script of it still runs (a Chrome is never started under a live script)
            waiting[org] = ("waiting_login", "chrome_starting")
            continue
        if t < STATE.retry_at.get(key, 0.0):
            waiting[org] = ("waiting_chrome", "chrome_start_failed")
            continue
        if slots <= 0:
            STATE.wait_since.setdefault(org, t)
            waiting[org] = ("waiting_chrome", "chrome_full")
            continue
        STATE.launched_at[key] = t
        STATE.wait_since.pop(org, None)
        slots -= 1
        try:
            os.makedirs(prof, mode=0o700, exist_ok=True)
            os.chmod(prof, 0o700)
            try:
                os.remove(os.path.join(prof, "DevToolsActivePort"))  # an old file must never be read as this start's port
            except FileNotFoundError:
                pass
            child = launch(_argv(cfg, prof))
        except Exception as e:  # noqa: BLE001  (a bad CHROME_BIN or a full disk: this org waits, every other org goes on)
            _note(f"chrome {key} could not be started ({type(e).__name__})")
            STATE.launched_at.pop(key, None)
            _failed_start(org, key, t, mail)
            waiting[org] = ("waiting_chrome", "chrome_start_failed")
            continue
        if child is not None and hasattr(child, "poll"):
            STATE.children[key] = child
        waiting[org] = ("waiting_login", "chrome_starting")
    for org in orgs:
        if keys[org] not in proven and org not in waiting:
            waiting[org] = ("idle", "no_work")
    STATE.status = dict(waiting)
    _cleanup(cfg, repo, mine, work, scripts, held)
    return Tick(pm, waiting, script_orgs)


def _failed_start(org: str, key: str, t: float, mail) -> None:
    n = STATE.fails.get(key, 0) + 1
    STATE.fails[key] = n
    STATE.retry_at[key] = t + BACKOFF[min(n, len(BACKOFF)) - 1]
    _note(f"chrome {key} did not start (try {n})")
    if n >= MAIL_AFTER and key not in STATE.mailed and mail:
        STATE.mailed.add(key)
        try:
            mail(org)
        except Exception:  # noqa: BLE001
            pass


def _signal(kill, pid, sig) -> None:
    try:
        kill(int(pid), sig)
    except (OSError, TypeError, ValueError):
        pass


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
    try:
        os.remove(prof + ".log")  # its Chrome's output (spawn_logged)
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


def selftest(chrome_bin: str | None = None, *, base: str | None = None, launch=None, ps=_ps, version=_version,
             started_at=_started_at, close=None, wait=LAUNCH_LIMIT, sleep=time.sleep) -> int:
    """Rollout gate (plan #254): start a throw-away auto profile with the real launch command, prove it (process list + DevTools
    handshake), close it with Browser.close, check its main process is gone, delete the folder. 0 = all passed."""
    import tempfile

    from .chrome import chrome_argv
    from .config import default_chrome

    root = base or tempfile.mkdtemp(prefix="chrome-selftest-")
    prof = profile_for(root, key_for(f"selftest-{os.getpid()}-{time.time()}"))
    os.makedirs(prof, mode=0o700, exist_ok=True)
    binary = chrome_bin or os.environ.get("CHROME_BIN") or default_chrome()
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
    try:
        if prof and os.path.getsize(prof + ".log") > LOG_MAX:  # a log is started again when it grows past LOG_MAX
            os.remove(prof + ".log")
    except OSError:
        pass
    return _spawn(argv, prof + ".log" if prof else None)


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] == ["selftest"]:
        raise SystemExit(selftest(sys.argv[2] if len(sys.argv) > 2 else None))
    print("usage: python -m autopilot_worker.chrome_ports selftest [chrome binary]")
    raise SystemExit(2)
