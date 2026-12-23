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
    def test_the_plans_ticks_what_thatcham_added_and_what_was_there_are_kept_apart(self):
        P = plan([BUMPER], ["Bumper Front"], manual=[CLIPS], qty={"Bumper Front": "2"}, cmt={"Bumper Front": "Lower"})
        rec = replan.both({}, P)
        self.assertEqual((rec["plan"], rec["added"], rec["others"]), (ticks([BUMPER], ["Bumper Front"]), ticks(), ticks()))
        now = ticks([BUMPER, LAMP], ["Bumper Front", "Fender Front LH"], CM=["Other items"])   # Thatcham added the N labour and the misc, a person had ticked the lamp
        for rec in (replan.both({}, P, ticks([LAMP]), now), replan.after({}, P, ticks([LAMP]), now)):
            self.assertEqual((rec["plan"], rec["added"], rec["others"]), (ticks([BUMPER], ["Bumper Front"]), ticks(N=["Fender Front LH"], CM=["Other items"]), ticks([LAMP])))
            self.assertEqual((rec["manual"], rec["qty"], rec["cmt"]), ([CLIPS], {"Bumper Front": "2"}, {"Bumper Front": "Lower"}))

    def test_the_same_plan_once_more_takes_nothing_off(self):   # a case that was put back: what Thatcham added for it is no leftover
        A = plan([BUMPER], ["Bumper Front"], manual=[CLIPS]); now = ticks([BUMPER], ["Bumper Front", "Fender Front LH"], CM=["Other items"])
        was = replan.after({}, A, ticks(), now)
        self.assertFalse(replan.changed(was, A)); self.assertEqual(replan.off(was, A), {})
        self.assertEqual({k: v for k, v in replan.after(was, A, now, now).items()}, was, "and the record stays as it is")
        self.assertEqual(replan.off(was, plan([BUMPER, LAMP], ["Bumper Front"])), {}, "only more parts: nothing to take off")

    def test_what_thatcham_added_goes_together_with_a_tick_of_the_plan(self):   # what the new plan's parts need, it adds again
        A = plan([BUMPER, LAMP], ["Bumper Front"]); was = replan.after({}, A, ticks([GRILLE]), ticks([BUMPER, LAMP, GRILLE], ["Bumper Front", "Fender Front LH"]))
        self.assertEqual(replan.off(was, plan([LAMP], ["Headlamp Assembly LH"])), ticks([BUMPER], ["Bumper Front", "Fender Front LH"]))
        self.assertEqual(replan.gone(was, plan([LAMP], ["Headlamp Assembly LH"])), ticks([BUMPER], ["Bumper Front"]))
        self.assertEqual(replan.off(was, plan([LAMP], ["Fender Front LH"])), ticks([BUMPER], ["Bumper Front"]), "labour the new plan asks for itself")

    def test_a_run_cut_off_half_way_leaves_both_plans_in_the_record(self):
        A, B = plan([BUMPER, LAMP], manual=[CLIPS, STRIKER]), plan([LAMP, GRILLE], manual=[STRIKER])
        a = replan.after({}, A, ticks(), ticks([BUMPER, LAMP], ["Fender Front LH"]))
        rec = replan.both(a, B)
        self.assertEqual(rec["plan"]["CP"], [BUMPER, LAMP, GRILLE]); self.assertEqual(rec["manual"], [CLIPS, STRIKER])
        self.assertTrue(replan.changed(rec, B)); self.assertEqual(replan.off(rec, B), ticks([BUMPER], ["Fender Front LH"]))   # the next run still takes it off
        self.assertEqual(replan.both(rec, B), rec, "a second cut-off run changes nothing")
        self.assertTrue(replan.changed(rec, A)); self.assertEqual(replan.gone(rec, A)["CP"], [GRILLE], "and back to the first names")

    def test_what_a_person_ticked_between_two_runs_is_not_ours(self):
        A = plan([BUMPER]); a = replan.after({}, A, ticks(), ticks([BUMPER]))
        B = plan([GRILLE]); b = replan.after(a, B, ticks([BUMPER, LAMP]), ticks([LAMP, GRILLE]))
        self.assertEqual((b["others"]["CP"], b["plan"]["CP"], b["added"]["CP"]), ([LAMP], [GRILLE], []))
        self.assertEqual(replan.off(b, plan())["CP"], [GRILLE])
        self.assertEqual(replan.both(a, B, ticks([BUMPER, LAMP]))["others"]["CP"], [LAMP], "known also when the run stops right after the tick")

    def test_a_part_that_is_a_manual_row_by_now_is_not_gone(self):   # apply_plan.py auto_manual: Merimen did not keep its tick
        was = replan.both({}, plan([BUMPER, LAMP]))
        self.assertEqual(replan.gone(was, {**plan([LAMP]), "_auto": {"items": ["CP " + BUMPER]}})["CP"], [])
        self.assertEqual(replan.gone(was, {**plan([LAMP]), "_auto": {"items": []}})["CP"], [BUMPER])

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
            replan.save(f, {"plan": ticks([BUMPER])}); self.assertEqual(replan.load(f)["plan"]["CP"], [BUMPER]); self.assertEqual(os.listdir(t), ["ticked_TST1234.json"])
            for bad in ("", "[1]", "{"):
                open(f, "w").write(bad); self.assertEqual(replan.load(f), {}, bad)

    def test_the_last_read_of_the_rows_is_one_of_this_case(self):   # the file is named by the plate, and a plate can have an older case
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "rows_TST1234_now.json"); first = replan.both({}, plan([BUMPER]))
            self.assertEqual(replan.last_read(f, first), [], "never read")
            json.dump([cat("Bumper Front")], open(f, "w")); self.assertEqual(replan.last_read(f, first), [cat("Bumper Front")])
            later = replan.both(replan.after(first, plan([BUMPER]), ticks(), ticks([BUMPER])), plan([LAMP]))
            self.assertEqual(later["since"], first["since"]); self.assertEqual(replan.last_read(f, later), [cat("Bumper Front")], "still the case's own after a run that was cut off")
            self.assertEqual(replan.last_read(f, {}), [], "no record: not known whose rows they are")
            os.utime(f, (first["since"] - 60,) * 2); self.assertEqual(replan.last_read(f, first), [])
            for bad in ("", '{"a": 1}'):
                open(f, "w").write(bad); self.assertEqual(replan.last_read(f, first), [], bad)

    def test_what_finish_set_for_both_sides_is_kept_until_the_plan_changes(self):
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "ticked_TST1234.json"); one = {"qty": {"Tailgate Hinge LH#1": "2"}, "cmt": {}}
            replan.note_pairs(None, {"x": "2"}, {}); replan.note_pairs(f, {"x": "2"}, {}); self.assertEqual(os.listdir(t), [], "no record: nothing is taken off there")
            A = plan([BUMPER], qty={"Bumper Front": "2"}); replan.save(f, replan.after({}, A, ticks(), ticks([BUMPER])))
            replan.note_pairs(f, one["qty"], {}); replan.note_pairs(f, {}, {"Tailgate Hinge LH#1": "Rear LH & Rear RH"}); replan.note_pairs(f, {}, {})
            two = {**one, "cmt": {"Tailgate Hinge LH#1": "Rear LH & Rear RH"}}; was = replan.load(f); self.assertEqual(was["pairs"], two)
            self.assertFalse(replan.pairs_old(was, A)); self.assertEqual(replan.after(was, A, ticks([BUMPER]), ticks([BUMPER]))["pairs"], two, "the same plan once more")
            for B in (plan([LAMP]), plan([BUMPER, LAMP], qty=A["qty"]), {**A, "manual": [STRIKER]}):   # also when only a part came: the other side's own row
                with self.subTest(B=B):
                    half = replan.both(was, B); self.assertEqual(half["pairs"], two, "cut off half way: the next run still knows it")
                    self.assertTrue(replan.pairs_old(was, B)); self.assertTrue(replan.pairs_old(half, B)); self.assertEqual(replan.after(half, B, ticks(), ticks(B["CP"]))["pairs"], {})
            self.assertFalse(replan.pairs_old({**was, "pairs": {"qty": {}, "cmt": {}}}, plan([LAMP]))); self.assertFalse(replan.pairs_old({}, A))

    # review 2026-12-23: every run ends with a read of the rows, so a person's value was the worker's own in the run after it
    def test_what_a_person_typed_is_kept_in_the_record(self):
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "ticked_TST1234.json"); A = plan([BUMPER], qty={"Bumper Front": "2"}); now = ticks([BUMPER])
            was = {}; replan.note_typed(None, was, {"qty": {"Bumper Front": ["5"]}}); replan.note_typed(f, {}, {"rows": [["Bumper Clips", "20", ""]]}); self.assertEqual(os.listdir(t), [], "no record: the owner's own run")
            replan.save(f, replan.after({}, A, ticks(), now)); was = replan.load(f); self.assertEqual(was["typed"], {})
            replan.note_typed(f, was, {}); replan.note_typed(f, was, {"qty": {}}); self.assertEqual(replan.load(f)["typed"], {}, "nothing found")
            replan.note_typed(f, was, {"qty": {"Bumper Front": ["5"]}}); replan.note_typed(f, was, {"qty": {"Bumper Front": ["5", "6"]}, "rows": [["Bumper Clips", "20", ""]]})
            replan.note_typed(f, was, {"cmt": {"Bumper Front": ["cracked"]}, "rows": [["Bumper Clips", "20", ""]]})
            all_ = {"qty": {"Bumper Front": ["5", "6"]}, "cmt": {"Bumper Front": ["cracked"]}, "rows": [["Bumper Clips", "20", ""]]}
            self.assertEqual((was["typed"], replan.load(f)["typed"]), (all_, all_))
            for rec in (replan.both(was, plan([LAMP])), replan.after(was, plan([LAMP]), now, ticks([LAMP])), replan.after(was, A, now, now)):
                self.assertEqual(rec["typed"], all_, "every later run knows it")

    def test_the_row_of_a_part_thatcham_added_goes_with_its_tick(self):   # review 2026-12-23: N on "Door Mirror RH (tts)" ticks the mirror itself
        A = plan([BUMPER, LAMP]); was = replan.after({}, A, ticks(), ticks([BUMPER, LAMP, GRILLE])); self.assertEqual(was["added"]["CP"], [GRILLE])
        self.assertEqual(replan.parts_off(was, plan([LAMP])), [BUMPER, GRILLE]); self.assertEqual(replan.parts_off(was, A), [], "the same plan again")
        self.assertEqual(replan.parts_off(was, {**plan([LAMP]), "_auto": {"items": ["CP " + BUMPER, "CP " + GRILLE]}}), [], "manual rows by now")

    def test_the_line_tickall_prints(self):
        self.assertEqual(replan.before('ticked 1|0|0|0\nbefore {"CP":["10@1111"],"N":[],"R":[],"CM":[]}\noff 1|0|0|0\nat x'), ticks([BUMPER]))
        self.assertEqual(replan.before("STOP: x"), {}); self.assertEqual(replan.before('before {"CP":['), {}); self.assertEqual(replan.before(None), {})


