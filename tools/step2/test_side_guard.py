#!/usr/bin/env python3
"""Offline tests (no Merimen): side_guard.rear_pairs (hinge / strut qty 2) and sync_check's misc / qty-2 coverage.
Run: python3 tools/step2/test_side_guard.py   (b19 2026-12-17, QCL288 Yaris)"""
import json, os, re, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import side_guard

SC = os.path.join(REPO, "tools", "naming-desk", "sync_check.py")
row = lambda n, q="1", cmt="": [n, q, "100.00", "Bent", n, "catalogue", cmt]


class RearPairs(unittest.TestCase):
    def test_single_hinge_qty1(self):   # QCL288: "Tailgate Hinge LH" qty 1, no comment
        r = side_guard.rear_pairs([row("Tailgate Hinge LH"), row("Bonnet Hinge LH")], {})
        self.assertEqual(r, {"Tailgate Hinge LH": {"qty": "2", "cmt": "Rear LH & Rear RH"}})

    def test_single_hinge_qty2_no_comment(self):
        r = side_guard.rear_pairs([row("Boot Lid Hinge", "2")], {})
        self.assertEqual(r, {"Boot Lid Hinge": {"qty": None, "cmt": "Rear LH & Rear RH"}})

    def test_already_right(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH", "2", "Rear LH & Rear RH")]), {})
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH", "2")[:6]], {"Tailgate Hinge LH": "Rear LH & Rear RH"}), {}, "a row without its comment: the ones read with cmtread")

    def test_lh_and_rh_rows_untouched(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH"), row("Tailgate Hinge RH")], {}), {})

    def test_single_strut(self):
        r = side_guard.rear_pairs([row("Tailgate Support"), row("Tailgate Support Strut LH") ][:1], {})
        self.assertEqual(r, {"Tailgate Support": {"qty": "2", "cmt": "Rear LH & Rear RH"}})

    def test_user_comment_kept(self):   # review 2026-12-17: never overwrite the user's own comment (playbook 07)
        r = side_guard.rear_pairs([row("Tailgate Hinge LH", cmt="Upper RH")])
        self.assertEqual(r["Tailgate Hinge LH"]["cmt"], None); self.assertEqual(r["Tailgate Hinge LH"]["qty"], "2")
        self.assertEqual(r["Tailgate Hinge LH"]["note"], "it says 'Upper RH', not LH & RH: kept")

    def test_not_the_hinge_itself(self):   # Hinge Cover / Support Bracket are other parts
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge Cover")], {}), {})
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Support Bracket")], {}), {})

    def test_qty3_left_alone(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH", "3", "Rear LH & Rear RH")]), {})

    def test_two_struts_untouched(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Support Strut LH"), row("Tailgate Support Strut RH")], {}), {})

    def test_door_and_bonnet_hinge_ignored(self):
        self.assertEqual(side_guard.rear_pairs([row("Door Rear Hinge Upper LH"), row("Bonnet Hinge LH")], {}), {})

    def test_unticked_row_ignored(self):
        self.assertEqual(side_guard.rear_pairs([row("Tailgate Hinge LH", "0")], {}), {})
        r = side_guard.rear_pairs([row("Tailgate Hinge", "0", "not this one"), row("Tailgate Hinge")], {"Tailgate Hinge": "not this one"})
        self.assertEqual(r, {"Tailgate Hinge": {"qty": "2", "cmt": "Rear LH & Rear RH"}}, "nor does its comment count for the other row of that name")


class Sensors(unittest.TestCase):
    """side_guard.sensor_pairs, on the plan before anything is ticked (playbook 07 Sensors)"""
    CAT = {"cat": [["1@1", "CT0422 [All] Bumper Rear Sensor (8934133220)", ""]]}; N = "Bumper Rear Sensor"

    def go(self, cat=None, **k):
        P = {"CP": ["1@1"], "manual": [], "qty": {}, "cmt": {}, **k}; done = side_guard.sensor_pairs(P, cat or self.CAT); return done, P["qty"], P["cmt"]

    def test_one_row_without_a_side_is_a_pair(self):
        for k in ({}, {"qty": None, "cmt": None, "manual": None}, {"qty": {self.N: "1"}}, {"qty": {self.N: None}}, {"qty": {self.N: 2}}):
            with self.subTest(k=k): self.assertEqual(self.go(**k), ([self.N], {self.N: 2}, {self.N: "Rear LH & Rear RH"}))
        self.assertEqual(self.go(CP=[], manual=[["50", self.N, "100", "1", ""]])[1], {self.N: 2})

    def test_a_planned_number_of_damaged_sensors_stays(self):   # review 2026-12-22 (M9), playbook 10 Jazz: 3 or 4 of the rear sensors
        for k in ({"qty": {self.N: 4}}, {"qty": {self.N + "#1": "3"}}, {"CP": [], "manual": [["50", self.N, "100", "4", "Rear LH & Rear RH (Inner & Outer)"]]}):
            with self.subTest(k=k): self.assertEqual(self.go(**k), ([], k.get("qty", {}), {}))

    def test_the_bracket_in_front_says_one_side_or_both(self):   # review 2026-12-23: submitted estimates have "[LH/RH]" x2 6 of 7 times, "[RH]" x1 and x2 alike
        cat = lambda *b: {"cat": [[f"1@{i}", f"CT0422 [{x}] {self.N if i == 0 else '- as above -'} (8934133220A{i})", ""] for i, x in enumerate(b)]}
        pair = ([self.N], {self.N: 2}, {self.N: "Rear LH & Rear RH"}); all_of = lambda c: [v for v, *_ in c["cat"]]
        for b, want in ((["LH/RH"], pair), (["Silver"], pair), (["RH"], ([], {}, {})), (["LH Optional"], ([], {}, {})), (["LH", "RH"], ([], {}, {})), (["All", "RH"], ([], {}, {}))):
            with self.subTest(b=b): c = cat(*b); self.assertEqual(self.go(c, CP=all_of(c)), want)


class Names(unittest.TestCase):
    """part_names(): how the label of Select Parts reads on the estimate (review 2026-12-23)"""
    def go(self, *labels): return list(side_guard.part_names({"cat": [[f"{10 + i}@{i}" if isinstance(l, str) else l[0], l if isinstance(l, str) else l[1], ""] for i, l in enumerate(labels)]}).values())

    def test_the_bracket_in_front_stands_behind_the_name(self):
        for l, want in (("LE0048 [All] Door Regulator Motor Front LH (72255TE7K01)", "Door Regulator Motor Front LH"), ("LE0048 [LHF & RHR same] Door Regulator Motor (85710BZ041)", "Door Regulator Motor [LHF & RHR same]"),
                        ("LT0071 [Inner - at Tailgate] Lamp Assembly Rear RH (tts) (81580BZ120)", "Lamp Assembly Rear RH (tts) [Inner - at Tailgate]"), ("LT0047 [ [-06/10]] Door Rear Aperture Weatherstrip LH (67872BZ010)", "Door Rear Aperture Weatherstrip LH"),
                        ("CM5073 [Rear [-01/05]] Wheel Hub (4245047040)", "Wheel Hub [Rear]"), ("CT0217 [ALL]  Emblem   Rear (75441BZ090)", "Emblem Rear"),
                        ("Bumper Clips [FRT]", "Bumper Clips [FRT]"), ("Windscreen [Tinted Glass] (123)", "Windscreen [Tinted Glass]"), ("Door Mirror RH (87910-0D)", "Door Mirror RH")):
            with self.subTest(l=l): self.assertEqual(self.go(l), [want])

    def test_a_part_without_a_number_keeps_the_end_of_its_name(self):
        self.assertEqual(self.go(["10@", "CT01 [All] Badge (Tailgate)"], ["10@77", "CT01 [All] Badge (Tailgate) (77)"], ["x", "CT01 [All] Badge (77)"]), ["Badge (Tailgate)", "Badge (Tailgate)", "Badge"])

    def test_as_above_is_the_item_with_the_same_code(self):   # not the line above it: the list is sorted by label
        clips = "CM1145 [%s] %s (%s)"
        got = self.go(clips % ("FRT & RR Bumper Same", "- as above -", "9004468378"), "CT0001 [All] Bumper Rear Cover (52159BZ)", clips % ("FRT", "Bumper Clips", "9004467500"), clips % ("All", "- As above -", "9004467499"))
        self.assertEqual(got, ["Bumper Clips [FRT & RR Bumper Same]", "Bumper Rear Cover", "Bumper Clips [FRT]", "Bumper Clips"])
        same = side_guard.part_names({"cat": [["10@1", "LT01 [All] Headlamp (1)"], ["20@2", "LT01 [All] Mirror (2)"], ["20@3", "LT01 [LH] - as above - (3)"], ["30@4", "LT01 [RH] - as above - (4)"]]})
        self.assertEqual((same["20@3"], same["30@4"]), ("Mirror [LH]", "Headlamp [RH]"), "the item of its own group first")
        self.assertEqual(side_guard.part_names({"cat": [["10@1", "CM1145 [Rear] - as above - (1)"]]}), {}, "its item is not in the list: no name, never a wrong one")

    def test_what_is_no_list_of_labels(self):
        for cat in (None, {}, {"cat": None}, {"cat": [["10@1"], []]}): self.assertEqual(side_guard.part_names(cat), {})
        self.assertEqual(side_guard.part_names({"cat": [["10@1", None], ["10@2", ""]]}), {})


class RealLabels(unittest.TestCase):
    """part_names() on 217 submitted estimates (labour_all.json: labels of Select Parts, rows of the estimate) and the price rows harvested from estimates"""
    @classmethod
    def setUpClass(cls):
        cls.cases = json.load(open(os.path.join(REPO, "tools", "mrm-bot", "labour_all.json"), encoding="utf-8")); cls.priced = {}
        for l in open(os.path.join(REPO, "tools", "merimen-part-prices-data.md"), encoding="utf-8"):
            m = re.match(r"^- (.+?) \| (\S+) \| ", l)
            if m: cls.priced.setdefault(m[2], set()).add(" ".join(m[1].split()).lower())
        number = lambda l: re.search(r"\(([^()]*)\)$", l)[1]
        cls.all = [(c, l, number(l), side_guard.part_names({"cat": [[f"{i}@{number(l)}", l] for i, l in enumerate(c["parts"])]}).get(f"{i}@{number(l)}")) for c in cls.cases for i, l in enumerate(c["parts"])]

    def test_every_label_has_the_shape(self):
        self.assertGreater(len(self.all), 5000); self.assertEqual([l for _, l, _, _ in self.all if not side_guard.LABEL.match(l)], [])

    def test_a_code_stands_for_one_name(self):
        of = {}
        for _, l, _, _ in self.all:
            m = side_guard.LABEL.match(l)
            if "as above" not in m[3]: of.setdefault(m[1], set()).add(re.sub(r"\s*\([^()]*\)$", "", m[3]))
        self.assertGreater(len(of), 800); self.assertEqual({c: n for c, n in of.items() if len(n) > 1}, {})

    def test_the_first_words_are_on_the_estimate(self):
        hit = [side_guard.base_name(n).lower() in {re.sub(r" x[\d.]+$", "", r).strip().lower() for r in c["partRows"]} for c, _, _, n in self.all if n]
        self.assertGreater(sum(hit) / len(hit), 0.99); self.assertGreater(len(hit), 5300)

    def test_the_whole_name_is_the_one_of_the_price_rows(self):   # joined by the part number; part of the price list was kept without its brackets
        exact, cut, other = 0, 0, []
        for _, _, no, n in self.all:
            have = self.priced.get(no)
            if not (have and n): continue
            if n.lower() in have: exact += 1
            elif side_guard.base_name(n).lower() in have and not any("[" in x and side_guard.base_name(x) == side_guard.base_name(n).lower() for x in have): cut += 1
            else: other.append(n)
        self.assertGreater(exact, 4700); self.assertLess(cut, 130); self.assertLess(len(other), 12, "a number that has another name in another model")


class Guard(unittest.TestCase):
    """guard(): what has no photo goes, with its quantity and comment (review 2026-12-23)"""
    CAT = {"cat": [["1@1", "CT0422 [All] Bumper Rear Sensor (111)", ""], ["2@2", "CT0423 [All] Bumper Front Bracket (222)", ""]]}

    def go(self, manual=(), qty=None, cmt=None):
        P = {"CP": ["1@1", "2@2"], "N": [], "R": [], "CM": [], "manual": [list(m) for m in manual], "qty": qty, "cmt": cmt}
        out = side_guard.guard(P, self.CAT, ["Bumper Front", "Bonnet"]); return [l for _, l, _ in out], P

    def test_the_quantity_and_comment_of_a_part_left_out_go_with_it(self):
        gone, P = self.go([["50", "Rear Panel", "1", "1", ""]], {"Bumper Rear Sensor": 2, "Bumper Front Bracket": 2}, {"Bumper Rear Sensor#1": "Rear LH & Rear RH", "Rear Panel [x]": "a", "Bumper Front Bracket": "b"})
        self.assertEqual((gone, P["CP"], P["manual"]), (["Bumper Rear Sensor", "Rear Panel"], ["2@2"], [])); self.assertEqual((P["qty"], P["cmt"]), ({"Bumper Front Bracket": 2}, {"Bumper Front Bracket": "b"}))

    def test_a_name_that_is_still_planned_keeps_them(self):
        P = {"CP": ["1@1"], "manual": [], "qty": {"Bumper Front Bracket": 2}, "cmt": None}; side_guard.guard(P, self.CAT, ["Bumper Front"]); self.assertEqual((P["CP"], P["qty"], P["cmt"]), ([], {"Bumper Front Bracket": 2}, None))
        for none in (None, {}): self.assertEqual([self.go(qty=none, cmt=none)[1][f] for f in ("qty", "cmt")], [none, none])

    def test_the_bracket_counts_only_for_a_bumper_part_that_does_not_say_which_bumper(self):
        """owner 2026-11-30 (NCH5773): "Bumper Clips [FRT]" is out on a rear hit. Most brackets say where a part sits, not where the hit is."""
        rear, front = ["Bumper Rear", "Lamp Assembly Rear RH"], ["Bumper Front", "Headlamp LH"]
        stays = ["LT0071 [Inner - at Tailgate] Lamp Assembly Rear RH (tts) (1)", "LE0021 [Frt. Door] Door Lock Cylinder RH (2)", "CM1145 [FRT & RR Same] Bumper Clips (3)", "CM1145 [All] - as above - (4)", "CM1146 [LH/RH,Front] Bumper Rear Retainer RH (5)"]
        for label, names, gone in ([(l, rear, []) for l in stays] + [("CM1145 [FRT] Bumper Clips (6)", rear, ["Bumper Clips [FRT]"]), ("CM1145 [For Frt. Bmpr. lower cover] Bumper Clips (7)", rear, ["Bumper Clips [For Frt. Bmpr. lower cover]"]),
                                   ("CM1145 [RR Bumper Side] Bumper Clips (8)", rear, []), ("CM1145 [Rear] Bumper Clips (9)", front, ["Bumper Clips [Rear]"]), ("CM1145 [FRT] Bumper Clips (6)", front, []),
                                   ("CT0501 [LH/RH,Front] Bumper Shock Absorber (10)", rear, ["Bumper Shock Absorber [LH/RH,Front]"])]):
            with self.subTest(label=label, names=names):
                P = {"CP": ["1@1"], "N": [], "R": [], "CM": []}; self.assertEqual([l for _, l, _ in side_guard.guard(P, {"cat": [["1@1", label]]}, names)], gone); self.assertEqual(P["CP"], [] if gone else ["1@1"])
        P = {"CP": ["1@1", "1@2"], "N": [], "R": [], "CM": []}; side_guard.guard(P, {"cat": [["1@1", "CM1145 [FRT] - as above - (1)"], ["1@2", "CM1145 [Rear] Bumper Clips (2)"]]}, rear)
        self.assertEqual(P["CP"], ["1@2"], "another variant of the clips, by its code")


class Until(unittest.TestCase):
    """until(): a script that broke on the way (no result line) is started once more, never a third time"""
    def go(self, *answers, mark=r"^set\b"):
        n = []; o = side_guard.until(lambda: (n.append(1), answers[len(n) - 1])[1], mark); return len(n), o

    def test_it(self):
        self.assertEqual(self.go("x\nset a=1"), (1, "x\nset a=1")); self.assertEqual(self.go("page did not load", "set a=1"), (2, "set a=1"))
        self.assertEqual(self.go(None, "", "set a=1"), (2, "")); self.assertEqual(self.go("offset 1", "NOT set"), (2, "NOT set"))

    def test_what_it_read_back_can_ask_for_the_second_start(self):   # review 2026-12-23: a lost Save
        shows = lambda o: "a=1" in o
        self.assertEqual(self.go("set a=0", "set a=1", mark=shows), (2, "set a=1")); self.assertEqual(self.go("set a=1", mark=shows), (1, "set a=1")); self.assertEqual(self.go(None, None, "set a=1", mark=shows), (2, ""))


class ReadRows(unittest.TestCase):
    """rows.mjs as printed -> rows; an estimate without a row is not one that could not be read (review 2026-12-23)"""
    def go(self, f, *answers):
        n, pauses = [], []; r = f(lambda: (n.append(1), answers[min(len(n), len(answers)) - 1])[1], sleep=pauses.append); return r, len(n), pauses

    def test_it(self):
        R = [["Bumper Front", "1"]]; one = json.dumps(R); read = side_guard.read_rows
        self.assertEqual(self.go(read, one), (R, 1, [])); self.assertEqual(self.go(read, "[]"), ([], 1, [])); self.assertEqual(self.go(read, "(node) [DEP0040] a warning\n" + one), (R, 1, []))
        self.assertEqual(self.go(read, "", "Error: page closed [x", one), (R, 3, [5, 5])); self.assertEqual(self.go(read, None), (None, 3, [5, 5, 5])); self.assertEqual(self.go(read, "TypeError: reading 'value'")[0], None)
        for said, r in (("[]", []), ("", []), (one, R)): self.assertEqual(self.go(side_guard.parse_rows, said)[0], r)


class Deletes(unittest.TestCase):
    """plan_deletes: the plan's "delete" as rows for delrow.mjs; keep = the parts the plan wants (cp_labels)"""
    D = ["Door Regulator Motor"]; TWIN, OTHER = "Door Regulator Motor [LHF & RHR same]", "Door Regulator Motor [RHF & LHR same]"

    def go(self, names, done=(), keep=()): return side_guard.plan_deletes(self.D, [row(n) for n in names], done, keep)

    def test_its_own_row_or_else_the_rows_with_a_bracket(self):
        self.assertEqual(self.go([*self.D, self.TWIN]), self.D); self.assertEqual(self.go([self.TWIN, self.OTHER]), [self.TWIN, self.OTHER])
        self.assertEqual(self.go(["Door Regulator Motor Cover"]), []); self.assertEqual(self.go([self.TWIN], done=self.D), [], "its own row went in an earlier run")

    def test_never_a_part_the_plan_wants(self):
        self.assertEqual(self.go([self.TWIN], keep=[self.TWIN]), []); self.assertEqual(self.go([self.TWIN, self.OTHER], keep=["door regulator motor  [LHF & RHR same]"]), [self.OTHER])
        self.assertEqual(self.go([*self.D, self.TWIN], keep=[self.TWIN]), self.D, "its own row still goes")

    def test_what_the_plan_wants_is_read_off_the_labels_of_select_parts(self):   # review 2026-12-23: cp_labels() had lost the bracket in front, so the planned row went
        with tempfile.TemporaryDirectory() as h:
            os.makedirs(f"{h}/s2"); put = lambda f, d: json.dump(d, open(f"{h}/s2/{f}_T1.json", "w"))
            put("cat", {"cat": [["50@1", "LE0048 [LHF & RHR same] Door Regulator Motor (85710BZ041)"], ["50@2", "LE0048 [RHF & LHR same] - as above - (85720BZ041)"], ["50@3", "LE0050 [All] Door Glass (3)"]]})
            put("final_plan", {"CP": ["50@1", "50@3"], "manual": [["50", "Door Striker", "8.80", "1", ""]]})
            keep = side_guard.cp_labels(h, "T1"); self.assertEqual(keep, [self.TWIN, "Door Glass", "Door Striker"])
            self.assertEqual(self.go([*self.D, self.TWIN, self.OTHER], keep=keep), self.D); self.assertEqual(self.go([self.TWIN, self.OTHER], keep=keep), [self.OTHER])
            put("apply", {"CP": ["50@2"]}); self.assertEqual(side_guard.cp_labels(h, "T1"), [self.OTHER, "Door Striker"], "what was really ticked comes first")

    def test_without_the_rows_only_a_name_that_cannot_hit_such_a_part(self):
        self.assertEqual(self.go([]), self.D); self.assertEqual(self.go([], keep=[self.TWIN]), []); self.assertEqual(self.go([], keep=["Door Regulator Motor"]), self.D)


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
        self.assertIn("note: Misc ticks not read", o); self.assertIn("number plate and tyre photos not checked", o)
        self.assertNotIn("ADD?", o.splitlines()[0])   # finish.py takes every line with that word for a part that is missing
        self.assertNotIn("'Front Number Plate' has a photo", o)   # 2026-12-22: it may be ticked: not judged, never a false finding
        self.assertIn("'Bonnet Latch' has a photo", o)


if __name__ == "__main__":
    unittest.main(verbosity=2)
