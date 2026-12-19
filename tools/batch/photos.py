#!/usr/bin/env python3
"""Step 3 + 8 in parallel.

  python3 photos.py model  <batch_dir> [PLATE ...] # photo model for every case in <batch_dir>/meta.json (or only these plates), PAR_MODEL at once (default 3)
  python3 photos.py upload <batch_dir> [PLATE ...] # upload photos (photoplan.json) + chkorder, PAR cases at once (default 5)

<batch_dir> holds <PLATE>/ (original photos), meta.json {PLATE: "<Merimen model text>"}, ids.txt (PLATE cid ext), report/ (case_report output).
"""
import re, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mrm import H, LOGOUT, run, safe, par, ids, wait_login, close_tabs_if_alone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PT = os.path.join(REPO, "typesafe", "photo_train")
# 2026-12-06 Mac (ported 2026-12-11, web WUH1984 speed): seconds into each 10 s settle wait at which a quick read may end it (only when the
# whole plan is there, see settled()); 0 = off = the old fixed waits
try: POLL = float(os.environ.get("SETTLE_POLL", "3"))
except ValueError: POLL = 3.0


def model(b, plates=None):
    # META=<file>: e.g. meta_rc.json (RC make/model only) so the 照片命名台 can go out before step 1 is finished (user 2026-11-04)
    mf = os.environ.get("META") or os.path.join(b, "meta.json"); meta = json.load(open(mf))
    # Mac 2026-12-16 (user-approved, review E2): PLATE args = only those cases (a late pending case), so the rows of the cases the user
    # may be naming are never rewritten (new rows change the photo numbers under their edits)
    for p in plates or []:
        if p not in meta: print(p, f"NOT in {os.path.basename(mf)}: add its make/model first", flush=True)
    todo = [p for p in meta if not plates or p in plates]
    def one(p):
        r = subprocess.run([os.path.join(PT, ".venv/bin/python"), "case_report.py", os.path.join(b, p), p, meta[p], os.path.join(b, "report")],
                           cwd=PT, capture_output=True, text=True)
        line = (r.stdout + r.stderr).strip().splitlines()[-1:] or ["?"]
        print(p, line[0], flush=True)
    with ThreadPoolExecutor(int(os.environ.get("PAR_MODEL", "3"))) as ex:
        list(ex.map(one, todo))
    nd = os.path.join(REPO, "tools", "naming-desk", "naming.py")
    o = subprocess.run([sys.executable, nd, "build", os.path.join(b, "report"), mf], capture_output=True, text=True)
    print("NAMING PAGE BUILT -> publish report/naming.html now:", (o.stdout + o.stderr).strip().splitlines()[-1:], flush=True)


def resume_ok():
    """FORCE=1, or the website worker (MRM_WORKER=1, 2026-11-29): photos already in Merimen are resumed after (only from a clean first k,
    two agreeing reads; else a hand fix), never skipped in silence: the worker has no one to read a "skipped" line."""
    return os.environ.get("FORCE") == "1" or os.environ.get("MRM_WORKER") == "1"


