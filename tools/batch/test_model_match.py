#!/usr/bin/env python3
"""python3 tools/batch/test_model_match.py   (cases of b23, user 2026-12-31)"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model_match import mark, in_range


class T(unittest.TestCase):
    def ok(self, *a, **k): r = mark(*a, **k); self.assertTrue(r.startswith("✅"), r)
    def no(self, what, *a, **k): r = mark(*a, **k); self.assertTrue(r.startswith("⚠️") and what in r, r)

    def test_all_match(self):
        self.ok("MITSUBISHI / LANCER 2.0 GT", "1998", "Auto", "10/02/2015", "MITSUBISHI Lancer 2007 On 4 Dr Sal 2 GT 148Bhp", "08/12-")
        self.ok("PERODUA / AXIA - 1000 G (AUTO)", "998", "Auto", "31/05/2019", "PERODUA Axia 2014 To 2019 5 Dr Hatch 1 G (A) 67Bhp (A)", "01/17-08/19")
        self.ok("MAZDA / CX-30 2.0G 2WD HIGH", "1998", "Auto", "10/06/2026", "MAZDA CX-30 2023 On 5 Dr SUV 2 2.0 High 162Bhp (A)", "03/23-")
        self.ok("PERODUA / KENARI EZ", "989", "Auto", "09/05/2002", "PERODUA Kenari 2000 On Mini Van 1 EZ 54Bhp (A)", "06/00-03/03")
        self.ok("NISSAN / GRAND LIVINA 1.6L A/T", "1598", "Auto", "15/08/2012", "NISSAN Grand Livina 2007 On MPV 1.6 104Bhp (A)", "06/11-08/13")
        self.ok("PROTON / PERSONA 1.6 AUTOMATIK", "1597", "Auto", "24/08/2011", "PROTON Persona 2007 To 2016 4 Dr Sal 1.6 Base Line 109Bhp (A)", "03/10-05/16")

    S = ("PROTON / SAGA 1.3 AUTOMATIK PREMIUM", "1332", "Auto", "17/07/2022", "PROTON Saga 2019 To 2022 4 Dr Sal 1.3 Premium 94Bhp (A)", "08/19-08/22")

    def test_warnings(self):
        self.ok(*self.S); self.no("一样接近", *self.S, status="UNSURE")
        self.no("自动还是手动", "MITSUBISHI / LANCER 2.0 GLS", "1998", "", "06/03/2008", "MITSUBISHI Lancer 2007 On 4 Dr Sal 2 GLS 153Bhp (A)", "08/07-06/09")
        self.no("没有价格资料", "TOYOTA / ALPHARD 3BA-AGH30W", "2493", "Auto", "08/09/2023", "TOYOTA ALPHARD MPV 2.5 (DBA-AGH30W) (A)", "20-", green=False)
        self.no("PREMIUM", self.S[0], *self.S[1:4], "PROTON Saga 2019 To 2022 4 Dr Sal 1.3 Standard 94Bhp (A)", self.S[5])
        self.no("排量对不上", self.S[0], "1597", *self.S[2:]); self.no("变速箱不同", *self.S[:2], "Manual", *self.S[3:])
        self.no("没有 G", "PERODUA / AXIA - 1000 G (AUTO)", "998", "Auto", "31/05/2019", "PERODUA Axia 2014 To 2019 5 Dr Hatch 1 E (A)", "01/17-08/19")
        self.no("没有 2.0G", "TOYOTA / CAMRY 2.0G (A)", "1998", "Auto", "26/09/2011", "TOYOTA Camry 4 Dr Sal 2.0 E (A)", "06/09-12/11")
        self.ok("TOYOTA / CAMRY 2.0G (A)", "1998", "Auto", "26/09/2011", "TOYOTA Camry 4 Dr Sal 2.0 G (A)", "06/09-12/11")
        self.no("年份不在", *self.S[:3], "17/09/2022", *self.S[4:])

    def test_range(self):
        self.assertTrue(in_range("31/12/2020", "18-20")); self.assertFalse(in_range("01/01/2021", "18-20")); self.assertIsNone(in_range("", "18-20"))


if __name__ == "__main__": unittest.main()
