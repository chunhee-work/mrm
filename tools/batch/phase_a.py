#!/usr/bin/env python3
"""Speed-up 4: run Phase A for a whole batch with ONE command, after the step-1 agents wrote data/<PLATE>.json.

  python3 phase_a.py <batch_dir> [PLATE ...]          # real run
  TEST=1 python3 phase_a.py <batch_dir> [PLATE ...]   # test on cases that ALREADY exist (ids.txt): no create, report dry-run,
                                                      # skips uploads that are already there; nothing new is written

Steps (playbook 00 Phase A), every case in parallel inside each step; a case that fails stops only itself:
  1 model variant (pick_model.py; UNSURE/CLOSEST -> the closest option is used, never a stop; flagged in the report)   2 photo model in the background (photos.py model)
  3 create (Mac: one run fills, checks the workshop COID, sends)                   4 ids from the worklist
  5 Adjuster Report (+ pink-box check)    6 discount/labour rates + betterment    7 narratives (VERIFY)
  8 DOC upload (compress > 5 MB)          9 naming page build (publish = Claude, Artifact tool)    10 photo upload + chkorder
  11 car-model report table (playbook 09 format) -> <batch_dir>/car_model_report.md
Timing of every step is printed and written to <batch_dir>/phase_a_timing.json.
"""
import json, os, re, subprocess, sys, threading, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mrm import run, safe, count_line, wait_login, ids, par, switched_off, H, LOGOUT
from pick_model import closest_of_make, pick

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEST = os.environ.get("TEST") == "1"
WORKER = os.environ.get("MRM_WORKER") == "1"   # 2026-11-29 website worker: the Mac runs as before when this is not set
# 2026-12-11 (Mac 2026-12-06 two lanes, ported for the worker: web WUH1984 Phase A 215 s one step after the other). Lane 1 = Merimen
# report pages: 5 report -> 6 rates -> 12 catalogue + Step 2 head start (never before the rates are saved) -> 7 narratives (after the
# betterment was read). Lane 2 = 9 naming page -> 8 DOC upload -> 10 photo upload -> 11 car-model report. LANES=0 = one step after
# the other, as before. The worker reads the lines without a lane tag (mac_run's checks anchor on "^PLATE: ..."); every line goes out
# whole (_LaneOut), so the two lanes never cut into each other's lines.
LANES = not switched_off("LANES")
LANE_TAGS = not WORKER   # `L1| ` / `L2| ` in front of a lane's lines on the Mac only
# website worker, 2026-12-22 (owner: "try for 1 time only, if can't then just pass"): REDO=5,6,7 = the steps 1-4 as always (they find the case
# that is there and make none), then only these of 5, 6, 12, 7, 8, 10, once more, one after the other. The worker asks for it at once after a
# run whose lines say that such a step did not go through (mac_run.phase_a), then goes on with a note.
REDO = [x for x in os.environ.get("REDO", "").split(",") if x]
_TL = threading.local()   # .lane = "L1"/"L2" inside a lane thread, .step = the step it is in (for the error line)


class _LaneOut:
    """Two lanes print at once: every line goes out WHOLE (never half of one lane inside the other's), at once (a LOGGEDOUT line must
    not sit in a buffer). On the Mac a lane's line has `L1| ` / `L2| ` in front; blank lines of a lane are dropped."""
    def __init__(self, raw):
        self.raw, self.lock, self.buf = raw, threading.Lock(), {}

    def write(self, s):
        tag = getattr(_TL, "lane", None); k = tag or threading.get_ident()
        with self.lock:
            *lines, rest = (self.buf.pop(k, "") + s).split("\n")
            if rest: self.buf[k] = rest
            for l in lines:
                if tag and not l.strip(): continue
                self.raw.write(f"{tag}| {l}\n" if tag and LANE_TAGS else l + "\n")
            if lines: self.raw.flush()
        return len(s)

    def flush(self):
        with self.lock: self.raw.flush()

    def close_lanes(self):
        """the lanes are done: what is left without a line end goes out, the real stdout comes back"""
        with self.lock:
            for k, rest in self.buf.items(): self.raw.write(rest + "\n")
            self.buf.clear(); self.raw.flush()
        return self.raw

    def __getattr__(self, k):
        return getattr(self.raw, k)


def wl_rows(wl):
    """wl.mjs output -> {plate: {caseid: extid}} (in the worklist's order). A row is "<PLATE> <case number> <number>": the text of an error has lines
    of three words too ("page.goto: Page crashed", "at <file> {") and is never a row, or a worklist nobody read would count as read."""
    rows = {}
    for l in wl.splitlines():
        x = l.split()
        if len(x) == 3 and x[1].isdigit(): rows.setdefault(x[0], {})[x[1]] = x[2]
    return rows


def worklist():
    """(wl.mjs output, it is an answer) for the website worker. A page without a row says nothing by itself: it may be blank or still loading.
    wl.mjs says EMPTY only when the page is the worklist and its own list is empty (a firm with no open case, 2026-12-22: without this no
    case of such a firm could ever be created); it counts when a second read 8 s later says the same."""
    rows = lambda o: bool(wl_rows(o))
    o = safe("wl.mjs") or ""
    if rows(o) or not o.strip().startswith("EMPTY"): return o, rows(o)
    time.sleep(8); o = safe("wl.mjs") or ""
    return o, rows(o) or o.strip().startswith("EMPTY")


def new_ids_mac(plates, b, I, wl, read, never=()):
    """Step 4 on the Mac: {plate: (caseid, extid)} of the case this batch made. `wl` = the worklist read just now, `read` = read it again.
    ids.txt wins; else the ONE case of the plate that is new since its first create try (create_before_<P>.json).
    2026-12-22: the create script ends ~25 s earlier than before, and a case just made shows in the worklist a few seconds late: a plate
    that was submitted and is not there yet is looked for again, 5 times 3 s apart. An older open case of the plate is never taken."""
    stopped = set()
    for n in range(6):
        if n:
            time.sleep(3); wl = read()
        R, wait = wl_rows(wl), []
        for p in [p for p in plates if p not in I and p not in stopped]:
            try:
                with open(os.path.join(b, f"create_before_{p}.json")) as f: before = set(json.load(f))
            except (OSError, ValueError):   # no record (TEST, an old batch folder): the old way: the plate's last row; `never` = plates it must not be done for
                if R.get(p) and p not in never: I[p] = list(R[p].items())[-1]
                continue
            new = [c for c in R.get(p, {}) if c not in before]
            mine = (MADE.get(p) or ("",))[0]   # the number the create named: that case and no other, however many are new
            if mine and not foreign(p, mine, R):
                if mine not in new: wait.append(p); continue
                more = [c for c in new if c != mine]; new = [mine]
                if more: print(f"   {p}: case {mine} is this batch's (the create named it); also new in the worklist: {', '.join(more)}")
            if len(new) == 1:
                I[p] = (new[0], R[p][new[0]])
            elif new:
                stopped.add(p); print(f"   STOP: {p} {len(new)} new open cases since the create ({', '.join(new)}): check by hand (playbook 02)")
            else: wait.append(p)
        if not wait: break
        if not n: print(f"   not in the worklist yet, looking again: {', '.join(wait)}", flush=True)
    return I


def unsure(lines):
    """{plate: last words of the create script} for a plate whose Next may have gone out with no known result. Not a form Merimen rejected
    (MSG=..., still on dsp_clmreg: no case) and not a case number. A case without an Adjuster is NOT in the worklist, so phase_a cannot see
    it: s4 stops the plate instead of only "create failed?" (a re-run would make a second case)."""
    U = {}
    for l in lines:
        m = re.match(r"\s*(\S+?): ", l)
        if not m or (" => " not in l and ": ERR " not in l): continue
        U.pop(m.group(1), None)
        rejected = "dsp_clmreg" in l and "MSG=" in l and "MSG=[]" not in l and "DUPCONFIRM" not in l
        if (": ERR " in l or "caseid=?" in l) and not rejected: U[m.group(1)] = l.split(": ", 1)[1].strip()[-140:]
    return U


WORKSHOPS = {"Sinar": "29709", "Extreme": "72619", "Lee Kean Hin": "70382", "Vp Airbresh": "22209"}   # the owner's four workshops: the COID the form must hold (playbook 02)


def wanted(case):
    """the COID the create form must hold for this case's workshop; None = not one of the four: then only "a repairer was chosen" is checked"""
    return next((v for k, v in WORKSHOPS.items() if k in (case.get("workshopMatch") or "")), None)


def mac_unsure(p, why):
    """Mac: create_unsure_<P> = the next run of this batch never sends the plate's form again by itself (step 3)"""
    with open(os.path.join(sys.argv[1], f"create_unsure_{p}"), "w") as f: f.write(why + "\n")


def mac_known(p):
    """Mac: it is known what became of the plate's create (its numbers are in ids.txt, or no case was made): both marks go"""
    for f in (os.path.join(sys.argv[1], f"create_unsure_{p}"), _next(p)):
        try: os.remove(f)
        except OSError: pass


GO_MARK = "(WK||GO)&&process.env.BATCH_DIR"   # in createpar2_sinar.mjs since 2026-12-23: it writes create_next_<P> on the Mac too


def create_go(todo, cf, want, started=False):
    """Step 3 on the Mac: ONE run of createpar2_sinar.mjs (word "go") fills every form, compares every workshop with the COID asked for
    (`want`) and only then sends them. -> (result lines, {plate: why} for a form that went out and has no result line, [plates never sent]).
    Before 2026-12-22 every form was filled twice (dry run, then submit), and safe() repeated the whole submit for ALL plates when one line
    held a logout text: a plate already created could be created again. The script now says for each plate what happened:
      <P> SENDING = Next is pressed now, a case may exist | <P>: ... => ... caseid= = Merimen's answer | <P>: ERR = an error after it went out
      <P>: NOTSENT = nothing of it was sent. Only such a plate, or one with no line at all, is tried again, once.
    A wrong workshop stops the whole batch as long as no form went out (`started` = cases of this batch are made already)."""
    left, res, uns, stop = list(todo), [], {}, {}
    try:
        with open(os.path.join(H, "createpar2_sinar.mjs"), encoding="utf-8") as f: marks = GO_MARK in f.read()
    except OSError: marks = True   # not there: node says so below
    if not marks:   # it knows "go", so nothing below would notice: a run cut off after Next would leave no trace and be sent again
        print("   STOP: createpar2_sinar.mjs in ~/mrm-bot is an old copy (it leaves no mark before it presses Next), nothing was submitted: FORCE=1 bash tools/mrm-bot/sync.sh install"); sys.exit(1)
    for n in (1, 2):
        cut = False
        try:
            o = run("createpar2_sinar.mjs", ",".join(left), "session_base.txt", cf, "go", json.dumps({p: want[p] for p in left if want.get(p)}), timeout=2400,
                    env={"BATCH_DIR": os.path.abspath(sys.argv[1])})   # it writes create_next_<P> there the moment before it presses Next
        except subprocess.TimeoutExpired as e:   # cut off: what the script had printed by then still counts
            cut = True; o = e.stdout or ""; o = o.decode("utf-8", "replace") if isinstance(o, bytes) else o
        L = [l.strip() for l in o.splitlines()]; tail = o.strip()[-120:]
        got = {p: [l[len(p) + 2:] for l in L if l.startswith(p + ": ") and not l.startswith(p + ": WAIT ")] for p in left}
        sent = {p for p in left if p + " SENDING" in L}; started = started or bool(sent)
        if not cut and (any(g.startswith("ERR ") for p in left if p not in sent for g in got[p])
                        or not sent and not any(got.values()) and any(" FILL " in l for l in L)):
            print('   STOP: createpar2_sinar.mjs in ~/mrm-bot is an old copy (it does not know "go", it only filled the forms), nothing was submitted: FORCE=1 bash tools/mrm-bot/sync.sh install'); sys.exit(1)
        res += [l for l in L if any(l.startswith(p + ": ") for p in left)]
        for p in left:
            if p in sent:
                if not got[p]: uns[p] = "the form went out, then no result line: " + tail
            elif not got[p]: stop[p] = "no line from the script: " + tail
            elif got[p][-1].startswith("NOTSENT "): stop[p] = got[p][-1][8:]
        wrong = [f"{p}: {w}" for p, w in stop.items() if w.startswith("workshop not matched")]
        if wrong and not started:
            print("   STOP: workshop not matched ->", wrong); sys.exit(1)
        left = [p for p in left if p in stop and not stop[p].startswith("workshop not matched")]
        if not left or n == 2: break
        if any(x in o for x in LOGOUT): wait_login()
        print("   create again (nothing was sent for it):", ", ".join(left), flush=True)
        for p in left: del stop[p]
    for p, w in stop.items(): print(f"   STOP: {p} not created, nothing was sent: {w}")
    return res, uns, [p for p in todo if p in stop]


