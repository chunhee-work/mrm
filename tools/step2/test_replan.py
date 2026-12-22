"""replan.py: the photo names changed after the parts were ticked, only what the earlier plan brought in goes.
Run: python3 tools/step2/test_replan.py"""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import replan

BUMPER, LAMP, GRILLE = "10@1111", "10@2222", "10@3333"
LAB = {BUMPER: "Bumper Front", LAMP: "Headlamp Assembly LH", GRILLE: "Grille Front [Upper]"}


def plan(CP=(), N=(), R=(), CM=(), manual=(), qty=None, cmt=None):
    return {"CP": list(CP), "N": list(N), "R": list(R), "CM": list(CM), "manual": [list(m) for m in manual], "qty": qty or {}, "cmt": cmt or {}}


def ticks(CP=(), N=(), R=(), CM=()):
    return {"CP": list(CP), "N": list(N), "R": list(R), "CM": list(CM)}


def cat(name, qty="1", cmt=""):
    return [name[:45], qty, "100.00", "Dented", name, "catalogue", cmt]


def man(name, qty="1", cmt="", price="8.80"):
    return [name[:45], qty, price, "Necessary", name, "manual", cmt]


CLIPS, STRIKER = ["40", "Bumper Clips", "10.00", "15", ""], ["100", "Door Striker", "8.80", "1", "Front RH"]


class Record(unittest.TestCase):
    def test_a_first_run_owns_its_ticks_and_what_thatcham_added_and_nothing_that_was_there(self):
        P = plan([BUMPER], ["Bumper Front"], manual=[CLIPS], qty={"Bumper Front": "2"}, cmt={"Bumper Front": "Lower"})
        rec = replan.both({}, P)
        self.assertEqual(rec["ours"], ticks([BUMPER], ["Bumper Front"])); self.assertEqual(rec["others"], ticks())
        now = ticks([BUMPER, LAMP], ["Bumper Front", "Fender Front LH"], CM=["Other items"])   # Thatcham added the N labour, a person had ticked the lamp
        rec = replan.after({}, P, ticks([LAMP]), now)
        self.assertEqual(rec["ours"], ticks([BUMPER], ["Bumper Front", "Fender Front LH"], CM=["Other items"])); self.assertEqual(rec["others"], ticks([LAMP]))
        self.assertEqual((rec["manual"], rec["qty"], rec["cmt"]), ([CLIPS], {"Bumper Front": "2"}, {"Bumper Front": "Lower"}))

    def test_a_run_cut_off_half_way_leaves_both_plans_in_the_record(self):
        A, B = plan([BUMPER, LAMP], manual=[CLIPS, STRIKER]), plan([LAMP, GRILLE], manual=[STRIKER])
        a = replan.after({}, A, ticks(), ticks([BUMPER, LAMP]))
        rec = replan.both(a, B)
        self.assertEqual(rec["ours"]["CP"], [BUMPER, LAMP, GRILLE]); self.assertEqual(rec["manual"], [CLIPS, STRIKER])
        self.assertTrue(replan.changed(rec, B)); self.assertEqual(replan.minus(rec["ours"], B)["CP"], [BUMPER])   # the next run still takes it off
        self.assertEqual(replan.both(rec, B), rec, "a second cut-off run changes nothing")

    def test_what_a_person_ticked_between_two_runs_is_not_ours(self):
        A = plan([BUMPER]); a = replan.after({}, A, ticks(), ticks([BUMPER]))
        B = plan([GRILLE]); b = replan.after(a, B, ticks([BUMPER, LAMP]), ticks([LAMP, GRILLE]))
        self.assertEqual(b["others"]["CP"], [LAMP]); self.assertEqual(b["ours"]["CP"], [GRILLE])
        self.assertEqual(replan.minus(b["ours"], plan())["CP"], [GRILLE])

    def test_changed_only_when_something_of_the_earlier_plan_is_not_in_this_one(self):
        A = plan([BUMPER], ["Bumper Front"], manual=[CLIPS], qty={"Bumper Front": "2"}); was = replan.both({}, A)
        self.assertFalse(replan.changed({}, A)); self.assertFalse(replan.changed(was, A))
        self.assertFalse(replan.changed(was, plan([BUMPER, LAMP], ["Bumper Front"], manual=[STRIKER, CLIPS], qty={"Bumper Front": "3"})))   # only more, or another value for the same row
        self.assertFalse(replan.changed(was, plan([BUMPER], ["Bumper Front"], manual=[["40", "Bumper  clips", "99", "15", ""]], qty={"Bumper Front": "2"})), "the price is not part of the row")
        for B in (plan([], ["Bumper Front"], manual=[CLIPS], qty={"Bumper Front": "2"}), plan([BUMPER], manual=[CLIPS], qty={"Bumper Front": "2"}),
                  plan([BUMPER], ["Bumper Front"], qty={"Bumper Front": "2"}), plan([BUMPER], ["Bumper Front"], manual=[CLIPS]),
                  plan([BUMPER], ["Bumper Front"], manual=[["40", "Bumper Clips", "10.00", "20", ""]], qty={"Bumper Front": "2"})):
            with self.subTest(B=B): self.assertTrue(replan.changed(was, B))

    def test_the_file(self):
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "ticked_TST1234.json")
            self.assertEqual(replan.load(f), {}); self.assertEqual(replan.load(None), {}); replan.save(None, {"x": 1})   # the owner's own run: no record
            replan.save(f, {"ours": ticks([BUMPER])}); self.assertEqual(replan.load(f)["ours"]["CP"], [BUMPER]); self.assertEqual(os.listdir(t), ["ticked_TST1234.json"])
            for bad in ("", "[1]", "{"):
                open(f, "w").write(bad); self.assertEqual(replan.load(f), {}, bad)

    def test_the_line_tickall_prints(self):
        self.assertEqual(replan.before('ticked 1|0|0|0\nbefore {"CP":["10@1111"],"N":[],"R":[],"CM":[]}\noff 1|0|0|0\nat x'), ticks([BUMPER]))
        self.assertEqual(replan.before("STOP: x"), {}); self.assertEqual(replan.before('before {"CP":['), {}); self.assertEqual(replan.before(None), {})


