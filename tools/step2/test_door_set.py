#!/usr/bin/env python3
"""python3 tools/step2/test_door_set.py - a replaced door brings its whole set, also when the catalogue lacks an item (WB8100R 2026-12-26)."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import labour_rules as L

cat = lambda *n: {"cat": [[f"50@{i}", f"CE{i:04d} [All] {x} ({i})", ""] for i, x in enumerate(n)]}


class DoorSet(unittest.TestCase):
    def test_what_the_catalogue_lacks_becomes_a_manual_row_at_the_price_of_the_same_model(self):
        P = {"CP": ["50@0"], "manual": []}; o = L.door_set(P, cat("Door Rear LH"), lambda n: "10.00")
        self.assertEqual([m[1] for m in P["manual"]], ["Door Handle Outer Release Rear LH", "Weather Sheeting Door Rear LH", "Door Rear Hinge Upper LH", "Door Rear Hinge Lower LH"])
        self.assertEqual(P["manual"][0], ["50", "Door Handle Outer Release Rear LH", "10.00", "1", ""]); self.assertEqual(len(o), 4)

    def test_other_spellings_and_rows_for_both_sides_count(self):
        P = {"CP": ["50@0", "50@1", "50@2"], "manual": [["40", "Door Outer Release Handle", "9", "1", "Front LH"]]}
        self.assertEqual(L.door_set(P, cat("Door Front LH", "Door Front Hinge", "Weather Sheeting Door Front"), lambda n: "10.00"), []); self.assertEqual(len(P["manual"]), 1)

    def test_a_row_of_the_other_door_does_not_count(self):
        P = {"CP": ["50@0", "50@1"], "manual": [["40", "Door Outer Release Handle", "9", "1", "Front LH"], ["40", "Weather Sheeting Door Rear LH", "9", "1", ""]]}
        L.door_set(P, cat("Door Rear LH", "Door Rear Hinge LH"), lambda n: "10.00"); self.assertEqual(P["manual"][-1][1], "Door Handle Outer Release Rear LH")

    def test_no_price_or_a_catalogue_item_is_only_a_line_to_look_at(self):
        P = {"CP": ["50@0"], "manual": []}; o = L.door_set(P, cat("Door Rear LH", "Door Rear Hinge LH", "Weather Sheeting Door Rear LH"), lambda n: None)
        self.assertEqual(P["manual"], []); self.assertEqual(len(o), 3); self.assertTrue(all("look:" in x for x in o))


if __name__ == "__main__": unittest.main()
