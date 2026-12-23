#!/usr/bin/env python3
"""Phase B for the cases the user marked 「完成」 (one or more), run as soon as each one is done.

  python3 phase_b.py <batch_dir> <db_dir> PLATE [PLATE ...]
  TEST=1 ...   no Merimen writes: builds the final names + photoplan (PHOTOPLAN=<file> to write elsewhere) and the new draft plan only

<db_dir> = ArtifactData dump of the 照片命名台 collections `names` and `orders` (naming.py final reads it).
Steps per case, in the order they run (the numbers are the ones in the printed lines; 4 runs before 3 since 2026-12-22):
  1 final names (user edits + rules)
  2 photoplan in the final order
  4 new Step 2 draft from the final names, and the list of photo names that changed since the head start (= what the REVISE planning
    agent must look at); then the marker db/names_ready_<PLATE> (all files the planner reads are written)
  3 photos (user 2026-11-04). "3 photos: start" is printed first: nothing was written in Merimen before that line (the worker reads it)
    - not in Merimen yet (the user pressed 完成 before Phase A reached the upload) -> upload with the final names and order;
    - already uploaded in Phase A with the model's names -> Merimen's list is matched to the plan by name, photos that are not there are
      sent (dropped at the upload, or added on the website since), relabel_ui (changed names), reorder_ui (changed order), check
    Merimen's own list decides at every step (class Photos), so a run that was cut off is simply run again
Then Claude: REVISE agent (only if something changed) -> apply_plan.py for these plates (ends with finish.py).
"""
import json, os, re, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mrm import H, safe, count_line, ids, wait_login, run, LOGOUT

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ND = os.path.join(REPO, "tools", "naming-desk", "naming.py")
TEST = os.environ.get("TEST") == "1"
SUF = "_test" if TEST else ""   # TEST never overwrites the real s2 files


def names(f):
    try: return [r.get("name") for r in json.load(open(f))]
    except (OSError, ValueError): return []


def maps(old, new):
    """relabel map {pos: [old name, new name]} on the CURRENT (old) order, and reorder map {pos: [name after relabel, new pos]}
    for every photo, matched by the original file (src). A photo that is stored twice: both get the same. One that is not in `new` keeps its
    name and place."""
    lab = {}; ordm = {}; pos = {}
    for j, x in enumerate(new):
        pos.setdefault(x[0], []).append((j + 1, x[2]))
    for i, x in enumerate(old):
        q = pos.get(x[0])
        j, nm = (q.pop(0) if len(q) > 1 else q[0]) if q else (i + 1, x[2])
        if nm != x[2]:
            lab[str(i + 1)] = [x[2], nm]
        ordm[str(i + 1)] = [nm, j]
    return lab, ordm


def fit(M, labels):
    """The plan places of Merimen's photos when its list is the plan's, in the plan's order, with some photos gone, and fits in exactly ONE way
    (the rule of photos.py one_way), else None: which of two photos with the same name is gone would be a guess."""
    def walk(ms, ls):
        at = []
        for i, l in enumerate(ls):
            if len(at) < len(ms) and ms[len(at)] == l: at.append(i)
        return at if len(at) == len(ms) else None
    first, last = walk(M, labels), walk(M[::-1], labels[::-1])
    return first if first is not None and first == [len(labels) - 1 - i for i in last[::-1]] else None