class Rows(unittest.TestCase):
    def go(self, rows, A, B, now):
        """keys delrow.mjs gets for these rows"""
        was = replan.after({}, A, ticks(), ticks(A["CP"], A["N"]))
        return replan.surplus(rows, replan.stay(rows, was, B, now, LAB))

    def test_only_the_rows_of_the_earlier_plan_go(self):
        A = plan([BUMPER, LAMP], manual=[CLIPS, STRIKER]); B = plan([LAMP], manual=[STRIKER])
        rows = [cat("Bumper Front"), cat("Headlamp Assembly LH"), man("Bumper Clips", "15"), man("Door Striker", cmt="Front RH"), man("Roof Rack")]
        self.assertEqual(self.go(rows, A, B, ticks([LAMP])), ["=Bumper Front#1", "=Bumper Clips#1"])
        self.assertEqual(self.go(rows[1:2] + rows[3:], A, B, ticks([LAMP])), [], "Merimen took the rows away with the untick")

    def test_a_part_that_is_still_ticked_keeps_its_row(self):   # Thatcham needs it for the new plan's parts
        A, B = plan([BUMPER, LAMP]), plan([LAMP])
        self.assertEqual(self.go([cat("Bumper Front"), cat("Headlamp Assembly LH")], A, B, ticks([BUMPER, LAMP])), [])

    def test_the_catalogue_row_and_its_manual_copy_are_two_rows(self):
        A = plan([BUMPER], manual=[["10", "Bumper Front", "100", "1", "Lower"]])
        rows = [cat("Bumper Front"), man("Bumper Front", cmt="Lower")]
        self.assertEqual(self.go(rows, A, plan([BUMPER]), ticks([BUMPER])), ["=Bumper Front#2"])
        self.assertEqual(self.go(rows, A, plan(manual=A["manual"]), ticks()), ["=Bumper Front#1"])
        self.assertEqual(self.go(rows, A, plan([LAMP]), ticks([LAMP])), ["=Bumper Front#1", "=Bumper Front#2"])

    def test_a_row_a_person_added_with_the_same_name_stays(self):
        A = plan(manual=[STRIKER]); rows = [man("Door Striker"), man("Door Striker", cmt="Front RH")]
        self.assertEqual(self.go(rows, A, plan([LAMP]), ticks([LAMP])), ["=Door Striker#2"], "the one with the plan's comment")
        A = plan([BUMPER]); rows = [cat("Bumper Front"), man("Bumper Front")]
        self.assertEqual(self.go(rows, A, plan([LAMP]), ticks([LAMP])), ["=Bumper Front#1"])

    def test_two_rows_of_one_name_and_the_new_plan_keeps_one(self):
        rear = ["100", "Door Striker", "8.80", "1", "Rear RH"]
        A = plan(manual=[STRIKER, rear]); rows = [man("Door Striker", cmt="Front RH"), man("Door Striker", cmt="Rear RH")]
        self.assertEqual(self.go(rows, A, plan(manual=[STRIKER]), ticks()), ["=Door Striker#2"])
        self.assertEqual(self.go(rows, A, plan(manual=[rear]), ticks()), ["=Door Striker#1"])
        self.assertEqual(self.go(rows[:1], A, plan(manual=[STRIKER]), ticks()), [], "one was gone already: the one that stays is not touched")

    def test_the_page_writes_the_bracket_without_the_space(self):
        self.assertEqual(self.go([cat("Grille Front[Upper]")], plan([GRILLE]), plan([LAMP]), ticks([LAMP])), ["=Grille Front[Upper]#1"])

    def test_old_row_reads_have_no_kind(self):   # rows.mjs before 2026-12-06: [name, qty, price, condition]
        rows = [["Bumper Front", "1", "100", "Dented"], ["Bumper Front", "1", "100", "Dented"]]
        A = plan([BUMPER], manual=[["10", "Bumper Front", "100", "1", ""]])
        self.assertEqual(self.go(rows, A, plan([BUMPER]), ticks([BUMPER])), ["=Bumper Front#1"], "one row of the two stays")
        self.assertEqual(self.go(rows, A, plan([LAMP]), ticks([LAMP])), ["=Bumper Front#1", "=Bumper Front#2"])

    def test_a_label_that_is_not_in_the_catalogue_file_deletes_nothing(self):
        was = replan.after({}, plan(["99@9999"]), ticks(), ticks(["99@9999"]))
        self.assertEqual(replan.surplus([cat("Something")], replan.stay([cat("Something")], was, plan([LAMP]), ticks([LAMP]), LAB)), [])

    def test_a_ticked_part_without_a_row(self):
        P = plan([BUMPER, LAMP]); now = ticks([BUMPER, LAMP])
        self.assertEqual(replan.missing([cat("Bumper Front"), cat("Headlamp Assembly LH")], P, now, LAB), [])
        self.assertEqual(replan.missing([cat("Headlamp Assembly LH"), man("Bumper Front")], P, now, LAB), ["Bumper Front"])
        self.assertEqual(replan.missing([cat("Headlamp Assembly LH")], P, ticks([LAMP]), LAB), [], "Merimen did not keep the tick: it is a manual row then")
        self.assertEqual(replan.missing([cat("Bumper Front")], plan([BUMPER]), ticks([BUMPER, LAMP]), LAB), [], "Thatcham's own part is not looked for")

    def test_rows_that_stand_already_come_first_for_addparts(self):
        rear = ["100", "Door Striker", "8.80", "1", "Rear RH"]
        was = replan.both({}, plan(manual=[rear])); P = plan(manual=[STRIKER, CLIPS, rear])
        self.assertEqual(replan.standing_first(was, P), [rear, STRIKER, CLIPS]); self.assertEqual(replan.standing_first({}, P), P["manual"])


