#!/usr/bin/env python3
"""Offline tests for split_plan.py (one case planned by several planners at once, 2026-12-26). No planner run, no Merimen.
Run: python3 tools/step2/test_split_plan.py"""
import json, os, sys, tempfile, threading, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import split_plan as sp
from test_slim_brief import fake_build

ENDS = {"CP": ["10@1", "70@2"], "manual": [["70", "Lamp", "5.00", "1", ""]], "qty": {"Bumper Clips": "15"}, "cmt": {}, "delete": ["Door Rear LH"], "flags": ["a"]}
SIDE = {"CP": ["40@3", "10@1"], "manual": [["40", "Door Striker", "9.00", "1", "Rear LH"]], "qty": {}, "cmt": {"Door Striker#1": "Front LH"}, "delete": [], "flags": []}
LAB = {"N": ["Bumper Front", "Door Front LH"], "R": ["Front Panel", "Roof Panel"], "CM": ["Road test"], "flags": ["b"]}
LAB2 = {"N": ["Bumper Front", "Front Panel"], "R": ["Door Front LH", "Boot Floor"], "CM": ["Road test", "Other items"], "flags": []}


class Merge(unittest.TestCase):
    def test_every_share_is_in_the_plan_once(self):
        P = sp.merge({"ends": ENDS, "side": SIDE, "labour": LAB, "labour2": LAB2})
        self.assertEqual(P["CP"], ["10@1", "70@2", "40@3"]); self.assertEqual([m[1] for m in P["manual"]], ["Lamp", "Door Striker"])
        self.assertEqual((P["qty"], P["cmt"], P["delete"], P["flags"][1:]), ({"Bumper Clips": "15"}, {"Door Striker#1": "Front LH"}, ["Door Rear LH"], ["a", "b"]))   # before them: 10@1 is in both

    def test_labour_stays_only_when_both_planners_want_the_panel(self):
        P = sp.merge({"ends": ENDS, "side": SIDE, "labour": LAB, "labour2": LAB2})
        self.assertEqual((P["N"], P["R"], P["CM"]), (["Bumper Front", "Door Front LH"], ["Front Panel"], ["Road test"]))   # N or R: the first planner decides
        self.assertEqual(P["labour_left_out"], ["Roof Panel", "Boot Floor"])

    def test_without_a_second_opinion_the_first_one_stands(self):
        P = sp.merge({"ends": ENDS, "side": SIDE, "labour": LAB})
        self.assertEqual((P["N"], P["R"], P["labour_left_out"]), (LAB["N"], LAB["R"], []))

    def test_the_same_manual_row_from_two_planners_is_one_row(self):
        e = dict(ENDS, manual=[["30", "Wheel Rim", "100.00", "1", "Front LH"]]); s = dict(SIDE, manual=[["30", "Wheel Rim", "120.00", "1", "Front LH"], ["40", "Wheel Rim", "100.00", "1", "Rear LH"]])
        self.assertEqual(len(sp.merge({"ends": e, "side": s, "labour": LAB})["manual"]), 2)

    def test_a_part_or_quantity_both_parts_planners_have_is_said(self):   # one of the two copies would go without a word
        P = sp.merge({"ends": dict(ENDS, cmt={"Clip": "Front"}), "side": dict(SIDE, qty={"Bumper Clips": "4"}, cmt={"Clip": "Front"}), "labour": LAB})
        F = " | ".join(P["flags"]); self.assertIn("10@1", F); self.assertIn("Bumper Clips", F); self.assertNotIn("Clip:", F); self.assertEqual(P["qty"], {"Bumper Clips": "15"})

    def test_a_panel_is_never_new_and_repaired(self):
        P = sp.merge({"ends": ENDS, "side": SIDE, "labour": dict(LAB, R=["Bumper Front", "Front Panel"])}); self.assertNotIn("Bumper Front", P["R"])


class Prompt(unittest.TestCase):
    def setUp(self): self.q = {k: fake_build(share=k) for k in sp.SHARES}

    def test_each_planner_gets_only_the_lists_it_needs(self):
        for k, q in self.q.items():
            lab = k.startswith("labour"); self.assertEqual("## CATALOGUE (every" in q, not lab, k); self.assertEqual("## LABOUR labels" in q, lab, k)
            self.assertIn("Bumper Front", q); self.assertIn("# RULES — brief", q); self.assertNotIn('"coverage": {', q)

    def test_the_share_is_the_last_word(self):
        for k, q in self.q.items(): self.assertIn("# YOUR SHARE", q[q.index("# OUTPUT"):], k)
        self.assertIn("BUMPER", self.q["ends"].split("# YOUR SHARE")[1].upper()); self.assertIn("doors", self.q["side"].split("# YOUR SHARE")[1])

    def test_no_place_on_the_car_is_left_without_a_planner(self):   # TBR2682: nobody ticked the Roof Panel
        e, s = (self.q[k].split("# YOUR SHARE")[1].lower() for k in ("ends", "side"))
        self.assertIn("roof", s); self.assertIn("neither side", e)

    def test_the_whole_plan_prompt_is_as_before(self):
        q = fake_build(); self.assertNotIn("YOUR SHARE", q); self.assertIn('"coverage": {', q); self.assertIn("## CATALOGUE (every", q)


class Run(unittest.TestCase):
    ANS = {"ends": ENDS, "side": SIDE, "labour": LAB, "labour2": LAB2}

    def go(self, bad=(), start=None):
        d = tempfile.mkdtemp(); out = os.path.join(d, "plan.json"); together = threading.Barrier(4, timeout=5); said = []
        json.dump({"CP": ["OLD"]}, open(os.path.join(d, "plan.side.json"), "w"))   # a share left over from an earlier run
        def ask(share, path):
            together.wait()
            if share in bad: return bad[share] and open(path, "w").write(bad[share])
            json.dump(self.ANS[share], open(path, "w"))
        ok = sp.run(out, ask, said.append); return ok, (json.load(open(out)) if os.path.exists(out) else None), said, os.listdir(d)

    def test_all_shares_run_at_once_and_make_one_plan(self):
        ok, P, _, files = self.go(); self.assertTrue(ok); self.assertEqual(P["CP"], ["10@1", "70@2", "40@3"]); self.assertEqual(files, ["plan.json"])

    def test_a_missing_or_broken_share_makes_no_plan(self):
        for bad in ({"side": ""}, {"ends": "{no json"}, {"labour": ""}, {"side": '{"flags": []}'}, {"labour": '{"CP": []}'}, {"side": '{"CP": [], "manual": [["40"]]}'}, {"ends": '{"CP": [], "qty": ["x"]}'}):
            ok, P, said, _ = self.go(bad); self.assertFalse(ok, bad); self.assertIsNone(P); self.assertTrue(said)

    def test_a_missing_second_opinion_does_not_stop_the_plan(self):
        ok, P, said, _ = self.go({"labour2": ""}); self.assertTrue(ok); self.assertEqual(P["R"], LAB["R"]); self.assertIn("labour2", " ".join(said))


if __name__ == "__main__":
    unittest.main()
