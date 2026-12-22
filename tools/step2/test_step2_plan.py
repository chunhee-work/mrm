#!/usr/bin/env python3
"""Tests for typesafe/step2_plan.py, the draft plan (files only, no Merimen):  python3 tools/step2/test_step2_plan.py"""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", "typesafe", "step2_plan.py")
CAT = [["10@cover", "52119 [WHITE] Bumper Front Cover (52119-0D918)", ""], ["10@sensor", "89341 [WHITE] Bumper Front Sensor (89341-33220)", ""],
       ["10@left", "52116 [ALL] Bumper Front Retainer LH (52116-0D140)", ""], ["10@right", "52115 [ALL] Bumper Front Retainer RH (52115-0D140)", ""]]


def draft(*names):
    d = tempfile.mkdtemp(prefix="step2_plan_")
    f = lambda n: os.path.join(d, n)
    json.dump({"cat": CAT, "labs": []}, open(f("cat.json"), "w"))
    json.dump([{"n": i, "name": n} for i, n in enumerate(names, 1)], open(f("rows.json"), "w"))
    r = subprocess.run([sys.executable, SCRIPT, f("cat.json"), f("rows.json"), "front", f("tick.json"), f("miss.json")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.load(open(f("tick.json")))["CP"], r.stdout


class BumperCompanions(unittest.TestCase):
    """user 2026-12-22 (rule of 2026-11-11, TBH3142): the brackets come with every bumper, the sensors only when the photos show them"""

    def test_a_bumper_brings_its_brackets_but_no_sensor_nobody_saw(self):
        cp, out = draft("Front Bumper")
        self.assertEqual(sorted(cp), ["10@cover", "10@left", "10@right"], out)

    def test_the_draft_says_to_look_for_sensor_holes(self):
        self.assertIn("Bumper Front Sensor: tick it only when the photos show sensors or sensor holes", draft("Front Bumper")[1])

    def test_a_sensor_photo_brings_the_sensor(self):
        cp, out = draft("Front Bumper", "Front Bumper Sensor LH", "Front Bumper Sensor RH")
        self.assertIn("10@sensor", cp, out)
        self.assertNotIn("tick it only when", out)


if __name__ == "__main__":
    unittest.main()
