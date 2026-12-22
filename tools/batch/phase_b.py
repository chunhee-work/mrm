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
  3 photos (user 2026-11-04). "3 photos: start" is printed first: nothing was written in Merimen before that line, so the worker puts
    a run that crashed before it back by itself, and leaves one that broke after it for a person (playbook 06)
    - not in Merimen yet (the user pressed 完成 before Phase A reached the upload) -> upload with the final names and order;
    - already uploaded in Phase A with the model's names -> check Merimen = old plan, relabel_ui (changed names), reorder_ui
      (changed order), check Merimen = new plan
Then Claude: REVISE agent (only if something changed) -> apply_plan.py for these plates (ends with finish.py).
"""
import json, os, re, subprocess, sys, time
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
    for every photo, matched by the original file (src)."""
    lab = {}; ordm = {}; pos = {}
    for j, x in enumerate(new):
        pos.setdefault(x[0], []).append((j + 1, x[2]))
    for i, x in enumerate(old):
        j, nm = pos[x[0]].pop(0) if pos.get(x[0]) else (i + 1, x[2])
        if nm != x[2]:
            lab[str(i + 1)] = [x[2], nm]
        ordm[str(i + 1)] = [nm, j]
    return lab, ordm


def heal(p, old, new, labels_file):
    """2026-11-12 batch 11 (TCG9645, VGL7278): photos whose upload was retried land at the END in Merimen, so the order
    no longer matches the Phase A plan. Labels were set per file at upload, so match Merimen's photos to the plan by label:
    in-order blocks first (difflib), the moved photos by label. Refuse (None) when a moved photo's label is shared by
    photos that get different final names - then it really is ambiguous and needs a hand fix."""
    import difflib
    try: M = json.load(open(labels_file))
    except (OSError, ValueError): return None
    oldl = [x[2] for x in old]
    if sorted(M) != sorted(oldl): return None
    lab0, ordm0 = maps(old, new)          # keyed by OLD plan position
    newname = {i: ordm0[str(i + 1)][0] for i in range(len(old))}; newpos = {i: ordm0[str(i + 1)][1] for i in range(len(old))}
    assign = {}
    for a, b2, size in difflib.SequenceMatcher(None, M, oldl, autojunk=False).get_matching_blocks():
        for k in range(size): assign[a + k] = b2 + k
    free = [i for i in range(len(oldl)) if i not in assign.values()]
    for m in range(len(M)):
        if m in assign: continue
        cand = [i for i in free if oldl[i] == M[m]]
        if len({newname[i] for i in cand}) > 1: return None
        assign[m] = cand[0]; free.remove(cand[0])
    lab, ordm = {}, {}
    for m, i in assign.items():
        if newname[i] != M[m]: lab[str(m + 1)] = [M[m], newname[i]]
        ordm[str(m + 1)] = [newname[i], newpos[i]]
    if sorted(v[1] for v in ordm.values()) != list(range(1, len(M) + 1)): return None
    return lab, ordm


