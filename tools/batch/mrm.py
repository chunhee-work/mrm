#!/usr/bin/env python3
"""Shared helpers for batch scripts: run Merimen .mjs scripts from ~/mrm-bot, in parallel, and survive logouts.

- run(*args)            node <script> ... in ~/mrm-bot, returns stdout+stderr
- wait_login()          if Merimen is logged out: print ONE line asking the user to run relogin, then wait
                        (poll session_base.txt) until it changes and the login check says OK; returns when usable
- par(fn, items, n)     run fn(item) for many cases at once (PAR env, default 5)
- ids(path)             {PLATE: (cid, ext)} from an ids.txt (lines: PLATE cid ext)
"""
import os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

H = os.path.expanduser("~/mrm-bot")
LOGOUT = ("Not Logged", "Please login", "Session Timeout", "LOGGEDOUT")


def switched_off(name, env=None):
    """A switch that brings an older way of one step back (LANES, HEADSTART_EARLY, SETTLE_POLL): "0", "off" and "no" mean off, as for the switches of
    tools/step2 and of the worker. Until 2026-12-23 each of the three knew one of the words only: LANES=off changed nothing, and nobody was told."""
    return str((os.environ if env is None else env).get(name) or "").strip().lower() in ("0", "off", "no")


# 2026-11-06 user: one Chrome window per account. MRM_ACCOUNT=<TC0607|NVISSAC|YUSTRI|CHONGAIAI> makes every script of a batch
# run in THAT account's window (CDP from ~/mrm-bot/state/cdp_<ACCOUNT>) with THAT account's session file — never another account's.
ACCOUNTS = {"TC0607": ("session_base.txt", "http://127.0.0.1:9222"), "NVISSAC": ("session_nv.txt", "http://127.0.0.1:9223"),
            "YUSTRI": ("session_rw.txt", "http://127.0.0.1:9224"), "CHONGAIAI": ("session_aman.txt", "http://127.0.0.1:9225")}
# 2026-12-05 (plan #254, the website worker gives every user's Merimen account its own Chrome): the worker checks this marker before
# it starts such a Chrome. An account it made (`a` + 32 hex) has its own session file session_<account>.txt and must come with
# MRM_CDP; it never falls back to TC0607's file or window.
AUTO_ACCOUNTS = 1
_AUTO = re.compile(r"^a[0-9a-f]{32}$")
ACC = os.environ.get("MRM_ACCOUNT", "TC0607")
if os.environ.get("MRM_WORKER") == "1":
    if not os.environ.get("MRM_ACCOUNT"):
        sys.exit("mrm.py: MRM_WORKER=1 needs MRM_ACCOUNT (never guessed)")
    if ACC not in ACCOUNTS and not os.environ.get("MRM_CDP"):
        sys.exit(f"mrm.py: account {ACC} is not one of {', '.join(ACCOUNTS)} and has no MRM_CDP (never another account's window)")
if _AUTO.match(ACC) and not (os.environ.get("MRM_CDP") and os.environ.get("MRM_CDP_BROWSER")):
    # with or without MRM_WORKER (a run by hand too): a worker-made account never falls back to TC0607's file or window
    sys.exit(f"mrm.py: account {ACC} is a worker-made Chrome and needs MRM_CDP and MRM_CDP_BROWSER (its Chrome is never assumed)")
if ACC in ACCOUNTS:
    SESSF, CDP = ACCOUNTS[ACC]
elif os.environ.get("MRM_CDP") and (_AUTO.match(ACC) or os.environ.get("MRM_WORKER") == "1"):
    # an auto account, or any other account name the worker gives with its own Chrome: its own session file, never TC0607's
    SESSF, CDP = f"session_{ACC}.txt", os.environ["MRM_CDP"]
else:
    SESSF, CDP = ACCOUNTS["TC0607"]  # the owner's own runs, as before
