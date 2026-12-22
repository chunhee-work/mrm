#!/usr/bin/env python3
"""Tests of pick_model.py on Merimen's real option lists: python3 tools/batch/test_pick_model.py   (nothing reaches Merimen)
The rules of pick() itself are tested in worker/tests/test_pick_model.py and by `python3 tools/batch/pick_model.py` (past cases)."""
import json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from pick_model import closest_of_make, pick
with open(os.path.join(HERE, "..", "..", "worker", "mac_host", "model_opts_sinar.json"), encoding="utf-8") as f: OPTS = json.load(f)


class ClosestOfMake(unittest.TestCase):
    """Owner 2026-12-22 ("it all should be automatic, should never stop and ask user"): a car whose name Merimen does not list still gets an option."""
    def go(self, make, name, cc="", gear="A", year="", opts=OPTS, **c):
        c = {"make": make, "rcModel": name, "cc": cc, "transmission": gear, "body": "", "jpjReg": "", "year": year, **c}
        r = pick(opts, c)
        self.assertFalse(r.get("pick") or r.get("closest"), "pick() finds this one by itself")
        return closest_of_make(opts, c)

    def test_a_name_written_another_way_or_misread_is_its_own_family(self):
        for make, name, cc, year, want in (("TOYOTA", "NEW VIOS 1.5G", "1496", "2019", "Vios "), ("HONDA", "ALL NEW CITY 1.5 V", "1497", "2021", "City 2014 On 4 Dr Sal 1.5 V"),
                                           ("PROTON", "PERSNA 1.6", "1597", "2017", "Persona 2016 To 2021 4 Dr Sal 1.6"), ("PERODUA", "MYV1 1.5", "1495", "2018", "Myvi "),
                                           ("PROTON", "X7O 1.8", "1799", "2019", "X70 "), ("MERCEDES-BENZ", "NEW C200 AVANTGARDE", "1991", "2018", "C-Class 2014 On 4 Dr Sal 2 C200 Avantgarde")):
            r = self.go(make, name, cc, year=year)
            self.assertTrue(r["closest_text"].startswith(want), (name, r["closest_text"])); self.assertEqual((r["status"], r["basis"], r["pick"]), ("CLOSEST", "name", None), name)

    def test_a_car_merimen_does_not_list_takes_the_option_that_fits_best(self):
        for make, name, cc, year in (("PROTON", "E.MAS 7", "0", "2025"), ("PERODUA", "D55L", "998", "2022"), ("HYUNDAI", "STARGAZER", "1497", "2024"), ("HONDA", "", "1497", "2021")):
            r = self.go(make, name, cc, year=year)
            self.assertEqual((r["status"], r["basis"], r["pick"]), ("CLOSEST", "facts", None), name); self.assertIn(r["closest"], [o["v"] for o in OPTS[make] if o["v"]])
        self.assertIn(" 1.5 ", self.go("HYUNDAI", "STARGAZER", "1497", year="2024")["closest_text"])      # the engine is the RC's

    def test_a_number_in_a_name_is_that_number(self):
        opts = {"MAZDA": [{"v": "30", "t": "CX-30 2019 On 5 Dr SUV 2 Mid [01/20-]"}, {"v": "5", "t": "CX-5 2017 On 5 Dr SUV 2.5 GLS [10/17-]"}]}
        r = self.go("MAZDA", "CX-60 2.5", "2488", year="2023", opts=opts)
        self.assertEqual((r["closest"], r["basis"]), ("5", "facts"))      # by its engine, never "nearly CX-30"
        self.assertEqual(self.go("MAZDA", "NEW CX30", "1998", year="2023", opts=opts)["basis"], "name")

    def test_a_grade_is_not_a_name(self):
        opts = {"HONDA": [{"v": "1", "t": "GL 1985 To 1990 4 Dr Sal 1.3 (M) [01/85-12/90]"}, {"v": "2", "t": "City 2014 On 4 Dr Sal 1.5 E [03/14-]"}]}
        self.assertEqual(self.go("HONDA", "HRV GL 1.5", "1497", year="2020", opts=opts)["closest"], "2")

    def test_a_make_without_an_option_has_none(self):
        for opts in ({}, {"BMW": []}, {"BMW": [{"v": "", "t": "--"}]}):
            r = closest_of_make(opts, {"make": "BMW", "rcModel": "320I"}); self.assertEqual((r["pick"], r["closest"], r["status"]), (None, None, "UNSURE"))


if __name__ == "__main__":
    unittest.main()