def redrop(p, ids, old, new, lf, b):
    """2026-12-06: Merimen holds FEWER photos than the Phase A plan (a photo dropped at upload and the one re-upload round of
    photos.py did not bring it back). Before: "NOT relabelled, fix by hand". Now the dropped photo is sent once more, with its
    final name, and the old plan is rewritten to what Merimen then holds, so heal() below relabels and reorders by label.
    Which photo is absent comes from the label COUNTS (not from chkorder's order walk, which reads a photo that was re-sent to
    the end as MISSING again: DCD4004, 7 photos stored twice). It is refused (None) when the labels in Merimen are not a part
    of the plan's labels, when an absent label belongs to more than one photo, when a file is in the plan twice, when two reads
    of the list differ, and after the one try (marker redrop_<P>). Mac only."""
    from collections import Counter
    mark = os.path.join(b, f"redrop_{p}")
    def read():
        os.environ["LABELS_OUT"] = lf
        try: safe("chkorder.mjs", p, *ids)
        finally: os.environ.pop("LABELS_OUT", None)
        try: return json.load(open(lf))
        except (OSError, ValueError): return None
    try: M = json.load(open(lf))
    except (OSError, ValueError): return None
    oldl = [x[2] for x in old]
    gone = Counter(oldl) - Counter(M)
    if os.path.exists(mark) or not M or Counter(M) - Counter(oldl) or sum(gone.values()) != len(old) - len(M) \
            or any(oldl.count(l) != 1 for l in gone) or read() != M:
        return None
    idx = [i for i, l in enumerate(oldl) if l in gone]; js = []
    for i in idx:
        j = [k for k, x in enumerate(new) if x[0] == old[i][0]]
        if len(j) != 1 or sum(1 for x in old if x[0] == old[i][0]) != 1: return None
        js.append(j[0])
    open(mark, "w").close()
    for j in js:   # photoplan.json holds the final plan by now: slice [j, j+1) = that file with its final name
        try:
            o = run("uploadphotos.mjs", p, *ids, str(j), str(j + 1), timeout=1200)  # review r13: above the script's 900 s wait
        except subprocess.TimeoutExpired:  # review r14: a run over its limit is a cut upload, never a crash of Phase B
            o = "ABORT batch (ran over)"
        if any(x in o for x in LOGOUT) or "reading 'value'" in o or "ABORT batch" in o or "docs now" not in o:   # never sent again blind; r14: only a finished upload counts
            print(f"   {p}: re-upload of the dropped photo stopped (logout or page not loaded)"); return None
    time.sleep(10)
    M2 = read()
    old2 = [x for i, x in enumerate(old) if i not in idx] + [list(new[j]) for j in js]
    if M2 is None or sorted(M2) != sorted(x[2] for x in old2):
        print(f"   {p}: after the re-upload Merimen has {len(M2 or [])} photos, the plan {len(old2)}"); return None
    print(f"   {p}: {len(js)} dropped photo(s) sent again with the final name (once): {[new[j][2] for j in js]}")
    return old2, (len(M2), sum(1 for a, x in zip(M2, old2) if a != x[2]))


def done_clean(p, chk, n):
    """Website worker: Merimen now holds exactly the new plan -> the kept pre-Phase-B plan and the upload marker are spent (a later
    完成 starts from photoplan.json). Kept when it does not match, so a put-back still compares with what Merimen had."""
    m = re.search(r"photos (\d+) plan (\d+) mismatch (\d+)", chk or "")
    if m and int(m.group(1)) == int(m.group(2)) == n and int(m.group(3)) == 0:
        for f in (f"oldplan_{p}.json", f"phase_b_upload_{p}"):
            try: os.remove(os.path.join(sys.argv[1], f))
            except OSError: pass


def healable(p, chk, lf, newplan):
    """Website worker: every photo is in but out of order, and Merimen already carries the FINAL names (a re-sent upload that
    landed at the end, or a reorder that did not fully land): keep the final plan as the old plan, so the next 完成 reorders by
    label (heal) instead of stopping for a hand fix. Prints HEALABLE <P> for the worker's stop text."""
    m = re.search(r"photos (\d+) plan (\d+) mismatch (\d+)", chk or "")
    try: ML = json.load(open(lf))
    except (OSError, ValueError): ML = None
    if m and int(m.group(1)) == int(m.group(2)) == len(newplan) and int(m.group(3)) > 0 \
            and ML is not None and sorted(ML) == sorted(x[2] for x in newplan):
        json.dump(newplan, open(os.path.join(sys.argv[1], f"oldplan_{p}.json"), "w"))
        try: os.remove(os.path.join(sys.argv[1], f"phase_b_upload_{p}"))
        except OSError: pass
        print(f"   HEALABLE {p}")