def _mark(p):
    return os.path.join(sys.argv[1], f"create_submitted_{p}")


def _next(p):
    return os.path.join(sys.argv[1], f"create_next_{p}")


def put(path, text):
    """The file whole or not at all. On a full disk this raises and what was there stays: open(path, "w") empties the file first, and an empty
    create mark read as "nothing was ever submitted" (review 2026-12-23)."""
    try:
        with open(path + ".tmp", "w") as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(path + ".tmp", path)
    except OSError:
        try: os.remove(path + ".tmp")   # half a report holds a customer's details: never left behind
        except OSError: pass
        raise


def read_mark(path):
    """create_submitted_<P> as a dict. {} = there is none, or nobody can read it. (An old one is only the list "before".)"""
    try:
        with open(path) as f: m = json.load(f)
    except (OSError, ValueError): return {}
    return m if isinstance(m, dict) else {"before": m} if isinstance(m, list) else {}


def next_pressed(p):
    """createpar2_sinar.mjs leaves this file the moment before it presses Next on the create form. With it and no known result, the
    case may exist in Merimen. Without it the run was cut off while the form was being filled: nothing was sent, so submitting
    again is safe. (The Mac takes it away once the result is known: mac_known.)"""
    return os.path.exists(_next(p))


ACCOUNT = os.environ.get("MRM_ACCOUNT", "")
OPEN_DAYS = 3   # how long another batch's submit with no known result and no visible case still holds the plate back


def _others(p):
    """(folder, its create_submitted_<P> as read_mark gives it, seconds since Next was pressed there or None) of every other website case's
    batch in the same root folder that works for this Merimen account (a mark that names another account is another worklist: never looked at)."""
    root = os.path.dirname(os.path.abspath(sys.argv[1])); own = os.path.basename(os.path.abspath(sys.argv[1]))
    for d in os.listdir(root):
        if d == own or not os.path.isdir(os.path.join(root, d)): continue
        o = read_mark(os.path.join(root, d, f"create_submitted_{p}"))
        if o.get("acc") and ACCOUNT and o["acc"] != ACCOUNT: continue
        try: age = time.time() - os.path.getmtime(os.path.join(root, d, f"create_next_{p}"))
        except OSError: age = None
        yield d, o, age


def released(p):
    """The open cases of the plate that a person on our side compared with this one: another accident of the car (another at-fault car). Their
    numbers stand in create_ok_<P> in this case's batch folder (worker/README.md); they no longer hold this case back."""
    try:
        with open(os.path.join(sys.argv[1], f"create_ok_{p}")) as f: return set(re.findall(r"\d+", f.read()))
    except OSError: return set()


def older_cases(p, rows):
    """The plate's open cases that no website case made: somebody made them by hand, or this disk does not know them any more. One of them may be
    this very claim, and a second case in Merimen cannot be undone (owner 2026-12-15: a case is not created while one of the car is open)."""
    return [c for c in rows.get(p, {}) if c not in released(p)]


def sibling_cases(p, rows):
    """{case id: batch folder} of the plate's worklist rows that another website case's batch (same root folder) made, but for the ones a person
    on our side released."""
    root = os.path.dirname(os.path.abspath(sys.argv[1])); out = {}
    for d, o, age in _others(p):
        try: got = {c for q, (c, _) in ids(os.path.join(root, d, "ids.txt")).items() if q == p}
        except (OSError, ValueError): got = set()
        if o.get("made"):
            # made, but the worklist does not show it, and it never did (its second number was not known: no ids.txt line; or it had no
            # Adjuster yet when its batch went on: "hidden"): held like an unknown result
            if age is not None and age < OPEN_DAYS * 86400 and (not got or o.get("hidden")) and o["made"] not in rows.get(p, {}): out["?"] = d
            got.add(o["made"])
        elif age is not None and (o or not got):
            # that batch pressed Next and its result is not known: a row new since its submit is its case. With no such row its
            # case may still be on the way, or sit in Merimen without an adjuster ("?"): the plate is held back for OPEN_DAYS,
            # not for ever (a case that was dealt with by hand or deleted must not block the car's next claim). A mark nobody can
            # read does not say which rows are new, so it is "?" too, unless ids.txt has that batch's case
            fresh = {c for c in rows.get(p, {}) if c not in set(o.get("before") or [])} if o else set()
            out.update({c: d for c in (fresh or ({"?"} if age < OPEN_DAYS * 86400 else set()))})
        out.update({c: d for c in got if c in rows.get(p, {})})
    ok = released(p)
    return {c: d for c, d in out.items() if c not in ok}


def creates_now(new):
    """s3 will submit the plate in this run: no submit of this batch may have made a case (none went out, or the one that
    did stopped before Next was pressed). `new` = new_rows(p, rows)."""
    return new is None


def new_rows(p, rows):
    """This batch's case of the plate: [the case id the submit printed] when it printed one, else the plate's case ids that are new
    since the submit (a run cut off before it printed), or None when no submit of this batch may have made one: Next was never pressed, so a
    row that is new all the same is somebody else's case. Next was pressed and the mark is gone or cannot be read: [], for nobody knows
    which rows are new. The plate is not submitted again (creates_now) and not guessed."""
    m = read_mark(_mark(p))
    if m.get("made"): return [m["made"]]
    if not next_pressed(p): return None
    if not isinstance(m.get("before"), list): return []
    before = set(m["before"])
    # another website case's batch (same root folder) owns its case ids: never one of ours. A batch there that also submitted this
    # plate with no known result makes a new row ambiguous ("?" -> two rows -> a person checks)
    root = os.path.dirname(os.path.abspath(sys.argv[1])); others, open_ = set(), False
    for d, o, age in _others(p):
        try: theirs = ids(os.path.join(root, d, "ids.txt"))
        except (OSError, ValueError): theirs = {}
        others |= {c for c, _ in theirs.values()}
        if o.get("made"): others.add(o["made"])
        elif age is not None and (o or p not in theirs): open_ = True   # it pressed Next: without that nothing of it went out, no case of it can show
    new = [c for c in rows.get(p, {}) if c not in before and c not in others]
    return new + ["?"] if new and open_ else new


def foreign(p, made, rows):
    """whose case `made` is when it is not this submit's (else None). The create reads the number from the page Merimen shows after it, so a
    page that is a list would give somebody else's: `rows` (the worklist) holding it under another plate says so. A plate the list writes a
    little differently (one is the beginning of the other) is the same car."""
    return next((q for q, r in rows.items() if made in r and not q.startswith(p) and not p.startswith(q)), None)


def forget(p, made, whose):
    """the mark drops a number that is not this case's: the result counts as not known (only a new row of the plate settles it) and s4 says why"""
    m = read_mark(_mark(p))
    if m: put(_mark(p), json.dumps({k: v for k, v in m.items() if k not in ("made", "ext")}))
    CREATE_NOTE[p] = f"the page after Next named case {made}, which is {whose}"


def submit_result(p, lines, rows=None):
    """After the submit (and its retry): the printed case id (and ext id) -> kept in the mark; every try rejected by Merimen (still the
    form, with a message) -> the mark is removed, so a case of the plate that appears later is never taken as this batch's.
    `rows` = the worklist from BEFORE the submit: a case that was in it is not the one this submit made."""
    mine = _mine(p, lines); made = printed(p, lines)
    if any("DUPCONFIRM" in l for l in mine) and (m := read_mark(_mark(p))): put(_mark(p), json.dumps({**m, "dup": 1}))   # s4 says it, in every run
    if made and any(made[0] in r for r in (rows or {}).values()):
        forget(p, made[0], "an older one of this plate" if made[0] in rows.get(p, {}) else f"the one of {foreign(p, made[0], rows) or 'another plate'}")
    elif made:
        put(_mark(p), json.dumps({**read_mark(_mark(p)), "made": made[0], "ext": made[1]}))
    elif not_pressed(p, lines) and not os.path.exists(_next(p)):
        # review r26: refused before Next on its last try, so nothing went out: the marks go, and a case of the plate made later
        # (by hand, or the car's next claim) is never taken as this batch's. create_next_ first: alone it says "a case may exist"
        for f in (_next(p), _mark(p)):
            try: os.remove(f)
            except OSError: pass
    elif mine and all("caseid=?" in l and "MSG=" in l and "MSG=[]" not in l and "DUPCONFIRM" not in l and "dsp_clmreg" in l for l in mine) \
            and not err_maybe_sent(p, lines):   # a try that ended in ERR may have saved
        for f in (_next(p), _mark(p)):
            try: os.remove(f)
            except OSError: pass
NOT_SENT = set()   # Mac: plates whose form never went out in this run (create_go): s4 does not wait for them in the worklist
UNSURE = {}        # Mac: plate -> what the create script said last when nobody knows whether a case was made (unsure(), s3 -> s4)
MADE = {}          # Mac: plate -> (case id, ext id or None) the create printed (s3 -> s4; the website worker keeps them in create_submitted_<P>)


def printed(p, lines):
    """(case id, ext id or None) of the plate's first result line that names a case; None = no line does"""
    return next((m.groups() for l in _mine(p, lines) for m in [re.search(r"caseid=(\d+)(?: extid=(\d+))?", l)] if m), None)


# Owner 2026-12-10 (Mac b16 TBG379 / TBW2429, Zurich General Takaful): Merimen answers the create "must have Handling Insurer indicated"
# when its insurer policy enquiry ("Contacting ZURICH for policy enquiries") is still running as Next is pressed. The form stays on
# dsp_clmreg, NO case is made, and a later submit makes exactly one. So the worker submits again after 20 s, automatically, until it
# goes through, at most CREATE_TRIES tries in all (a safety cap: a broken insurer service never loops for ever). Only this answer is
# retried; any other message keeps the stop. Before each new submit the worklist is read (no case of the plate new since the first
# submit, no other website case of the plate), and the create_submitted_<P> mark keeps the first "before" list.
HANDLING_INSURER = re.compile(r"must have Handling Insurer indicated", re.I)
CREATE_TRIES = 5
CREATE_WAIT_S = 20


