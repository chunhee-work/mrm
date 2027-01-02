#!/usr/bin/env python3
"""Offline tests for slim_brief.py + price_lookup.py (speed job 2026-12-22): output spec, one-line reply, parallel price lookups,
brief.md rules all in the prompt. Every subprocess is replaced; no catalogue, no API.
Run: python3 tools/step2/test_slim_brief.py"""
import io, os, re, sys, threading, unittest, contextlib
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, "tools"))
import slim_brief


def fake_build(revise=False, share=None, split=False):
    """slim_brief.build() with the case files replaced: 3 names without a catalogue item, a catalogue of one line."""
    sb = slim_brief
    saved = (sb.case, sb.catalogue, sb.precedent, sb.jload, sb.price)
    sb.case = lambda B, p, names_file=None: ("TOYOTA YARIS", "Front", {}, {}, [{"n": 1, "name": "Bumper Front"}], [], None)
    sb.catalogue = lambda p: ("-- group 10@\n123|Bumper Front", ["Bumper R&R"], {"10@123": "Bumper Front"}, ["Road test"])
    sb.precedent = lambda p, m: ""
    sb.jload = lambda f, d=None: {"missing": ["Part A", "Part B", "Part C"]} if "miss_" in f else (d if d is not None else None)
    sb.price = lambda n, m: f"1.00 (9 rows, {n})"
    try:
        if split: return sb.sections("/b", "X1", out="/o/final_plan_X1.json")
        return sb.build("/b", "X1", revise=revise, out="/o/final_plan_X1.json", **({"share": share} if share else {}))
    finally: sb.case, sb.catalogue, sb.precedent, sb.jload, sb.price = saved


class OutputSpec(unittest.TestCase):
    def setUp(self): self.p = fake_build(); self.spec = self.p[self.p.index("# OUTPUT"):]

    def test_after_is_not_asked_for(self):
        self.assertNotIn('"after"', self.spec)

    def test_flags_are_short(self):
        self.assertRegex(self.spec, r'"flags"[^\n]*(one short line|max \d+ words|short)')

    def test_coverage_only_where_the_covering_name_differs(self):
        self.assertNotIn("EVERY non-view photo name", self.spec)
        self.assertRegex(self.spec, r'(?is)"coverage".*(different name|differs|other name)')

    def test_reply_is_one_line_except_stop(self):
        self.assertNotIn("5 lines or fewer", self.spec)
        self.assertRegex(self.spec, r"(?is)exactly one line.*STOP")

    def test_revise_text_does_not_ask_for_full_coverage(self):
        r = fake_build(revise=True)
        self.assertNotIn('fix\n"coverage" for those names', r)
        self.assertNotRegex(r, r'(?s)fix\s+"coverage" for those names, keep')


class BriefRulesAllInPrompt(unittest.TestCase):
    def test_every_rule_bullet_of_brief_md_is_in_the_prompt(self):
        # brief.md: "A rule added here must also go into slim_brief.py" -> the prompt is built from the file, so none can be lost
        s = open(os.path.join(REPO, "tools", "step2", "brief.md"), encoding="utf-8").read()
        rules = s[s.index("Rules to apply that the draft often misses:"):s.index("## REVISE mode")]
        p = fake_build()
        bullets = [l for l in rules.splitlines() if l.startswith("- ")]
        self.assertGreater(len(bullets), 20)
        for b in bullets:
            self.assertIn(b, p, "brief.md rule missing from the slim prompt: " + b[:70])

    def test_misc_combined_rule_has_a_place_to_go(self):
        s = open(os.path.join(REPO, "tools", "step2", "brief.md"), encoding="utf-8").read()
        self.assertNotIn("in the plan's notes", s)   # there is no `notes` key; flags is the key that is kept


class BumperSensors(unittest.TestCase):
    def test_the_planner_is_told_to_look_for_sensors_in_the_bumper_photo(self):
        """sensors only when the photos show them (user 2026-12-22): the draft no longer adds them, so the planner has to look"""
        p = fake_build(); allowed = p[p.index("Allowed tool use"):p.index("Decide from the names first")]
        line = [l for l in allowed.splitlines() if "no name says Sensor" in l]
        self.assertEqual(len(line), 1, allowed); self.assertIn("open that bumper photo", line[0]); self.assertIn("sensor holes", line[0])


