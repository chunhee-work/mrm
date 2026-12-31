#!/usr/bin/env python3
"""user 2026-12-31 TBE8338: the engine-bay photo (1008, right after the chassis number) was named Interior View at 2%:  python3 tools/batch/test_engine_photo.py"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "typesafe", "photo_train"))
from name_rules import apply_case


def case(*names):
    rs = [{"n": i + 1, "name": n, "conf": c, "how": "model", "alts": ["Front View", "Engine Number"]} for i, (n, c) in enumerate(names)]
    apply_case(rs, "TOYOTA CAMRY 4 Dr Sal", lambda n: n); return [r["name"] for r in rs], rs


START = [("Front View Right", .7), ("Front View Left", .7), ("Rear View Right", .6), ("Rear View Left", .6), ("Road Tax", .9), ("Odometer Reading", .9), ("Chassis Number", .9)]


class T(unittest.TestCase):
    def test_unsure_photo_after_the_chassis_number_is_the_engine(self):
        n, rs = case(*START, ("Interior View", .024), ("Rear View", .6))
        self.assertEqual(n[7:], ["Engine Compartment", "Rear View"]); self.assertEqual(rs[7]["alts"][0], "Interior View")

    def test_a_sure_photo_keeps_its_name(self):
        self.assertEqual(case(*START, ("Boot Lid", .8))[0][7], "Boot Lid")

    def test_only_one_engine_photo(self):
        self.assertEqual(case(("Engine Compartment", .9), *START, ("Interior View", .02))[0][8], "Interior View")


if __name__ == "__main__": unittest.main()