def match(M, old, new, own=None):
    """Which photo is which in Merimen: M = the names in its list, old = the plan it was given -> (rows, gone).
    rows: for each photo, in Merimen's order, its plan row [file, type, name]. One that cannot be told is [None, "", name], and with a 4th field when
    that makes no difference: the files it can be, which all get the same final name (the first one stands for it, for the name and the place).
    gone: the plan rows that are certainly not in Merimen; None = nothing is certain (a name the plan does not have, or has less often).
    A name was set per file at the upload, so a photo that was sent again and landed at the end (2026-11-12 batch 11, TCG9645, VGL7278) is found
    by its name: in-order blocks first (difflib), then the moved ones. A photo that is there twice: the copy goes with it.
    Not to be told: a name the plan does not have (someone changed it in Merimen or added a photo there), and photos that share a name when one of
    them moved, is gone or is there twice. Before 2026-12-22 one such photo, or one that was missing, left every new name of the case undone.
    own: the upload page's own count (photos.py keep_own): exactly so many photos are there = the first ones of the plan, although names repeat."""
    import difflib
    from collections import Counter
    final = {x[0]: x[2] for x in new}
    def told(x): return x if len(x) < 4 or (len({final.get(f) for f in x[3]}) == 1 and x[3][0] in final) else x[:3]   # a row of an earlier run: these names may differ now
    labels = [x[2] for x in old]; at = list(range(len(M))) if own == len(M) and M == labels[:own] else fit(M, labels)
    if at is not None: return [told(old[i]) for i in at], [x for i, x in enumerate(old) if i not in at]
    name = [v[0] for v in maps(old, new)[1].values()]; who = {}   # the final name of every plan row, and the plan places of every name
    for i, l in enumerate(labels): who.setdefault(l, []).append(i)
    got = {}
    for a, b, size in difflib.SequenceMatcher(None, M, labels, autojunk=False).get_matching_blocks():
        for k in range(size): got[a + k] = b + k
    odd = {l for m, l in enumerate(M) if m not in got} | {l for i, l in enumerate(labels) if i not in got.values()}   # moved, there twice or gone
    rows = []
    for m, l in enumerate(M):
        w = who.get(l, [])
        if m not in got and w: got[m] = ([i for i in w if i not in got.values()] or w)[0]
        if len(w) == 1 or (w and l not in odd): rows.append(told(old[got[m]])); continue
        can = [f for i in sorted(w, key=lambda i: i != got[m]) for f in (old[i][3] if len(old[i]) > 3 else [old[i][0]])]   # the paired one first
        rows.append(told([None, "", l, can]) if can and None not in can else [None, "", l])
    if Counter(M) - Counter(labels): return rows, None
    # certainly gone: the only photo of its name, and every photo of a name the list does not have at all (an upload cut off before them)
    return rows, [x for i, x in enumerate(old) if (len(who[x[2]]) == 1 or x[2] not in M) and i not in got.values()]


def moves(rows, new):
    """For the photos Merimen holds (rows, in its order): the relabel map, the reorder map (new places 1..n without a hole: a photo that is
    not in Merimen has none), and the rows as they stand after the relabel and after the reorder."""
    lab, ordm = maps([[x[3][0] if len(x) > 3 else x[0], x[1], x[2]] for x in rows], new)
    order = sorted(range(len(rows)), key=lambda i: ordm[str(i + 1)][1])
    for k, i in enumerate(order, 1): ordm[str(i + 1)][1] = k
    named = [[x[0], x[1], ordm[str(i + 1)][0]] for i, x in enumerate(rows)]
    return lab, ordm, named, [named[i] for i in order]


def holds(M, plans):
    """Which of `plans` Merimen's list shows: the one that has most of its names, then the one in the same order, then the newest -> (the plan, its
    files). A run that was cut off in a write never knows whether it landed, so the list decides. When two plans are both exactly this list (photos
    of one name were to change places), the photos in which they differ cannot be told: no file in their rows."""
    from collections import Counter
    best = max(plans, key=lambda x: (sum((Counter(M) & Counter(r[2] for r in x)).values()), [r[2] for r in x] == M))
    same = [x for x in plans if [r[2] for r in x] == M]
    return [r if all(x[i][0] == r[0] for x in same) else [None, "", r[2]] for i, r in enumerate(best)], {r[0] for r in best} - {None}


def rel(plan, b, p):
    """The plan with every photo as its path inside the case folder: the same photo when the batch folder was moved or is reached by another path."""
    d = os.path.join(b, p) + os.sep
    def cut(f): return f if not f or not os.path.isabs(f) else f[len(d):] if f.startswith(d) else f.rsplit(f"/{p}/", 1)[-1]
    return [[cut(x[0]), *x[1:]] for x in plan]


def before_plans(b, p, ppf):
    """The photo plans Phase A can have uploaded, the likeliest first (Merimen's list says which: holds): photos_plan_<P>.json (photos.py, before it
    sends the first photo; a second Phase A run may have named a photo anew since), report/before_<P>.json (kept by a run that did not reach its
    end, or a TEST), report/final_<P>.json (naming.py final, run by hand, writes the user's names there), and photoplan.json. That one is keyed by
    plate, so another case of the same car may have written it since: only when it names this batch's photos."""
    out = []
    try: out.append(rel(json.load(open(os.path.join(b, f"photos_plan_{p}.json"))), b, p))
    except (OSError, ValueError): pass
    for x in ("before", "final"):
        try: out.append([[r["src"], "", r["name"]] for r in json.load(open(os.path.join(b, "report", f"{x}_{p}.json")))])
        except (OSError, ValueError, KeyError): pass
    try: rows = json.load(open(ppf)).get(p, [])
    except (OSError, ValueError): rows = []
    if all(x[0].startswith(os.path.join(b, p) + os.sep) for x in rows): out.append(rel(rows, b, p))
    return out


