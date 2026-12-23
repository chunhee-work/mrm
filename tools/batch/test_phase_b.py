#!/usr/bin/env python3
"""Tests for the photo part of Phase B (every subprocess and every Merimen script replaced; run by the main session).

Two halves:
- Case: what phase_b.py starts, in which order, for a given photo count (upload or not, the hand-over PHOTOS_ZERO_READ to photos.py, the
  names_ready_<P> marker, the draft and the catalogue).
- Merimen: a small photo list in memory that chkorder / uploadphotos / relabel_ui / reorder_ui read and write as the real page does, with photos that
  are dropped and logouts before or after a write lands. The photos must end with the final names in the final order, none twice, none with the
  name of another one, however often the run is cut off.
"""
import contextlib, io, json, os, random, re, sys, tempfile, types, unittest
from subprocess import CompletedProcess

TMP = tempfile.mkdtemp(prefix="phase_b_test_")
os.environ["HOME"] = TMP
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phase_b                                   # noqa: E402  (module name built here, never in a shell command)

VAR = "PHOTOS_ZERO_READ"
P = "TST1234"
NAMES = [f"Photo {i}" for i in range(5)]


def run_main(c, sub_run, safe, run, wait_login=lambda *a, **k: None, worker=False):
    """phase_b.main() with everything it starts replaced; what it prints goes to c.out."""
    new = {"safe": safe, "run": run, "wait_login": wait_login, "subprocess": types.SimpleNamespace(run=sub_run, CompletedProcess=CompletedProcess, TimeoutExpired=TimeoutError),
           "time": types.SimpleNamespace(sleep=c.sleeps.append, time=lambda: 1.0)}
    keep = {k: getattr(phase_b, k) for k in new}; old = {k: os.environ.get(k) for k in ("MRM_WORKER", "PHOTOPLAN", VAR)}
    for k in old: os.environ.pop(k, None)
    if worker: os.environ["MRM_WORKER"] = "1"
    for k, v in new.items(): setattr(phase_b, k, v)
    sys.argv = ["phase_b.py", c.b, c.db, P]
    try:
        with contextlib.redirect_stdout(c.out): phase_b.main()
    finally:
        for k, v in keep.items(): setattr(phase_b, k, v)
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


def folder(c):
    """the batch folder of the case as the worker writes it"""
    c.b = tempfile.mkdtemp(dir=TMP); c.db = tempfile.mkdtemp(dir=TMP); c.out = io.StringIO()
    for d in ("report", "data", "db"): os.makedirs(os.path.join(c.b, d))
    json.dump({"case": {"veh": {}, "acc": {}}, "report": {}}, open(os.path.join(c.b, "data", P + ".json"), "w"))
    open(os.path.join(c.b, "ids.txt"), "w").write(f"{P} 11 12\n"); json.dump([], open(os.path.join(c.b, "report", f"extras_{P}.json"), "w"))
    os.makedirs(os.path.join(phase_b.H, "s2"), exist_ok=True); c.cat = os.path.join(phase_b.H, "s2", f"cat_{P}.json")
    if os.path.exists(c.cat): os.remove(c.cat)


def write(f, x):
    with open(f, "w") as h: json.dump(x, h)


class Case:
    """one Phase B run: reads = what the first, second ... chkorder read of P says (last one repeats)."""
    def __init__(self, reads, worker=False, before=False, stop=False, cat=False, stale=False):
        folder(self)
        self.plan = [[os.path.join(self.b, P, n + ".jpg"), "Photographs of Damaged Parts", n] for n in NAMES]
        write(os.path.join(phase_b.H, "photoplan.json"), {P: self.plan})
        write(os.path.join(self.b, "report", f"final_{P}.json"), [{"src": n + ".jpg", "name": n} for n in NAMES])
        self.mk = os.path.join(self.b, "db", f"names_ready_{P}")
        if stale: open(self.mk, "w").write("1")
        self.stop = stop; self.marker_at_photos = None; self.said = {}   # said[tool] = what was printed when it started
        if cat: open(self.cat, "w").write("{}")
        if before: write(os.path.join(self.b, f"oldplan_{P}.json"), {"plans": [self.plan]})   # a Phase B before this one started an upload
        self.reads = list(reads); self.log = []; self.worker = worker; self.sleeps = []

    def safe(self, script, *a, **k):
        self.log.append(("safe", script)); self.said.setdefault(script, self.out.getvalue())
        if script != "chkorder.mjs": return "saved\n"
        r = self.reads.pop(0) if len(self.reads) > 1 else self.reads[0]
        return r if isinstance(r, str) else f"{P} photos {r} plan {len(NAMES)} mismatch 0 \n"

    def sub_run(self, args, **kw):
        tool = os.path.basename(str(args[1]))
        self.log.append(("sub", tool, dict(kw.get("env") or os.environ).get(VAR)))   # what the child would see at that moment
        self.said.setdefault(tool, self.out.getvalue())
        if tool == "photos.py": self.marker_at_photos = os.path.exists(self.mk)
        if tool == "naming.py" and self.stop and args[2] == "final":
            return CompletedProcess(args, 1, stdout="STOP: dump BOTH db collections", stderr="")
        return CompletedProcess(args, 0, stdout="", stderr="")

    def run(self):
        run_main(self, self.sub_run, self.safe, lambda *a, **k: "ok", worker=self.worker); return self

    def photos_call(self):
        return next((x for x in self.log if x[0] == "sub" and x[1] == "photos.py"), None)

    def reads_before_photos(self):
        n = 0
        for x in self.log:
            if x[0] == "sub" and x[1] == "photos.py": return n
            n += x[0] == "safe" and x[1] == "chkorder.mjs"
        return n