# 2026-12-02 (owner: website worker moves to the mrm-bot Mac, next to the owner's own Chrome on 9222): MRM_CDP points this account's
# scripts at the worker's own Chrome window instead (e.g. http://127.0.0.1:9322), so the two never share a window or a login
CDP = os.environ.get("MRM_CDP") or CDP
# 2026-12-05 (review): that window has its own session file too. sync_session copies the window's newest session into SESSF before
# every script; with one shared file the worker's window and the owner's 9222 window kept overwriting each other's session, and a
# script could open the other window's session in its tab (an old session tested in a browser logs the newer one out)
# (an auto account or another worker-given name already has its own session_<account>.txt: no port added)
if ACC in ACCOUNTS and os.environ.get("MRM_CDP") and CDP != ACCOUNTS[ACC][1]:
    SESSF = f"{SESSF[:-4]}_{CDP.rsplit(':', 1)[-1].strip('/')}.txt"   # session_base.txt + :9322 -> session_base_9322.txt


def old_select_parts_copies():
    """Review rounds 22-23: the Select Parts node scripts in ~/mrm-bot that predate the wait-polling STOP / "at" contract (no
    PRESS_AS). apply_plan.py and add_missing.py run from a checkout but these from ~/mrm-bot; an old copy there would tick with the
    old double press and its STOP fix would only repeat the old code. A file that is absent is not judged."""
    old = [f for f in ("waitready.mjs", "tickall.mjs", "gonext.mjs")
           if os.path.exists(f"{H}/{f}") and "PRESS_AS" not in open(f"{H}/{f}", encoding="utf-8").read()]
    # PR 260 round 2: an installed folder (tickall.mjs there) without the read-back script (or applyall.mjs with APPLYALL on) would
    # stop every case as "Save not confirmed": the same check stop as an old copy, before anything is ticked
    if os.path.exists(f"{H}/tickall.mjs"):
        need = ["selcheck.mjs"] + (["applyall.mjs"] if os.environ.get("APPLYALL", "0").strip() in ("1", "on", "yes") else [])
        old += [f"{f} (missing)" for f in need if not os.path.exists(f"{H}/{f}")]
    return old


OLD_COPIES_FIX = ("run `bash tools/mrm-bot/sync.sh diff` (keep any hand fix in ~/mrm-bot: `collect` it first), then "
                  "`FORCE=1 bash tools/mrm-bot/sync.sh install`; nothing was ticked")


# plan #254: the browser id the worker proved for this account's own Chrome (/devtools/browser/<id>). An auto Chrome's port is the
# OS's to give again: if that Chrome went away and another account's Chrome now answers on the port, the run stops at once (exit 76,
# the worker puts the job back) and never copies or uses that other account's session.
BROWSER = os.environ.get("MRM_CDP_BROWSER") or ""
CHROME_CHANGED = 76


def same_chrome():
    if not BROWSER:
        return
    import json as _j, urllib.error as _e, urllib.request as _u
    gone = True  # fail closed: without proof that the same Chrome answers, no session is copied and no script runs
    for _ in range(5):  # a slow answer (a busy Chrome) is asked again; refused, another browser id or no answer at all stops the run
        try:
            ws = str(_j.load(_u.urlopen(CDP + "/json/version", timeout=5)).get("webSocketDebuggerUrl") or "")
        except _e.URLError as x:
            if isinstance(getattr(x, "reason", None), ConnectionRefusedError):
                break  # nothing listens on the port: the Chrome is gone
            time.sleep(2)
            continue
        except ConnectionRefusedError:
            break
        except Exception:
            time.sleep(2)
            continue
        m = re.match(r"^wss?://[^/]+(/devtools/browser/[^?#]+)$", ws)
        gone = not m or m.group(1) != BROWSER  # another Chrome answers on the port
        break
    if gone:
        print("CHROMECHANGED: this account's Chrome went away (the worker starts it again and goes on)", flush=True)
        os._exit(CHROME_CHANGED)  # every thread of the batch stops here, before any script touches the other Chrome


def acc_env():
    return {**os.environ, "SESSF": SESSF, "CDP": CDP}