def upload(b, plates):
    I = ids(os.path.join(b, "ids.txt")); plates = plates or list(I)
    wait_login()
    def one(p):
        c, e = I[p]
        def key(out):  # only chkorder's own lines: stderr noise (a Node warning with a pid) must not make two reads differ
            return tuple(l for l in (out or "").splitlines() if l.startswith(p + " MISSING") or l.startswith(p + " photos "))
        def exact(out, expect):
            """2026-12-06 (Mac): the list holds the WHOLE plan in the plan's order (count = plan = expect, mismatch 0, no MISSING line).
            Only this read may end a wait early: a page that loaded badly reads 0 or short, never the full list in order."""
            s = "\n".join(out or ())
            k = re.search(r"photos (\d+) plan (\d+) mismatch (\d+)", s)
            return bool(k) and expect is not None and "MISSING" not in s and int(k.group(1)) == int(k.group(2)) == expect and k.group(3) == "0"
        def settled(expect=None):
            """Two chkorder reads 10 s apart that agree (max 4 reads) -> that read, else None (playbook 06: two agreeing reads decide).
            2026-12-06 Mac (photo upload 127 s for 1 case, ~90 s of it these waits): with expect = the plan's photo count, a quick read
            ~SETTLE_POLL s (3) into each 10 s wait may answer at once, but ONLY when the whole plan is there in order (exact()).
            A short, empty, odd or unreadable list is never taken earlier than before: the read that counts still comes 10 s after
            the last one and two of those must agree, with the same maximum wait. SETTLE_POLL=0 = the old waits exactly."""
            last = None
            if POLL <= 0:
                expect = None
            for _ in range(4):
                t0 = time.time()
                if expect is not None:
                    time.sleep(min(POLL, 10))
                    out = key(safe("chkorder.mjs", p, c, e))
                    if exact(out, expect):
                        return "\n".join(out)
                    time.sleep(max(0.0, 10 - (time.time() - t0)))
                else:
                    time.sleep(10)
                out = key(safe("chkorder.mjs", p, c, e))
                if exact(out, expect):
                    return "\n".join(out)
                if out and out == last:
                    return "\n".join(out)
                last = out
            return None
        with open(os.path.join(H, "photoplan.json")) as f:
            plan = json.load(f).get(p)
        if not plan:
            print(p, "not in photoplan.json: skipped", flush=True); return
        names = [x[2] for x in plan]
        seen = {"out": None, "cut": False}   # 2026-12-06 Mac: resume_point's last settled read / an upload was cut by a logout
        once = lambda i: names.count(names[i]) == 1  # noqa: E731  a same-name photo that is short is never guessed (playbook 06)
        have = [l for l in key(safe("chkorder.mjs", p, c, e)) if l.startswith(p + " photos ")]  # never a stderr line read as "0 photos"
        m = re.search(r"photos (\d+)", have[-1] if have else "")
        if not m:
            print(p, "photo list unreadable: NOT uploaded, check by hand (playbook 06)", flush=True); return
        def one_way(have):
            """True when `have` fits the plan in order in exactly ONE way (photo_sync._one_way): else which copy is there is a guess."""
            ways = [1] + [0] * len(have)
            for n in names:
                for j in range(len(have), 0, -1):
                    if have[j - 1] == n:
                        ways[j] = min(2, ways[j] + ways[j - 1])
            return ways[len(have)] == 1
        def resume_point(zero_ok):
            """Where to go on when Merimen already holds photos: k when it holds exactly the first k in order and none of those k names comes
            again later (else which copy is there is a guess), 0 when two reads agree it holds none, else None (said why)."""
            # a first read of 0 (zero_ok) keeps the plain two-agreeing-reads rule (0 is what a badly loaded page reads too);
            # when photos were there or an upload ran, the whole plan in order may answer at once (exact())
            out = settled(None if zero_ok else len(names)); seen["out"] = out
            k = re.search(r"photos (\d+) plan (\d+)", out or "")
            mm = re.search(r"MISSING ([\d,]+)", out or "")
            if not k:
                print(p, "photo list unreadable or still moving: NOT uploaded, run again (playbook 06)", flush=True); return None
            k = int(k.group(1))
            if k > len(names):
                print(p, "more photos than the plan: some are there twice, delete the copies by hand (playbook 06)", flush=True); return None
            if k == len(names):
                bad = re.search(r"mismatch (\d+)", out or "")
                if bad and int(bad.group(1)):  # the right count but not the plan's photos: never "nothing to upload" without a word
                    print(p, "has as many photos as the plan but", bad.group(1), "do not match it: check by hand (playbook 06)", flush=True)
                else:
                    print(p, "already has every photo of the plan -> nothing to upload", flush=True)
                return k
            if k == 0 and not zero_ok:  # photos were there (or were just sent): a 0 now is a page that loaded badly, never "upload from 0"
                print(p, "the photo list reads 0 after photos were there or an upload ran (a logout cut it): NOT re-sent. If Merimen really has none, run again (a first read of 0 confirmed twice uploads from 0), else check by hand (playbook 06)", flush=True); return None
            tail = [str(i) for i in range(k, len(names))]
            if k and ((mm.group(1).split(",") if mm else []) != tail or not one_way(names[:k])):
                print(p, "photos already there are not a clean start of the plan: NOT uploaded, check by hand (playbook 06)", flush=True); return None
            return k
        def send(frm, to):
            """Mac 2026-12-15 (b18: 10 cases at once, each with its whole plan in one window, stalled - 17-49 photos in 930 s, then
            uploadphotos.mjs's 900 s wait cut them; chunks of 30 photos per call took ~23 s each, every case at once): upload
            plan[frm:to] in chunks of UPLOAD_CHUNK (default 30, 0 = one window as before), one after the other per case."""
            ch = int(os.environ.get("UPLOAD_CHUNK", "30"))
            end = min(to, len(names))
            if ch <= 0 or end - frm <= ch:
                return send1(frm, to)
            for a in range(frm, end, ch):
                if not send1(a, min(a + ch, end)):
                    return False
            return True
        def send1(frm, to):
            """Upload plan[frm:to] once. A logout is NEVER answered by running the same upload again (that re-sends what landed before it,
            DCD4004): after the relogin the list is read and the upload goes on from what is there. -> False when it had to stop."""
            try:
                o = run("uploadphotos.mjs", p, c, e, str(frm), str(to), timeout=3600)
            except subprocess.TimeoutExpired:  # review r15: the killed script's popup may still be sending: never resumed (round 9 rule)
                seen["cut"] = True
                print(p, "the upload ran over its time limit: unconfirmed, NOT re-sent, run again (playbook 06)", flush=True); return False
            # review r12: done only when the script reached its closing "docs now" line (a crash before its handler, or a kill,
            # prints neither ABORT nor a logout and is a cut upload too)
            if not any(x in o for x in LOGOUT) and "reading 'value'" not in o and "ABORT batch" not in o and "docs now" in o:
                return True
            # review r10: an aborted chunk (the form showed fewer rows than files) is read again and resumed like a cut upload,
            # never skipped while the next chunk uploads past the gap
            out_ = any(x in o for x in LOGOUT)
            if out_:
                wait_login()
            seen["cut"] = True   # after a cut upload the final check always reads again (never a kept read)
            # after an upload ran, a 0 read is the page blip, never "upload from 0" (a hand fix instead). r11/r12: only a FIRST chunk
            # that says "nothing sent" (closed or crashed before any Start upload) trusts two agreeing reads of 0, as on the first read
            k = resume_point(frm == 0 and not out_ and "ABORT batch (nothing sent)" in o and "reading 'value'" not in o)
            if k is None:
                return False
            if k >= min(to, len(names)):  # all there after all: the checks below still run
                return True
            try:
                o = run("uploadphotos.mjs", p, c, e, str(k), str(to), timeout=3600)
            except subprocess.TimeoutExpired:  # review r15: as the first call, never a crash of photos.py
                o = "ABORT batch (ran over)"
            if any(x in o for x in LOGOUT) or "reading 'value'" in o or "ABORT batch" in o or "docs now" not in o:
                if any(x in o for x in LOGOUT):
                    wait_login()
                print(p, "the resumed upload stopped again (logout, page not loaded or form short): NOT re-sent, run again (playbook 06)", flush=True); return False
            return True
        if m.group(1) != "0" and not resume_ok():   # 2026-11-04: never upload twice (batch 8 duplicated 3 cases)
            print(p, "already has", m.group(1), "photos -> skipped (FORCE=1 to resume after them)", flush=True); return
        # a page that loaded badly also reads 0, and FORCE=1 never starts from 0 over photos that are there: two reads that agree decide
        start = resume_point(m.group(1) == "0")
        if start is None:
            return
        if start and not resume_ok():  # the first read's 0 was a blip: photos ARE there, and only FORCE=1 resumes after them
            print(p, "already has", start, "photos -> skipped (FORCE=1 to resume after them)", flush=True); return
        if start < len(names) and not send(start, 999):
            return
        # 2026-11-04: re-upload photos Merimen dropped (batch 9: SYG7166 #3, VFT4204 #4 #19 found by hand); Phase B relabel puts them in order
        # 2026-11-29 (DCD4004: 7 photos up twice): ONE re-upload round, only from a chkorder read that two reads 10 s apart agree on,
        # never from an empty read. A re-sent photo lands at the end, so a second round would read it as MISSING again and send it
        # twice: whatever is still short after the one round is for a hand fix (playbook 06)
        resent = []; wrote = False   # wrote: a re-upload ran after the read `out` (decides whether `out` may be kept)
        out = settled(len(names)) if start < len(names) else None
        n = re.search(r"photos (\d+) plan (\d+)", out or "")
        m = re.search(r"MISSING ([\d,]+)", out or "")
        miss = m.group(1).split(",") if m else []
        if start >= len(names):
            pass  # nothing was sent: only the final check below
        elif out is None or not n or n.group(1) == "0":
            print(p, "photo list unreadable, empty or still moving: nothing re-uploaded (the final check below decides)", flush=True)
        elif miss and not all(once(int(i)) for i in miss):
            # chkorder's walk cannot tell which of two same-name photos dropped: re-sending its guess can store one twice
            print(p, "a missing photo shares its name with another: NOT re-uploaded, check by hand (playbook 06)", flush=True)
        elif miss and len(miss) != int(n.group(2)) - int(n.group(1)):
            # more MISSING positions than photos short: some photos are there out of order, and re-sending them would store them twice
            print(p, "photos out of order AND short: NOT re-uploaded, check by hand (playbook 06)", flush=True)
        elif miss:
            sent = []
            for i in miss:
                # review r13: above the script's own 900 s wait (a kill at 600 s left its tab open and crashed this run), and
                # done only with the closing line, as in send1
                try:
                    o = run("uploadphotos.mjs", p, c, e, i, str(int(i) + 1), timeout=1200)
                except subprocess.TimeoutExpired:
                    o = "ABORT batch (ran over)"
                if any(x in o for x in LOGOUT) or "reading 'value'" in o or "ABORT batch" in o or "docs now" not in o:  # never sent again blind: the check below says what is short
                    if any(x in o for x in LOGOUT):
                        wait_login()
                    print(p, "re-upload stopped at", i, "(logout, page not loaded or form short): the rest NOT sent", flush=True); break
                sent.append(i)
            resent = sent; wrote = True   # a re-upload round ran (even a cut one): the final check reads again
            print(p, "re-uploaded missing photos", ",".join(sent) or "none", "(once; anything still short = hand fix)", flush=True)
        # 2026-12-06 Mac: the final check read the list again (20-40 s) even when nothing was written since the last settled read.
        # That read is kept in two cases only: (a) nothing was sent in this run (resume_point's read said every photo is there);
        # (b) the read after the upload showed the whole plan in order, no re-upload ran and no logout cut the upload.
        # A short, odd or unreadable list, a re-upload round or a cut upload is always read again, as before.
        if POLL > 0 and start >= len(names) and seen["out"]:
            last = seen["out"]
        elif POLL > 0 and out and not wrote and not seen["cut"] and exact(out.splitlines(), len(names)):
            last = out
        else:
            last = settled(len(names))
        print(p, (last or "photo list unreadable").splitlines()[-1], flush=True)
        f = re.search(r"photos (\d+) plan (\d+)", last or "")
        if f and int(f.group(1)) > int(f.group(2)):
            print(p, "more photos than files: some are there twice, delete the copies by hand (same label + same size, playbook 06)", flush=True)
        elif f and int(f.group(1)) < int(f.group(2)):
            print(p, "photos still short: hand fix (playbook 06)", flush=True)
        elif f and int((re.search(r"mismatch (\d+)", last or "") or [0, "0"])[1]):  # same count, but not the plan's photos in its order
            if resent:  # a re-sent photo lands at the end: phase_b.py puts it back in order (playbook 06)
                print(p, "every photo is there, a re-sent one is out of order: Phase B reorders it", flush=True)
            else:
                print(p, "photo count is right but some do not match the plan: check by hand (playbook 06)", flush=True)
    par(one, plates)
    close_tabs_if_alone()


if __name__ == "__main__":
    cmd, b = sys.argv[1], sys.argv[2]
    model(b, sys.argv[3:]) if cmd == "model" else upload(b, sys.argv[3:])