class HandOver(unittest.TestCase):
    """When Phase B has read "0 photos" twice for a case and hands it to photos.py, it says so in PHOTOS_ZERO_READ (comma list of plates), so photos.py
    does not wait ~30 s for the same answer again (speed job 2026-12-22, see test_photos.py): only for a case whose own two reads both gave a
    readable 0 and that no Phase B before this one worked on."""
    def test_two_reads_of_0_are_handed_over(self):
        c = Case([0, 0]).run(); call = c.photos_call()
        self.assertIsNotNone(call, c.log)
        self.assertEqual(c.reads_before_photos(), 2)          # phase_b read twice, as before
        self.assertIn(P, (call[2] or "").split(","), c.log)

    def test_a_first_read_of_0_that_the_second_read_contradicts_is_not_an_upload_and_not_handed_over(self):
        c = Case([0, 3]).run()
        self.assertIsNone(c.photos_call(), c.log)             # 3 of 5 photos there: never "upload"

    def test_the_second_read_comes_10_s_after_a_first_0_and_at_once_is_no_read_wasted(self):
        """playbook 06: two reads 10 s apart decide "no photos" (the page draws its frame before the rows)"""
        self.assertEqual(Case([0, 0]).run().sleeps[:1], [10]); self.assertEqual(Case([0, 5]).run().sleeps[:1], [10]); self.assertEqual(Case([5]).run().sleeps, [])

    def test_an_upload_that_was_cut_off_is_never_handed_over_as_empty(self):
        c = Case([0, 0], worker=True, before=True).run(); call = c.photos_call()   # photos were sent before: two reads of 0 are doubtful
        self.assertIsNotNone(call, c.log)
        self.assertNotIn(P, (call[2] or "").split(","), c.log)

    def test_photos_there_start_no_upload_and_no_hand_over(self):
        c = Case([5]).run()
        self.assertIsNone(c.photos_call(), c.log)

    def test_an_unreadable_second_read_stops_the_run_and_uploads_nothing(self):
        c = Case([0, f"{P} photos ? plan 5 mismatch ?\n"])    # website review r4: not read is never "0 photos" (a second upload)
        with self.assertRaises(RuntimeError): c.run()
        self.assertIsNone(c.photos_call(), c.log)


class Marker(unittest.TestCase):
    """names_ready_<P> (batch/db): final names, extras, photoplan and the Step 2 draft are written, before the photo work."""
    def test_written_before_the_photo_work_and_holds_epoch_seconds(self):
        c = Case([0, 0], cat=True).run()
        self.assertTrue(c.marker_at_photos, c.log)
        self.assertTrue(open(c.mk).read().isdigit())
        self.assertFalse([f for f in os.listdir(os.path.dirname(c.mk)) if f.endswith(".tmp")])

    def test_the_draft_is_built_before_the_photos(self):
        c = Case([0, 0], cat=True).run()
        tools = [x[1] for x in c.log if x[0] == "sub"]
        self.assertLess(tools.index("step2_plan.py"), tools.index("photos.py"), tools)

    def test_a_case_with_nothing_to_upload_gets_it_too(self):
        c = Case([5]).run(); self.assertTrue(os.path.exists(c.mk))

    def test_a_stale_marker_is_gone_and_a_stop_writes_none(self):
        c = Case([5], stop=True, stale=True)
        with self.assertRaises(SystemExit): c.run()           # website review 2026-12-18: no final names = the run ends here
        self.assertFalse(os.path.exists(c.mk)); self.assertIsNone(c.photos_call(), c.log)

    def test_a_stale_marker_is_removed_before_anything_is_read(self):
        c = Case([5], stale=True); seen = []; orig = c.safe
        c.safe = lambda *a, **k: (seen.append(os.path.exists(c.mk)), orig(*a, **k))[1]
        c.run(); self.assertEqual(seen[0], False)

    def test_a_catalogue_the_head_start_did_not_leave_is_read_before_the_draft(self):
        c = Case([5]); orig = c.safe; asked = []
        def safe(script, *a, **k):
            if script == "selcat2.mjs": asked.append(a); open(c.cat, "w").write("{}")
            return orig(script, *a, **k)
        c.safe = safe; c.run()
        self.assertEqual(asked, [("11", "12", "session_base.txt", f"s2/cat_{P}.json")])
        self.assertIn("step2_plan.py", [x[1] for x in c.log]); self.assertNotIn("NO head-start catalogue", c.out.getvalue())
        c = Case([5], cat=True).run(); self.assertNotIn(("safe", "selcat2.mjs"), c.log)      # there already: not read again
        c = Case([5]).run(); self.assertIn("NO head-start catalogue", c.out.getvalue())      # Merimen gave none


class PhotoStage(unittest.TestCase):
    """"3 photos: start" is printed after the draft and before the first write to Merimen: the worker tells by it whether a run that broke had
    already started its photo work."""
    LINE = "3 photos: start"

    def test_the_draft_is_built_before_the_line_and_the_upload_starts_after_it(self):
        c = Case([0, 0], cat=True).run()
        self.assertNotIn(self.LINE, c.said["step2_plan.py"])
        self.assertIn(self.LINE, c.said["photos.py"])

    def test_the_first_relabel_and_reorder_start_after_the_line(self):
        m = Merimen(["a", "b", "c"]); m.desk = [["b.jpg", "B"], ["a.jpg", "a"], ["c.jpg", "c"]]; m.run()
        self.assertIn(self.LINE, m.said["relabel_ui.mjs"]); self.assertIn(self.LINE, m.said["reorder_ui.mjs"])