GAP = float(os.environ.get("START_GAP", "0.5"))
# one start lock per Merimen ACCOUNT (owner 2026-12-06: no 25-min queue for 100 cases): the 0.5 s rule protects one account's login
# (2026-11-30: 6 starts in the same instant logged TC0607 out), so starts of the same account are spaced across every process and
# HOME of this macOS user (the worker on 9322 and the owner's hand runs on 9222 can both drive TC0607: /tmp is shared by both),
# while different accounts' Chromes start in parallel. One lock for the whole Mac mini capped it at 2 starts/s for every case.
_ACC_TAG = re.sub(r"[^A-Za-z0-9_-]", "_", ACC)[:64] or "x"
START_LOCK = os.environ.get("MRM_START_LOCK") or f"/tmp/mrm-start-{os.getuid()}-{_ACC_TAG}"
START_LOCK_HOME = os.environ.get("MRM_START_LOCK_HOME")   # the fallback lock; default: this user's own home folder (pwd), per account


def _stagger(clock=time.time, sleep=time.sleep):
    """2026-11-30 test: 6 scripts started in the SAME instant -> all failed and TC0607 was logged out; started 0.5 s apart,
    12 ran at once (14/14 OK, still logged in). Every node start of this Merimen account, across all processes and HOMEs of this
    user, waits until GAP s after the last start of the same account (file lock on START_LOCK); other accounts do not wait. worker/autopilot_worker/mac_run.py relies on this for the .mjs starts."""
    import fcntl
    # 0600, never through a link, and only a file of this user: /tmp is shared, a link or another user's file planted there must
    # not be written through or let someone else hold the lock. Else the same lock in this user's own home folder (pwd, not $HOME:
    # the worker's HOME differs), so starts stay spaced; only when neither opens does each start wait one full gap.
    import pwd
    fd = None
    for path in (START_LOCK, START_LOCK_HOME or os.path.join(pwd.getpwuid(os.getuid()).pw_dir, f".mrm-start-{_ACC_TAG}.lock")):
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        except OSError as ex:
            print(f"mrm.py: start lock {path} unusable ({ex.__class__.__name__})", file=sys.stderr)
            continue
        if os.fstat(fd).st_uid == os.getuid():
            break
        print(f"mrm.py: start lock {path} belongs to another user", file=sys.stderr)
        os.close(fd); fd = None
    if fd is None:
        sleep(GAP)
        return
    with os.fdopen(fd, "r+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            fh.seek(0); last = float(fh.read().strip() or 0)
            w = last + GAP - clock()
            if 0 < w <= GAP:   # a clock jumped back: never wait longer than one gap
                sleep(w)
            fh.seek(0); fh.truncate(); fh.write(repr(clock())); fh.flush()
        except ValueError:
            fh.seek(0); fh.truncate(); fh.write(repr(clock())); fh.flush()
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


TIMES = os.path.join(H, "state", "script_times.tsv")


def _log_time(a, secs, wait):
    """2026-12-22: one line per script (when, which run, script, plates or case id, seconds, seconds waited for its turn), so a slow step is found after a
    batch. Only plates and case ids are written, never another argument. A problem with the log never stops a run."""
    try:
        key = next((x for x in map(str, a[1:]) if re.fullmatch(r"\d{6,9}|[A-Z]{1,10}\d{1,5}[A-Z]{0,2}(,[A-Z]{1,10}\d{1,5}[A-Z]{0,2})*", x)), "-")
        with open(TIMES, "a") as f:
            f.write("\t".join((time.strftime("%Y-%m-%dT%H:%M:%S"), os.path.basename(sys.argv[0]) or "-", os.path.basename(str(a[0])), key[:80], f"{secs:.1f}", f"{wait:.1f}")) + "\n")
    except Exception:
        pass


# 2026-12-22 (measured): a script that connects to the shared Chrome waits there for every page of every other script that still has no answer from
# Merimen, and gives up after 30 s. It had no page yet, so it did nothing: started again is safe for every script, also for one that saves.
HELD = re.compile(r"connectOverCDP: Timeout")


def run(*a, timeout=900, env=None):
    a = [SESSF if x == "session_base.txt" else x for x in a]
    for left in (2, 1, 0):
        sync_session()  # checks same_chrome first   # a newer login in the window always wins over the saved file, before ANY script touches Merimen
        t0 = time.time(); _stagger(); t1 = time.time()   # never two Merimen scripts in the same instant (0.5 s apart)
        try:
            r = subprocess.run(["node", *a], capture_output=True, text=True, cwd=H, timeout=timeout, env={**acc_env(), **(env or {})})
        finally:
            _log_time(a, time.time() - t1, t1 - t0)
        if not left or not HELD.search(r.stderr):
            return r.stdout + r.stderr
        print(f"   {os.path.basename(str(a[0]))}: Chrome was held by a page without an answer, started again", flush=True)


def sync_session():
    """2026-11-06 (user: "you opened a new Merimen page and kicked my login out"): if the account's window shows a NEWER session than
    the saved file (the user logged in by hand), save the window's session FIRST, so a check never runs with an old session
    (testing an old session in the same browser logs the new one out)."""
    import json as _j, urllib.request as _u
    same_chrome()  # never copy a session out of a Chrome that is not this account's own
    try:
        tabs = _j.load(_u.urlopen(CDP + "/json/list", timeout=5))
    except Exception:
        return
    f = os.path.join(H, SESSF); cur = open(f).read().strip() if os.path.exists(f) else ""
    old = dict(kv.split("=", 1) for kv in cur.split("&") if "=" in kv)
    q = newest_session(tabs)
    if q and (q["CFID"], q["CFTOKEN"]) != (old.get("CFID"), old.get("CFTOKEN")):
        # 2026-12-02: swapped in whole (several cases' scripts sync at once after a re-login: a node script must never read half a file)
        tmp = f"{f}.{os.getpid()}.{threading.get_ident()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # a live Merimen session: only this user may read it
        with os.fdopen(fd, "w") as out:
            out.write("&".join(f"{k}={q[k]}" for k in ("CFID", "CFTOKEN", "USID", "RID") if k in q))
        os.replace(tmp, f)


def _logon_key(q):
    """lastlogon=dd/mm/yyyy HH:MM (URL-encoded) -> a sortable tuple; () when missing or unreadable."""
    import re
    from urllib.parse import unquote_plus
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2})", unquote_plus(q.get("lastlogon", "")))
    return tuple(int(m.group(i)) for i in (3, 2, 1, 4, 5)) if m else ()


