#!/usr/bin/env python3
"""Tests for the photo part of Phase B (every subprocess and every Merimen script replaced; run by the main session).

When Phase B has read "0 photos" twice for a case and hands it to photos.py, it says so in the environment variable PHOTOS_ZERO_READ
(comma list of plates), so photos.py does not wait ~30 s for the same answer again (speed job 2026-12-22, see test_photos.py).
The variable is set ONLY for a case whose own two reads both gave a readable 0; never for a case Phase B did not read as 0 (a flaky first
read, an unreadable second read, the website worker's put-back marker).
"""
import contextlib, io, json, os, sys, tempfile, types, unittest
from subprocess import CompletedProcess

TMP = tempfile.mkdtemp(prefix="phase_b_test_")
os.environ["HOME"] = TMP
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phase_b                                   # noqa: E402  (module name built here, never in a shell command)

VAR = "PHOTOS_ZERO_READ"
P = "TST1234"
NAMES = [f"Photo {i}" for i in range(5)]


class Case:
    """one Phase B run: reads = what the first, second ... chkorder read of P says (last one repeats)."""
    def __init__(self, reads, worker=False, marker=False, stop=False, cat=False, stale=False):
        self.b = tempfile.mkdtemp(dir=TMP); self.db = tempfile.mkdtemp(dir=TMP)
        os.makedirs(os.path.join(self.b, "report")); os.makedirs(os.path.join(self.b, "data"))
        json.dump({"case": {"veh": {}, "acc": {}}, "report": {}}, open(os.path.join(self.b, "data", P + ".json"), "w"))
        open(os.path.join(self.b, "ids.txt"), "w").write(f"{P} 11 12\n")
        self.plan = [[f"/x/{n}.jpg", "Photographs of Damaged Parts", n] for n in NAMES]
        os.makedirs(phase_b.H, exist_ok=True)
        json.dump({P: self.plan}, open(os.path.join(phase_b.H, "photoplan.json"), "w"))
        json.dump([{"name": n} for n in NAMES], open(os.path.join(self.b, "report", f"final_{P}.json"), "w"))
        json.dump([], open(os.path.join(self.b, "report", f"extras_{P}.json"), "w"))
        self.mk = os.path.join(self.b, "db", f"names_ready_{P}"); os.makedirs(os.path.dirname(self.mk), exist_ok=True)
        if stale: open(self.mk, "w").write("1")
        self.stop = stop; self.marker_at_photos = None; self.out = io.StringIO(); self.said = {}   # said[tool] = what was printed when it started
        cf = os.path.join(phase_b.H, "s2", f"cat_{P}.json"); os.makedirs(os.path.dirname(cf), exist_ok=True)
        if cat: open(cf, "w").write("{}")
        elif os.path.exists(cf): os.remove(cf)
        if marker: open(os.path.join(self.b, f"phase_b_upload_{P}"), "w").close()
        self.reads = list(reads); self.log = []; self.worker = worker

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
        keep = {k: getattr(phase_b, k) for k in ("safe", "wait_login", "run", "subprocess")}
        phase_b.safe, phase_b.wait_login, phase_b.run = self.safe, lambda *a, **k: None, lambda *a, **k: "ok"
        phase_b.subprocess = types.SimpleNamespace(run=self.sub_run, CompletedProcess=CompletedProcess)
        old = {k: os.environ.get(k) for k in ("MRM_WORKER", "PHOTOPLAN", VAR)}
        for k in old: os.environ.pop(k, None)
        if self.worker: os.environ["MRM_WORKER"] = "1"
        sys.argv = ["phase_b.py", self.b, self.db, P]
        try:
            with contextlib.redirect_stdout(self.out): phase_b.main()
        finally:
            for k, v in keep.items(): setattr(phase_b, k, v)
            for k, v in old.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v
        return self

    def photos_call(self):
        return next((x for x in self.log if x[0] == "sub" and x[1] == "photos.py"), None)

    def reads_before_photos(self):
        n = 0
        for x in self.log:
            if x[0] == "sub" and x[1] == "photos.py": return n
            n += x[0] == "safe" and x[1] == "chkorder.mjs"
        return n


class HandOver(unittest.TestCase):
    def test_two_reads_of_0_are_handed_over(self):
        c = Case([0, 0]).run(); call = c.photos_call()
        self.assertIsNotNone(call, c.log)
        self.assertEqual(c.reads_before_photos(), 2)          # phase_b read twice, as before
        self.assertIn(P, (call[2] or "").split(","), c.log)

    def test_a_first_read_of_0_that_the_second_read_contradicts_is_not_an_upload_and_not_handed_over(self):
        c = Case([0, 3]).run()
        self.assertIsNone(c.photos_call(), c.log)             # 3 of 5 photos there: never "upload"

    def test_an_upload_that_was_cut_off_is_never_handed_over_as_empty(self):
        c = Case([0, 0], worker=True, marker=True).run(); call = c.photos_call()   # photos were sent before: two reads of 0 are doubtful
        self.assertIsNotNone(call, c.log)
        self.assertNotIn(P, (call[2] or "").split(","), c.log)

    def test_photos_there_start_no_upload_and_no_hand_over(self):
        c = Case([5]).run()
        self.assertIsNone(c.photos_call(), c.log)

    def test_an_unreadable_second_read_stops_the_run_and_uploads_nothing(self):
        c = Case([0, f"{P} photos ? plan 5 mismatch ?\n"])    # website review r4: not read is never "0 photos" (a second upload)
        with self.assertRaises(RuntimeError): c.run()
        self.assertIsNone(c.photos_call(), c.log)

    def test_the_websites_put_back_marker_is_not_handed_over(self):
        c = Case([4], worker=True, marker=True).run(); call = c.photos_call()
        self.assertIsNotNone(call, c.log)                     # the marker sends it to photos.py (resume)
        self.assertNotIn(P, (call[2] or "").split(","), c.log)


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


class PhotoStage(unittest.TestCase):
    """"3 photos: start" is printed after the draft and before the first write to Merimen: the worker puts a run that crashed before it
    back by itself, and never one that broke after it (playbook 06: a photo write that broke half way needs a person)."""
    LINE = "3 photos: start"

    def test_the_draft_is_built_before_the_line_and_the_upload_starts_after_it(self):
        c = Case([0, 0], cat=True).run()
        self.assertNotIn(self.LINE, c.said["step2_plan.py"])
        self.assertIn(self.LINE, c.said["photos.py"])

    def test_the_first_relabel_and_reorder_start_after_the_line(self):
        c = Case([5])
        old = [[f, t, n + " old"] for f, t, n in c.plan]; old[0], old[1] = old[1], old[0]   # Phase A's plan: other names, another order
        json.dump({P: old}, open(os.path.join(phase_b.H, "photoplan.json"), "w")); first = json.dumps({P: c.plan}); orig = c.sub_run
        def sub(args, **kw):   # naming.py plan writes the plan with the final names
            if os.path.basename(str(args[1])) == "naming.py" and args[2] == "plan": open(os.path.join(phase_b.H, "photoplan.json"), "w").write(first)
            return orig(args, **kw)
        c.sub_run = sub; c.run()
        self.assertIn(self.LINE, c.said["relabel_ui.mjs"]); self.assertIn(self.LINE, c.said["reorder_ui.mjs"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