class Rows(unittest.TestCase):
    def left(self, rows, A, B, now, seen=(), lab=LAB):
        """replan.leftover() for these rows: A = the earlier plan, B = this one"""
        return replan.leftover(rows, replan.after({}, A, ticks(), ticks(A["CP"], A["N"])), B, now, lab, seen)

    def go(self, *a, **k):
        """keys delrow.mjs gets; nothing is named as changed by a person"""
        keys, of, typed = self.left(*a, **k); self.assertEqual(typed, []); self.assertEqual(replan.surplus(a[0], of), keys, "not one was deleted: the same ones again")
        return keys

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

    def test_a_row_a_person_changed_is_left_and_named(self):   # playbook 07: what a person typed is never touched
        A, B, now = plan(manual=[CLIPS, STRIKER]), plan([LAMP]), ticks([LAMP]); rows = [man("Bumper Clips", "20"), man("Door Striker", cmt="Front RH, cracked")]
        self.assertEqual(self.left(rows, A, B, now), ([], {}, ["Bumper Clips", "Door Striker"]))
        self.assertEqual(self.left(rows, A, B, now, seen=[man("Bumper Clips", "15"), man("Door Striker", cmt="Front RH")])[2], ["Bumper Clips", "Door Striker"])
        self.assertEqual(self.go(rows, A, B, now, seen=rows), ["=Bumper Clips#1", "=Door Striker#1"], "so it stood when the worker last read it: finish.py's own change")
        self.assertEqual(self.go([man("Door Striker")], A, B, now), ["=Door Striker#1"], "a comment that never stuck is no change")
        found = {}; was = replan.after({}, A, ticks(), ticks()); replan.leftover(rows, was, B, now, LAB, [], found)
        self.assertEqual(found, {"rows": [["Bumper Clips", "20", ""], ["Door Striker", "1", "Front RH, cracked"]]})
        was["typed"] = found; self.assertEqual(replan.leftover(rows, was, B, now, LAB, rows)[::2], ([], ["Bumper Clips", "Door Striker"]), "also when the worker has read them since (review 2026-12-23)")

    def test_the_row_of_a_part_thatcham_added_goes_too(self):
        A, B = plan([BUMPER]), plan([LAMP]); was = replan.after({}, A, ticks(), ticks([BUMPER, GRILLE])); go = lambda now, rows: replan.leftover(rows, was, B, now, LAB)[0]
        rows = [cat("Bumper Front"), cat("Grille Front [Upper]"), cat("Headlamp Assembly LH")]
        self.assertEqual(go(ticks([LAMP]), rows), ["=Bumper Front#1", "=Grille Front [Upper]#1"])
        self.assertEqual(go(ticks([LAMP, GRILLE]), rows), ["=Bumper Front#1"], "Thatcham ticked it again for the new plan's parts")

    def test_two_rows_of_one_name_and_the_new_plan_keeps_one(self):
        rear = ["100", "Door Striker", "8.80", "1", "Rear RH"]
        A = plan(manual=[STRIKER, rear]); rows = [man("Door Striker", cmt="Front RH"), man("Door Striker", cmt="Rear RH")]
        self.assertEqual(self.go(rows, A, plan(manual=[STRIKER]), ticks()), ["=Door Striker#2"])
        self.assertEqual(self.go(rows, A, plan(manual=[rear]), ticks()), ["=Door Striker#1"])
        self.assertEqual(self.go(rows[:1], A, plan(manual=[STRIKER]), ticks()), [], "one was gone already: the one that stays is not touched")

    def test_two_parts_of_one_name_stand_in_the_order_of_their_groups(self):   # playbook 07: the same item in two groups
        front, rear = "100@7777", "40@7777"; lab = {front: "Door Striker", rear: "Door Striker"}; rows = [cat("Door Striker"), cat("Door Striker")]
        A = plan([front, rear]); go = lambda B, r=rows: self.go(r, A, plan([B]), ticks([B]), lab=lab)
        self.assertEqual(go(rear), ["=Door Striker#2"]); self.assertEqual(go(front), ["=Door Striker#1"])
        self.assertEqual(go(front, rows[:1]), [], "both ticks share one row: it is the one that stays")

    def test_a_part_without_a_number_is_a_manual_row_to_the_page_reader(self):
        mould = "20@"; lab = {**LAB, mould: "Roof Moulding"}; rows = [man("Roof Moulding"), cat("Bumper Front")]; A = plan([mould, BUMPER])
        self.assertEqual(self.go(rows, A, plan([BUMPER]), ticks([BUMPER]), lab=lab), ["=Roof Moulding#1"])
        self.assertEqual(self.go(rows, A, plan([mould]), ticks([mould]), lab=lab), ["=Bumper Front#1"])

    def test_the_page_writes_the_bracket_without_the_space(self):
        self.assertEqual(self.go([cat("Grille Front[Upper]")], plan([GRILLE]), plan([LAMP]), ticks([LAMP])), ["=Grille Front[Upper]#1"])

    # review 2026-12-23: Select Parts writes "[bracket] Name", the row "Name [bracket]"; the two lamps of one side have one name
    OUT, INN = "70@81551", "70@81580"; L = "Lamp Assembly Rear RH (tts) "; LAMPS = {OUT: L + "[outer]", INN: L + "[Inner - at Tailgate]"}

    def test_the_bracket_says_which_of_two_lamps_goes(self):
        A = plan([self.OUT, self.INN]); rows = [cat(self.L + "[outer]"), cat(self.L + "[Inner - at Tailgate]")]
        self.assertEqual(self.go(rows, A, plan([self.OUT]), ticks([self.OUT]), lab=self.LAMPS), ["=" + self.L + "[Inner - at Tailgate]#1"])
        self.assertEqual(self.go(rows, A, plan([self.INN]), ticks([self.INN]), lab=self.LAMPS), ["=" + self.L + "[outer]#1"])

    def test_a_bracket_the_page_writes_another_way_is_named_never_guessed(self):
        A = plan([self.OUT, self.INN]); odd = cat(self.L + "[Inner]"); go = lambda rows, B: self.left(rows, A, plan([B]), ticks([B]), lab=self.LAMPS)[::2]
        self.assertEqual(go([cat(self.L + "[outer]"), odd], self.OUT), ([], [self.L + "[Inner]"]))
        self.assertEqual(go([cat(self.L + "[outer]"), odd], self.INN), (["=" + self.L + "[outer]#1"], []), "that part stays: nothing is lost")
        self.assertEqual(self.left([cat("Fog Lamp [RH]")], A, plan([self.OUT]), ticks([self.OUT]), lab=self.LAMPS)[::2], ([], []), "another part's row is not this one")

    def test_the_quantity_a_plan_gives_by_the_name_with_or_without_the_bracket(self):
        man_ = lambda q: [man("Badge [Black]", q)]; lab = {"20@": "Badge [Black]"}
        for key in ("Badge [Black]", "Badge"): self.assertEqual(self.go(man_("2"), plan(["20@"], qty={key: "2"}), plan(), ticks(), lab=lab), ["=Badge [Black]#1"])
        self.assertEqual(self.left(man_("3"), plan(["20@"], qty={"Badge": "2"}), plan(), ticks(), lab=lab)[::2], ([], ["Badge [Black]"]), "a person changed it")

    def test_old_row_reads_have_no_kind(self):   # rows.mjs before 2026-12-06: [name, qty, price, condition]
        rows = [["Bumper Front", "1", "100", "Dented"], ["Bumper Front", "1", "100", "Dented"]]
        A = plan([BUMPER], manual=[["10", "Bumper Front", "100", "1", ""]])
        self.assertEqual(self.go(rows, A, plan([BUMPER]), ticks([BUMPER])), ["=Bumper Front#2"], "one row of the two stays")
        self.assertEqual(self.go(rows, A, plan([LAMP]), ticks([LAMP])), ["=Bumper Front#1", "=Bumper Front#2"])

    def test_a_label_that_is_not_in_the_catalogue_file_deletes_nothing(self):
        self.assertEqual(self.go([cat("Something")], plan(["99@9999"]), plan([LAMP]), ticks([LAMP])), [])

    def test_after_a_delete_only_what_is_still_too_many_goes_again(self):
        A = plan([BUMPER], manual=[CLIPS]); rows = [cat("Bumper Front"), man("Bumper Clips", "15"), man("Bumper Clips", "4", "Upper")]
        keys, of, _ = self.left(rows, A, plan([LAMP]), ticks([LAMP])); self.assertEqual(keys, ["=Bumper Front#1", "=Bumper Clips#1"])
        self.assertEqual(replan.surplus(rows[1:], of), ["=Bumper Clips#1"]); self.assertEqual(replan.surplus(rows[2:], of), []); self.assertEqual(replan.surplus([], of), [])
        two = [man("Bumper Clips", "15"), man("Bumper Clips", "15")]; keys, of, _ = self.left(two, plan(manual=[CLIPS, CLIPS]), plan([LAMP]), ticks([LAMP]))
        self.assertEqual(keys, ["=Bumper Clips#1", "=Bumper Clips#2"]); self.assertEqual(replan.surplus(two[:1], of), ["=Bumper Clips#1"], "one of the two is still there")

    def test_a_ticked_part_without_a_row(self):
        P = plan([BUMPER, LAMP]); now = ticks([BUMPER, LAMP]); miss = lambda rows, P=P, now=now, was=None, lab=LAB: replan.missing(rows, was or {}, P, now, lab)
        self.assertEqual(miss([cat("Bumper Front"), cat("Headlamp Assembly LH")]), [])
        clip = [["10", "Bumper Front", "1", "1", ""]]
        self.assertEqual(miss([cat("Headlamp Assembly LH"), man("Bumper Front")], was={"manual": clip}), ["Bumper Front"], "the manual row is the worker's own copy")
        self.assertEqual(miss([cat("Headlamp Assembly LH")], now=ticks([LAMP])), [], "Merimen did not keep the tick: it is a manual row then")
        self.assertEqual(miss([cat("Bumper Front")], plan([BUMPER])), [], "Thatcham's own part is not looked for")
        self.assertEqual(miss([man("Roof Moulding")], plan(["20@"]), ticks(["20@"]), lab={"20@": "Roof Moulding"}), [], "a part without a number is a manual row to rows.mjs")

    def test_a_ticked_part_with_a_bracket_is_looked_for_by_its_whole_name(self):
        P = plan([self.OUT, self.INN]); miss = lambda *names, kind=cat: replan.missing([kind(self.L + n) for n in names], {}, P, ticks(P["CP"]), self.LAMPS)
        self.assertEqual(miss("[outer]", "[Inner - at Tailgate]"), []); self.assertEqual(miss("[outer]"), [self.L + "[Inner - at Tailgate]"]); self.assertEqual(miss("[OUTER]", "[Inner  -  at Tailgate]"), [])
        self.assertEqual(miss("[outer]", "[Inner]"), [], "the page writes it another way: Next is not pressed again for a spelling")
        self.assertEqual(miss("[Inner]"), [self.L + "[outer]"], "one row stands for one part"); self.assertEqual(miss("[outer]", kind=man), [self.L + "[Inner - at Tailgate]"], "a part without a number reads as manual")

    def test_rows_that_stand_already_come_first_for_addparts(self):   # it takes the first plan rows of a name for the ones that are there
        rear = ["100", "Door Striker", "8.80", "1", "Rear RH"]; P = plan(manual=[STRIKER, CLIPS, rear])
        self.assertEqual(replan.standing_first([man("Door Striker", cmt="Rear RH")], P), [rear, STRIKER, CLIPS])
        self.assertEqual(replan.standing_first([], P), P["manual"]); self.assertEqual(replan.standing_first([cat("Door Striker", cmt="Rear RH")], P), P["manual"], "the catalogue row is not the copy")
        self.assertEqual(replan.standing_first([man("Door Striker")], P), [STRIKER, CLIPS, rear], "the comment did not stick: the first one")


