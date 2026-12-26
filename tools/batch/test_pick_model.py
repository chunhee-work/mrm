"""python3 tools/batch/test_pick_model.py : the grade letter on the RC against a model name that ends in the same letter."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pick_model as P  # noqa: E402

HRV = {"HONDA": [{"v": v, "t": f"HR-V 2015 To 2022 5 Dr SUV 1.8 {g} 140Bhp {b}", "c": "clsMTRModelLevel1"} for v, g, b in
                 (("8055", "E", "(A) [02/15-12/18]"), ("8054", "S", "(A) [02/15-12/18]"), ("8056", "V", "(A) [02/15-12/18]"),
                  ("10413", "E", "[01/19-07/22]"), ("10414", "V", "[01/19-07/22]"), ("10415", "RS", "[01/19-07/22]"))]}


def case(rc, sched="", reg="02/09/2016", year="2016"):
    return {"make": "HONDA", "rcModel": rc, "schedModel": sched, "cc": "1799", "transmission": "Auto", "body": "5 Dr SUV", "jpjReg": reg, "year": year}


class Grade(unittest.TestCase):
    def test_v_of_hrv_is_not_the_grade(self):   # NDF9335, b22: RC "HR-V 1.8L V" got 1.8 E
        r = P.pick(HRV, case("HONDA / HR-V 1.8L V", "HD245 HONDA HR-V 1.8 V"))
        self.assertEqual((r["pick"], r["status"]), ("8056", "OK"))

    def test_other_grades(self):
        self.assertEqual(P.pick(HRV, case("HONDA / HR-V 1.8L E"))["pick"], "8055")
        self.assertEqual(P.pick(HRV, case("HONDA / HR-V 1.8L S"))["pick"], "8054")
        self.assertEqual(P.pick(HRV, case("HONDA / HR-V 1.8L V", reg="18/11/2021", year="2021"))["pick"], "10414")


if __name__ == "__main__":
    unittest.main()