class Undo(unittest.TestCase):
    A = plan([BUMPER, LAMP, GRILLE], qty={"Bumper Front": "2", "Grille": "3"}, cmt={"Headlamp Assembly LH": "Lower", "Grille Front": "Upper"})

    def go(self, rows, B, A=None): return replan.undo(rows, replan.both({}, A or self.A), B)

    def test_what_only_the_earlier_plan_gave_is_taken_back(self):
        rows = [cat("Bumper Front", "2"), cat("Headlamp Assembly LH", cmt="Lower"), cat("Grille Front [Upper]", "3", "Upper")]
        self.assertEqual(self.go(rows, plan([BUMPER, LAMP, GRILLE])), {"qty": {"Bumper Front#1": "1", "Grille Front#1": "1"}, "cmt": {"Headlamp Assembly LH#1": "", "Grille Front#1": ""}})
        self.assertEqual(self.go(rows, self.A), {"qty": {}, "cmt": {}})
        self.assertEqual(self.go(rows, plan([BUMPER, LAMP, GRILLE], qty={"Bumper Front": "4"}, cmt={"Headlamp Assembly LH": "Upper"})),
                         {"qty": {"Grille Front#1": "1"}, "cmt": {"Grille Front#1": ""}}, "the new plan writes its own value")

    def test_what_a_person_typed_stays(self):
        rows = [cat("Bumper Front", "5"), cat("Headlamp Assembly LH", cmt="Lower, cracked")]
        self.assertEqual(self.go(rows, plan([BUMPER, LAMP])), {"qty": {}, "cmt": {}})

    def test_a_manual_row_is_no_catalogue_row(self):
        rows = [man("Bumper Front", "2"), cat("Bumper Front", "2")]
        self.assertEqual(self.go(rows, plan([BUMPER]))["qty"], {"Bumper Front#2": "1"})

    def test_rows_read_without_a_kind(self):   # the bracket says which one is the catalogue row; two rows with one full text cannot be told apart
        A = plan([GRILLE], manual=[["100", "Grille Front", "8.80", "1", "Lower"]], cmt={"Grille Front": "Upper"}); new = plan([GRILLE], manual=A["manual"])
        rows = lambda full: [[*cat(full, cmt="Upper")[:5], None, "Upper"], [*man("Grille Front", cmt="Lower")[:5], None, "Lower"]]
        self.assertEqual(self.go(rows("Grille Front [Upper]"), new, A)["cmt"], {"Grille Front#1": ""})
        self.assertEqual(self.go(rows("Grille Front"), new, A)["cmt"], {})

    def test_a_key_for_one_of_two_rows(self):
        A = plan([BUMPER], qty={"Bumper Front#2": "3"}, cmt={"Bumper Front#1": "Lower"}); rows = [cat("Bumper Front", "3", "Lower"), cat("Bumper Front", "3", "Lower")]
        self.assertEqual(self.go(rows, plan([BUMPER]), A), {"qty": {"Bumper Front#2": "1"}, "cmt": {"Bumper Front#1": ""}})

    def test_the_beginning_of_a_name_counts_for_a_quantity_only(self):   # as setqty.mjs / setcmt.mjs read their keys
        A = plan([LAMP], qty={"Headlamp": "2"}, cmt={"Headlamp": "Lower"}); rows = [cat("Headlamp Assembly LH", "2", "Lower")]
        self.assertEqual(self.go(rows, plan([LAMP]), A), {"qty": {"Headlamp Assembly LH#1": "1"}, "cmt": {}})
        self.assertEqual(self.go(rows, plan([LAMP], qty={"Headlamp": "2"}), A)["qty"], {})


if __name__ == "__main__": unittest.main()