SENDS = 2   # how often Phase B sends one photo that Merimen does not have
RAN_OVER = "ABORT batch (ran over)"


class Photos:
    """What Merimen holds for one case. <batch>/oldplan_<P>.json = {"plans": what the list can be, the newest first (holds() tells which), "sent":
    {file: times}}. It is written BEFORE every write to Merimen, so the next run (after a logout, a restart, a crash) goes on from Merimen's own
    list: no photo is sent twice and no name lands on another photo."""
    def __init__(self, p, ids, b, plans, keep):
        self.p, self.ids, self.b, self.keep = p, ids, b, keep
        self.f = os.path.join(b, f"oldplan_{p}.json"); self.own = os.path.join(b, f"photos_own_{p}"); self.M = None; self.count = None; self.line = ""; self.unsure = ()
        try: r = json.load(open(self.f))
        except (OSError, ValueError): r = None
        self.first = r is None   # no Phase B of this case ran before
        if self.first or isinstance(r, list): r = {"plans": [x for x in (r and rel(r, b, p), *plans) if x]}   # a list = the file of a run before 2026-12-22, which may have written a plan since
        self.sent = r.get("sent") or {}; self.note(r.get("plans") or [[]])

    def note(self, plans):
        self.plans = plans; self.now = False   # now = the last read is still what Merimen holds
        self.sent.update(dict.fromkeys(self.unsure, SENDS))   # may be there although it could not be told: never a second copy by a guess
        if not self.keep: return   # TEST writes nothing
        with open(self.f + ".tmp", "w") as h: json.dump({"plans": plans, "sent": self.sent}, h)
        os.replace(self.f + ".tmp", self.f)

    def look(self):
        """Reads the photo list -> count = (photos, plan, mismatch) against photoplan.json, None when it could not be read (never "0 photos")."""
        lf = os.path.join(self.b, f"merimen_labels_{self.p}.json")
        try: os.remove(lf)   # an older list is never taken for this read
        except OSError: pass
        self.line = count_line(safe("chkorder.mjs", self.p, *self.ids, env={"LABELS_OUT": lf}))
        m = re.search(r"photos (\d+) plan (\d+) mismatch (\d+)", self.line)
        try: self.M = json.load(open(lf)) if m else None
        except (OSError, ValueError): self.M = None
        self.count = tuple(int(x) for x in m.groups()) if m else None; self.now = True
        return self.count

    def rows(self, new):
        """match() for the list as last read; no rows when it is empty or was not read."""
        try: own = int(open(self.own).read())
        except (OSError, ValueError): own = None
        plan, files = holds(self.M or [], self.plans)
        rows, gone = match(self.M, plan, new, own) if self.M else ([], None)
        self.there = None if gone is None else files - {x[0] for x in gone}   # the photos that are or may be in Merimen; None = nothing is certain
        self.unsure = files - {x[0] for x in rows + (gone or [])} if rows else ()
        return rows

    def send(self, frm, to):
        """photoplan.json [frm, to) = photos of the final plan with their final names, in windows of 30. "" when the script says it ended, else why not."""
        most = 3600 * -(-(to - frm) // 30)   # as photos.py: the script gives up 900 s after the LAST photo that landed, and a minute before this limit it closes its page and ends
        try: o = run("uploadphotos.mjs", self.p, *self.ids, str(frm), str(to), "30", timeout=most, env={"MAX_S": str(most - 60)})
        except subprocess.TimeoutExpired: o = RAN_OVER   # review r14: a run over its limit is a cut upload, never a crash of Phase B
        if any(x in o for x in LOGOUT): wait_login(); return "Merimen logged out"   # the worker's run ends here (exit 75): the next one goes on from the list
        why = [l for l in o.splitlines() if "ABORT batch" in l or "reading 'value'" in l] or ([] if "docs now" in o else ["it did not end"])
        return why[0][:150] if why else ""

    def add(self, rows, new):
        """Photos of the final plan that Merimen does not have are sent with their final name (at the end; the reorder puts them in place):
        - dropped at the upload (2026-12-06; photos.py sent it once more already), or the rest of an upload that was cut off. Which ones they are
          comes from the list itself (match), never from chkorder's order walk, which reads a photo that was re-sent to the end as MISSING again
          (DCD4004, 7 photos stored twice);
        - added on the website after Phase A's upload (2026-12-22): its file is not in the old plan, so it was never sent.
        Only when two reads 10 s apart agree, and never when the list has a name nobody knows. -> the rows Merimen then holds."""
        if self.there is None: return rows
        try:   # photos.py ran over its time limit with these: its tab may go on sending them (as RAN_OVER below)
            self.sent.update({x[0]: SENDS for x in rel([[f] for f in json.load(open(os.path.join(self.b, f"photos_over_{self.p}.json")))], self.b, self.p)})
        except (OSError, ValueError): pass
        todo = [j for j, x in enumerate(new) if x[0] not in self.there and self.sent.get(x[0], 0) < SENDS]
        if not todo: return rows
        M = self.M; time.sleep(10); self.look()
        if self.M != M: return self.rows(new)
        if os.path.exists(self.own): os.remove(self.own)   # the list changes now
        parts = []
        for j in todo:
            if parts and parts[-1][1] == j: parts[-1][1] = j + 1
            else: parts.append([j, j + 1])
        for frm, to in parts:
            part = new[frm:to]; self.note([rows + part, rows])
            print(f"   {self.p}: {to - frm} photo(s) not in Merimen, sent with the final name: {[x[2] for x in part][:6]}", flush=True)
            why = self.send(frm, to)
            if why == RAN_OVER: self.sent.update({x[0]: SENDS for x in part}); self.note(self.plans)   # its tab may go on sending: never sent again (photos.py)
            if why: print(f"   {self.p}: that upload stopped before its end: {why}", flush=True); break
            for x in part: self.sent[x[0]] = self.sent.get(x[0], 0) + 1   # sent to the end: when Merimen still does not have it, once more, then never again
            rows = rows + part; self.note([rows])
        time.sleep(10); self.look()
        return self.rows(new)

    def finish(self, new):
        """What Merimen lacks, then the final names, then the final order, then the check line (the last one printed for this case)."""
        p = self.p; rows = self.rows(new)
        if rows: rows = self.add(rows, new)
        if rows:
            lab, ordm, named, placed = moves(rows, new); moved = sum(1 for k, v in ordm.items() if int(k) != v[1])
            left = [x[2] for x in rows if not x[0] and len(x) < 4]
            print(f"3 {p}: relabel {len(lab)} · reorder {moved}" + ("" if len(rows) == len(new) else f" ({len(rows)} photos in Merimen, {len(new)} on the naming page)"))
            if left: print(f"   {p}: {len(left)} photo(s) in Merimen cannot be told by name, left as they are: {left[:6]}")
            rf = os.path.join(self.b, f"reorder_{p}.json"); env = {"EXPECT_ROWS": str(len(rows))}   # the photo list = the Relabel page with exactly this many rows
            json.dump(lab, open(os.path.join(self.b, f"relabel_{p}.json"), "w")); json.dump(ordm, open(rf, "w"))
            def saved(*a):   # the page said that every name it has is the one we think, and that it was saved
                ro = (safe(*a, "save", env=env) or "").strip().splitlines(); print("   " + (ro[-1:] or [""])[0][:150])
                return bool(ro) and ro[-1].strip() == "saved" and any(re.match(r"(set|rows) \d+ bad \[\]$", l.strip()) for l in ro)
            ok = True
            if lab:   # one case at a time: parallel relabel windows close each other's popups (batch 8)
                self.note([named, rows]); ok = saved("relabel_ui.mjs", *self.ids, json.dumps(lab))
            if moved and ok:   # reorder_ui.mjs checks every name first: when the names did not land after all, it saves nothing
                self.note([placed, named, rows]); ok = saved("reorder_ui.mjs", *self.ids, rf)
        if not self.now: self.look()
        if rows and ok and self.M == [x[2] for x in placed]: self.note([placed])   # both writes are in: a later 完成 starts from exactly this
        print("   " + self.line[:150])


def main():
    b, db, plates = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3:]   # the node scripts run in ~/mrm-bot
    rep = os.path.join(b, "report"); many = len(plates) > 1; left = []
    def leave(p, why):
        """The owner's batches (several plates): one that cannot go on does not take the others with it. It is left out, that is said, and the run ends
        with exit 1. With one plate (the worker) the error is the run's own."""
        if not many: raise RuntimeError(why)
        plates.remove(p); left.append(p); print(f"STOP: {why}. {p} is left out, the other plates go on", flush=True)
    data = {}
    for p in list(plates):
        try:
            with open(os.path.join(b, "data", p + ".json")) as f: data[p] = json.load(f)
        except (OSError, ValueError) as e: leave(p, f"{p}: data/{p}.json could not be read ({e})")
    # the names the head start was made with (Phase A = the model's names). naming.py final writes over final_<P>.json at once, so they are kept
    # beside it until a run of this plate reaches its end: a run that broke and is started again, or a TEST, still finds what changed since
    bef = {p: os.path.join(rep, f"before_{p}.json") for p in plates}; told = {p: set() for p in plates}
    for p in plates:
        fin = os.path.join(rep, f"final_{p}.json")
        if os.path.exists(bef[p]):   # what the run before this one said had changed: it may be on the estimate by now, so a name that changed twice is told again
            try:
                with open(os.path.join(b, f"revise_{p}.json")) as f: r = json.load(f)
                told[p] = {*r["new"], *r["removed"]}
            except (OSError, ValueError, KeyError, TypeError): pass
        elif os.path.exists(fin): shutil.copyfile(fin, bef[p] + ".tmp"); os.replace(bef[p] + ".tmp", bef[p])
    before = {p: names(bef[p]) for p in plates}
    PPF = os.environ.get("PHOTOPLAN") or os.path.join(H, "photoplan.json")
    I = ids(os.path.join(b, "ids.txt"))
    C = {p: Photos(p, I.get(p, ()), b, before_plans(b, p, PPF), not TEST) for p in plates}
    zero = []   # plates whose list THIS run read as 0 twice (both reads readable)
    if not TEST:   # a marker from an earlier run says nothing about this one (names_ready_<P> = final names, photo plan and draft of this run are written)
        for p in plates:
            try: os.remove(os.path.join(b, "db", f"names_ready_{p}"))
            except OSError: pass
        wait_login(start=True)
        for p in list(plates):   # what Merimen holds, before anything changes
            for again in range(2):   # 2026-11-12: a flaky page load reads 0 photos -> read once more, 10 s later (playbook 06), before deciding "upload"
                if again: time.sleep(10)
                try: n = C[p].look()
                except subprocess.TimeoutExpired: n = None
                if n is None:   # no count line (a logged-out or broken page): unreadable, never "0 photos" (a second upload, review r4).
                    # Raised with a clear reason: the worker puts a crashed run back by itself, nothing was changed yet
                    leave(p, f"{p}: the photo list in Merimen could not be read (chkorder.mjs printed no count line)"); break
                if n[0]: break
            else:
                zero.append(p)
    for p in list(plates):   # one plate at a time: naming.py ends at the first plate it cannot do
        o = subprocess.run([sys.executable, ND, "final", rep, db, p], capture_output=True, text=True)
        fo = (o.stdout + o.stderr).strip()
        print("1 final names:", fo[-400:])
        for l in fo.splitlines():  # review r14: the NEEDS A NAME line in full, however long the cut above is (a note on the case)
            if "NEEDS A NAME" in l and l not in fo[-400:]: print(l)
        no = f"naming.py final failed (exit {o.returncode}): no final names"   # review 2026-12-18: the old final_<P>.json (model names) must never stand in for them
        if o.returncode == 0:
            o = subprocess.run([sys.executable, ND, "plan", rep, b, p], capture_output=True, text=True)
            print("2 photoplan:", (o.stdout + o.stderr).strip()[-200:])
            no = f"naming.py plan failed (exit {o.returncode}): no photo plan"
        if o.returncode == 0: continue
        print(f"STOP: {p} {no}, nothing was changed in Merimen")
        if not many: sys.exit(1)
        plates.remove(p); left.append(p)
    zero = [p for p in zero if p in plates]
    newplan = {p: rel(json.load(open(PPF)).get(p, []), b, p) for p in plates}
    # 2026-12-22 speed job: the Step 2 draft needs only the final names, never the photos in Merimen, so it is built BEFORE the photo work
    # (it used to wait for the whole upload / relabel). Then names_ready_<P> says: final names, extras, photoplan and draft are written.
    # Nothing the planner or apply_plan reads is written after this point (photo work only talks to Merimen and writes relabel_/reorder_/oldplan_ files).
    for p in plates:
        fin = os.path.join(rep, f"final_{p}.json"); after = names(fin)
        old, new = {n for n in before[p] if n}, {n for n in after if n}
        changed = sorted(new - (old - told[p])); gone = sorted((old | told[p]) - new)
        cat = os.path.join(H, "s2", f"cat_{p}.json")
        if not os.path.exists(cat) and not TEST:   # Phase A's head start left none: read it here, once (reads only)
            os.makedirs(os.path.dirname(cat), exist_ok=True); safe("selcat2.mjs", *I[p], "session_base.txt", f"s2/cat_{p}.json")
        if os.path.exists(cat):
            imp = data[p].get("report", {}).get("impact") or data[p]["case"]["acc"].get("impact", "front")
            r = subprocess.run([sys.executable, os.path.join(REPO, "typesafe", "step2_plan.py"), f"s2/cat_{p}.json", fin, imp,
                                f"s2/tick_{p}{SUF}.json", f"s2/miss_{p}{SUF}.json"], cwd=H, capture_output=True, text=True,
                               env={**os.environ, "VEHICLE": data[p]["case"]["veh"].get("modelText", "")})
            open(os.path.join(H, "s2", f"plan_{p}{SUF}.log"), "w").write(r.stdout + r.stderr)
            if r.returncode != 0:  # review r14: an older draft must not stay as if it were made on these names
                for n in (f"tick_{p}{SUF}.json", f"miss_{p}{SUF}.json"):
                    try:
                        os.remove(os.path.join(H, "s2", n))
                    except OSError:
                        pass
                print(f"   {p}: draft plan failed (exit {r.returncode}): {' '.join((r.stderr or r.stdout or '').split())[-120:]}")
        print(f"4 {p}: new names {changed or '-'} | removed {gone or '-'}" + ("" if os.path.exists(cat) else " | NO head-start catalogue"))
        json.dump({"new": changed, "removed": gone}, open(os.path.join(b, f"revise_{p}.json"), "w"), indent=1)
        if not TEST and after and newplan[p] and os.path.exists(os.path.join(rep, f"extras_{p}.json")):
            os.makedirs(os.path.join(b, "db"), exist_ok=True)
            mk = os.path.join(b, "db", f"names_ready_{p}"); tmp = mk + f".{os.getpid()}.tmp"
            open(tmp, "w").write(str(int(time.time()))); os.replace(tmp, mk)   # one atomic write
    print("3 photos: start", flush=True)   # read by the worker (mac_run.PHOTO_START): the first write to Merimen of this run comes after this line
    if zero:   # PHOTOS_ZERO_READ (2026-12-22): photos.py need not read these lists a third and fourth time. Never for a case a Phase B before this
        # one worked on (it may have sent photos): photos.py keeps its own full check there
        for p in zero: C[p].note([newplan[p], *C[p].plans])   # the plan before stays: when photos are there after all, the list says whose names they have
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "photos.py"), "upload", b, *zero],
                       env={**os.environ, "PHOTOS_ZERO_READ": ",".join(p for p in zero if C[p].first)})
    for p in list(plates):
        if TEST:
            lab, ordm, *_ = moves(C[p].plans[0], newplan[p]); print(f"3 {p}: relabel {len(lab)} · reorder {sum(1 for k, v in ordm.items() if int(k) != v[1])}"); continue
        try:
            if p in zero: print(f"3 {p}: upload with final names"); C[p].look()
            else: C[p].now = False   # read against the plan file before this run changed it: the check line is read again
            C[p].finish(newplan[p])
        except Exception as e:   # e.g. a relabel over its time limit
            if not many: raise
            leave(p, f"{p}: the photo work broke ({type(e).__name__}: {str(e)[:120]})"); continue
        # only when the photos are as the plan has them: the run that puts right the rest must still say which names changed (revise_<P>.json)
        n = C[p].count
        if n and n[0] == n[1] and not n[2] and os.path.exists(bef[p]): os.remove(bef[p])
    if left: sys.exit(1)


if __name__ == "__main__":
    main()
