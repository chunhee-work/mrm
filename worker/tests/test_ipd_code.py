"""tools/mrm-bot/ipd_code.py: the PIAM IPD code of a police station (2026-12-26: every report said BRU01 = Brunei)."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "mrm-bot"))
import ipd_code as i


class T(unittest.TestCase):
    def test_our_cases(self):
        for s, c in (("TRAFIK SETIU", "TRG07"), ("TRAFIK KUALA TERENGGANU", "TRG05"), ("TRAFIK HULU TERENGGANU", "TRG03"), ("TRAFIK KEMAMAN", "TRG04")):
            self.assertEqual(i.code(s), c)

    def test_from_report_number(self):
        self.assertEqual(i.code("", "TRAFIKKUALATERENGGANU/001234/26"), "TRG05")

    def test_station_inside_a_district(self):
        self.assertEqual(i.code("BP Parit Raja"), "JHR01")

    def test_unknown_is_none(self):
        self.assertIsNone(i.code("TRAFIK NOWHERE", "XX/1/26")); self.assertIsNone(i.code("", ""))

    def test_list(self):
        self.assertEqual(len(i.LIST), 163); self.assertEqual(len({c["code"] for c in i.LIST}), 163)


if __name__ == "__main__":
    unittest.main()
