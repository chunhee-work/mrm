#!/usr/bin/env python3
"""python3 tools/step2/test_photo_check.py - what the second look at the photos may put into a plan (no Merimen, no planner)."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_check as c

COVER = ["70@52159", "CE0026 [All] Bumper Rear Cover (52159)", ""]
SENS = ["70@89341", "CE0263 [RH] Bumper Rear Sensor (89341)", ""]
LAMP = ["70@81270", "CE0003 [All] Number Plate Lamp/Lamps (81270)", ""]
def plan(*cp, **k): return {"CP": list(cp), "N": [], "R": [], "manual": [], "qty": {}, "cmt": {}, **k}
def seen(**k): return {"rear_sensors": 0, "front_sensors": 0, "sensor_photo": [3, 4], "plate_lamps": 0, "plate_lamp_photo": [], "unnamed": [], **k}


class Merge(unittest.TestCase):
    def test_two_sensors_in_the_full_view_are_added_once_with_quantity_and_comment(self):   # W3990A, TBR2682
        P = plan("70@52159"); cat = {"cat": [COVER, SENS]}
        self.assertIn("added Bumper Rear Sensor qty 2", c.merge(P, cat, seen(rear_sensors=2))[0])
        self.assertIn("70@89341", P["CP"]); self.assertEqual((P["qty"], P["cmt"]), ({"Bumper Rear Sensor": "2"}, {"Bumper Rear Sensor": "Rear LH & Rear RH"}))
        self.assertEqual(c.merge(P, cat, seen(rear_sensors=2)), [])

    def test_a_catalogue_without_the_sensor_gets_a_priced_manual_row_or_only_a_line(self):
        P = plan("70@52159"); o = c.merge(P, {"cat": [COVER]}, seen(rear_sensors=2), price=lambda n: "59.10")
        self.assertEqual(P["manual"], [["70", "Bumper Rear Sensor", "59.10", "2", "Rear LH & Rear RH"]]); self.assertIn("59.10", o[0])
        P = plan("70@52159"); o = c.merge(P, {"cat": [COVER]}, seen(rear_sensors=2), price=lambda n: None)
        self.assertEqual(P["manual"], []); self.assertIn("look", o[0])

    def test_a_sensor_listed_once_per_colour_is_taken_in_the_colour_of_the_car(self):   # WSD6576, orange Myvi: ten rows, one code
        cat = {"cat": [COVER, ["70@A0", "CE0263 [White] Bumper Rear Sensor (A0)", ""], ["70@A1", "CE0263 [Pearl White] - as above - (A1)", ""], ["70@D1", "CE0263 [Orange Metallic] - as above - (D1)", ""]]}
        for col, v in (("Orange", "70@D1"), ("White", "70@A0"), ("Purple", "70@A0"), ("", "70@A0")):
            P = plan("70@52159"); c.merge(P, cat, seen(rear_sensors=2), colour=col); self.assertEqual(P["CP"], ["70@52159", v])

    def test_a_planned_colour_row_as_above_is_a_planned_sensor(self):   # WYP5152 test: Silver Metallic planned, a second row was added (RM118.20 twice)
        cat = {"cat": [COVER, ["70@A0", "CE0263 [White] Bumper Rear Sensor (A0)", ""], ["70@B0", "CE0263 [Silver Metallic] - as above - (B0)", ""]]}
        P = plan("70@52159", "70@B0", qty={"Bumper Rear Sensor": 2}); self.assertEqual(c.merge(P, cat, seen(rear_sensors=2), colour="Yellow"), []); self.assertEqual(P["CP"], ["70@52159", "70@B0"])

    def test_more_sensors_seen_than_planned_is_a_line_for_the_review(self):   # WB8100R: four, the plan had one row of 2
        P = plan("70@52159", manual=[["70", "Bumper Rear Sensor", "271.50", "2", "Rear LH & Rear RH"]]); o = c.merge(P, {"cat": [COVER]}, seen(rear_sensors=3))
        self.assertEqual(len(o), 1); self.assertIn("look: 3 rear bumper sensors", o[0]); self.assertEqual(len(P["manual"]), 1)
        self.assertEqual(c.merge(P, {"cat": [COVER]}, seen(rear_sensors=2)), [])

    def test_no_replaced_bumper_no_sensor(self):
        P = plan(); self.assertEqual(c.merge(P, {"cat": [COVER, SENS]}, seen(rear_sensors=2)), []); self.assertEqual(P["CP"], [])

    def test_one_or_four_seen_and_two_catalogue_rows_are_only_told(self):
        for n in (1, 4):
            P = plan("70@52159"); o = c.merge(P, {"cat": [COVER, SENS]}, seen(rear_sensors=n)); self.assertIn("look", o[0]); self.assertEqual(P["CP"], ["70@52159"])
        P = plan("70@52159"); o = c.merge(P, {"cat": [COVER, SENS, ["70@9", "CE0262 [LH] Bumper Rear Sensor (9)", ""]]}, seen(rear_sensors=2))
        self.assertIn("look", o[0]); self.assertEqual(P["CP"], ["70@52159"])

    def test_the_second_plate_lamp(self):   # TBR2682
        P = plan("70@81270", cmt={"Number Plate Lamp/Lamps": "Rear LH"}); c.merge(P, {"cat": [LAMP]}, seen(plate_lamps=2))
        self.assertEqual((P["qty"], P["cmt"]), ({"Number Plate Lamp/Lamps": "2"}, {"Number Plate Lamp/Lamps": "Rear LH & Rear RH"}))
        P = plan(); self.assertEqual(c.merge(P, {"cat": [LAMP]}, seen(plate_lamps=2)), []); self.assertEqual(P["CP"], [])

    def test_an_unnamed_part_is_told_never_added(self):   # TAV9292 door moulding
        P = plan(); o = c.merge(P, {"cat": []}, seen(unnamed=[{"part": "Door Rear Moulding", "side": "RH", "photo": [44], "why": "X"}]))
        self.assertIn("Door Rear Moulding RH", o[0]); self.assertEqual((P["CP"], P["manual"]), ([], []))

    def test_an_answer_that_is_not_what_was_asked_changes_nothing(self):
        for s in ({}, None, [], {"rear_sensors": "2", "unnamed": "x"}, {"rear_sensors": True}):
            P = plan("70@52159"); self.assertEqual(c.merge(P, {"cat": [COVER, SENS]}, s), []); self.assertEqual(P["CP"], ["70@52159"])

    def test_the_answer_is_found_in_the_text(self):
        self.assertEqual(c.parse('Here: {"a": 1} {"rear_sensors": 2, "unnamed": [{"part": "x"}]} done')["rear_sensors"], 2); self.assertIsNone(c.parse("sorry"))


if __name__ == "__main__": unittest.main()