class SeveralPlates(unittest.TestCase):
    """The owner's batches: one plate that cannot go on is left out and said, the others are done, and the run ends with exit 1."""
    def go(self, bad):
        c = Case([5]); Q = "TST5678"; self.did = {P: [], Q: []}
        json.dump(json.load(open(os.path.join(c.b, "data", P + ".json"))), open(os.path.join(c.b, "data", Q + ".json"), "w")); open(os.path.join(c.b, "ids.txt"), "a").write(f"{Q} 21 22\n")
        write(os.path.join(phase_b.H, "photoplan.json"), {x: [[os.path.join(c.b, x, n + ".jpg"), "T", n] for n in NAMES] for x in (P, Q)})
        for x in (P, Q): write(os.path.join(c.b, "report", f"final_{x}.json"), [{"src": n + ".jpg", "name": n} for n in NAMES])
        if bad == "data": os.remove(os.path.join(c.b, "data", P + ".json"))
        if bad == "half data": open(os.path.join(c.b, "data", P + ".json"), "w").write('{"case": {')
        def safe(script, *a, **k):
            x = a[0] if a[0] in self.did else next(p for p, i in ((P, "11"), (Q, "21")) if i == a[0]); self.did[x].append(script)
            if script != "chkorder.mjs": return "saved\n"
            if x == P and bad == "list": return "Error: net::ERR\n"
            if x == P and bad == "late list": raise TimeoutError("900 s")
            if x == P and bad == "after the upload":
                if "3 photos: start" in c.out.getvalue(): raise TimeoutError("900 s")
                return f"{x} photos 0 plan 5 mismatch 5 \n"
            if x == P and bad == "photos" and "3 photos: start" in c.out.getvalue(): raise TimeoutError("900 s")
            return f"{x} photos 5 plan 5 mismatch 0 \n"
        def sub(args, **kw):
            self.did[P if P in args else Q].append((os.path.basename(str(args[1])), args[2]))
            return CompletedProcess(args, 1 if P in args and args[2] == bad else 0, stdout="", stderr="no final names" if args[2] == bad else "")
        old, real = sys.argv, phase_b.main
        def main(): sys.argv = [*sys.argv[:3], P, Q]; real()
        phase_b.main = main
        try:
            with self.assertRaises(SystemExit) as x: run_main(c, sub, safe, lambda *a, **k: "ok")
        finally: phase_b.main = real; sys.argv = old
        self.assertEqual(x.exception.code, 1); self.out = c.out.getvalue(); return Q

    def test_one_that_cannot_go_on_does_not_take_the_other_with_it(self):
        for bad in ("data", "half data", "list", "late list", "final", "plan", "photos", "after the upload"):      # the 1st, 2nd, 4th and last: review round 4 (2026-12-23)
            Q = self.go(bad); self.assertRegex(self.out, rf"STOP: {P}.*", bad); self.assertNotRegex(self.out, rf"STOP: {Q}", bad)
            self.assertIn(f"4 {Q}: new names - | removed -", self.out, bad); self.assertIn(f"{Q} photos 5 plan 5 mismatch 0", self.out, bad)
            if bad not in ("photos", "after the upload"): self.assertNotIn(f"4 {P}:", self.out, bad)


