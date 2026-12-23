#!/usr/bin/env python3
"""Offline tests (no Merimen): side_guard.rear_pairs (hinge / strut qty 2) and sync_check's misc / qty-2 coverage.
Run: python3 tools/step2/test_side_guard.py   (b19 2026-12-17, QCL288 Yaris)"""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import side_guard

SC = os.path.join(REPO, "tools", "naming-desk", "sync_check.py")
row = lambda n, q="1": [n, q, "100.00", "Bent", n, "catalogue", ""]


class RearPairs(unittest.TestCase):
    def test_single_hinge_qty1(self):   # QCL288: "Tailgate Hinge LH" qty 1, no comment
        r = side_guard.rear_pairs([row("Tailgate Hinge LH"), row("Bonnet Hinge LH")], {})
        self.assertEqual(r, {"Tailgate Hinge LH": {"qty": "2", "cmt": "Rear LH & Rear RH"}})

    def test_single_hinge_qty2_no_comment(self):
        r = side_guard.rear_pairs([row("Boot Lid Hinge", "2")], {})
        self.assertEqual(r, {"Boot Lid Hinge": {"qty": None, "cmt": "Rear LH & Rear RH"}})

    def test_already_right(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH", "2")], {"Tailgate Hinge LH": "Rear LH & Rear RH"}), {})

    def test_lh_and_rh_rows_untouched(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH"), row("Tailgate Hinge RH")], {}), {})

    def test_single_strut(self):
        r = side_guard.rear_pairs([row("Tailgate Support"), row("Tailgate Support Strut LH") ][:1], {})
        self.assertEqual(r, {"Tailgate Support": {"qty": "2", "cmt": "Rear LH & Rear RH"}})

    def test_user_comment_kept(self):   # review 2026-12-17: never overwrite the user's own comment (playbook 07)
        r = side_guard.rear_pairs([row("Tailgate Hinge LH")], {"Tailgate Hinge LH": "Upper RH"})
        self.assertEqual(r["Tailgate Hinge LH"]["cmt"], None); self.assertEqual(r["Tailgate Hinge LH"]["qty"], "2")
        self.assertEqual(r["Tailgate Hinge LH"]["note"], "it says 'Upper RH', not LH & RH: kept")

    def test_not_the_hinge_itself(self):   # Hinge Cover / Support Bracket are other parts
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge Cover")], {}), {})
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Support Bracket")], {}), {})

    def test_qty3_left_alone(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH", "3")], {"Tailgate Hinge LH": "Rear LH & Rear RH"}), {})

    def test_two_struts_untouched(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Support Strut LH"), row("Tailgate Support Strut RH")], {}), {})

    def test_door_and_bonnet_hinge_ignored(self):
        self.assertEqual(side_guard.rear_pairs([row("Door Rear Hinge Upper LH"), row("Bonnet Hinge LH")], {}), {})

    def test_unticked_row_ignored(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH", "0")], {}), {})


class Sensors(unittest.TestCase):
    """side_guard.sensor_pairs, on the plan before anything is ticked (playbook 07 Sensors)"""
    CAT = {"cat": [["1@1", "11 [BRS] Bumper Rear Sensor (111)", ""]]}; N = "Bumper Rear Sensor"

    def go(self, **k):
        P = {"CP": ["1@1"], "manual": [], "qty": {}, "cmt": {}, **k}; done = side_guard.sensor_pairs(P, self.CAT); return done, P["qty"], P["cmt"]

    def test_one_row_without_a_side_is_a_pair(self):
        for k in ({}, {"qty": None, "cmt": None, "manual": None}, {"qty": {self.N: "1"}}, {"qty": {self.N: None}}, {"qty": {self.N: 2}}):
            with self.subTest(k=k): self.assertEqual(self.go(**k), ([self.N], {self.N: 2}, {self.N: "Rear LH & Rear RH"}))
        self.assertEqual(self.go(CP=[], manual=[["50", self.N, "100", "1", ""]])[1], {self.N: 2})

    def test_a_planned_number_of_damaged_sensors_stays(self):   # review 2026-12-22 (M9), playbook 10 Jazz: 3 or 4 of the rear sensors
        for k in ({"qty": {self.N: 4}}, {"qty": {self.N + "#1": "3"}}, {"CP": [], "manual": [["50", self.N, "100", "4", "Rear LH & Rear RH (Inner & Outer)"]]}):
            with self.subTest(k=k): self.assertEqual(self.go(**k), ([], k.get("qty", {}), {}))


class Guard(unittest.TestCase):
    """guard(): what has no photo goes, with its quantity and comment (review 2026-12-23)"""
    CAT = {"cat": [["1@1", "11 [BRS] Bumper Rear Sensor (111)", ""], ["2@2", "11 [BFB] Bumper Front Bracket (222)", ""]]}

    def go(self, manual=(), qty=None, cmt=None):
        P = {"CP": ["1@1", "2@2"], "N": [], "R": [], "CM": [], "manual": [list(m) for m in manual], "qty": qty, "cmt": cmt}
        out = side_guard.guard(P, self.CAT, ["Bumper Front", "Bonnet"]); return [l for _, l, _ in out], P

    def test_the_quantity_and_comment_of_a_part_left_out_go_with_it(self):
        gone, P = self.go([["50", "Rear Panel", "1", "1", ""]], {"Bumper Rear Sensor": 2, "Bumper Front Bracket": 2}, {"Bumper Rear Sensor#1": "Rear LH & Rear RH", "Rear Panel [x]": "a", "Bumper Front Bracket": "b"})
        self.assertEqual((gone, P["CP"], P["manual"]), (["Bumper Rear Sensor", "Rear Panel"], ["2@2"], [])); self.assertEqual((P["qty"], P["cmt"]), ({"Bumper Front Bracket": 2}, {"Bumper Front Bracket": "b"}))

    def test_a_name_that_is_still_planned_keeps_them(self):
        P = {"CP": ["1@1"], "manual": [], "qty": {"Bumper Front Bracket": 2}, "cmt": None}; side_guard.guard(P, self.CAT, ["Bumper Front"]); self.assertEqual((P["CP"], P["qty"], P["cmt"]), ([], {"Bumper Front Bracket": 2}, None))
        for none in (None, {}): self.assertEqual([self.go(qty=none, cmt=none)[1][f] for f in ("qty", "cmt")], [none, none])


class Until(unittest.TestCase):
    """until(): a script that broke on the way (no result line) is started once more, never a third time"""
    def go(self, *answers):
        n = []; o = side_guard.until(lambda: (n.append(1), answers[len(n) - 1])[1], r"^set\b"); return len(n), o

    def test_it(self):
        self.assertEqual(self.go("x\nset a=1"), (1, "x\nset a=1")); self.assertEqual(self.go("page did not load", "set a=1"), (2, "set a=1"))
        self.assertEqual(self.go(None, "", "set a=1"), (2, "")); self.assertEqual(self.go("offset 1", "NOT set"), (2, "NOT set"))


class Deletes(unittest.TestCase):
    """plan_deletes: the plan's "delete" as rows for delrow.mjs; keep = the parts the plan wants (cp_labels)"""
    D = ["Door Regulator Motor"]; TWIN, OTHER = "Door Regulator Motor [LHF & RHR same]", "Door Regulator Motor [RHF & LHR same]"

    def go(self, names, done=(), keep=()): return side_guard.plan_deletes(self.D, [row(n) for n in names], done, keep)

    def test_its_own_row_or_else_the_rows_with_a_bracket(self):
        self.assertEqual(self.go([*self.D, self.TWIN]), self.D); self.assertEqual(self.go([self.TWIN, self.OTHER]), [self.TWIN, self.OTHER])
        self.assertEqual(self.go(["Door Regulator Motor Cover"]), []); self.assertEqual(self.go([self.TWIN], done=self.D), [], "its own row went in an earlier run")

    def test_never_a_part_the_plan_wants(self):
        self.assertEqual(self.go([self.TWIN], keep=[self.TWIN]), []); self.assertEqual(self.go([self.TWIN, self.OTHER], keep=["door regulator motor  [LHF & RHR same]"]), [self.OTHER])
        self.assertEqual(self.go([*self.D, self.TWIN], keep=[self.TWIN]), self.D, "its own row still goes")

    def test_without_the_rows_only_a_name_that_cannot_hit_such_a_part(self):
        self.assertEqual(self.go([]), self.D); self.assertEqual(self.go([], keep=[self.TWIN]), []); self.assertEqual(self.go([], keep=["Door Regulator Motor"]), self.D)


def sync(plan_names, rows, sel=None, sel_raw=None):
    """run sync_check FULL (JEV=0) in a fake HOME; returns stdout"""
    with tempfile.TemporaryDirectory() as h:
        os.makedirs(f"{h}/mrm-bot/state"); os.makedirs(f"{h}/names")
        json.dump({"T1": [["x", "y", n] for n in plan_names]}, open(f"{h}/mrm-bot/photoplan.json", "w"))
        json.dump(rows, open(f"{h}/mrm-bot/state/rows_T1_now.json", "w"))
        if sel is not None:
            json.dump(sel, open(f"{h}/mrm-bot/state/sel_T1_now.json", "w"))
        if sel_raw is not None:
            open(f"{h}/mrm-bot/state/sel_T1_now.json", "w").write(sel_raw)
        return subprocess.run([sys.executable, SC, f"{h}/names", "T1"], capture_output=True, text=True,
                              env={**os.environ, "HOME": h, "FULL": "1", "JEV": "0", "BATCH_DIR": h}).stdout


NAMES = ["Front Number Plate", "Tailgate Hinge LH", "Tailgate Hinge RH", "Bonnet Latch"]
SEL = {"CM": ["Air cond system checking", "Number plate, front", "Number plate, rear"]}


class SyncCheck(unittest.TestCase):
    def test_qty1_hinge_still_reports_rh_and_missing_misc_reports_plate(self):
        o = sync(NAMES, [row("Tailgate Hinge LH", "1")], {"CM": []})
        self.assertIn("'Tailgate Hinge RH' has a photo", o)
        self.assertIn("'Front Number Plate' has a photo", o)

    def test_qty2_hinge_and_misc_cover_but_real_miss_stays(self):
        o = sync(NAMES, [row("Tailgate Hinge LH", "2")], SEL)
        self.assertNotIn("Tailgate Hinge RH", o)
        self.assertNotIn("Front Number Plate", o)
        self.assertIn("'Bonnet Latch' has a photo", o)   # the check is not loosened

    def test_empty_sel_file_is_reported_not_silent(self):   # the checkall race: file truncated while selstate runs
        o = sync(NAMES, [row("Tailgate Hinge LH", "2")], sel_raw="")
        self.assertIn("note: Misc ticks not read", o); self.assertIn("number plate and tyre photos not checked", o)
        self.assertNotIn("ADD?", o.splitlines()[0])   # finish.py takes every line with that word for a part that is missing
        self.assertNotIn("'Front Number Plate' has a photo", o)   # 2026-12-22: it may be ticked: not judged, never a false finding
        self.assertIn("'Bonnet Latch' has a photo", o)


if __name__ == "__main__":
    unittest.main(verbosity=2)