class KeepTyped(unittest.TestCase):
    """playbook 07: a quantity or comment a person typed is not written over by a later run"""
    A = plan([BUMPER, LAMP], qty={"Bumper Front": "2"}, cmt={"Bumper Front": "Lower"})

    def go(self, rows, want, seen, f="qty", B=None, A=None): return replan.keep_typed(rows, want, f, replan.both({}, A or self.A), B or self.A, seen)

    def test_it_stays_in_every_later_run(self):   # review 2026-12-23: the run that kept it reads the rows at its end
        for f, mine, theirs in (("qty", "2", "5"), ("cmt", "Lower", "Lower, cracked")):
            with self.subTest(f=f):
                at = lambda v: [cat("Bumper Front", v)] if f == "qty" else [cat("Bumper Front", "1", v)]
                was, found = replan.both({}, self.A), {}; self.assertEqual(replan.keep_typed(at(theirs), {"Bumper Front": mine}, f, was, self.A, at(mine), found), ({}, ["Bumper Front " + theirs]))
                self.assertEqual(found, {f: {"Bumper Front": [theirs]}}); replan.note_typed(None, was, found)
                again = lambda now, want=mine: replan.keep_typed(at(now), {"Bumper Front": want}, f, was, self.A, at(theirs))[1]
                self.assertEqual(again(theirs), ["Bumper Front " + theirs]); self.assertEqual(again("9"), ["Bumper Front 9"], "typed over once more")
                self.assertEqual(again(mine), [], "the worker's own value is back"); self.assertEqual(again(theirs, theirs), [], "the plan asks for the same now")
        was["typed"] = {"qty": {"Headlamp Assembly LH": ["3"]}}; found = {}
        self.assertEqual(replan.keep_typed([cat("Bumper Front", "3")], {"Bumper Front": "4"}, "qty", was, self.A, [cat("Bumper Front", "3")], found), ({"Bumper Front": "4"}, []), "another row's: this 3 is finish.py's own")
        self.assertEqual(found, {})

    def test_a_value_the_worker_did_not_leave_there_stays(self):
        self.assertEqual(self.go([cat("Bumper Front", "5")], {"Bumper Front": "2"}, [cat("Bumper Front", "2")]), ({}, ["Bumper Front 5"]))
        self.assertEqual(self.go([cat("Bumper Front", "1", "Lower, cracked")], {"Bumper Front": "Lower"}, [cat("Bumper Front", "1", "Lower")], "cmt"), ({}, ["Bumper Front Lower, cracked"]))

    def test_everything_else_is_written(self):
        want, seen = {"Bumper Front": "4"}, [cat("Bumper Front", "3")]
        for q, why in (("1", "the default"), ("2", "the plan's"), ("3", "finish.py's own: it stood there at the last read"), ("4", "there already")):
            with self.subTest(why): self.assertEqual(self.go([cat("Bumper Front", q)], want, seen), (want, []))
        self.assertEqual(self.go([cat("Bumper Front", "5")], want, []), (want, []), "never read: nobody knows who typed it")
        self.assertEqual(self.go([cat("Bumper Front", "5")], want, [cat("Headlamp Assembly LH")]), (want, []), "a new row: Merimen's own value")
        self.assertEqual(self.go([], want, seen), (want, []), "setqty.mjs says itself that no row has that name")

    def test_only_the_row_that_was_typed_on_is_left(self):
        rows, seen = [cat("Bumper Front", "5"), cat("Bumper Front", "1")], [cat("Bumper Front", "2"), cat("Bumper Front", "2")]
        self.assertEqual(self.go(rows, {"Bumper Front": "2"}, seen), ({"Bumper Front#2": "2"}, ["Bumper Front 5"]))
        self.assertEqual(self.go(rows, {"Bumper Front": "2", "Bumper Front#2": "6"}, seen), ({"Bumper Front#2": "6"}, ["Bumper Front 5"]), "the key for that row wins")

    def test_what_finish_set_for_both_sides_is_no_persons_value(self):   # a pair before, now each side has its own row and the plan says 1
        was = {**replan.both({}, self.A), "pairs": {"qty": {"Bumper Front#1": "7"}, "cmt": {"Bumper Front#1": "Front LH & Front RH"}}}; seen = [cat("Bumper Front", "3", "x")]
        self.assertEqual(replan.keep_typed([cat("Bumper Front", "7")], {"Bumper Front": "1"}, "qty", was, self.A, seen), ({"Bumper Front": "1"}, []))
        self.assertEqual(replan.keep_typed([cat("Bumper Front", "1", "Front LH & Front RH")], {"Bumper Front": "Front LH"}, "cmt", was, self.A, seen), ({"Bumper Front": "Front LH"}, []))
        self.assertEqual(replan.keep_typed([cat("Bumper Front", "8")], {"Bumper Front": "1"}, "qty", was, self.A, seen)[1], ["Bumper Front 8"])

    def test_a_manual_row_has_the_quantity_of_its_plan_row(self):
        A = plan(manual=[CLIPS]); self.assertEqual(self.go([man("Bumper Clips", "15")], {"Bumper Clips": "20"}, [man("Bumper Clips", "20")], A=A, B=plan(manual=[CLIPS])), ({"Bumper Clips": "20"}, []))