class Merimen:
    """The photo list of one case in Merimen (self.list = [file, name] in order) and the website's naming desk (self.desk = [file, final name])."""
    WRITES = ("photos.py", "uploadphotos.mjs", "relabel_ui.mjs", "reorder_ui.mjs")

    def __init__(self, uploaded, held=None):
        """uploaded = the names Phase A sent (file "a.jpg" = the photo it named "a"); held = the files Merimen really has, in its order"""
        folder(self); up = [x if isinstance(x, list) else [x + ".jpg", x] for x in uploaded]; by = dict(up)
        write(os.path.join(self.b, "report", f"final_{P}.json"), [{"src": f, "name": n} for f, n in up])
        write(os.path.join(phase_b.H, "photoplan.json"), {P: [[self.path(f), "", n] for f, n in up]})
        self.list = [[f, by[f]] for f in (held if held is not None else [f for f, n in up])]; self.desk = [list(x) for x in up]
        self.refuse = set()     # files Merimen never stores, and nobody says so
        self.logout = {}        # {n-th write: "before" | "after" | k}: Merimen logs out before / after it landed, or after k of its photos
        self.nw = 0; self.log = []; self.said = {}; self.saved = True; self.counts = True   # counts: the upload page says how many it finished
        self.blank = 0          # so many reads draw the page without its photos
        self.late = False       # an upload runs over its time limit: nothing of it is seen yet
        self.over = None        # photos.py's own upload runs over its time limit after so many photos
        self.closed = None      # an upload of Phase B reaches its limit after so many photos and closes its page
        self.sleeps = []

    def path(self, f): return os.path.join(self.b, P, f)
    def plan(self): return json.load(open(os.path.join(phase_b.H, "photoplan.json")))[P]

    def write_(self, script, rows=None, do=None):
        """one write to Merimen: rows are stored one by one, do() at once; a logout ends the run as under the worker (exit 75)"""
        at = self.logout.get(self.nw); self.nw += 1; self.log.append(script); self.said.setdefault(script, self.out.getvalue())
        if at == "before": raise SystemExit(75)
        for k, r in enumerate(rows or []):
            if k == at: raise SystemExit(75)
            if r[0] not in self.refuse: self.list.append(list(r))
        if do: do()
        if at is not None: raise SystemExit(75)

    def safe(self, script, *a, env=None, **k):
        L = [n for f, n in self.list]
        if script == "chkorder.mjs":
            want = [x[2] for x in self.plan()]; self.log.append(script)
            if self.blank: self.blank -= 1; L = []
            write(env["LABELS_OUT"], L)
            return f"{P} photos {len(L)} plan {len(want)} mismatch {sum(1 for i, n in enumerate(want) if i >= len(L) or L[i] != n)} x\n(node:1) Warning: noise\n"
        if script == "selcat2.mjs": open(self.cat, "w").write("{}"); return ""
        if int(env["EXPECT_ROWS"]) != len(L): return "no photo relabel page\n"
        if script == "relabel_ui.mjs":
            J = json.loads(a[2]); bad = [k for k, (old, new) in J.items() if L[int(k) - 1] != old]
            def do():
                if not bad and self.saved:
                    for k, (old, new) in J.items(): self.list[int(k) - 1][1] = new
            self.write_(script, do=do); return f"set {len(J) - len(bad)} bad {json.dumps(bad)}\n" + ("" if bad else "saved\n")
        assert script == "reorder_ui.mjs", script
        J = json.load(open(a[2])); bad = [k for k in range(1, len(L) + 1) if J[str(k)][0] != L[k - 1]]
        assert sorted(v[1] for v in J.values()) == list(range(1, len(L) + 1)), J     # every place once
        def do():
            if not bad: self.list = [r for _, r in sorted(zip([J[str(i + 1)][1] for i in range(len(L))], self.list), key=lambda x: x[0])]
        self.write_(script, do=do); return f"rows {len(L)} bad {json.dumps(bad)}\n" + ("" if bad else "saved\n")

    def run_(self, script, p, cid, ext, frm, to, win, timeout=0, env=None):
        assert (script, p, cid, ext) == ("uploadphotos.mjs", P, "11", "12")
        assert int(env["MAX_S"]) == timeout - 60   # the script ends itself (and closes its page) before it would be killed
        if self.closed is not None:   # so it did, after so many photos: the rest is not on its way
            self.log.append(script); self.list += [[os.path.basename(f), n] for f, t, n in self.plan()[int(frm):int(frm) + self.closed]]
            return "uploadphotos: its page is closed and nothing more is sent\nABORT batch (time limit reached, page closed)\n"
        if self.late: self.log.append(script); raise TimeoutError
        self.write_(script, [[os.path.basename(f), n] for f, t, n in self.plan()[int(frm):int(to)]]); return f"docs now {len(self.list)}\n"

    def sub_run(self, args, **kw):
        tool = os.path.basename(str(args[1])); out = ""
        if tool == "naming.py" and args[2] == "final": write(os.path.join(self.b, "report", f"final_{P}.json"), [{"src": f, "name": n} for f, n in self.desk])
        if tool == "naming.py" and args[2] == "plan": write(os.path.join(phase_b.H, "photoplan.json"), {P: [[self.path(f), "T", n] for f, n in self.desk]})
        if tool == "photos.py" and self.list:   # its own read shows photos: nothing is sent
            self.log.append("photos.py read"); return CompletedProcess(args, 0, stdout="", stderr="")
        if tool == "photos.py":   # the whole plan from 0; its exit 75 ends only itself, and it keeps the upload page's own count
            write(os.path.join(self.b, f"photos_plan_{P}.json"), self.plan())
            if self.over is not None: write(os.path.join(self.b, f"photos_over_{P}.json"), [f for f, t, n in self.plan()]); self.list = [[os.path.basename(f), n] for f, t, n in self.plan()[:self.over]]; return CompletedProcess(args, 0, stdout=out, stderr="")
            try: self.write_(tool, [[os.path.basename(f), n] for f, t, n in self.plan()])
            except SystemExit:
                self.out_ = True
                if self.counts and self.list and not self.refuse: write(os.path.join(self.b, f"photos_own_{P}"), len(self.list))
        return CompletedProcess(args, 0, stdout=out, stderr="")

    def once(self):
        """one run of phase_b.py -> its exit code"""
        self.out_ = False
        def safe(*a, **k):
            if self.out_: raise SystemExit(75)     # photos.py met the logout: the next script of phase_b.py does too
            return self.safe(*a, **k)
        try: run_main(self, self.sub_run, safe, self.run_, worker=True); return 0
        except SystemExit as x: return x.code

    def run(self, most=9):
        """runs it as the worker does: again after every logout; -> how many runs it took"""
        for n in range(1, most + 1):
            if self.once() == 0: return n
        raise AssertionError("still logged out")

    @property
    def last(self): return [l for l in self.out.getvalue().splitlines() if l.strip()][-1].strip()