class DoorPrices(unittest.TestCase):
    def test_the_usual_door_copies_are_priced_before_the_planner_starts(self):   # every planner with a door asked for the same ones (5-8 s)
        d = slim_brief.door_names(["Door Front LH", "Door Rear LH", "Runningboard Panel LH", "Rear Bumper"], ["Runningboard Panel LH"])
        for n in ("Door Striker", "Door Outer Release Handle Front LH", "Door Outer Release Handle Rear LH", "Door Regulator Motor LH", "Weather Sheeting Door Front LH", "Weather Sheeting Door Rear LH",
                  "Door Front Hinge Upper LH", "Door Rear Hinge Lower LH", "Door Check Strap Rear LH"): self.assertIn(n, d)
        self.assertNotIn("Runningboard Panel LH", d)   # priced already
        self.assertEqual(len(d), len(set(d)))

    def test_a_bare_name_is_not_offered(self):   # WB8100R run 4: bare names in the list -> the planner wrote one bare row for two doors, at the bare price
        d = slim_brief.door_names(["Door Rear LH"], [])
        for n in ("Door Outer Release Handle", "Door Rear Hinge", "Weather Sheeting Door Rear", "Door Check Strap Rear"): self.assertNotIn(n, d)

    def test_only_for_the_doors_that_are_there(self):
        self.assertEqual(slim_brief.door_names(["Rear Bumper", "Door Mirror LH"], []), [])
        d = slim_brief.door_names(["Door Rear RH"], [])
        self.assertFalse([n for n in d if "Front" in n or "LH" in n or "Mirror" in n]); self.assertIn("Door Rear Hinge Upper RH", d)

    def test_they_are_in_the_prompt(self):
        sb = slim_brief; keep = sb.door_names; sb.door_names = lambda n, h: ["Door Striker"]
        try: self.assertIn("- Door Striker: 1.00", fake_build())
        finally: sb.door_names = keep


class Prices(unittest.TestCase):
    def test_lookups_run_in_parallel_and_keep_order(self):
        sb = slim_brief; n = 3; bar = threading.Barrier(n, timeout=3)
        class R:   # a subprocess.run result
            def __init__(s, name): s.stdout = f"REF {name!r}: RM10.00  <- median of 7 rows, same model x"
        def run(cmd, **kw):
            bar.wait()   # returns only when all 3 lookups are in flight at once; a sequential loop times out
            return R(cmd[3])
        orig = sb.subprocess.run; sb.subprocess.run = run
        try: res = sb.prices(["Part A", "Part B", "Part C"], "TOYOTA YARIS")
        finally: sb.subprocess.run = orig
        self.assertEqual(len(res), 3)
        self.assertTrue(all("10.00 (7 rows" in x for x in res), res)
        self.assertEqual([x.split(":")[0] for x in res], ["- Part A", "- Part B", "- Part C"])

    def test_a_failed_lookup_says_so(self):
        sb = slim_brief
        def run(cmd, **kw): raise OSError("x")
        orig = sb.subprocess.run; sb.subprocess.run = run
        try: res = sb.prices(["Part A"], "M")
        finally: sb.subprocess.run = orig
        self.assertIn("lookup failed", res[0])

    def test_refs_command_answers_several_parts_in_one_call(self):
        import price_lookup as pl
        blocks = [{"model": "TOYOTA YARIS 2019", "case": "A", "parts": [["Bumper Front", "1", "100.00"], ["Grille", "2", "50.00"]], "totals": ""}]
        pl.load = lambda: blocks
        argv, sys.argv = sys.argv, ["price_lookup.py", "refs", "Bumper Front", "Grille", "--model", "TOYOTA YARIS 2019"]
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out): pl.main()
        finally: sys.argv = argv
        self.assertEqual(len(re.findall(r"^REF ", out.getvalue(), re.M)), 2)


if __name__ == "__main__":
    unittest.main()