class TypedSince(unittest.TestCase):
    """review 2026-12-23: every run looks for what a person typed, also when it has no reason to touch that row"""
    A = plan([BUMPER], manual=[CLIPS], qty={"Bumper Front": "2"}, cmt={"Bumper Front": "Lower"})
    LEFT = [cat("Bumper Front", "2", "Lower"), man("Bumper Clips", "15")]

    def go(self, *rows, seen=LEFT, **rec): return replan.typed_since(list(rows), {**replan.both({}, self.A), **rec}, self.A, seen)

    def test_what_the_worker_left_there_is_not_a_persons(self):
        bumper, clips = self.LEFT; self.assertEqual(self.go(bumper, clips), {}); self.assertEqual(self.go(cat("Bumper Front"), man("Bumper Clips", "15")), {}, "the default")
        self.assertEqual(self.go(cat("Bumper Front", "9"), seen=[]), {}, "never read: nobody knows who typed it")
        both = {"pairs": {"qty": {"Bumper Clips#1": "2"}, "cmt": {"Bumper Clips#1": "LH & RH"}}}; pair = man("Bumper Clips", "2", "LH & RH")
        self.assertEqual(self.go(bumper, pair, **both), {}, "finish.py's, for both sides"); self.assertEqual(self.go(bumper, pair)["rows"], [["Bumper Clips", "2", "LH & RH"]])

    def test_what_a_person_typed(self):
        bumper, clips = self.LEFT
        self.assertEqual(self.go(cat("Bumper Front", "5", "Lower"), clips), {"qty": {"Bumper Front": ["5"]}}); self.assertEqual(self.go(cat("Bumper Front", "0", "Lower"), clips), {"qty": {"Bumper Front": ["0"]}})
        self.assertEqual(self.go(cat("Bumper Front", "2", "Lower, cracked"), clips), {"cmt": {"Bumper Front": ["Lower, cracked"]}})
        # a manual row counts as a whole: leftover() deletes rows, and never one a person changed or added
        self.assertEqual(self.go(bumper, man("Bumper Clips", "20")), {"qty": {"Bumper Clips": ["20"]}, "rows": [["Bumper Clips", "20", ""]]})
        self.assertEqual(self.go(bumper, clips, man("Fog Lamp Cover")), {"rows": [["Fog Lamp Cover", "1", ""]]})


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

    def test_what_one_row_got_for_both_sides_goes_when_the_other_side_has_its_own(self):   # finish.py's pair rules, on a manual row too
        N, both, none = "Tailgate Hinge LH", "Rear LH & Rear RH", {"qty": {}, "cmt": {}}; A = plan([LAMP])
        was = {**replan.after({}, A, ticks(), ticks([LAMP])), "pairs": {"qty": {N + "#1": "2"}, "cmt": {N + "#1": both}}}
        go = lambda *rows, B=plan([LAMP, GRILLE]): replan.undo(rows, was, B); gone = {"qty": {N + "#1": "1"}, "cmt": {N + "#1": ""}}
        for r in (cat, man):
            with self.subTest(r=r.__name__):
                self.assertEqual(go(r(N, "2", both)), gone); self.assertEqual(go(r(N, "2", both), B=A), none, "the same parts: it still stands for both")
                self.assertEqual(go(r(N, "3", "left one")), none, "a person's own")
        self.assertEqual(go(cat(N), cat(N, "2", both)), {"qty": {N + "#2": "1"}, "cmt": {N + "#2": ""}}, "a new row of that name stands before it")
        self.assertEqual(go(man(N, "2", both), B=plan([LAMP], manual=[["70", N, "8.80", "2", "Rear LH"]])), {"qty": {}, "cmt": gone["cmt"]}, "the new plan's row has 2 itself")
        self.assertEqual(go(cat(N, "2", both), B=plan([LAMP, GRILLE], qty={N: "2"}, cmt={"Tailgate Hinge": "x"})), {"qty": {}, "cmt": gone["cmt"]})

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