def main():
    b, db, plates = sys.argv[1], sys.argv[2], sys.argv[3:]
    rep = os.path.join(b, "report")
    data = {p: json.load(open(os.path.join(b, "data", p + ".json"))) for p in plates}
    before = {p: names(os.path.join(rep, f"final_{p}.json")) for p in plates}       # Phase A = the model's names
    PPF = os.environ.get("PHOTOPLAN") or os.path.join(H, "photoplan.json")
    oldplan = {p: json.load(open(PPF)).get(p, []) for p in plates}
    fileplan = dict(oldplan)
    WORKER = os.environ.get("MRM_WORKER") == "1"
    if WORKER:
        # 2026-11-29 website worker: a run put back after a logout must compare Merimen with the plan from BEFORE this Phase B
        # (step 2 below already rewrote photoplan.json with the final names). Kept per case until the worker's Phase B ends clean.
        for p in plates:
            f = os.path.join(b, f"oldplan_{p}.json")
            if os.path.exists(f):
                oldplan[p] = json.load(open(f))
            elif not TEST:
                json.dump(oldplan[p], open(f, "w"))
    I = ids(os.path.join(b, "ids.txt")); have = {}
    zero2 = set()   # 2026-12-22: plates whose list THIS run read as 0 twice (both reads readable): photos.py need not read it a third and fourth time
    if not TEST:   # a marker from an earlier run says nothing about this one (names_ready_<P> = final names, photo plan and draft of this run are written)
        for p in plates:
            try: os.remove(os.path.join(b, "db", f"names_ready_{p}"))
            except OSError: pass
        wait_login(start=True)
        for p in plates:   # Merimen vs the OLD plan, before the plan file changes
            lf = os.path.join(b, f"merimen_labels_{p}.json"); os.environ["LABELS_OUT"] = lf
            o = ([l for l in safe("chkorder.mjs", p, *I[p]).strip().splitlines() if " photos " in l] or [""])[-1]; m = re.search(r"photos (\d+) plan (\d+) mismatch (\d+)", o)
            os.environ.pop("LABELS_OUT", None)
            if not m:   # no count line (a logged-out or broken page): unreadable, never "0 photos". Raised with a clear reason: the
                # worker puts a crashed run back by itself (nothing was changed yet), where a STOP would wait for a person
                raise RuntimeError(f"{p}: the photo list in Merimen could not be read (chkorder.mjs printed no count line)")
            have[p] = (int(m.group(1)), int(m.group(3))) if m else (0, 0)
            if m and int(m.group(1)) == 0:   # 2026-11-12: a flaky page load reads 0 photos -> read once more before deciding "upload"
                os.environ["LABELS_OUT"] = lf
                o = ([l for l in safe("chkorder.mjs", p, *I[p]).strip().splitlines() if " photos " in l] or [""])[-1]; m = re.search(r"photos (\d+) plan (\d+) mismatch (\d+)", o)
                os.environ.pop("LABELS_OUT", None)
                if not m:  # review r4: the second read printed no count line: not read is never "0 photos" (a second upload)
                    raise RuntimeError(f"{p}: the photo list in Merimen could not be read (chkorder.mjs printed no count line)")
                have[p] = (int(m.group(1)), int(m.group(3)))
                # an upload was cut off here before: photos may be there, so photos.py keeps its own full check
                if have[p][0] == 0 and not os.path.exists(os.path.join(b, f"phase_b_upload_{p}")): zero2.add(p)
            if WORKER and m and int(m.group(1)) == int(m.group(2)) == len(fileplan[p]) > 0 and int(m.group(3)) == 0 \
                    and [x[2] for x in oldplan[p]] != [x[2] for x in fileplan[p]]:  # chkorder reads labels only: they must tell the plans apart
                # Merimen holds exactly the plan file (a hand fix, or a put-back whose relabel had finished): that is the old plan now
                oldplan[p] = fileplan[p]; json.dump(oldplan[p], open(os.path.join(b, f"oldplan_{p}.json"), "w"))
    o = subprocess.run([sys.executable, ND, "final", rep, db, *plates], capture_output=True, text=True)
    fo = (o.stdout + o.stderr).strip()
    print("1 final names:", fo[-400:])
    for l in fo.splitlines():  # review r14: the NEEDS A NAME stop line in full, however long the cut above is
        if "NEEDS A NAME" in l and l not in fo[-400:]: print(l)
    if o.returncode != 0:   # review 2026-12-18: the old final_<P>.json (model names) must never stand in for the user's final names
        print(f"STOP: {' '.join(plates)} naming.py final failed (exit {o.returncode}): no final names, nothing was changed in Merimen"); sys.exit(1)
    stop = "STOP" in fo   # no names_ready_<P> below when a name is still open
    o = subprocess.run([sys.executable, ND, "plan", rep, b, *plates], capture_output=True, text=True)
    print("2 photoplan:", (o.stdout + o.stderr).strip()[-200:])
    if o.returncode != 0:
        print(f"STOP: {' '.join(plates)} naming.py plan failed (exit {o.returncode}): no photo plan, nothing was changed in Merimen"); sys.exit(1)
    stop = stop or "STOP" in (o.stdout + o.stderr)
    newplan = {p: json.load(open(PPF)).get(p, []) for p in plates}
    # 2026-12-22 speed job: the Step 2 draft needs only the final names, never the photos in Merimen, so it is built BEFORE the photo work
    # (it used to wait for the whole upload / relabel). Then names_ready_<P> says: final names, extras, photoplan and draft are written.
    # Nothing the planner or apply_plan reads is written after this point (photo work only talks to Merimen and writes relabel_/reorder_/oldplan_ files).
    for p in plates:
        fin = os.path.join(rep, f"final_{p}.json"); after = names(fin)
        changed = sorted({n for n in after if n} - {n for n in before[p] if n})
        gone = sorted({n for n in before[p] if n} - {n for n in after if n})
        cat = os.path.join(H, "s2", f"cat_{p}.json")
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
                print(f"   NOTE {p}: draft plan failed (exit {r.returncode}): {' '.join((r.stderr or r.stdout or '').split())[-120:]}")
        print(f"4 {p}: new names {changed or '-'} | removed {gone or '-'}" + ("" if os.path.exists(cat) else " | NO head-start catalogue"))
        json.dump({"new": changed, "removed": gone}, open(os.path.join(b, f"revise_{p}.json"), "w"), indent=1)
        if not TEST and not stop and after and newplan[p] and os.path.exists(os.path.join(rep, f"extras_{p}.json")):
            os.makedirs(os.path.join(b, "db"), exist_ok=True)
            mk = os.path.join(b, "db", f"names_ready_{p}"); tmp = mk + f".{os.getpid()}.tmp"
            open(tmp, "w").write(str(int(time.time()))); os.replace(tmp, mk)   # one atomic write
    print("3 photos: start", flush=True)   # read by the worker (mac_run.photo_stage): the first write to Merimen of this run comes after this line
    up = [p for p in plates if not TEST and have[p][0] == 0]
    if WORKER and not TEST:  # an upload of this Phase B cut off by a logout: photos.py resumes after the photos already there
        up += [p for p in plates if p not in up and os.path.exists(os.path.join(b, f"phase_b_upload_{p}"))]
        for p in up:
            open(os.path.join(b, f"phase_b_upload_{p}"), "w").close()
    if up:   # PHOTOS_ZERO_READ: the plates this run read as 0 twice (photos.py then skips its own two extra reads, see photos.py resume_point)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "photos.py"), "upload", b, *up],
                       env={**os.environ, "PHOTOS_ZERO_READ": ",".join(p for p in up if p in zero2)})
    for p in plates:
        if not TEST and not WORKER and p not in up and 0 < have[p][0] < len(oldplan[p]):
            r = redrop(p, I[p], oldplan[p], newplan[p], os.path.join(b, f"merimen_labels_{p}.json"), b)
            if r: oldplan[p], have[p] = r
        lab, ordm = maps(oldplan[p], newplan[p])
        print(f"3 {p}: " + ("upload with final names" if p in up else f"relabel {len(lab)} · reorder {sum(1 for k, v in ordm.items() if int(k) != v[1])}"))
        json.dump(lab, open(os.path.join(b, f"relabel_{p}.json"), "w")); json.dump(ordm, open(os.path.join(b, f"reorder_{p}.json"), "w"))
        if p in up and WORKER and not TEST:
            lf = os.path.join(b, f"merimen_labels_{p}.json"); os.environ["LABELS_OUT"] = lf
            last = safe("chkorder.mjs", p, *I[p])
            os.environ.pop("LABELS_OUT", None)
            print("   " + count_line(last)[:150])
            done_clean(p, last, len(newplan[p]))
            healable(p, last, lf, newplan[p])   # the marker goes with it, so the next 完成 takes the relabel/reorder path below
        if TEST or p in up:
            continue
        n, bad = have[p]
        if bad or n != len(oldplan[p]):
            healed = heal(p, oldplan[p], newplan[p], os.path.join(b, f"merimen_labels_{p}.json"))
            if healed is None:
                print(f"   {p}: Merimen has {n} photos / {bad} mismatches vs the Phase A plan -> NOT relabelled, fix by hand (playbook 06)"); continue
            lab, ordm = healed
            json.dump(lab, open(os.path.join(b, f"relabel_{p}.json"), "w")); json.dump(ordm, open(os.path.join(b, f"reorder_{p}.json"), "w"))
            print(f"   {p}: {bad} photos were out of order after the upload -> matched by label: relabel {len(lab)} · reorder {sum(1 for k, v in ordm.items() if int(k) != v[1])}")
        relabelled = not lab
        if lab:   # one case at a time: parallel relabel windows close each other's popups (batch 8)
            os.environ["EXPECT_ROWS"] = str(n or len(oldplan[p]))   # the photo list is the Relabel page with exactly this many rows (also under 21 photos)
            ro = (safe("relabel_ui.mjs", *I[p], json.dumps(lab), "save") or "").strip().splitlines()
            os.environ.pop("EXPECT_ROWS", None)
            print("   " + (ro[-1:] or [""])[0][:150])
            relabelled = bool(ro) and ro[-1].strip() == "saved" and any(re.match(r"set \d+ bad \[\]$", l.strip()) for l in ro)
            if WORKER and relabelled and sorted(v[1] for v in ordm.values()) == list(range(1, len(newplan[p]) + 1)) \
                    and sorted(x[0] for x in oldplan[p]) == sorted(x[0] for x in newplan[p]):  # every photo matched by its own file
                # the names are saved, the order not yet: Merimen now holds the final names in its current order. Kept as the old
                # plan, so a put-back after a logout in the reorder below only reorders (maps() by file: no relabel)
                json.dump([newplan[p][ordm[str(i)][1] - 1] for i in range(1, len(ordm) + 1)], open(os.path.join(b, f"oldplan_{p}.json"), "w"))
        if any(int(k) != v[1] for k, v in ordm.items()):
            os.environ["EXPECT_ROWS"] = str(len(ordm))
            print("   " + ((safe("reorder_ui.mjs", *I[p], os.path.join(b, f"reorder_{p}.json"), "save")or "").strip().splitlines() or [""])[-1][:150])
            os.environ.pop("EXPECT_ROWS", None)
        lf = os.path.join(b, f"merimen_labels_{p}.json")
        if WORKER: os.environ["LABELS_OUT"] = lf
        last = safe("chkorder.mjs", p, *I[p])
        os.environ.pop("LABELS_OUT", None)
        print("   " + count_line(last)[:150])
        if WORKER:
            done_clean(p, last, len(newplan[p]))
            # only when every label really is the final one (the relabel saved), and not again after a heal that did not land
            # (the old plan was already this final plan): then the reorder cannot land on its own -> the stop says fix by hand
            if relabelled and oldplan[p] != newplan[p]:
                healable(p, last, lf, newplan[p])

if __name__ == "__main__":
    main()
