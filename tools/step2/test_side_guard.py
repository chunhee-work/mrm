#!/usr/bin/env python3
"""Offline tests (no Merimen): side_guard.rear_pairs (hinge / strut qty 2) and sync_check's misc / qty-2 coverage.
Run: python3 tools/step2/test_side_guard.py   (b19 2026-12-17, QCL288 Yaris)"""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import side_guard

SC = os.path.join(REPO, "tools", "naming-desk", "sync_check.py")
row = lambda n, q="1": [n, q, "100.00", "Bent", n, "catalogue", ""]


class Label(unittest.TestCase):   # CDN8745 2026-12-26: a bracket inside the bracket (model years) left "RT0203 [ [-01/10]] ..." as the name
    def test_bracket_inside_the_bracket(self):
        import labour_rules
        for l, n in (("RT0203 [ [-01/10]] Door Glass Weatherstrip Outer Front RH (68161B1033)", "Door Glass Weatherstrip Outer Front RH"),
                     ("CM0432 [Crankshaft [01/12-03/14]] Engine Pulley(s) (1104A102)", "Engine Pulley(s)"), ("LBH000 [All] Bonnet Hinge LH (53402BZ070)", "Bonnet Hinge LH")):
            self.assertEqual((side_guard.label(l), labour_rules._name(l)), (n, n))


class WheelCentre(unittest.TestCase):   # playbook 07: Suspension Crossmember -> Wheel Centre + Wheel Hub; WB8100R 2026-12-26: the planner forgot it in 1 of 7 runs
    CAT = {"cat": [["60@1", "CM5072 [Incl. Bearing] Wheel Hub Rear (1)", False], ["130@2", "CM0360 [All] Suspension Crossmember Rear (2)", False], ["80@1", "CM5072 [Incl. Bearing] Wheel Hub Rear (1)", False]]}
    price = staticmethod(lambda n: "34.70")

    def test_added_where_the_hub_is_with_its_comment(self):
        P = {"CP": ["60@1", "130@2"], "cmt": {"Wheel Hub Rear": "Rear LH"}}
        self.assertEqual(side_guard.wheel_centre(P, self.CAT, self.price), ["Wheel Centre Rear LH 34.70"]); self.assertEqual(P["manual"], [["60", "Wheel Centre", "34.70", "1", "Rear LH"]])
        self.assertEqual(side_guard.wheel_centre(P, self.CAT, self.price), [])   # there now: never twice

    def test_the_catalogue_part_first(self):
        C = {"cat": self.CAT["cat"] + [["60@9", "CM0006 [For Alloy Wheels] Wheel Centre (9)", False]]}; P = {"CP": ["60@1", "130@2"], "cmt": {"Wheel Hub Rear": "Rear LH"}, "manual": []}
        side_guard.wheel_centre(P, C, self.price); self.assertIn("60@9", P["CP"]); self.assertEqual((P["manual"], P["cmt"]["Wheel Centre"]), ([], "Rear LH"))

    def test_left_alone(self):
        for P in ({"CP": ["60@1"], "cmt": {"Wheel Hub Rear": "Rear LH"}}, {"CP": ["130@2"]}, {"CP": ["60@1", "130@2"]},   # no crossmember; no hub; side not known
                  {"CP": ["60@1", "130@2"], "cmt": {"Wheel Hub Rear": "Rear LH"}, "manual": [["60", "Wheel Centre Rear LH", "20.00", "1", ""]]}):
            n = len(P.get("manual") or []); self.assertEqual(side_guard.wheel_centre(P, self.CAT, self.price), []); self.assertEqual(len(P.get("manual") or []), n)

    def test_no_price_adds_nothing(self):
        P = {"CP": ["60@1", "130@2"], "cmt": {"Wheel Hub Rear": "Rear LH"}}; self.assertEqual(side_guard.wheel_centre(P, self.CAT, lambda n: ""), ["Wheel Centre Rear LH: no price, add it by hand"])
        self.assertFalse(P.get("manual"))

    def test_manual_hub(self):   # a car without catalogue (BPL9459): names carry the side; the front one is there, the rear one is not
        P = {"CP": [], "manual": [["30", "Wheel Hub Front LH", "450.00", "1", ""], ["130", "Suspension Crossmember Front", "1", "1", ""], ["30", "Wheel Centre Front LH", "74.80", "1", ""],
                                  ["60", "Wheel Hub Rear LH", "785.00", "1", ""], ["130", "Suspension Crossmember Rear", "1", "1", ""]]}
        self.assertEqual(side_guard.wheel_centre(P, {}, self.price), ["Wheel Centre Rear LH 34.70"]); self.assertEqual(P["manual"][-1], ["60", "Wheel Centre", "34.70", "1", "Rear LH"])