def _mine(p, lines):
    return [l for l in lines if " => " in l and re.match(rf"\s*{re.escape(p)}:?\s", l)]


def not_pressed(p, lines):
    """review r26: the plate's LAST line is createpar2's own refusal before Next ("ERR … Next not pressed"): nothing of it was sent."""
    mine = [l for l in lines if re.match(rf"\s*{re.escape(p)}:*\s", l)]
    return bool(mine) and re.match(rf"\s*{re.escape(p)}:+\s*ERR .*Next not pressed", mine[-1]) is not None


def err_maybe_sent(p, lines):
    """review r27: a try of the plate ended in ERR after Next may have been pressed (it may have saved). createpar2's own refusal
    before Next ("ERR … Next not pressed") sent nothing, so it never counts."""
    return any(re.match(rf"\s*{re.escape(p)}:+\s*ERR", l) and "Next not pressed" not in l for l in lines)


def form_refused(l):
    """A create line where Merimen answered the form with a message and stayed on it (no duplicate-warning page): no case was made."""
    return "caseid=?" in l and "MSG=" in l and "MSG=[]" not in l and "DUPCONFIRM" not in l and "dsp_clmreg" in l


def handling_insurer_refused(p, lines):
    """This try of the plate came back "must have Handling Insurer indicated": every result line of the plate is that refusal and no
    line of it ended in ERR (a try that ended in ERR may have saved)."""
    mine = _mine(p, lines)
    return bool(mine) and all(form_refused(l) and HANDLING_INSURER.search(l.split("MSG=", 1)[1]) for l in mine) \
        and not err_maybe_sent(p, lines)


def retry_handling_insurer(todo, out, submit, read_wl, sleep=time.sleep, tries=CREATE_TRIES, sent=None):
    """Website worker: submits the plates whose create Merimen refused with "must have Handling Insurer indicated" again, CREATE_WAIT_S
    apart, until they go through or `tries` tries were made. `submit(plates)` -> the createpar2 output of one submit, `read_wl()` ->
    worklist(). Returns (the lines of every try, {plate: tries made})."""
    lines = out.splitlines(); n = {p: (sent or {}).get(p, 1) for p in todo}   # review r27: the at-once resubmit counts as a try
    wait = [p for p in todo if handling_insurer_refused(p, lines)]
    while True:
        wait = [p for p in wait if n[p] < tries]
        if not wait:
            break
        sleep(CREATE_WAIT_S)
        wl, read = read_wl()
        if not read:   # no worklist, no proof that no case was made: no new submit
            print(f"   {', '.join(wait)}: not submitted again: the worklist could not be read", flush=True); break
        rows = wl_rows(wl); go = []
        for p in wait:
            new = new_rows(p, rows)
            if new:   # a case of the plate showed up since the first submit: never a second submit (s4 takes it or stops)
                print(f"   {p}: not submitted again: the worklist shows a new case of this plate ({', '.join(new)})", flush=True); continue
            sib = sibling_cases(p, rows)
            if sib:
                print(f"   {p}: not submitted again: another website case of this plate ({', '.join(f'{c} ({d})' for c, d in sib.items())})", flush=True); continue
            go.append(p)
        if not go:
            break
        for p in go:
            try: os.remove(_next(p))   # this submit has not pressed Next yet
            except OSError: pass
        print(f"   create again after {CREATE_WAIT_S} s (Merimen: must have Handling Insurer indicated): {', '.join(f'{p} try {n[p] + 1} of {tries}' for p in go)}", flush=True)
        o = submit(go) or ""
        lines += o.splitlines()
        print("\n".join("   " + l for l in o.splitlines() if "=>" in l), flush=True)
        for p in go: n[p] += 1
        wait = [p for p in go if handling_insurer_refused(p, o.splitlines())]
    return lines, n


def create_stops(todo, lines, n):
    """Website worker: the STOP line of every plate whose LAST try Merimen refused with a message (no case made)."""
    out = []
    for p in todo:
        mine = _mine(p, lines)
        last = [l for l in lines if re.match(rf"\s*{re.escape(p)}:*\s", l)]
        if last and re.match(rf"\s*{re.escape(p)}:+\s*ERR", last[-1]):   # review r26: a later try ended in ERR: s4 says that one
            continue
        if mine and form_refused(mine[-1]):
            msg = mine[-1].split("MSG=", 1)[1].split(" => ")[0][:200]
            out.append(f"   STOP: {p} not created: Merimen did not accept the form: {msg}" + (f" ({n[p]} tries)" if n.get(p, 1) > 1 else ""))   # review r28: n counts tries (an at-once resubmit too)
    return out


T = {}
CREATE_NOTE = {}   # plate -> why this run's submit shows no case (s3 fills it, s4 prints it when the case is not in the worklist)


DOC_NAMES = ((r"\bGERAN|\bRC\b|OWNERSHIP", "RC"), (r"JPJ|SEARCH|\bTP\s*INS", "JPJ SEARCH"), (r"POLICY|\bINS\b|\bINSURAN", "INS"),
             (r"\bP\.?\s*REPORT|POLICE|POLIS|LAPORAN|KEPUTUSAN", "P.REPORT"))


def doc_name(f):
    """The Document Name (FDESC) of a PDF of the case, by what it is (playbook 06 "Documents"), read from its file name; DOC = one bundle, or not known.
    The third party's insurance comes before the client's own (TP INS), and "polis insurans" is a policy, not the police. "_" stands between words."""
    return next((n for rx, n in DOC_NAMES if re.search(rx, f.replace("_", " "), re.I)), "DOC")


def docs_missing(files, n, rows, lost=(), say=False):
    """Which of the case's PDFs Merimen's list lacks -> [files]. n = its PDF rows, rows = their texts, lost = the file names an upload run did not
    see land. Judged name by name: no row of a name = all its files; fewer rows than files (two DOC, one row) = the lost ones when they are
    exactly as many as are short, else it is not known which: none. A row under a name that is none of ours can be any of them, and so can a
    name that is there twice: [] = send nothing (a duplicate is worse than a gap; the case carries on with a note).
    say = only for that note: a name without a row is named although another one is there twice (three rows for three files, one is missing)."""
    if n == 0:
        return list(files)
    def says(row, word):   # whole words: AAA1_DOC is not AAA1_DOC_2
        return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", row, re.I)
    out, known = [], 0
    for name in dict.fromkeys(f["fdesc"] for f in files):
        mine = [f for f in files if f["fdesc"] == name]
        stems = [os.path.splitext(os.path.basename(f["path"]))[0] for f in mine]
        have = sum(1 for r in rows if any(says(r, w) for w in (name, *stems))); known += have
        gone = [f for f in mine if os.path.basename(f["path"]) in lost]
        out += mine if not have else gone if len(gone) == len(mine) - have else []
    return out if known == n and (say or len(out) <= len(files) - n) else []


def step(name):
    def deco(fn):
        def w(*a, **k):
            _TL.step = name
            t0 = time.time(); print(f"\n== {name}", flush=True)
            # inside a lane the time line names its step (the other lane's lines may stand in between)
            r = fn(*a, **k); T[name] = round(time.time() - t0, 1); print(f"   ({T[name]} s)" + (f"   <- {name}" if getattr(_TL, "lane", None) else ""), flush=True); return r
        return w
    return deco


def run_lanes(s5, s6, s9, s12, headstart, s7, s8, s10, s11):
    """Phase A's two lanes (see LANES). Order rules kept: 12 (catalogue page) only after 6 (rates saved) and 9 (final names); 7
    (narratives) after 6 (betterment read). A lane that fails or exits (wait_login's exit 75 under the worker) lets the other lane
    finish, then the run ends with that code (75 first), as an error always did."""
    ERR, named, named_ok = [], threading.Event(), []   # named: step 9 is over (report/final_<P>.json written, or it failed)

    def lane(tag, fn):
        _TL.lane = tag; _TL.step = "-"; t0 = time.time()
        try:
            fn()
        except BaseException as e:   # also SystemExit: wait_login()'s exit 75 (worker logout) would end only this thread, unseen
            ERR.append((tag, getattr(_TL, "step", "-"), e, traceback.format_exc()))
        finally:
            T[f"lane {tag[1:]}"] = round(time.time() - t0, 1)
            named.set()   # never leave lane 1 waiting on a lane 2 that ended

    def lane1():
        s5(); s6()
        named.wait()
        if not named_ok:   # step 9 failed: no final names for the catalogue plan (the run ends non-zero below anyway)
            print("   12 Step 2 head start skipped: step 9 (naming page) did not finish", flush=True)
        else:
            s12(); headstart()
        s7()   # order kept: narratives only after the betterment was read (playbook 05)

    def lane2():
        try:
            s9(); named_ok.append(1)
        finally:
            named.set()
        s8(); s10(); s11()

    out0 = sys.stdout; sys.stdout = _LaneOut(out0)
    th = [threading.Thread(target=lane, args=(t, f), name=t, daemon=True) for t, f in (("L1", lane1), ("L2", lane2))]
    try:
        for t in th: t.start()
        for t in th: t.join()
    finally:
        sys.stdout = sys.stdout.close_lanes() if isinstance(sys.stdout, _LaneOut) else out0
    if ERR:
        # a lane failed: the other one has finished; now the error is said and the run ends non-zero, as an error always did
        codes = []
        for tag, st, e, tb in ERR:
            if isinstance(e, SystemExit):
                codes.append(e.code); print(f"\nLANE {tag} STOPPED in step '{st}' (exit {e.code})", flush=True)
            else:
                print(f"\nLANE {tag} FAILED in step '{st}': {type(e).__name__}: {str(e)[:200]}", flush=True)
                sys.stderr.write(tb); sys.stderr.flush()
        real = any(not isinstance(e, SystemExit) for _, _, e, _ in ERR)
        sys.exit(75 if 75 in codes else 1 if real or not codes else (codes[0] if codes[0] not in (0, None) else 1))