def newest_session(tabs):
    """The query of the Merimen tab with the NEWEST login (its lastlogon), else the first tab with a session, as before. Speed test
    2026-12-02 08:26 MYT: the worker's re-login opens its own new tab, and the old logged-out tab (07:45 login) stayed open beside it;
    taking the first tab in Chrome's list could save the old session, so every script read the login page right after a good login."""
    best, best_key = None, None
    for t in tabs:
        u = t.get("url", "")
        if t.get("type") == "page" and "merimen" in u and "CFID=" in u and "?" in u:
            q = dict(kv.split("=", 1) for kv in u.split("?", 1)[1].split("&") if "=" in kv)
            if not (q.get("CFID") and q.get("CFTOKEN")):
                continue
            k = _logon_key(q)
            if best is None or k > best_key:
                best, best_key = q, k
    return best


def logged_in():
    # PASSIVE check first: the window's own tab + its own session, no new page, no saved file (never kicks a fresh login out)
    sync_session()
    _stagger()   # 2026-12-06: the login checks start node too (every apply_plan / finish / checkall starts with them)
    try:
        r = subprocess.run(["node", "chklogin_passive.mjs"], cwd=H, capture_output=True, text=True, timeout=60, env=acc_env()).stdout.strip()
    except subprocess.TimeoutExpired:   # review r7: a hung check is "not read", never a crash of the script that asked
        r = ""
    if r.endswith("OK") or r.endswith("LOGGEDOUT"):
        return r.endswith("OK")
    # 2026-12-22: no answer (no Merimen tab with a session, Chrome away) = not known. Opening a page to find out can log the user out (playbook 00).
    if os.environ.get("MRM_WORKER") != "1":
        return None
    # 2026-11-06: one Chrome window per account -> always test TC0607 (session_base) in its own window, never the newest other session
    said = False
    for _ in range(2):   # review r6: NOTLOADED / no answer = the page did not load, not a logout: read once more first
        _stagger()
        try:
            r = subprocess.run(["node", "chklogin.mjs"], cwd=H, capture_output=True, text=True, timeout=120, env=acc_env()).stdout.strip()
        except subprocess.TimeoutExpired:
            r = ""
        said = said or bool(r)
        if r.endswith("OK") or r.endswith("LOGGEDOUT"):
            break
    return r.endswith("OK") if said else None   # not one word: the checks never reached Chrome (held by a page without an answer): not known, no logout