class PhotoWork(unittest.TestCase):
    """The photos end as the naming desk has them. Nothing here stops the case: what is left over is said by the last line (N photos, N mismatch)."""
    ABC = ["a", "b", "c", "d", "e"]

    def check(self, m, want=None, says=None):
        self.assertEqual(m.list, want if want is not None else m.desk, m.out.getvalue())
        self.assertIn(says or f"photos {len(m.desk)} plan {len(m.desk)} mismatch 0", m.last)

    def test_nothing_changed_writes_nothing(self):
        m = Merimen(self.ABC); self.assertEqual(m.run(), 1); self.check(m); self.assertEqual(set(m.log), {"chkorder.mjs"})

    def test_new_names_and_a_new_order(self):
        m = Merimen(self.ABC); m.desk = [["c.jpg", "C"], ["a.jpg", "b"], ["b.jpg", "a"], ["d.jpg", "d"], ["e.jpg", "e"]]; m.run(); self.check(m)

    def test_a_photo_that_landed_at_the_end_is_named_and_put_in_place(self):
        m = Merimen(self.ABC, held=["a.jpg", "c.jpg", "d.jpg", "e.jpg", "b.jpg"]); m.desk[1][1] = "B"; m.desk[4][1] = "E"; m.run(); self.check(m)

    def test_a_dropped_photo_is_sent_again_and_all_get_their_names(self):
        m = Merimen(self.ABC, held=["a.jpg", "c.jpg", "d.jpg", "e.jpg"]); m.desk[1][1] = "B"; m.desk[2][1] = "C"; m.run(); self.check(m)
        self.assertEqual(m.log.count("uploadphotos.mjs"), 1)

    def test_a_photo_added_on_the_website_after_phase_a_is_sent(self):
        m = Merimen(self.ABC); m.desk.insert(2, ["new1.jpg", "n1"]); m.desk.insert(3, ["new2.jpg", "n2"]); m.desk.append(["new3.jpg", "a"]); m.run(); self.check(m)
        self.assertEqual(m.log.count("uploadphotos.mjs"), 2)          # photos that stand together go in one upload

    def test_a_photo_merimen_never_takes_is_sent_twice_at_most_and_the_rest_is_right(self):
        m = Merimen(self.ABC, held=["a.jpg", "c.jpg", "d.jpg", "e.jpg"]); m.refuse = {"b.jpg"}; m.desk[0][1] = "A"
        for _ in range(4): m.run()
        self.assertEqual(m.log.count("uploadphotos.mjs"), 2)
        self.check(m, [["a.jpg", "A"], ["c.jpg", "c"], ["d.jpg", "d"], ["e.jpg", "e"]], "photos 4 plan 5")

    def test_two_swapped_names_are_not_swapped_back_after_a_logout(self):
        for at in ("before", "after"):     # the relabel had not landed / had landed when Merimen logged out
            m = Merimen(self.ABC); m.desk[0][1], m.desk[1][1] = "b", "a"; m.logout = {0: at}
            self.assertEqual(m.run(), 2); self.check(m)
            self.assertEqual(m.log.count("relabel_ui.mjs"), 2 if at == "before" else 1)

    def test_a_logout_in_the_reorder(self):
        for at in ("before", "after"):
            m = Merimen(self.ABC); m.desk = [["b.jpg", "a"], ["a.jpg", "b"], *m.desk[2:]]; m.logout = {1: at}; self.assertEqual(m.run(), 2); self.check(m)

    def test_a_relabel_that_did_not_save_is_done_by_the_next_run(self):
        revise = lambda m: json.load(open(os.path.join(m.b, f"revise_{P}.json")))
        m = Merimen(self.ABC); m.desk[0][1] = "A"; m.saved = False; m.run(); self.assertIn("mismatch 1", m.last)
        m.saved = True; m.run(); self.check(m)
        self.assertEqual(revise(m), {"new": ["A"], "removed": ["a"]})            # the second run is not told that no name changed (round 3: it was)
        m.run(); self.assertEqual(revise(m), {"new": [], "removed": []})

    def test_a_name_that_changed_again_before_a_run_reached_its_end_is_told_both_times(self):
        """review round 4 (2026-12-23), the owner's Mac: "removed a" only, and nothing at all when the first name came back, although the plan of the name
        in between was on the estimate by then"""
        revise = lambda m: json.load(open(os.path.join(m.b, f"revise_{P}.json")))
        for last, want in (("B", {"new": ["B"], "removed": ["A", "a"]}), ("a", {"new": ["a"], "removed": ["A"]}), ("A", {"new": ["A"], "removed": ["a"]})):
            m = Merimen(self.ABC); m.desk[0][1] = "A"; m.saved = False; m.run(); self.assertEqual(revise(m), {"new": ["A"], "removed": ["a"]})
            m.desk[0][1] = last; m.saved = True; m.run(); self.assertEqual(revise(m), want); self.check(m)
            m.run(); self.assertEqual(revise(m), {"new": [], "removed": []})      # that run reached its end
            m.desk[0][1] = "C"; m.run(); self.assertEqual(revise(m), {"new": ["C"], "removed": [last]})

    def test_done_again_with_other_names(self):
        m = Merimen(self.ABC); m.desk[0][1] = "x"; m.run(); m.desk[0][1] = "y"; m.desk[1:3] = [["c.jpg", "c2"], ["b.jpg", "b"]]; m.run(); self.check(m)

    def test_an_upload_of_everything_that_was_cut_off_goes_on(self):
        for at in ("before", 2, "after"):
            m = Merimen(self.ABC, held=[]); m.desk[0][1] = "A"; m.logout = {0: at}; self.assertEqual(m.run(), 2); self.check(m)

    def test_an_upload_that_was_cut_off_and_then_new_names(self):
        m = Merimen(self.ABC, held=[]); m.logout = {0: 3}; self.assertEqual(m.once(), 75)
        m.desk = [["e.jpg", "E"], ["b.jpg", "a"], ["a.jpg", "b"], ["c.jpg", "c"], ["d.jpg", "d"]]; m.run(); self.check(m)

    def test_an_upload_that_was_cut_off_between_photos_of_one_name_goes_on_from_the_pages_own_count(self):
        up = [["a.jpg", "a"]] + [[f"t{i}.jpg", "Tailgate"] for i in range(9)] + [["b.jpg", "b"]]
        for counts, new in ((True, 0), (True, 1), (False, 0)):
            m = Merimen(up, held=[]); m.counts = counts; m.logout = {0: 6}; self.assertEqual(m.once(), 75)
            if new: m.desk[3][1] = "Tailgate left"; m.desk[8][1] = "Tailgate right"      # the user took 完成 back and named two of them
            m.run()
            if counts: self.check(m); continue
            self.check(m, up[:6] + up[-1:], "photos 7 plan 11")                           # which Tailgates are missing is a guess: none is sent

    def test_photos_of_a_name_merimen_does_not_have_at_all_are_sent_although_they_share_it(self):
        """review round 2 (2026-12-22): only the group at the cut stays open; before, everything after it was given up when names repeat"""
        up = [["a.jpg", "a"]] + [[f"b{i}.jpg", "Bumper"] for i in range(4)] + [[f"t{i}.jpg", "Tailgate"] for i in range(4)]
        m = Merimen(up, held=["a.jpg", "b0.jpg", "b1.jpg"]); m.desk[7][1] = "Tailgate inside"
        for _ in range(3): m.run()
        self.check(m, m.desk[:3] + m.desk[5:], "photos 7 plan 9"); self.assertEqual(m.log.count("uploadphotos.mjs"), 1)

    def test_two_reads_of_0_although_photos_are_there_lose_no_name(self):
        """review round 2: the record then knew only the new names, so every renamed photo stayed unknown for good"""
        m = Merimen(self.ABC); m.desk = [["b.jpg", "B"], ["a.jpg", "A"], *m.desk[2:]]; m.blank = 2; m.run()
        self.assertIn("photos.py read", m.log); self.check(m); self.assertNotIn("uploadphotos.mjs", m.log)
        m.desk[3][1] = "D"; m.blank = 2; m.run(); self.check(m)               # 完成 again

    def test_an_upload_that_ran_over_its_time_is_never_sent_again(self):
        m = Merimen(self.ABC, held=["a.jpg", "c.jpg", "d.jpg", "e.jpg"]); m.desk[0][1] = "A"; m.late = True; m.run(); m.late = False      # its tab may go on sending
        for _ in range(3): m.run()
        self.assertEqual(m.log.count("uploadphotos.mjs"), 1); self.check(m, [["a.jpg", "A"], ["c.jpg", "c"], ["d.jpg", "d"], ["e.jpg", "e"]], "photos 4 plan 5")
        m.list.append(["b.jpg", "b"]); m.run()                                                   # it lands after all: with its final name, and it stays at the end
        self.check(m, [["a.jpg", "A"], ["c.jpg", "c"], ["d.jpg", "d"], ["e.jpg", "e"], ["b.jpg", "b"]], "photos 5 plan 5"); self.assertIn("cannot be told by name, left as they are: ['b']", m.out.getvalue())

    def test_an_upload_that_closed_its_page_at_its_limit_is_finished_by_the_next_run(self):
        """review round 4 (2026-12-23): nothing of it is on its way any more, so the rest is sent by the run after it, each photo once"""
        m = Merimen(self.ABC + ["f"], held=["a.jpg", "e.jpg", "f.jpg"]); m.desk[0][1] = "A"; m.closed = 1; m.run(); self.assertIn("time limit reached, page closed", m.out.getvalue())
        self.check(m, [["a.jpg", "A"], ["b.jpg", "b"], ["e.jpg", "e"], ["f.jpg", "f"]], "photos 4 plan 6")
        m.closed = None; m.run(); self.check(m); self.assertEqual(m.log.count("uploadphotos.mjs"), 2)

    def test_an_upload_of_photos_py_that_ran_over_its_time_is_never_sent_again_either(self):
        m = Merimen(self.ABC, held=[]); m.desk[0][1] = "A"; m.desk.append(["new.jpg", "n"]); m.over = 2; m.run(); self.assertNotIn("uploadphotos.mjs", m.log)
        self.check(m, [["a.jpg", "A"], ["b.jpg", "b"]], "photos 2 plan 6")
        m.desk.append(["new2.jpg", "n2"]); m.run()                                 # a photo that run did not have is sent
        self.check(m, [["a.jpg", "A"], ["b.jpg", "b"], ["new2.jpg", "n2"]], "photos 3 plan 7")

    def test_a_name_changed_between_two_phase_a_runs_is_known_by_the_plan_the_upload_was_given(self):
        for kept in (True, False):
            m = Merimen(self.ABC); given = m.plan(); m.desk[0][1] = "second name"
            m.sub_run([0, "naming.py", "final"]); m.sub_run([0, "naming.py", "plan"])                       # the second Phase A run writes the new name everywhere
            if kept: write(os.path.join(m.b, f"photos_plan_{P}.json"), given)
            m.desk[1][1] = "B"; m.run()
            self.check(m, None if kept else [["a.jpg", "a"], ["b.jpg", "B"], *m.list[2:]], None if kept else "mismatch 1")

    def test_a_batch_folder_that_was_moved_sends_no_photo_twice(self):
        m = Merimen(self.ABC); m.run()
        f = os.path.join(m.b, f"oldplan_{P}.json"); r = json.load(open(f)); self.assertEqual([x[0] for x in r["plans"][0]], ["a.jpg", "b.jpg", "c.jpg", "d.jpg", "e.jpg"])
        new = m.b + " moved"; os.rename(m.b, new); m.b = new; m.desk[1][1] = "B"; m.run(); self.check(m); self.assertNotIn("uploadphotos.mjs", m.log)
        # the record of a version before 2026-12-22 has whole paths, here of the folder's old place
        write(os.path.join(m.b, f"oldplan_{P}.json"), [["/old/place/" + P + "/" + n, "T", x] for n, x in m.desk]); m.desk[2][1] = "C"; m.run()
        self.check(m); self.assertNotIn("uploadphotos.mjs", m.log)

    def test_names_written_before_the_first_real_run_are_not_taken_for_the_ones_in_merimen(self):
        """a TEST run, or naming.py final (and plan) by hand, has put the user's names into final_<P>.json (and photoplan.json) already"""
        revise = lambda m: json.load(open(os.path.join(m.b, f"revise_{P}.json")))
        m = Merimen(self.ABC); m.desk[0][1] = "A"; phase_b.TEST = True
        try: m.run()
        finally: phase_b.TEST = False
        self.assertEqual(revise(m), {"new": ["A"], "removed": ["a"]}); m.run(); self.check(m)
        self.assertEqual(revise(m), {"new": ["A"], "removed": ["a"]})                             # the plan was made on "a": it still has to be revised
        self.assertFalse(os.path.exists(os.path.join(m.b, "report", f"before_{P}.json")))         # this run reached its end
        m.desk[1][1] = "B"; m.run(); self.assertEqual(revise(m), {"new": ["B"], "removed": ["b"]}); self.check(m)
        m = Merimen(self.ABC); m.desk[0][1] = "A"; m.sub_run([0, "naming.py", "final"]); m.run(); self.check(m)

    def test_what_changed_is_still_known_after_a_run_that_was_cut_off(self):
        m = Merimen(self.ABC); m.desk[0][1] = "A"; m.logout = {0: "before"}; self.assertEqual(m.once(), 75); m.run(); self.check(m)
        self.assertEqual(json.load(open(os.path.join(m.b, f"revise_{P}.json"))), {"new": ["A"], "removed": ["a"]})

    def test_photos_that_could_be_each_other_are_judged_with_the_names_of_the_run_that_uses_them(self):
        """review round 2: both were to get one name, so either stood for the other; the relabel did not land, and then they got different names"""
        up = [["b1.jpg", "b"], ["b2.jpg", "b"], ["b3.jpg", "b"], ["c.jpg", "c"]]
        m = Merimen(up, held=["b1.jpg", "b3.jpg", "c.jpg"]); m.saved = False
        for x in m.desk[:3]: x[1] = "Bonnet"
        m.run(); m.saved = True; m.desk[0][1], m.desk[1][1], m.desk[2][1] = "one", "two", "three"; m.desk[3][1] = "C"; m.run()
        self.check(m, [["b1.jpg", "b"], ["b3.jpg", "b"], ["c.jpg", "C"]], "photos 3 plan 4")

    def test_a_photo_stored_twice_gets_the_same_name_beside_the_first(self):
        m = Merimen(self.ABC, held=["a.jpg", "b.jpg", "c.jpg", "d.jpg", "e.jpg", "b.jpg"]); m.desk[1][1] = "B"; m.desk[3][1] = "D"; m.run()
        self.check(m, [["a.jpg", "a"], ["b.jpg", "B"], ["b.jpg", "B"], ["c.jpg", "c"], ["d.jpg", "D"], ["e.jpg", "e"]], "photos 6 plan 5")

    def test_a_name_changed_in_merimen_is_left_and_nothing_is_sent(self):
        m = Merimen(self.ABC); m.list[1][1] = "by hand"; m.desk[0][1] = "A"; m.desk.append(["new.jpg", "n"]); m.run()     # b may seem gone: it is not
        self.check(m, [["a.jpg", "A"], ["b.jpg", "by hand"], ["c.jpg", "c"], ["d.jpg", "d"], ["e.jpg", "e"]], "photos 5 plan 6")
        self.assertIn("1 photo(s) in Merimen cannot be told by name", m.out.getvalue()); self.assertNotIn("uploadphotos.mjs", m.log)
        m = Merimen(self.ABC); m.list[1][1] = "e"; m.run(); self.assertNotIn("uploadphotos.mjs", m.log)     # by hand to the name of another photo

    TWO = [["a.jpg", "a"], ["b1.jpg", "b"], ["c.jpg", "c"], ["b2.jpg", "b"], ["d.jpg", "d"], ["e.jpg", "e"]]

    def test_two_photos_of_one_name_get_their_own_new_names_while_the_list_is_in_order(self):
        m = Merimen(self.TWO); m.desk[1][1] = "b left"; m.desk[3][1] = "b right"; m.run(); self.check(m)

    def test_one_of_two_photos_of_a_name_moved_so_both_keep_it_and_the_rest_is_done(self):
        m = Merimen(self.TWO, held=["a.jpg", "c.jpg", "b2.jpg", "d.jpg", "e.jpg", "b1.jpg"])     # which "b" is which is a guess
        m.desk[1][1] = "b left"; m.desk[3][1] = "b right"; m.desk[0][1] = "A"; m.desk[5][1] = "E"; m.run()
        self.assertEqual({f: n for f, n in m.list}, {"a.jpg": "A", "b1.jpg": "b", "b2.jpg": "b", "c.jpg": "c", "d.jpg": "d", "e.jpg": "E"})
        for _ in range(2): m.run()                              # nor by a later run: no name, no second copy
        self.assertEqual(sorted(f for f, n in m.list), sorted(f for f, n in m.desk)); self.assertNotIn("uploadphotos.mjs", m.log)

    def test_two_photos_of_a_name_whose_change_of_places_may_not_have_landed_are_left_alone(self):
        for at in ("before", "after"):
            m = Merimen([["b1.jpg", "b"], ["b2.jpg", "b"], ["c.jpg", "c"]]); m.desk = [m.desk[1], m.desk[0], m.desk[2]]; m.logout = {0: at}; m.once()
            m.logout = {}; m.desk = [["b2.jpg", "right"], ["b1.jpg", "left"], ["c.jpg", "C"]]; m.run()     # both orders read b, b, c
            self.assertEqual({f: n for f, n in m.list}, {"b1.jpg": "b", "b2.jpg": "b", "c.jpg": "C"})
        m = Merimen([["b1.jpg", "b"], ["b2.jpg", "b"], ["c.jpg", "c"]]); m.desk = [m.desk[1], m.desk[0], m.desk[2]]; m.run()     # it landed: they are known
        m.desk = [["b2.jpg", "right"], ["b1.jpg", "left"], ["c.jpg", "C"]]; m.run(); self.check(m)

    def test_photos_of_a_name_that_all_get_the_same_new_name_get_it_and_stay_unknown(self):
        m = Merimen([["b1.jpg", "b"], ["b2.jpg", "b"], ["b3.jpg", "b"], ["c.jpg", "c"]], held=["b1.jpg", "b3.jpg", "c.jpg"])
        for x in m.desk[:3]: x[1] = "Bonnet"
        m.run(); self.check(m, [["b1.jpg", "Bonnet"], ["b3.jpg", "Bonnet"], ["c.jpg", "c"]], "photos 3 plan 4")
        m.desk[0][1] = "Bonnet left"; m.desk[3][1] = "C"; m.run()                          # one of them only: which one it is was never known
        self.check(m, [["b1.jpg", "Bonnet"], ["b3.jpg", "Bonnet"], ["c.jpg", "C"]], "photos 3 plan 4"); self.assertNotIn("uploadphotos.mjs", m.log)

    def test_which_of_two_photos_of_a_name_is_gone_is_never_guessed(self):
        m = Merimen([["a.jpg", "a"], ["b1.jpg", "b"], ["b2.jpg", "b"], ["c.jpg", "c"]], held=["a.jpg", "b1.jpg", "c.jpg"]); m.desk[0][1] = "A"
        for _ in range(3): m.run()
        self.check(m, [["a.jpg", "A"], ["b1.jpg", "b"], ["c.jpg", "c"]], "photos 3 plan 4"); self.assertNotIn("uploadphotos.mjs", m.log)

    def test_the_record_of_a_run_before_this_version_is_understood(self):
        m = Merimen(self.ABC); m.desk[0][1] = "A"; old = m.plan()
        write(os.path.join(m.b, f"oldplan_{P}.json"), old); m.sub_run([0, "naming.py", "final"])     # that run was cut off after its step 1
        m.run(); self.check(m)

    def test_an_empty_or_strange_plan_file_never_sends_photos_that_are_there(self):
        m = Merimen(self.ABC); os.remove(os.path.join(m.b, "report", f"final_{P}.json"))
        write(os.path.join(phase_b.H, "photoplan.json"), {P: [["/other/case/x.jpg", "T", "x"]]})      # another case of the same car wrote it since
        m.desk[0][1] = "A"; m.run()
        self.assertEqual([f for f, n in m.list], ["a.jpg", "b.jpg", "c.jpg", "d.jpg", "e.jpg"]); self.assertNotIn("uploadphotos.mjs", m.log)

    def test_test_mode_reads_and_writes_nothing(self):
        m = Merimen(self.ABC); m.desk[0][1] = "A"; phase_b.TEST = True
        try: m.run()
        finally: phase_b.TEST = False
        self.assertEqual(m.log, []); self.assertIn(f"3 {P}: relabel 1 · reorder 0", m.out.getvalue())
        self.assertFalse(os.path.exists(os.path.join(m.b, f"oldplan_{P}.json")))

    def test_random_cases_with_logouts(self):
        """never a second copy, never the name of another photo; with names that do not repeat every photo is there, named and in place"""
        for seed in range(int(os.environ.get("SEEDS", "600"))):
            r = random.Random(seed); n = r.randint(1, 9); one = seed % 2 == 0
            pool = [f"n{i}" for i in range(n)] if one else ["Bumper", "Door", "Door", "Tailgate", "Hood"]
            up = [[f"{i}.jpg", pool[i] if one else r.choice(pool)] for i in range(n)]; names = [x[1] for x in up]
            held = [x[0] for x in up]
            if r.random() < .5:       # Phase A: some photos were dropped; photos.py sends them once more (to the end) when none of them shares its name
                lost = sorted(r.sample(held, r.randint(0, min(2, n - 1)))); held = [f for f in held if f not in lost]
                if all(names.count(dict(up)[f]) == 1 for f in lost): held += [f for f in lost if r.random() < .7]
            m = Merimen(up, held if r.random() < .8 else []); m.counts = r.random() < .5; before = {f: {x} for f, x in up}
            for turn in range(r.randint(1, 3)):          # 完成, and perhaps 完成 again with other names
                for x in m.desk:
                    if r.random() < .4: x[1] = f"new{r.randint(0, 99)}" if one else r.choice(pool)
                if one:
                    seen = set()
                    for x in m.desk:
                        while x[1] in seen: x[1] += "'"
                        seen.add(x[1])
                if r.random() < .4: r.shuffle(m.desk)
                if r.random() < .3: m.desk.insert(r.randint(0, len(m.desk)), [f"add{turn}.jpg", f"add{turn}" if one else r.choice(pool)])
                m.nw = 0; m.logout = {r.randint(0, 3): r.choice(["before", "after", 1, 2]) for _ in range(r.randint(0, 2))}
                for f, x in m.desk: before.setdefault(f, set()).add(x)
                m.run()
            files = [f for f, x in m.list]; note = f"seed {seed}\n{m.list}\n{m.desk}\n{m.out.getvalue()}"
            self.assertEqual(len(files), len(set(files)), note)
            for f, x in m.list: self.assertIn(x, before[f], note)
            if one: self.assertEqual(m.list, m.desk, note)


if __name__ == "__main__":
    unittest.main(verbosity=2)