def main():
    sys.argv[1] = os.path.abspath(sys.argv[1])   # the page scripts run in ~/mrm-bot: a path as typed is not found there (as phase_b.py)
    if os.environ.get("MRM_WORKER") == "1":   # the worker reads this run's timing: never the file of an earlier run that ended early
        try: os.remove(os.path.join(sys.argv[1], "phase_a_timing.json"))
        except OSError: pass
    b = sys.argv[1]; data = {os.path.basename(f)[:-5]: json.load(open(os.path.join(b, "data", f)))
                             for f in os.listdir(os.path.join(b, "data")) if f.endswith(".json") and (
                                 f[:-5] in sys.argv[2:] if sys.argv[2:] else re.fullmatch(r"[A-Z]{1,3}\d{1,4}[A-Z]?\.json", f))}
    # 2026-11-12: only plate-named files (a _TEMPLATE file once created a duplicate case). Review r6: plates given on the command line
    # (the worker always gives one) are loaded by name, so a plate outside the old pattern (PUTRAJAYA1, 1M4U12) is not dropped
    # 2026-11-04: a missing CLAIMANT own insurance is not a blocker (playbook 01) -> never skip a case for it (VDV9302 was skipped)
    blocking = lambda d: [m for m in d.get("missing", []) if not re.search(r"own insurance|claimant.*insurance|\bINS\b", m, re.I)]
    plates = sys.argv[2:] or [p for p, d in data.items() if "case" in d and not blocking(d)]
    # 2026-11-19: TM2555 was skipped with no word (its "missing" held notes, not missing documents) -> say it loudly
    for p in sorted(set(data) - set(plates)):
        print(f"   SKIPPED {p}: missing {blocking(data[p]) or 'no case key'}  (notes that are not missing documents go in 'notes')", flush=True)
    opts = json.load(open(os.path.join(H, "model_opts_sinar.json")))
    # 2026-11-04: a make with no model list (batch 9 SUZUKI) made the create fail -> dump it first (dumpmodels merges makes)
    # review r22: a list counts only with a real option (non-empty value), the same test dumpmodels' merge uses; a placeholder-only
    # list stored before is asked for again. A list still not loaded after two dumps ends the case as "did not load", never as a make Merimen has not.
    real = lambda o: {k for k, v in o.items() if k != "__ins3" and isinstance(v, list) and any(isinstance(x, dict) and x.get("v") for x in v)}
    need = sorted({data[p]["case"]["veh"]["make"].upper() for p in plates} - real(opts))
    unloaded = set()
    if need and not TEST:
        # 2026-12-14 (Mac b17): dumped while logged out -> an empty BMW list and WUH8189 got no model; wait for the login first
        for _ in range(2):
            wait_login(unsure_ok=True)
            print("   dumping model lists for", need, flush=True); dump = safe("dumpmodels_sinar.mjs", ",".join(need), timeout=900) or ""
            opts = json.load(open(os.path.join(H, "model_opts_sinar.json")))
            noopt = set(re.findall(r"^NOOPTION (\S.*?)\s*$", dump, re.M))   # review r23: not offered by Merimen, never "did not load"
            need = sorted(set(need) - real(opts) - noopt)
            if not need:
                break
        unloaded = set(need)
    tag = os.path.basename(os.path.normpath(b))
    cf, rf, uf = (os.path.join(H, f"{x}_{tag}.json") for x in ("cases", "report", "uploads"))
    t_all = time.time()
    wait_login(start=True)

    # 2026-11-10 user: 'marginal ones, don't add' -> Jev model-variant + loss-description votes removed (pick_model was 16/16 already;
    # loss desc had no proven catch). Kept: insurer + Liberty branch (a wrong branch fails the create, VDV9302).
    def jev_options(p, case, rep):
        """2026-11-10 (Jev test 2, 55 insurers: 94.5%, 43/43 at conf >= 0.9; Liberty branch 98%): second vote on the at-fault
        insurer, our client's insurer and the Liberty branch. Only a confident disagreement is flagged; Claude re-reads the
        I-SEARCH / policy before the create. State, city and police station stay with the code rules (they were better).
        -> the lines to print. Website worker (2026-12-22): nobody re-reads there and the case is never held back, so each difference is a
        note that stays with the finished case: Merimen locks the insurer and the branch after the save."""
        def note(what, ours, other):
            other = "none of Merimen's insurers" if other == "__none__" else other
            return f"NOTE {p}: the {what} was entered as {ours}, a second check reads {other}: check it in Merimen before submitting"
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "typesafe"))
            from judgments import ask, answer
            ins = [x for x in json.load(open(os.path.join(H, "model_opts_sinar.json"))).get("__ins3", []) if "=" in x and x.split("=", 1)[0]]
            names = {x.split("=", 1)[0]: x.split("=", 1)[1] for x in ins}
            crit = {n: None for n in names.values()}; crit["__none__"] = "None of these insurers."
            qs, want = {}, {}
            for k, txt, coid in (("ins", case.get("insName"), case.get("insCOID")), ("cli", (case.get("client") or {}).get("insName"), (case.get("client") or {}).get("insCOID"))):
                if txt and coid in names:
                    qs[k] = {"type": "choice", "instructions": "Which Merimen insurer is `%s`?" % k, "criteria": crit}; want[k] = (txt, names[coid])
            REG = {"East Coast": "Terengganu, Pahang, Kelantan", "East Malaysia": "Sabah, Sarawak, Labuan", "Klang Valley": "Selangor, Kuala Lumpur, Putrajaya",
                   "Northern": "Penang, Kedah, Perlis, Perak", "Southern": "Johor, Melaka, Negeri Sembilan"}
            if str(case.get("insCOID")) == "61" and rep.get("accPlace"):
                qs["br"] = {"type": "choice", "instructions": "This claim is against Liberty General Insurance. Which Liberty branch handles an accident at `place`?",
                            "criteria": {k: "Liberty branch for " + v for k, v in REG.items()}}
            if not qs: return []
            r = ask({"ins": want.get("ins", ("", ""))[0], "cli": want.get("cli", ("", ""))[0], "place": rep.get("accPlace", "")}, qs)
            out = []
            for k, (txt, mine) in want.items():
                v, c = answer(r, k); who = "at-fault insurer" if k == "ins" else "client insurer"
                if v != mine and c >= 0.80: out.append(note(f"{who} '{txt}'", mine, v) if WORKER else "⚠️ Jev %s '%s' = %s (%.2f), ours %s -> re-read I-SEARCH/policy" % (who, txt, v, c, mine))
            if "br" in qs:
                v, c = answer(r, "br"); bm = re.sub(r"[\\^$]", "", case.get("branchMatch") or "")   # a pattern ("^East\ Coast", "Klang|KL"): its words
                if c >= 0.80 and not any(x.strip().lower() in v.lower() for x in bm.split("|") if x.strip()): out.append(note(f"Liberty branch for '{rep.get('accPlace')}'", bm or "HQ", v) if WORKER else "⚠️ Jev Liberty branch = %s (%.2f), ours branchMatch '%s' (HQ fails the create)" % (v, c, bm))
            if WORKER and out: return out
            return [f"{p}: " + (" · ".join(out) or "Jev agrees on insurer" + (" + Liberty branch" if "br" in qs else ""))]
        except Exception as e:
            return [f"{p}: Jev option check skipped: {str(e)[:80]}"]

    made_ids = ids(os.path.join(b, "ids.txt")) if os.path.exists(os.path.join(b, "ids.txt")) else {}

    # playbook 12 rule 9 (website worker): when the top options are close, the adjusters' choices (model_choice_stats.json, next
    # to this script) add up to 3 points, so `closest` may be the history pick (plan #178 §1)
    stats = {}
    if WORKER:
        try:
            stats = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_choice_stats.json"), encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"   model_choice_stats.json not read ({type(e).__name__}): the RC score alone decides")

    @step("1 model variant")
    def s1():
        meta = {}
        for p in plates:
            v = data[p]["case"]["veh"]; r = data[p]["report"]["veh"]
            rc = {"make": v["make"], "rcModel": v.get("rcModel", ""), "cc": v.get("cc", ""), "transmission": v.get("transmission", ""),
                  "body": v.get("body", ""), "jpjReg": r.get("jpjReg", ""), "year": v.get("year") or r.get("manYear", ""),
                  # Mac b16 2026-12-10: RC without a grade -> the schedule's grade; a used import is bracketed by the year made
                  "schedModel": v.get("schedModel", ""), "status": v.get("status", ""), "chassis": v.get("chassis", "")}   # Mac b18: Japanese chassis no. -> model code
            res = pick(opts, rc, stats)
            if not (res.get("pick") or res.get("closest")):   # owner 2026-12-22: no option of the RC's family is never a stop
                res = closest_of_make(opts, rc, stats)
            if TEST and v.get("modelValue"):
                ok = "same as before" if res["pick"] == v["modelValue"] else f"DIFFERENT (before {v['modelValue']})"
                print(f"   {p}: {res['status']} {res.get('text')}  -> {ok}")
            else:
                print(f"   {p}: {res['status']} {res.get('text')}" + ("" if res["status"] == "OK" else f"   top3 {res['top']}"))
                # user/owner 2026-11-29 (playbook 12 rule 9): an UNSURE / CLOSEST model is never a stop; the closest option
                # is taken, said and flagged ⚠️ in the car-model report (modelStatus). Website worker: never over a model
                # already chosen for this case (a put-back keeps the value the case was created with)
                # an UNSURE pick takes `closest` (it may be the history pick), not the RC-only winner (plan #178 §1)
                best = res["pick"] if res["status"] == "OK" else (res.get("closest") or res["pick"])
                chosen = best if (res["pick"] or not (WORKER and v.get("modelValue"))) else None
                if WORKER and v.get("modelValue") and p in made_ids:   # the case exists with this model: the batch keeps it
                    chosen = None
                if chosen:
                    v["modelValue"] = chosen
                    if res["status"] != "OK":
                        nxt = ", ".join(t for t, sc, val in (res.get("top") or []) if val != chosen and sc > -99)[:160]
                        print(f"   {p}: closest match ({res.get('basis', 'RC')}) {res.get('closest_text') or ''}" + (f"; also close: {nxt}" if nxt else ""))
                        if res.get("basis") == "facts":   # another car's catalogue and price: it must be seen at the end too (the worker's ready note)
                            print(f"   {p} MODEL NOT IN MERIMEN'S LIST: the RC says \"{v.get('rcModel', '')}\", the closest {v['make']} was used "
                                  f"({res.get('closest_text')}): check the model in Merimen before submitting")
                        elif WORKER:   # nobody there sees the car-model report with its ⚠️ (playbook 12 rule 9)
                            print(f"   NOTE {p}: the car model is not certain: the RC says \"{v.get('rcModel', '')}\", the closest was used "
                                  f"({res.get('closest_text')}): check the model in Merimen before submitting")
                v["modelStatus"] = res["status"]
            # 2026-11-10 (user: "jev is fast and cheap, add it in"): Jev second vote, ~0.3 s. Test on 16 past cases: when Jev's
            # confidence >= 0.70 it was right 7/7; low-confidence answers were often wrong -> only a high-confidence DISAGREEMENT is flagged.
            for l in jev_options(p, data[p]["case"], data[p]["report"]): print("   " + l)
            if WORKER and not v.get("modelValue") and v.get("make", "").upper() in unloaded:   # review r22: not a missing option
                print(f"   STOP: {p} the Merimen model list of {v.get('make', '')} did not load (tried twice)")
                sys.exit(1)
            if WORKER and not v.get("modelValue"):   # Merimen has no such make: nothing to choose from
                print(f"   STOP: {p} not created: the car make {v.get('make', '')} is not in Merimen's list of makes")
                sys.exit(1)
            mk = v["make"].upper(); txt = next((o["t"] for o in opts.get(mk, []) if o["v"] == v["modelValue"]), res.get("text") or "")
            v["modelText"] = f"{mk} {txt}"; meta[p] = v["modelText"]
        # 2026-11-04: MERGE with what is already there (a re-run for 1-2 plates wiped the other cases' meta 3 times in batches 8-9)
        mf = os.path.join(b, "meta.json"); old = {}
        try: old = json.load(open(mf))
        except (OSError, ValueError): pass
        json.dump({**old, **meta}, open(mf, "w"), indent=1)
        oldc = {}
        try: oldc = json.load(open(cf))
        except (OSError, ValueError): pass
        json.dump({**oldc, **{p: data[p]["case"] for p in plates}}, open(cf, "w"), indent=1)
        return meta
    meta = s1()

    @step("2 photo model (background)")
    def s2():
        # 2026-11-04: the photo model normally ran already (page published before phase_a); never re-run it, the user may be
        # naming photos on the page and new rows would change the photo numbers under their edits
        if all(os.path.exists(os.path.join(b, "report", f"rows_{p}.json")) for p in plates):
            print("   rows already there, skipped"); return None
        # Mac 2026-12-16 (user-approved, review E2): only the plates with no rows yet (a late pending case), never every case again
        need = [p for p in plates if not os.path.exists(os.path.join(b, "report", f"rows_{p}.json"))]
        return subprocess.Popen([sys.executable, os.path.join(os.path.dirname(__file__), "photos.py"), "model", b] + need)
    photo_proc = s2()

    @step("3 create")
    def s3():
        if TEST:
            print("   TEST: no create"); return
        # 2026-11-29 (website worker): a plate already in ids.txt exists in Merimen (an earlier run made it) -> never create it twice
        # Mac 2026-12-16: on the owner's runs too (ids.txt is what stops a second create of a plate made by an earlier run)
        idf = os.path.join(b, "ids.txt"); have = ids(idf) if os.path.exists(idf) else {}
        old = [p for p in plates if p in have]
        if old:
            print(f"   {', '.join(old)}: already in ids.txt, not created again")
        todo = [p for p in plates if p not in have]
        if not todo: return
        rows = {}
        if WORKER:
            # 2026-11-29 (website worker): a run cut off after the submit leaves no ids.txt line, but the case is in the worklist ->
            # never again. The submit records the plate's worklist rows from BEFORE it (create_submitted_<P>); a row that is new since
            # then is this batch's case. Rows that were there before (an older claim on the car, another website case of the plate)
            # are never taken over. While one is open nothing is created (owner 2026-12-15): it may be this very claim, createpar2 clicks
            # through Merimen's "already an active claim", and a second case cannot be deleted. Somebody on our side compares the at-fault
            # cars and releases the case (released(), worker/README.md).
            wl, read = worklist()
            if not read:
                print(f"   STOP: {', '.join(todo)} not created: the worklist could not be read ({wl.strip()[-80:]})"); sys.exit(1)
            rows = wl_rows(wl)
            for p in list(todo):
                new = new_rows(p, rows)
                if creates_now(new):
                    # no submit of this batch may have made a case (none went out, or one stopped before Next was pressed):
                    # the plate is created now, so the other website cases of the plate are looked at every time
                    sib = sibling_cases(p, rows)
                    if sib:   # the same claim uploaded twice: createpar2 would click through Merimen's "already an active claim"
                        if list(sib) == ["?"]:
                            print(f"   STOP: {p} not created: another website case ({sib['?']}) pressed Create for this plate and its result is not known: this one may be the same claim (playbook 02)")
                            todo.remove(p); plates.remove(p); continue
                        print(f"   STOP: {p} not created: another website case already made open case {', '.join(f'{c} ({d})' for c, d in sib.items())} of this plate (playbook 02)")
                        todo.remove(p); plates.remove(p)
                    elif (older := older_cases(p, rows)):
                        print(f"   STOP: {p} not created: another Merimen case of this plate is open already: {', '.join(older)} (playbook 02)")
                        todo.remove(p); plates.remove(p)
                    continue
                if len(new) == 1:
                    print(f"   {p}: case {new[0]} made by this batch, not created again"); todo.remove(p)
                elif not new and next_pressed(p):
                    # a submit of this batch went out and its result is not known (cut off by a restart, a logout or a page error
                    # after Next), and no new row shows. The case may still exist: it is in the personal worklist only once its
                    # adjuster is saved, a few seconds after Next. Submitting again would make a second case (createpar2 clicks
                    # through Merimen's "already an active claim"), so a person looks first (playbook 00: stop at an unclear create).
                    why = "the worklist shows no new case of this plate: a case without an Adjuster may exist" if read_mark(_mark(p)) else "the record of it cannot be read: a case may exist"
                    print(f"   STOP: {p} not created again: an earlier submit of this batch did not report its result and {why} (playbook 02)")
                    todo.remove(p); plates.remove(p)
                elif len(new) > 1:
                    print(f"   STOP: {p} not created: {len(new)} new open cases of this plate since this batch's submit ({', '.join(new)}) (playbook 02)")
                    todo.remove(p); plates.remove(p)
            if not todo: return
        # 2026-11-29: the spare Lonpac case 22322366 was used for TAP9700 (REUSE=PLATE=cid:ext in createpar2_sinar.mjs); no spare
        # left -> Lonpac is created normally (playbook 02).
        if not WORKER:
            # Mac 2026-11-29: a plate already in the worklist is never created again (a re-run for 1-2 plates must not make
            # duplicates). The website worker checks the worklist above by rows new since its own submit instead (an older claim
            # on the same car must not block a new case there).
            wlt = safe("wl.mjs"); have_wl = set(wl_rows(wlt))
            if not have_wl:   # Mac 2026-12-16: a blank page prints nothing; the account always has open cases -> no check possible, no create
                print(f"   STOP: {', '.join(todo)} not created: the worklist could not be read ({wlt.strip()[-80:]})"); sys.exit(1)
            old = [p for p in todo if p in have_wl]
            if old:
                print(f"   already in the worklist, not created again: {', '.join(old)}")
            for p in list(todo):   # create_next_<P> alone = that run was cut off after Next, before anybody could say what became of it
                held = [f for f in (os.path.join(b, f"create_unsure_{p}"), _next(p)) if os.path.exists(f)]
                if not held: continue
                if p in have_wl: mac_known(p); continue   # it shows now: step 4 takes it
                print(f"   STOP: {p} not created again: the last create of this batch had no known result, a case without an Adjuster may exist (not in the worklist). Check Merimen by hand; no case there -> delete {' and '.join(held)} and run again")
                todo.remove(p); plates.remove(p)
            todo = [p for p in todo if p not in have_wl]
            if not todo: return
        dry = safe("createpar2_sinar.mjs", ",".join(todo), "session_base.txt", cf, timeout=1800) if WORKER else ""   # the Mac: one run, create_go below
        # 2026-12-22 (owner: a failed Merimen step is done once more, never a question): a form that was not filled, or has no workshop, is
        # filled once more before anybody is told. A Lookup that did not answer is an ERR line (ours, tried again later); only one that
        # answered twice without this name (FILL with no rep=) asks the firm's user for the right workshop.
        again = [p for p in todo if WORKER and not re.search(rf"^{re.escape(p)} FILL .*rep=\d", dry, re.M)]
        if again:
            why = "; ".join(l.strip().replace(": ERR ", ": error: ")[:120] for l in dry.splitlines() if ": ERR " in l) or "no workshop chosen"
            print(f"   the form is filled once more ({why}): {', '.join(again)}", flush=True)
            dry = "\n".join([l for l in dry.splitlines() if l.split(":")[0].split(" ")[0] not in again]
                            + (safe("createpar2_sinar.mjs", ",".join(again), "session_base.txt", cf, timeout=1800) or "").splitlines())
        # the Mac checks the owner's four workshops by COID (create_go). The website worker (any firm) matches the user's whole workshop name
        # instead (mac_batch.workshop_keys), so there only "a repairer was chosen" is checked: another firm's "Sinar Motor" must not stop.
        bad = [l for l in dry.splitlines() if "FILL" in l and not re.search(r"rep=(\d+)", l)]
        if bad:
            print("   STOP: workshop not matched ->", bad); sys.exit(1)
        filled = {l.split()[0] for l in dry.splitlines() if " FILL " in l}
        if WORKER and [p for p in todo if p not in filled]:
            # the dry run is the check before the submit (workshop, script copy): a plate it could not fill is not submitted blind
            print(f"   STOP: {', '.join(p for p in todo if p not in filled)} not created: the form could not be filled in the dry run ({'; '.join(l.strip()[:120] for l in dry.splitlines() if ': ERR ' in l) or 'no line'}), nothing was submitted"); sys.exit(1)
        if WORKER and any("FILL" in l and " v=next2 " not in l for l in dry.splitlines()):
            # an old ~/mrm-bot copy writes no create_next mark: a submit cut off after Next would be sent again (a second case)
            print("   STOP: createpar2_sinar.mjs in ~/mrm-bot is an old copy (not the v=next2 one: no create_next mark, or MSG not only Merimen's answer), nothing was submitted: FORCE=1 bash tools/mrm-bot/sync.sh install"); sys.exit(1)
        if WORKER:
            for p in todo:
                if new_rows(p, rows) is None:   # a resubmit after a submit that made nothing keeps the first "before" list
                    put(_mark(p), json.dumps({"before": list(rows.get(p, {})), "acc": ACCOUNT}))   # not written (a full disk): the run ends here, nothing was sent
                try: os.remove(_next(p))   # this submit has not pressed Next yet
                except OSError: pass
        uns, want = {}, {}
        if WORKER: out = safe("createpar2_sinar.mjs", ",".join(todo), "session_base.txt", cf, "submit", timeout=2400)
        else:
            for p in todo:   # step 4 waits for a plate that was submitted here and shows in the worklist a few seconds late (new_ids_mac)
                f = os.path.join(b, f"create_before_{p}.json")
                if not os.path.exists(f):
                    with open(f, "w") as fh: json.dump([], fh)   # todo holds only plates with no open case in the worklist (checked above)
            want = {p: wanted(data.get(p, {}).get("case", {})) for p in todo}
            r_, uns, no = create_go(todo, cf, want); NOT_SENT.update(no); out = "\n".join(r_)
        print("\n".join("   " + l for l in out.splitlines() if "=>" in l or ": WAIT " in l))
        np_ =[p for p in todo if WORKER and not_pressed(p, out.splitlines())]
        if np_:   # review r26 (owner: a failed Merimen step is tried once more): refused before Next, nothing sent: submit once more at once
            for p in np_:
                try: os.remove(_next(p))
                except OSError: pass
            print(f"   create again (a field did not take, Next was not pressed, nothing sent): {', '.join(np_)}", flush=True)
            o1 = safe("createpar2_sinar.mjs", ",".join(np_), "session_base.txt", cf, "submit", timeout=2400) or ""
            print("\n".join("   " + l for l in o1.splitlines() if "=>" in l))   # review r27: its ERR goes through the create note below
            out += "\n" + o1
        def notes(text):
            # why a submit shows no case (not a stop of its own: the case may be made and found in the worklist below; s4 says it
            # when the case is not there). Read in order over every try: the last try's answer is the reason (review r27/r28)
            for l in text.splitlines():
                m_ = re.match(r"\s*(\S+?):+\s", l)
                if not m_ or m_.group(1) not in todo: continue
                if ": ERR " in l:
                    print("   create note:", l.strip().replace(": ERR ", ": error: ")[:200])
                    CREATE_NOTE[m_.group(1)] = l.split(": ERR ", 1)[1].strip()[:160]
                elif "=>" in l and "caseid=?" in l and " D=[" in l:
                    CREATE_NOTE[m_.group(1)] = "Merimen showed: " + l.split(" D=", 1)[1].strip()[:160]
                elif "=>" in l and "caseid=?" in l and " HINT=[" in l:
                    CREATE_NOTE[m_.group(1)] = "the form says: " + l.split(" HINT=", 1)[1].split(" => ")[0].strip()[:160]
                elif "=>" in l:   # review r27: a later try got an answer: an earlier try's note no longer says why
                    CREATE_NOTE.pop(m_.group(1), None)
        if WORKER:
            notes(out)
        # 2026-11-04: retry a failed create once at once (batch 9 TDG7387 failed then worked on a manual re-run, ~10 min lost).
        # Only when Merimen REJECTED the form (MSG=... and still on dsp_clmreg): no case was made, so a retry cannot duplicate one.
        # Mac 2026-12-10 b16: TBG379 + TBW2429 (Zurich General Takaful) came back "must have Handling Insurer indicated" while Merimen was still
        # "Contacting ZURICH for policy enquiries"; no case was made and a second submit made exactly one case each. So the Mac retry is real now:
        # the plate WITHOUT the colon, after 20 s, only for a form Merimen answered with a message and only when no duplicate page was shown.
        # Website worker: only Merimen's "must have Handling Insurer indicated" is submitted again inside the run (owner 2026-12-10,
        # retry_handling_insurer: 20 s apart, at most CREATE_TRIES tries, worklist checked before each). Any other message (MSG not
        # empty, no duplicate-warning page) made no case: its marks go (submit_result) and the reason is the stop, so the next run
        # (Try again) submits afresh.
        fail = [] if WORKER else [l.split()[0].rstrip(":") for l in out.splitlines() if "=>" in l and form_refused(l)]
        out2 = ""
        # Mac 2026-12-10 (user "wait 20 s and try again until it succeeds"): up to 5 tries, but after the first retry only Merimen's
        # "must have Handling Insurer indicated" (the insurer's policy enquiry still running) is tried again; a rejected form made no case
        tries = 0
        while fail and tries < 5:
            tries += 1; time.sleep(20)
            print(f"   retry create ({tries}):", fail, flush=True)
            r_, u_, no = create_go(fail, cf, want, started=True)   # only the Mac comes here
            uns.update(u_); NOT_SENT.update(no); o2 = "\n".join(r_); out2 += "\n" + o2
            print("\n".join("   " + l for l in o2.splitlines() if "=>" in l))
            fail = [l.split()[0].rstrip(":") for l in o2.splitlines() if "=>" in l and form_refused(l) and HANDLING_INSURER.search(l)]
        if WORKER:
            every, tried = retry_handling_insurer(todo, out, lambda ps: safe("createpar2_sinar.mjs", ",".join(ps), "session_base.txt", cf, "submit", timeout=2400),
                                                  worklist, sent={p: 2 for p in np_})
            out2 = "\n".join(every[len(out.splitlines()):])
            notes(out2)   # review r26/r28: a retry's own answer is the reason s4 gives, not the first try's
            for l in create_stops(todo, every, tried): print(l)
            for p in todo: submit_result(p, out.splitlines() + out2.splitlines(), rows)
        else:
            said = out.splitlines() + out2.splitlines(); UNSURE.update(unsure(said)); UNSURE.update(uns); old = wl_rows(wlt)
            for p, got in [(p, printed(p, said)) for p in todo]:
                if got and any(got[0] in r for r in old.values()): UNSURE[p] = f"the page after Next named case {got[0]}, which was open before this create"
                elif got: MADE[p] = got
                # at once, not only at the end of step 4: this run may be cut off while it looks for the case in the worklist
                if p in UNSURE: mac_unsure(p, UNSURE[p])
                elif p not in MADE: mac_known(p)   # Merimen refused the form, or it never went out
    s3()

    @step("4 ids")
    def s4():
        wl = safe("wl.mjs"); I = ids(os.path.join(b, "ids.txt")) if os.path.exists(os.path.join(b, "ids.txt")) else {}
        if WORKER:
            # website worker: a worklist row is this case only when it is the ONE row new since this batch's submit (s3); never
            # another open case of the plate, and nothing in TEST (no submit)
            for again in (False, True):
                for p in plates:
                    if p not in I and not TEST:
                        made = read_mark(_mark(p)).get("made")
                        if made and (whose := foreign(p, made, wl_rows(wl))): forget(p, made, f"the one of {whose}")
                    new = None if p in I or TEST else new_rows(p, wl_rows(wl))
                    if new and len(new) == 1 and new[0] in wl_rows(wl).get(p, {}):
                        I[p] = (new[0], wl_rows(wl)[p][new[0]])
                        put(_mark(p), json.dumps({**read_mark(_mark(p)), "made": new[0]}))   # settled: other batches of the plate now see it as ours
                if again or TEST or all(p in I for p in plates): break
                time.sleep(8); wl = safe("wl.mjs")   # a case just made shows in the worklist a few seconds late (or one read came back empty): read once more
            for p in [p for p in plates if p not in I and not TEST]:
                # made, but not in the worklist: Merimen shows a case there only once its Adjuster is set, and the create form's list had no such
                # name. The create printed both numbers of the case: step 5 sets the names on it, or says which one Merimen does not have
                m = read_mark(_mark(p))
                if m.get("made") and m.get("ext"):
                    I[p] = (m["made"], m["ext"]); print(f"   {p}: case {m['made']} does not show in the worklist yet, going on with the numbers the create gave")
                    put(_mark(p), json.dumps({**m, "hidden": 1}))   # another website case of this car cannot see it there (sibling_cases)
        else:
            new_ids_mac([p for p in plates if p not in NOT_SENT], b, I, wl, lambda: safe("wl.mjs"))
            late = [p for p in plates if p not in I and p in MADE]; now = wl_rows(safe("wl.mjs")) if late else {}
            for p in late:   # as on the website worker: made without an Adjuster (its list was slow, or has no such name), so the worklist never shows it
                (c, x), whose = MADE[p], foreign(p, MADE[p][0], now)
                if x and not whose:
                    I[p] = (c, x); print(f"   {p}: case {c} does not show in the worklist yet, going on with the numbers the create gave")
                else: UNSURE[p] = f"the page after Next named case {c}, which is the one of {whose}" if whose else f"case {c} was made, its second number was not on the page"
        if not (WORKER and TEST):   # a worker TEST run never leaves ids for a later live run to trust
            put(os.path.join(b, "ids.txt"), "".join(f"{p} {c} {e}\n" for p, (c, e) in I.items()))
        for p in [p for p in plates if WORKER and not TEST and p in I and read_mark(_mark(p)).get("dup")]:
            # a claim the worklist did not show: no Adjuster yet, handed in already, or another user's
            print(f"   NOTE {p}: Merimen said that this car has an active claim already, and the case was made all the same: compare the at-fault cars before submitting (playbook 02)")
        if not WORKER and not TEST:
            for p in I: mac_known(p)
        miss = [p for p in plates if p not in I]
        for p in miss if WORKER and not TEST else []:
            n = new_rows(p, {})
            if n and len(n) == 1:
                print(f"   STOP: {p} case {n[0]} was made by this batch, but the worklist does not show it and the create did not say its second number (playbook 02)")
        for p in miss if WORKER and not TEST else []:
            n = new_rows(p, {})
            if n and len(n) == 1: continue   # said above
            if next_pressed(p):   # Next went out: nobody knows yet whether Merimen made the case
                print(f"   STOP: {p} no case in the worklist after the submit: {CREATE_NOTE.get(p) or 'Merimen gave no answer'} (a case may exist, playbook 02)")
            elif CREATE_NOTE.get(p): print(f"   STOP: {p} not created: {CREATE_NOTE[p]}")
        for p in [p for p in miss if p in UNSURE]:   # Mac
            mac_unsure(p, UNSURE[p])
            print(f"   STOP: {p} a case may exist (a case without an Adjuster is not in the worklist): check Merimen by hand before any re-run, playbook 02. The create script said: {UNSURE[p]}")
        if miss:
            print("   not in the worklist (create failed?):", miss)
        return I
    I = s4(); ok = [p for p in plates if p in I]
    if not TEST and not ok:   # Mac 2026-12-16 (review): on the owner's runs too: every plate stopped -> no step 5-12 on empty ids
        print("   no case left to work on in this run (every stop is printed above)")
        sys.exit(1)   # no case to work on (its stop is printed above): the later steps would only open Merimen pages of no case

    @step("5 Adjuster Report")
    def s5():
        try:
            with open(rf) as f: rep = json.load(f)
        except (OSError, ValueError): rep = {}   # none yet, or one a full disk left empty (it stopped every later run of the case)
        # Mac 2026-12-10 (user "do 2 & 3"): the create may start before the whole field check is done, so the report takes
        # data/<P>.json as it is NOW, not as it was when phase_a started
        for p in ok:
            try:
                fresh = json.load(open(os.path.join(b, "data", p + ".json")))
                if isinstance(fresh.get("report"), dict) and fresh["report"] != data[p].get("report"):
                    data[p]["report"] = fresh["report"]; print(f"   {p}: report data re-read (changed after the start)", flush=True)
            except (OSError, ValueError):
                pass
        for p in ok:
            c, e = I[p]; r = dict(data[p]["report"]); r.update(cid=c, extid=e, adjFile=f"EXT/{c}/TP")
            # Mac b19 2026-12-16 (WSS2376, 2009 RC with no log book no.): Merimen refuses the save "JPJ Log Book No should be specified." and
            # lands on dsp_estmain -> nothing saved, no catalogue. A blank log book no. is sent as "-" (BHX8151 saved that way)
            if not str((r.get("veh") or {}).get("jpjLogbook") or "").strip():
                r["veh"] = {**(r.get("veh") or {}), "jpjLogbook": "-"}; print(f"   {p}: no JPJ log book no. read from the RC -> '-' (check the RC)", flush=True)
            r.update({k: v for k, v in rep.get(p, {}).items() if k == "betterment"}); rep[p] = r
        put(rf, json.dumps(rep, indent=1))
        out = safe("reportpar.mjs", ",".join(ok), "session_base.txt", rf, *([] if TEST else ["save"]), timeout=2400)
        print("\n".join("   " + l for l in out.splitlines() if re.match(r"^\S+: ", l) or "REPORT FIELD GUESSED" in l))  # review r17: a note
        # Mac b19 2026-12-16: a save that did not reach the next page -> show Merimen's own message (was hidden: "JPJ Log Book No should be specified.")
        al = list(dict.fromkeys(l.strip() for l in out.splitlines() if re.match(r"^\s+\[\d+\] ", l)))
        if al:
            print("   " + (f"{ok[0]}: " if len(ok) == 1 else "") + "Merimen said: " + " | ".join(al[-3:]), flush=True)   # the last ones are what still held the save
        f = os.path.join(b, "_ids_ok.txt"); open(f, "w").write("".join(f"{p} {I[p][0]} {I[p][1]}\n" for p in ok))
        print("\n".join("   " + l for l in safe("pinkchk.mjs", f).splitlines()))

    @step("6 rates + betterment")
    def s6():
        if TEST and WORKER:
            print("   TEST: rates not saved"); return
        out = safe("disclabourpar.mjs", ",".join(ok), "session_base.txt", rf, timeout=1800)
        # playbook 05: verify by reload PD 10 / SP 0 / L 30x4 (without the Part Discount every later Save fails). A plate whose
        # read-back is not that is set once more; still wrong -> said, and the run goes on (owner 2026-12-06, 2026-12-22: the worker
        # puts it on the case as a note)
        good = lambda l: re.search(r"PD=10(\.0+)? SP=0(\.0+)? L=30(\.0+)?/30(\.0+)?/30(\.0+)?/30(\.0+)?\b", l)  # noqa: E731
        # every plate of the step needs a good read-back line: one with no line at all (the script crashed before it) counts too
        fine = lambda txt, p: any(l.strip().startswith(p + ":") and good(l) for l in txt.splitlines())  # noqa: E731
        for l in out.splitlines():
            if "WAIT TIMEOUT" in l: print("   " + l.strip())
        bad = [p for p in ok if not fine(out, p)]
        if bad:
            print(f"   rates not as playbook 05 on reload for {', '.join(bad)}: set again")
            again = safe("disclabourpar.mjs", ",".join(bad), "session_base.txt", rf, timeout=1800)
            out = "\n".join(l for l in out.splitlines() if not any(l.strip().startswith(p + ":") for p in bad)) + "\n" + again
            still = [p for p in bad if not fine(again, p)]
            if still:
                print("\n".join("   " + l.strip() for l in again.splitlines() if l.strip()))
                print(f"   ⚠️ {', '.join(still)} rates still not as playbook 05 after two tries" + ("" if WORKER else ": set them in Merimen"))
        rep = json.load(open(rf))
        for l in out.splitlines():
            m = re.match(r"(\S+): .*Betterment=(.+)$", l.strip())
            if m and m.group(1) in rep:
                rep[m.group(1)]["betterment"] = m.group(2).strip(); print("   " + l.strip())
            elif ": ERR " in l or ": WAIT TIMEOUT " in l or "rates not kept" in l:
                print("   " + l.strip())
        put(rf, json.dumps(rep, indent=1))

    unnamed = set()   # several plates (the owner's batches): no final names or no photo plan. Steps 12 and 10 leave them out, the run ends with exit 1
    # 2026-12-11 (web WUH1984 speed): naming page + catalogue right after the rates (step 6), so the Step 2 head start runs beside
    # steps 7-11. Never before step 6: the catalogue page (dsp_selection) is opened only after the rates are saved (Mac lanes, 2026-12-06)
    @step("9 naming page (wait for photo model)")
    def s9():
        if photo_proc:
            photo_proc.wait()
        nd = os.path.join(REPO, "tools", "naming-desk", "naming.py")
        rb = subprocess.run([sys.executable, nd, "build", os.path.join(b, "report"), os.path.join(b, "meta.json")], capture_output=True, text=True)
        print("   " + (rb.stdout.strip().splitlines() or ["naming page not built"])[-1][:120])
        if rb.returncode != 0:  # review r15: never silent (the worker's own names stand; the build only re-applies the rules)
            tail_ = " ".join((rb.stderr or rb.stdout or "").split())[-120:]  # r16: one line, with the plates, so the case sees it
            print(f"   {' '.join(ok)}: naming page build failed (exit {rb.returncode}): {tail_}")
        db0 = os.path.join(b, "db0"); os.makedirs(os.path.join(db0, "names"), exist_ok=True); os.makedirs(os.path.join(db0, "orders"), exist_ok=True)
        open(os.path.join(db0, "orders", ".listed"), "w").close()   # 2026-11-04: Phase A has no user edits yet; naming.py final refuses to run without this (batch 8 photo upload crashed)
        # website worker: no plate left (a STOP above) -> naming.py with no plates would mean EVERY rows_*.json and rewrite
        # ~/mrm-bot/photoplan.json for a plate whose case belongs to another batch
        if not TEST and ok:   # Mac 2026-12-16 (review): on the owner's runs too, no plate left = never naming.py for EVERY case
            for p in ok:   # what phase_b.py kept of the names of an earlier Phase A
                try: os.remove(os.path.join(b, "report", f"before_{p}.json"))
                except OSError: pass
            for p in ok:   # one plate at a time (as phase_b.py): naming.py ends at the first plate it cannot do
                for what, args in (("final", [os.path.join(b, "report"), db0]), ("plan", [os.path.join(b, "report"), b])):
                    o = subprocess.run([sys.executable, nd, what, *args, p], capture_output=True, text=True)
                    if o.returncode == 0: continue
                    # review 2026-12-18 (same as phase_b.py): never upload from an older photoplan.json
                    print(f"STOP: {p} naming.py {what} failed (exit {o.returncode}): {((o.stderr or o.stdout or '').strip().splitlines() or ['no output'])[-1]}", flush=True)
                    if len(ok) == 1: sys.exit(1)
                    unnamed.add(p); print(f"   {p}: no head start and no photo upload in this run, the other plates go on", flush=True); break
        print("   -> Claude publishes report/naming.html to the 照片命名台 URL (Artifact tool)")

    @step("12 Step 2 head start (read-only)")
    def s12():
        # 2026-11-04 (user: "make the workflow faster"): while the user names photos, dump every catalogue (READ ONLY, nothing is
        # ticked) and draft a plan from the model's names, so Claude can start the planning agents now and only re-plan the
        # photos the user changes. SPEC=0 skips it.
        if TEST or os.environ.get("SPEC", "1") != "1":
            return
        os.makedirs(os.path.join(H, "s2"), exist_ok=True)
        def cat(p):
            try:  # review r17: an old catalogue file is never read as this run's (selcat2 writes none on a page that did not load)
                os.remove(os.path.join(H, "s2", f"cat_{p}.json"))
            except OSError:
                pass
            o = safe("selcat2.mjs", *I[p], "session_base.txt", f"s2/cat_{p}.json")
            fin = os.path.join(b, "report", f"final_{p}.json")
            if not os.path.exists(os.path.join(H, "s2", f"cat_{p}.json")) or not os.path.exists(fin):
                for n in (f"tick_{p}.json", f"miss_{p}.json"):  # review r15: no older draft left behind here either
                    try:
                        os.remove(os.path.join(H, "s2", n))
                    except OSError:
                        pass
                return f"{p}: no catalogue/final ({o.strip()[-80:]})"
            imp = data[p].get("report", {}).get("impact") or data[p]["case"]["acc"].get("impact", "front")
            r = subprocess.run([sys.executable, os.path.join(REPO, "typesafe", "step2_plan.py"), f"s2/cat_{p}.json", fin, imp,
                                f"s2/tick_{p}.json", f"s2/miss_{p}.json"], cwd=H, capture_output=True, text=True,
                               env={**os.environ, "VEHICLE": data[p]["case"]["veh"].get("modelText", "")})
            open(os.path.join(H, "s2", f"plan_{p}.log"), "w").write(r.stdout + r.stderr)
            if r.returncode != 0:  # review r14: never leave an older draft behind as if it were this one
                for n in (f"tick_{p}.json", f"miss_{p}.json"):
                    try:
                        os.remove(os.path.join(H, "s2", n))
                    except OSError:
                        pass
                return f"{p}: draft plan failed (exit {r.returncode}): {' '.join((r.stderr or r.stdout or '').split())[-120:]}"
            return f"{p}: catalogue {len(json.load(open(os.path.join(H, 's2', f'cat_{p}.json')))['cat'])} items, draft plan ok"
        for l in par(cat, [p for p in ok if p not in unnamed]):
            print("   " + l)
        print("   -> Claude starts the planning agents now (tools/step2/brief.md, model names); after the user's done: REVISE mode")
    def headstart_early():
        if not WORKER or TEST or switched_off("HEADSTART_EARLY"):
            return
        # web WUH1984 (2026-12-11): the Step 2 head start (an agent run of ~5 min) starts HERE, while steps 7-11 fill Merimen,
        # instead of after Phase A (2-3 min later). The worker's end-of-Phase-A start() keeps this one (same names, rules, catalogue).
        for p in ok:
            r = subprocess.run([sys.executable, "-c", "import sys\nfrom autopilot_worker import mac_headstart as h\n"
                                "print('head start', sys.argv[2], 'started now' if h.start(sys.argv[1], sys.argv[2]) else 'not started now')", b, p],
                               capture_output=True, text=True, cwd=os.path.join(REPO, "worker"))   # where autopilot_worker is, however the worker was started
            print("   " + ((r.stdout.strip() or r.stderr.strip()[-160:] or "head start: no answer").splitlines() or [""])[-1])

    @step("7 narratives")
    def s7():
        if TEST and WORKER:
            print("   TEST: narratives not saved"); return
        out = safe("narrpar.mjs", ",".join(ok), "session_base.txt", rf, timeout=1800)
        print("\n".join("   " + l for l in out.splitlines() if "VERIFY" in l or "STOP" in l or ": ERR " in l or ": WAIT TIMEOUT " in l))

    @step("8 DOC upload")
    def s8():
        import fitz, shutil
        os.makedirs(os.path.join(b, "up"), exist_ok=True); U = {}
        for p in ok:
            files = []
            for f in sorted(os.listdir(os.path.join(b, p))):
                if not f.lower().endswith(".pdf"):
                    continue
                desc = doc_name(f)
                src = os.path.join(b, p, f); dst = os.path.join(b, "up", f"{p}_{desc.replace('.', '').replace(' ', '_')}.pdf")
                k = 1
                while any(x["path"] == dst for x in files):  # 2026-11-29: two police reports / two DOCs must not overwrite each other
                    k += 1; dst = os.path.join(b, "up", f"{p}_{desc.replace('.', '').replace(' ', '_')}_{k}.pdf")
                if os.path.getsize(src) > 5_000_000:
                    # user 2026-11-03 (CEW7805): one pass at 150 dpi left 14.7 MB and Merimen dropped it silently -> step down until < 4.8 MB
                    try:
                        for dpi, jq in ((150, 70), (120, 60), (100, 55), (85, 50), (72, 45), (60, 40)):
                            d = fitz.open(src); o = fitz.open()
                            for pg in d:
                                q = o.new_page(width=pg.rect.width, height=pg.rect.height); q.insert_image(q.rect, stream=pg.get_pixmap(dpi=dpi).tobytes("jpeg", jpg_quality=jq))
                            o.save(dst, deflate=True, garbage=4)
                            if os.path.getsize(dst) < 4_800_000:
                                break
                        print(f"   {p}: {f} compressed to {os.path.getsize(dst)/1e6:.1f} MB at {dpi} dpi")
                    except Exception as e:   # e.g. a locked PDF: no plate may lose its documents and photos over it. When Merimen drops it, the count below says so
                        shutil.copy(src, dst); print(f"   {p}: {f} could not be made smaller ({type(e).__name__}), sent as it is")
                else:
                    shutil.copy(src, dst)
                files.append({"path": dst, "fdesc": desc})
            U[p] = {"cid": I[p][0], "ext": I[p][1], "files": files}
        json.dump(U, open(uf, "w"), indent=1)
        if TEST:
            print("   TEST: upload list built, nothing uploaded:", {p: [x["fdesc"] for x in U[p]["files"]] for p in ok}); return
        last = {}   # plate -> what its document list held when it was read last: (number of PDF rows, -1 = not read; the rows' texts)
        def _pdf_rows(p):
            o = safe("listdocs_pdf.mjs", *I[p], env={"LISTROWS": "1"}).strip().splitlines()
            n = int(o[-1]) if o and o[-1].strip().isdigit() else -1
            last[p] = n, [l[5:] for l in o if l.startswith("ROW: ")]
            return last[p]

        # which files the last upload run of a case did not see land: kept in the batch folder, so a run after a logout knows them too
        lostf = {p: os.path.join(b, f"docs_lost_{p}.txt") for p in ok}
        def _lost(p):
            try:
                return set(open(lostf[p]).read().split())
            except OSError:
                return set()
        def _upload(ps):
            """uploadpar.mjs for these cases -> (its output, True = it ran over its time: what it sent may still land)"""
            try:
                out = safe("uploadpar.mjs", ",".join(ps), "session_base.txt", uf, timeout=2400)
            except subprocess.TimeoutExpired:   # review r8: ran over: unconfirmed, the verify below decides (never a crash)
                return "uploadpar ran over 2400 s: files unconfirmed", True
            for p in ps:
                if f"{p}: uploaded " in out:   # a run that broke before its last line says nothing about any file
                    m = re.search(rf"^{re.escape(p)} NOT CONFIRMED FILES (\S+)$", out, re.M)
                    open(lostf[p], "w").write("\n".join(m[1].split(",")) if m else "")
            return out, "RANOVER" in out   # review r10: the run stopped itself at its own limit: the same rule (no second send)

        send = list(ok); full = {p: list(U[p]["files"]) for p in ok}; late = set()   # late = the upload ran over: what it sent may still land
        if True:
            # 2026-11-29 website worker: a job put back after a logout runs this step again; uploadpar.mjs does not look first
            # Mac 2026-12-15: the owner's runs too (b18: a stopped phase_a re-run uploaded BRT3706/CCC2817/CDT2000's first PDF a second time)
            for p in ok:
                n, rows = _pdf_rows(p)
                # owner 2026-12-14 (DBB1830): the list did not read -> read it once more, then go on without uploading (never a stop). An empty list of a
                # case an earlier run already worked on is read twice as well (playbook 06: the whole set goes again only when two reads show none)
                if n < 0 or (n == 0 and p in made_ids):
                    n, rows = _pdf_rows(p)
                if n >= len(U[p]["files"]):
                    print(f"   {p}: {n} PDF rows already in Merimen, not uploaded again"); send.remove(p)
                elif n < 0:  # review r6: no upload on a list that did not load (the case may hold its PDFs from another batch folder)
                    print(f"   {p}: the Merimen document list did not read twice: not uploaded again (a duplicate is worse), carrying on"); send.remove(p)
                elif n > 0:
                    # owner 2026-12-14 (DBB1830 had 1 of 2): upload ONLY the missing PDFs, never the ones already there
                    miss = docs_missing(U[p]["files"], n, rows, _lost(p))
                    if not miss:
                        print(f"   {p}: {n} of {len(U[p]['files'])} PDF rows in Merimen and it is not clear which is missing: not uploaded again (a duplicate is worse), carrying on"); send.remove(p); continue
                    print(f"   {p}: {n} of {len(U[p]['files'])} PDF rows in Merimen: uploading only the missing {len(miss)} ({', '.join(x['fdesc'] for x in miss)})")
                    U[p]["files"] = miss
                    json.dump(U, open(uf, "w"), indent=1)
        if send:
            out, over = _upload(send); late |= set(send if over else ())
            print("\n".join("   " + l for l in out.splitlines() if "uploaded" in l or "skip" in l.lower()))
            # verify: every case must now list all its PDF rows (docsInList counts photos too, so check PDF rows only).
            # owner 2026-12-14: still short -> ONE more try with only the missing ones, then carry on (never a stop)
            for p in send:
                n, rows = _pdf_rows(p)
                if n == 0:  # playbook 06: the whole set goes again only when two reads show no document at all
                    n, rows = _pdf_rows(p)
                if not 0 <= n < len(full[p]) or os.environ.get("MRM_WORKER") != "1":
                    continue
                if over:   # r9: the killed run's popup may still be uploading: a second try could send the same PDF twice
                    print(f"   {p}: upload ran over 2400 s: unconfirmed, not sent again"); continue
                miss = docs_missing(full[p], n, rows, _lost(p))
                if not miss:
                    print(f"   {p}: {n} of {len(full[p])} PDF rows after the upload and it is not clear which is missing: not sent again"); continue
                U[p]["files"] = miss; json.dump(U, open(uf, "w"), indent=1)
                print(f"   {p}: {n} of {len(full[p])} PDF rows after the upload: one more try with the missing {len(miss)}")
                if _upload([p])[1]:
                    late.add(p); print(f"   {p}: the second upload ran over 2400 s")
                _pdf_rows(p)
        # what each case's list holds in the end. Short, not read or one too many never stops the case; the website worker makes this line a note
        # on the finished case (mac_run.py _checks_a; playbook 06 "carries on with a note"), and does this step once more when the list did not load
        for p in ok:
            n, rows = last[p]; want = len(full[p]); miss = docs_missing(full[p], n, rows, _lost(p), say=True) if n >= 0 else []
            how = ", nothing was sent" if n < 0 and p not in send else ", the upload ran over its time" if n < want and p in late else ""
            print(f"   {p}: PDF rows in Merimen = {'?' if n < 0 else n} of {want}" + (f", missing {', '.join(x['fdesc'] for x in miss)}" if miss else "")
                  + how + ("" if n >= want else "   [not blocking, carrying on]"))

    @step("10 photo upload")
    def s10():
        # user 2026-11-04: upload in Phase A with the model's names (the user may name slowly); a case the user ALREADY marked
        # 完成 (Claude passes DONE_PLATES=P1,P2 after reading db status) is left for phase_b.py, which uploads it with the final names.
        done = set(filter(None, os.environ.get("DONE_PLATES", "").split(",")))
        todo, resume = [], []
        worker = os.environ.get("MRM_WORKER") == "1"
        try:
            with open(os.path.join(H, "photoplan.json")) as f: plan = json.load(f)
        except (OSError, ValueError): plan = {}
        # 2026-11-29 website worker: a case marked 完成 is still checked, so an upload cut off by a logout is finished (with the
        # model's names; Phase B then relabels) instead of leaving Phase B a short list it cannot fix. On the Mac unchanged.
        for p in [x for x in ok if x not in unnamed and (worker or x not in done)]:
            bare = sum(1 for x in plan.get(p) or [] if not str(x[2] or "").strip())
            if bare and not TEST:   # 2026-12-22: a photo goes up with a name or not at all: Phase B tells the photos in Merimen apart by their names
                print(f"   {p}: {bare} photo(s) have no name yet — left for phase_b.py (all go up with the final names)"); continue
            have = count_line(safe("chkorder.mjs", p, *I[p]))
            m = re.search(r"photos (\d+) plan (\d+)", have)
            if not TEST and worker and m and 0 < int(m.group(1)) < int(m.group(2)):
                # 2026-11-29 website worker: an upload cut off by a logout is put back and run again: resume after a clean first k
                # photos (photos.py FORCE=1), else a line says what is short and Phase B sends it (playbook 06). Never a silent short list
                print(f"   {p}: {have.strip()[:70]} — resuming after them"); resume.append(p)
            elif p in done:
                print(f"   {p}: marked 完成 — left for phase_b.py (final names)")
            elif TEST or (m and m.group(1) != "0"):   # 2026-11-04: ANY photo already in Merimen -> never upload again (batch 8: 3 cases got every photo twice)
                print(f"   {p}: {have.strip()[:70]} — skipped (already has photos)")
            else:
                todo.append(p)
        def photos_upload(pl, env=None):
            cmd = [sys.executable, os.path.join(os.path.dirname(__file__), "photos.py"), "upload", b, *pl]
            if not getattr(_TL, "lane", None):
                subprocess.run(cmd, env=env); return
            # two lanes: photos.py's lines come through this lane's print (whole lines), as they are written
            pr = subprocess.Popen(cmd, env={**(env or os.environ), "PYTHONUNBUFFERED": "1"}, stdout=subprocess.PIPE, text=True, errors="replace")
            for l in pr.stdout:
                print(l.rstrip("\n"), flush=True)
            pr.wait()
        if todo and not TEST:
            photos_upload(todo)
        if resume:
            photos_upload(resume, env={**os.environ, "FORCE": "1"})

    @step("11 car-model report")
    def s11():
        vmm = re.search(r"\{.*\}", safe("vmodel.mjs", os.path.join(b, "_ids_ok.txt")), re.S)
        try: vm = json.loads(vmm.group(0)) if vmm else None
        except ValueError: vm = None   # the text of an error has braces too
        if vm is None:   # review r10/r11: no JSON (Chrome not reached): no crash, and the rows already in the report stay as they are
            print("   car-model report not read (vmodel.mjs printed nothing)"); return
        rows = ["| 车牌 | Registration Date | RC 资料 | Merimen 选的车型 | 车型年份范围 | 选择理由 |", "|---|---|---|---|---|---|"]
        for p in ok:
            v = data[p]["case"]["veh"]; reg = data[p]["report"]["veh"].get("jpjReg", "")
            m = vm.get(p, ""); rng = re.search(r"\[([^\]]+)\]\s*$", m); name = re.sub(r"\s*\[[^\]]+\]\s*$", "", m)
            green = any(o["v"] == v.get("modelValue") and o.get("c", "").endswith("1") for o in opts.get(v["make"].upper(), []))
            rc = f"{v.get('rcModel','')} · {v.get('cc','')}cc · {v.get('fuel','')} {v.get('transmission','')}".strip()
            rows.append(f"| {p} | 📅 `{reg}` | {rc} | {name} | 📅 `{rng.group(1) if rng else ''}` | {'' if green else '⚠️ no price data '}{'' if v.get('modelStatus', 'OK') == 'OK' else '⚠️ closest option (not exact) '}(reason: Claude fills) |")
        # 2026-11-04: MERGE with the rows already there (a partial re-run for 1 plate wiped the other 7 cases' rows in batch 9)
        f = os.path.join(b, "car_model_report.md"); new = {r.split("|")[1].strip(): r for r in rows[2:]}
        old = [l for l in (open(f).read().splitlines() if os.path.exists(f) else []) if l.startswith("| ") and not l.startswith("| 车牌")]
        keep = [l for l in old if l.split("|")[1].strip() not in new]
        rows = rows[:2] + keep + list(new.values())
        open(f, "w").write("\n".join(rows) + "\n"); print("\n".join(rows))

    if REDO:
        for n, fn in (("5", s5), ("6", s6), ("12", lambda: (s12(), headstart_early())), ("7", s7), ("8", s8), ("10", s10)):
            if n in REDO: fn()
    elif not LANES:
        # LANES=0: one step after the other, the order before the lanes
        s5(); s6(); s9(); s12(); headstart_early(); s7(); s8(); s10(); s11()
    else:
        run_lanes(s5, s6, s9, s12, headstart_early, s7, s8, s10, s11)

    T["TOTAL"] = round(time.time() - t_all, 1)   # wall time (with two lanes: less than the sum of the steps)
    json.dump(T, open(os.path.join(b, "phase_a_timing.json"), "w"), indent=1)
    print("\nTIMING (s):", json.dumps(T))
    if unnamed: sys.exit(1)   # said in step 9


if __name__ == "__main__":
    main()