class B22b(unittest.TestCase):
    CAT = {"cat": [["40@1", "CE5000 [RHF & LHR same] Door Regulator Motor (1)", False], ["40@2", "CE5000 [LHF & RHR same] - as above - (2)", False],
                   ["40@3", "LFD000 [All] Door Front LH (3)", False], ["40@4", "RFD000 [All] Door Front RH (4)", False]]}

    def test_motor_says_which_door(self):   # W3990A
        P = {"CP": ["40@2", "40@3"]}; self.assertEqual(side_guard.motor_comments(P, self.CAT), ["Door Regulator Motor"])
        self.assertEqual(P["cmt"], {"Door Regulator Motor": "Front LH"})

    def test_the_boot_garnish_called_number_plate_holder_stays_with_a_finisher_photo(self):   # TBE8338 Camry 2027-01-01: Toyota 76801 = the chrome strip over the plate
        C = {"cat": [["70@7680106906", "CT0105 [Set] Number Plate Holder Rear (7680106906)", False]]}
        for names, left in ((["Boot Lid Finisher"], ["70@7680106906"]), (["Rear Number Plate"], [])):
            P = {"CP": ["70@7680106906"], "manual": []}; side_guard.guard(P, C, names); self.assertEqual(P["CP"], left)

    def test_a_number_plate_is_not_its_holder(self):   # split planner 2026-12-26: TBR2682 + WSD6576 got both holders for a plate photo
        C = {"cat": [["10@9", "CT0107 [All] Bumper Front Number Plate Holder (9)", False], ["70@8", "CT0105 [All] Number Plate Holder Rear (8)", False], ["70@7", "CE0003 [All] Number Plate Lamp/Lamps (7)", False]]}
        for names, left in ((["Front Number Plate", "Rear Number Plate", "Rear Number Plate Lamp"], ["70@7"]), (["Number Plate Holder Front", "Rear Number Plate Holder", "Rear Number Plate Lamp"], ["10@9", "70@8", "70@7"])):
            P = {"CP": ["10@9", "70@8", "70@7"], "manual": [["10", "Number Plate Front Holder", "30.00", "1", ""]]}; side_guard.guard(P, C, names)
            self.assertEqual((P["CP"], len(P["manual"])), (left, len(left) - 1 and 1))

    def test_motor_left_alone(self):
        for P in ({"CP": ["40@2", "40@3", "40@4"]}, {"CP": ["40@3"]}, {"CP": ["40@2", "40@3"], "cmt": {"Door Regulator Motor#1": "Rear LH"}}):
            self.assertEqual(side_guard.motor_comments(P, self.CAT), [])

    def test_side_skirt_beside_the_metal_sill(self):   # TBR2682
        rows = [row("Runningboard Panel Outer LH"), row("Runningboard Panel LH [Accessories]")]
        self.assertEqual(side_guard.thatcham_extra(rows, ["Runningboard Panel LH"]), ["Runningboard Panel LH [Accessories]"])
        self.assertEqual(side_guard.thatcham_extra(rows, ["Side Skirt LH"]), [])
        self.assertEqual(side_guard.thatcham_extra(rows[1:], ["Runningboard Panel LH"]), [])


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
        self.assertIn("check by hand", r["Tailgate Hinge LH"]["note"])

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
        self.assertIn("note: Misc ticks not read", o)
        self.assertIn("'Front Number Plate' has a photo", o)


class AsAbove(unittest.TestCase):
    def test_a_manual_hinge_copy_has_the_catalogue_name_and_its_place_as_comment(self):   # WYP5152 test: "Door Front Hinge Upper RH" 25.20 found no catalogue price
        C = {"cat": [["40@1", "CM0153 [RH Lower,LH Upper] Door Front Hinge (68730)", False]]}
        P = {"CP": ["40@1"], "manual": [["100", "Door Front Hinge Upper RH", "25.20", "1", ""], ["100", "Door Rear Hinge Upper RH", "9.00", "1", ""], ["10", "Horn", "9", "1", ""]], "qty": {"Door Front Hinge Upper RH": 1}}
        self.assertEqual(side_guard.manual_places(P, C), ["Door Front Hinge Upper RH"])
        self.assertEqual(P["manual"], [["100", "Door Front Hinge", "25.20", "1", "Upper RH"], ["100", "Door Rear Hinge Upper RH", "9.00", "1", ""], ["10", "Horn", "9", "1", ""]]); self.assertEqual(P["qty"], {})

    def test_a_sensor_planned_as_a_colour_row_gets_quantity_and_comment(self):   # WYP5152 test 2026-12-26
        cat = {"cat": [["70@A0", "CE0263 [White] Bumper Rear Sensor (A0)", ""], ["70@B0", "CE0263 [Silver Metallic] - as above - (B0)", ""]]}
        P = {"CP": ["70@B0"]}; self.assertEqual(side_guard.sensor_pairs(P, cat), ["Bumper Rear Sensor"])
        self.assertEqual((P["qty"], P["cmt"]), ({"Bumper Rear Sensor": 2}, {"Bumper Rear Sensor": "Rear LH & Rear RH"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
