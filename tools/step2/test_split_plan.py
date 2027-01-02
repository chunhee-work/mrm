#!/usr/bin/env python3
"""Offline tests for split_plan.py (one case planned by several planners at once, 2026-12-26). No planner run, no Merimen.
Run: python3 tools/step2/test_split_plan.py"""
import json, os, sys, tempfile, threading, time, unittest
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


class TwoHalves(unittest.TestCase):
    """2027-01-01 (user "speed up the slow part"): the first half needs nothing from Merimen and runs while the case is created; the second half gets the catalogue"""
    def halves(self, k):
        import slim_brief as sb
        keep = (sb.case, sb.catalogue, sb.precedent, sb.jload, sb.prices)
        sb.case = lambda B, p, *a: ("TOYOTA YARIS", "Front", {}, {}, [{"n": 1, "name": "Bumper Front"}], [], None)
        def cat(p): raise SystemExit("no catalogue yet")
        sb.catalogue, sb.precedent, sb.jload, sb.prices = cat, lambda p, m: "", lambda f, d=None: d, lambda n, m: self.fail("prices looked up before the draft")
        try: one = sb.sections("/b", "X1", out="/o/final_plan_X1.json", first=True)
        finally: sb.case, sb.catalogue, sb.precedent, sb.jload, sb.prices = keep
        full = fake_build(split=True)
        return "\n\n".join(sp.first(one, k)), "\n\n".join(sp.second(full, k))

    def test_the_labour_planners_go_through_the_label_list_again(self):
        # six reviewed cases: "your list stands" alone lost inner panels (labour rows missed 9 in one go, 12-19 in two halves)
        full = ["# RULES x", "## LABOUR labels\na", "## MISC labels\nb", "## CATALOGUE\nc", "# OUTPUT\nz\nWrite the file ONCE"]
        for k in ("labour", "labour2"): self.assertIn("label list from top to bottom", sp.second(full, k)[-1])
        for k in ("ends", "side"): self.assertNotIn("label list from top to bottom", sp.second(full, k)[-1])

    def test_the_first_half_has_the_rules_and_names_and_no_catalogue(self):
        for k in sp.SHARES:
            a, b = self.halves(k)
            for t in ("# RULES — brief", "Bumper Front", "# YOUR SHARE", "Do not write any file now"): self.assertIn(t, a, k)
            for t in ("## CATALOGUE (", "## LABOUR labels (", "## DRAFT", "## PRICES", "# OUTPUT"): self.assertNotIn("\n\n" + t, a, k)

    def test_the_second_half_has_only_what_came_from_merimen(self):
        for k in sp.SHARES:
            a, b = self.halves(k); lab = k.startswith("labour")
            self.assertEqual("## CATALOGUE (every" in b, not lab, k); self.assertEqual("## LABOUR labels (" in b, lab, k)
            self.assertIn("# OUTPUT", b); self.assertIn("## DRAFT", b); self.assertNotIn("# RULES", b); self.assertIn("# YOUR SHARE", b)


class Talk(unittest.TestCase):
    """one planner asked twice in the same conversation (a small program stands in for it: no planner run)"""
    FAKE = """import sys, json, time
def out(o): print(json.dumps(o), flush=True)
for i, l in enumerate(sys.stdin):
    t = json.loads(l)["message"]["content"]
    if i == 0:
        if t == "die": sys.exit(3)
        out({"type": "result", "subtype": "success", "is_error": t == "bad", "result": "list"}); continue
    if t.startswith("write "):
        open(t[6:], "w").write(json.dumps({"CP": ["1@1"]}))
        out({"type": "user", "message": {"content": []}}); time.sleep(5)
    out({"type": "result", "subtype": "success", "result": "done"})
"""
    def talk(self, text):
        d = tempfile.mkdtemp(); f = os.path.join(d, "fake.py")
        with open(f, "w") as h: h.write(self.FAKE)
        t = sp.Talk([sys.executable, f], text, d, os.path.join(d, "log")); self.addCleanup(t.close); return t, d

    def test_the_answer_is_taken_as_soon_as_the_file_is_there(self):
        t, d = self.talk("names"); self.assertTrue(t.ready(10)); p = os.path.join(d, "x.json"); t0 = time.time()
        self.assertTrue(t.ask("write " + p, lambda: sp.read(p, "ends"), 20)); self.assertLess(time.time() - t0, 3); self.assertIsNotNone(t.w.poll())

    def test_a_planner_that_died_or_failed_in_the_first_half_says_so(self):
        for text in ("die", "bad"): t, _ = self.talk(text); self.assertFalse(t.ready(10), text)

    def test_an_end_without_a_file_is_no_answer(self):
        t, d = self.talk("names"); self.assertFalse(t.ask("nothing", lambda: None, 10))

    def test_a_planner_that_hangs_is_given_up(self):
        t, d = self.talk("names"); t.ready(10); t0 = time.time(); self.assertFalse(t.ask("write " + os.path.join(d, "y.json"), lambda: None, 1)); self.assertLess(time.time() - t0, 4)


if __name__ == "__main__":
    unittest.main()