def wait_login(start=False, unsure_ok=False):
    # 2026-12-06 Mac (ported 2026-12-11): start=True = the check at the top of a script. A parent script that checked less than 2 min ago
    # passes LOGIN_OK=<time> to its children (apply_plan -> finish -> checkall -> fillprices each checked again: ~2 s x 4 per case).
    # safe() after a logout in a script's output always checks for real (start=False); under MRM_WORKER that still ends the run (exit 75).
    if start:
        try:
            if time.time() - float(os.environ.get("LOGIN_OK", "0")) < 120:
                return
        except ValueError:
            pass
    # unsure_ok (2026-12-22): the same for a check that cannot tell (no Merimen tab with a session open): go on, every script says so itself when
    # Merimen is logged out. Only after a script SAID that is "not known" a reason to wait: else a run with a good login waited for ever.
    ok = logged_in()
    if ok is None and (start or unsure_ok):
        return
    if ok:
        os.environ["LOGIN_OK"] = str(time.time())
        return
    if os.environ.get("MRM_WORKER") == "1":
        # 2026-11-29 website worker: it logs in by itself; the run ends here (exit 75) and the worker logs in again and puts the job back
        print("LOGGEDOUT: Merimen logged out (the worker logs in again and goes on)", flush=True); sys.exit(75)
    f = os.path.join(H, SESSF)
    t0 = os.path.getmtime(f)
    _stagger()
    subprocess.run(["node", "ensuretab.mjs"], cwd=H, capture_output=True, timeout=120, env=acc_env())   # user 2026-10-30: a merimen.com.my page must be open BEFORE login
    print("LOGGEDOUT: please run  cd ~/mrm-bot && node relogin.mjs   (waiting, will continue by itself)", flush=True)
    # user 2026-11-04: "when you get stuck on the login, just send me a notification" -> flag file; tools/mrm-bot/login_watch.sh
    # (running in the background) exits on it and Claude sends a push notification. Also a Mac banner.
    nf = os.path.join(H, "state", "NEED_LOGIN"); os.makedirs(os.path.dirname(nf), exist_ok=True)
    open(nf, "w").write(time.strftime("%H:%M:%S"))
    subprocess.run(["osascript", "-e", 'display notification "Merimen logged out: cd ~/mrm-bot && node relogin.mjs" with title "MRM: please log in" sound name "Glass"'], capture_output=True)
    n = 0
    while True:
        time.sleep(10)
        n += 1
        # 2026-11-19: the user may log in straight in the window (session file unchanged) -> passive check every 60 s too
        new = os.path.getmtime(f) != t0
        ok = logged_in() if new or n % 6 == 0 else False
        if ok or (new and ok is None):   # None = no Merimen tab to read it from; the new session file says the login worked
            try: os.remove(nf)
            except OSError: pass
            os.environ["LOGIN_OK"] = str(time.time())
            print("login OK, continuing", flush=True)
            return


# scripts that only read Merimen: a page blip may still be read again inside one run under the website worker (MRM_WORKER=1)
READ_ONLY = {"rows.mjs", "chkorder.mjs", "wl.mjs", "listdocs_pdf.mjs", "listphotos.mjs", "vmodel.mjs", "selstate.mjs", "cmtread.mjs",
             "adjtotal.mjs", "esttotal.mjs", "emptycond.mjs", "selcat2.mjs", "miscread.mjs", "pinkchk.mjs", "chklogin.mjs",
             "chklogin_passive.mjs", "selcheck.mjs"}


def safe(*a, retries=2, timeout=900, env=None):
    """run a script; if the output shows a logout, wait for the user's relogin and run it again"""
    for _ in range(retries + 1):
        o = run(*a, timeout=timeout, env=env)
        said = any(x in o for x in LOGOUT)
        if not said and "reading 'value'" not in o:
            return o
        wait_login(unsure_ok=not said)   # under MRM_WORKER a logout ends the run here (exit 75)
        if os.environ.get("MRM_WORKER") == "1" and a and a[0] not in READ_ONLY:
            # 2026-11-29 website worker: never run a script again inside the same run (a create or an upload that broke after it
            # wrote would write twice); a put-back runs the whole phase again, with its worklist / PDF / photo checks first
            return o
    return o


def count_line(out):
    """chkorder.mjs: its "<PLATE> photos N plan N mismatch N" line, also when a warning (stderr) follows it; without one the last line."""
    L = (out or "").strip().splitlines()
    return ([l for l in L if " photos " in l] or L or [""])[-1]


def par(fn, items, n=None):
    n = int(n or os.environ.get("PAR", "5"))
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, items))


def ids(path):
    out = {}
    for l in open(path):
        p = l.split()
        if len(p) == 3:
            out[p[0]] = (p[1], p[2])
    return out


if __name__ == "__main__":
    print("login:", {True: "OK", False: "LOGGEDOUT"}.get(logged_in(), "NOT KNOWN (no Merimen tab)"))


# 2026-11-12 batch 11: closetabs.mjs at the end of one run closed the tabs of another run working at the same time
# (estfill "Target page closed" -> 'est []', 'manual []'). Every script that imports mrm registers itself; tabs are
# closed only when no other registered run is still alive.
_RUN = os.path.join(H, "state", "run")
os.makedirs(_RUN, exist_ok=True)
# 2026-12-05 (plan #254): the file holds "<account> <pid>", so the worker never closes an account's Chrome while its script runs
_pidf = os.path.join(_RUN, str(os.getpid()))
with open(_pidf + ".tmp", "w") as _f:
    _f.write(f"{ACC} {os.getpid()}")
os.replace(_pidf + ".tmp", _pidf)
# 2026-12-02 (the website worker starts several cases' scripts at once): the pid files above are checked BEFORE closetabs.mjs runs,
# so a run that starts while it runs lost its tabs. Every run also holds state/run.lock SHARED for its whole life (the kernel lets
# it go when the process ends); closetabs runs only with it held EXCLUSIVELY, and a run starting meanwhile waits those few seconds.
import fcntl as _fcntl
_RUNLOCK = open(os.path.join(H, "state", "run.lock"), "a")
_fcntl.flock(_RUNLOCK, _fcntl.LOCK_SH)


def close_tabs_if_alone():
    others = []
    for f in os.listdir(_RUN):
        if f == str(os.getpid()) or not f.isdigit():  # (a "<pid>.tmp" is another run writing its file right now)
            continue
        try:
            os.kill(int(f), 0); others.append(f)
        except (ValueError, ProcessLookupError, PermissionError):
            try: os.remove(os.path.join(_RUN, f))
            except OSError: pass
    try: os.remove(os.path.join(_RUN, str(os.getpid())))
    except OSError: pass
    if others:
        print("closetabs skipped: other runs still working:", ",".join(others)); return
    try:
        _fcntl.flock(_RUNLOCK, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
    except BlockingIOError:
        print("closetabs skipped: another run just started"); return
    try:
        safe("closetabs.mjs")
    finally:
        _fcntl.flock(_RUNLOCK, _fcntl.LOCK_UN)
