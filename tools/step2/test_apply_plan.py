"""apply_plan.py without Merimen: a temp HOME, a stub mrm.py that records every script call, a stub finish.py that records FRESH.
Run: python3 tools/step2/test_apply_plan.py
Differs from the Mac's test: applyall.mjs runs in two stages here (STAGE=sel, then STAGE=det), it is off by default, and the old chain
reads the ticks back with selcheck.mjs."""
import json, os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import manual_prices  # noqa: E402
import replan  # noqa: E402
MRM = '''import json, os, time
time.sleep = lambda s: None   # the pauses before a page is read again
OLD_COPIES_FIX = ""
def old_select_parts_copies(): return []
def wait_login(*a, **k): return True
def close_tabs_if_alone(*a, **k): pass
def safe(*a, env=None, **k):
    n = os.path.basename(str(a[0])); open(os.environ["CALLS"], "a").write(json.dumps([n] + [str(x) for x in a[1:]]) + "\\n")
    k = sum(1 for l in open(os.environ["CALLS"]) if json.loads(l)[0] == n)
    if n == "applyall.mjs": n += ":" + (env or {}).get("STAGE", "?")
    v = json.load(open(os.environ["ANSWERS"])).get(n, "")
    if isinstance(v, int): raise SystemExit(v)   # Merimen logged out: the real safe() ends the run with 75 on the worker
    v = v[min(k, len(v)) - 1] if isinstance(v, list) else v   # a list = one answer per call
    if isinstance(v, dict):   # addparts.mjs: its record of the prices it moved is there afterwards (moved = the case id) or gone (moved = "")
        f = os.path.expanduser("~/mrm-bot/s2/moved_TST1234.json")
        if v["moved"]: json.dump({"cid": v["moved"]}, open(f, "w"))
        elif os.path.exists(f): os.remove(f)
        v = v["out"]
    if n == "setcmt.mjs" and not v: v = "VERIFY x -> y\\nVERIFYK " + open(str(a[-1])).read()   # every comment is on the page after the Save
    return v
run = safe
'''
LOOKUP = 'DATA, OTHER_TIER = "", "other"\ndef load(): return []\ndef ref_info(*a): return None\n'   # no reference prices: only the fixed ones
FIN = '''import os, sys   # finish.py: what it was started with; ROWS_AT_THE_END = the rows file as checkall.py leaves it
for name, v in (("fresh", os.environ.get("FRESH", "?")), ("plates", " ".join(sys.argv[1:])), ("priced", os.environ.get("FINISH_FROM_APPLY", "?"))): open(os.environ["CALLS"] + "." + name, "w").write(v)
if os.environ.get("ROWS_AT_THE_END"): open(os.path.expanduser("~/mrm-bot/state/rows_TST1234_now.json"), "w").write(os.environ["ROWS_AT_THE_END"])
'''
SEL = {"CP": ["Bumper Front (1)"], "CL": ["N Bumper Front"], "CLR": [], "CM": [], "btns": ["Save"]}
ROW = [["Bumper Front", "1", "100", "Dented", "Bumper Front", "catalogue", ""]]
TWO = ["applyall.mjs", "applyall.mjs"]   # Select Parts + Next, then the details page
CHAIN = ["tickall.mjs", "selcheck.mjs", "gonext.mjs", "rows.mjs", "estfill.mjs", "setqty.mjs", "setcmt.mjs", "fillempty.mjs", "rows.mjs"]
MODULES = ("apply_plan.py", "side_guard.py", "manual_prices.py", "hinge_cmt.py", "labour_table.py", "labour_table.json", "tick_check.py", "cmt_verify.py", "replan.py")

class Case(unittest.TestCase):
    def go(self, result, plan=None, head="", sel=None, env=None, answers=None, cat=None, worker=False):
        """run apply_plan.py for one plate; applyall.mjs answers RESULT {ok, sel: SEL, **sel} for its first stage and `head` + RESULT
        <result> for its second; `answers` replaces what a script prints; `cat` = the catalogue's [value, label, ""] rows.
        -> (script names called, all calls, printed text)"""
        t = self.t = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, t, True)
        for d in ("tools/step2", "tools/batch", "mrm-bot/s2", "mrm-bot/state", "batch/db"): os.makedirs(f"{t}/{d}")
        for f in MODULES: shutil.copy(f"{HERE}/{f}", f"{t}/tools/step2/{f}")
        open(f"{t}/tools/batch/mrm.py", "w").write(MRM); open(f"{t}/tools/step2/finish.py", "w").write(FIN)
        open(f"{t}/tools/price_lookup.py", "w").write(LOOKUP)
        open(f"{t}/batch/ids.txt", "w").write("TST1234 7000001 800001\n")
        P = {"CP": [], "N": [], "R": [], "CM": [], "manual": [], "qty": {"Bumper Clips": "15"}, "cmt": {"Headlamp": "LH"}, **(plan or {})}
        json.dump(P, open(f"{t}/mrm-bot/s2/final_plan_TST1234.json", "w"))
        if cat is not None: json.dump({"cat": cat}, open(f"{t}/mrm-bot/s2/cat_TST1234.json", "w"))
        res = lambda d: "" if d is None else "RESULT " + json.dumps(d)
        det = None if result is None else {"ok": False, "why": [], "rows": ROW, "cmt": [["Bumper Front", ""]], "empty": [], "total": "TOTAL RM100", "priceOff": [], **result}
        one = None if result is None else {"ok": True, "sel": SEL, "cpStill": [], "notOnPage": [], **(sel or {})}
        json.dump({"applyall.mjs:sel": res(one), "applyall.mjs:det": head + "\n" + res(det), "tickall.mjs": "at x\nticked 1|1|0|0",
                   "selcheck.mjs": json.dumps({"sel": SEL, "miss": [], "gone": [], "n": 5}), "gonext.mjs": "at x", "rows.mjs": json.dumps(ROW), "estfill.mjs": "PDC filled",
                   "addparts.mjs": "added 1 of 1 (existing 0)\nVERIFY 1 rows: x", "setqty.mjs": "set Bumper Clips=15", "fillempty.mjs": "empty left 0", **(answers or {})}, open(f"{t}/answers.json", "w"))
        e = {**os.environ, "HOME": t, "BATCH_DIR": f"{t}/batch", "CALLS": f"{t}/calls", "ANSWERS": f"{t}/answers.json", "APPLYALL": "1", "FINISH": "1",
             "MANUAL_PRICES": "off", "LABOUR_TABLE": "off", **(env or {})}
        e.pop("MRM_WORKER", None); self.env = {**e, "MRM_WORKER": "1"} if worker else e
        return self.again()
    def again(self, plates=("TST1234",), code=0):
        """apply_plan.py on the case of the last go() (its files stay); with an exit code other than 0 the text has what went to stderr too"""
        t = self.t; open(f"{t}/calls", "w").close()
        for f in ("fresh", "plates", "priced"):
            if os.path.exists(f"{t}/calls.{f}"): os.remove(f"{t}/calls.{f}")
        r = subprocess.run([sys.executable, f"{t}/tools/step2/apply_plan.py", *plates], capture_output=True, text=True, cwd=t, env=self.env)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        calls = [json.loads(l) for l in open(f"{t}/calls")]
        return [c[0] for c in calls], calls, r.stdout + (r.stderr if code else "")
    def js(self, f): return json.load(open(f"{self.t}/mrm-bot/{f}"))
    def fresh(self): return open(f"{self.t}/calls.fresh").read()
    def then(self, plan, answers, code=0):
        """the plan was made again for this case, and what the scripts print from now on"""
        json.dump({"CM": [], "qty": {}, "cmt": {}, **plan}, open(f"{self.t}/mrm-bot/s2/final_plan_TST1234.json", "w"))
        a = json.load(open(f"{self.t}/answers.json")); json.dump({**a, **answers}, open(f"{self.t}/answers.json", "w"))
        return self.again(code=code)
    def ran_on(self): return os.path.exists(f"{self.t}/calls.fresh")   # the last run started finish.py
    def adds(self, calls): return [c[-1] for c in calls if c[0] == "addparts.mjs"]   # "save", or "heal": nothing is added
    def priced(self): return open(f"{self.t}/calls.priced").read()   # the plates finish.py is told their manual rows were priced in this run

class ApplyPlan(Case):
    def test_clean_case_runs_one_script(self):
        n, _, out = self.go({"ok": True, "priceOff": ["Bumper Front"]}); self.assertEqual(n, TWO, out)
        self.assertEqual(self.fresh(), "TST1234"); self.assertEqual(self.js("state/sel_TST1234_mine.json"), SEL); self.assertEqual(self.js("state/rows_TST1234_now.json"), ROW)
        self.assertEqual(self.js("state/fresh_TST1234.json")["priceOff"], ["Bumper Front"])   # finish.py: nothing off = no listprice.mjs
        self.assertIn("applyall done in", out)   # the worker's landing check looks for "applyall done"
        self.assertNotIn("PRICE NOT SET", out)
    def test_a_row_without_a_catalogue_price_that_lost_its_own_is_said(self):
        _, _, out = self.go({"ok": True, "naOff": ["Fender Liner 88.00 (page 172.80)"]}); self.assertIn('\nTST1234 MANUAL PRICE NOT SET: ["Fender Liner 88.00 (page 172.80)"]\n', out)
    def test_off_by_default_is_the_old_chain_only(self):
        n, _, out = self.go({"ok": True}, env={"APPLYALL": ""}); self.assertEqual(n, CHAIN, out); self.assertEqual(self.fresh(), "")
    def test_a_select_parts_save_not_confirmed_stops_the_case(self):
        n, _, out = self.go({"ok": True}, sel={"ok": False, "stop": "STOP: Save not confirmed"}); self.assertEqual(n, TWO[:1], out)
        self.assertFalse(os.path.exists(f"{self.t}/calls.fresh"), "finish.py must not run on a stopped case")
    # review 2026-12-22: a batch of the owner's own Mac; the website worker runs one case per run
    def test_a_case_that_breaks_does_not_keep_the_others_from_finish(self):
        self.go({"ok": True}, env={"APPLYALL": ""}); open(f"{self.t}/batch/ids.txt", "a").write("TST9999 7000002 800002\n")   # no plan file: one() raises
        _, _, out = self.again(["TST9999", "TST1234"], 1)
        self.assertEqual(open(f"{self.t}/calls.plates").read(), "TST1234"); self.assertIn("TST9999 broke in apply_plan.py", out)
        self.assertRegex(out, r"(?m)^Traceback \(most recent call last\):\n(?:\s.*\n)+FileNotFoundError: ", "mac_run.parse reads it as Python prints it")
    def test_a_logout_ends_the_whole_run_with_its_own_code(self):
        self.go({"ok": True}, env={"APPLYALL": ""}); os.remove(f"{self.t}/calls.plates")
        a = json.load(open(f"{self.t}/answers.json")); json.dump({**a, "tickall.mjs": 75}, open(f"{self.t}/answers.json", "w"))
        n, _, _ = self.again(code=75); self.assertEqual(n, ["tickall.mjs"]); self.assertFalse(os.path.exists(f"{self.t}/calls.plates"), "finish.py must not run")
    def test_empty_conditions_only_fillempty(self):
        n, _, out = self.go({"why": ['empty conditions: ["Bumper Front"]']}); self.assertEqual(n, TWO + ["fillempty.mjs", "rows.mjs"], out)
        self.assertEqual(self.js("state/sel_TST1234_mine.json"), SEL); self.assertEqual(self.js("state/rows_TST1234_now.json"), ROW)
        self.assertEqual(self.fresh(), "", "a repaired case is read again by finish.py"); self.assertIn("applyall done after a short repair", out)
    def test_a_small_repair_needs_the_ticks_of_applyall(self):
        n, _, out = self.go({"why": ['empty conditions: ["Bumper Front"]']}, sel={"sel": {}}); self.assertEqual(n, TWO + CHAIN, out)
    def test_qty_and_comments_only_their_scripts(self):
        n, calls, out = self.go({"why": ["qty not saved: Bumper Clips", "comment not saved: Headlamp"]})
        self.assertEqual(n, TWO + ["setqty.mjs", "setcmt.mjs", "rows.mjs"], out)
        self.assertEqual(json.loads(calls[2][4]), {"Bumper Clips": "15"}); self.assertEqual(self.js("s2/cmt_TST1234.json"), {"Headlamp": "LH"}); self.assertEqual(self.fresh(), "")
        self.assertNotIn("NOT SET", out)
    def test_a_name_the_plan_does_not_hold_is_the_whole_old_chain(self):   # a manual row's own quantity / comment: setqty / setcmt cannot set it
        for why in ("qty not saved: Roof Rack", "comment not saved: Roof Rack"):
            with self.subTest(why=why): n, _, out = self.go({"why": [why]}); self.assertEqual(n, TWO + CHAIN, out)
    def test_comment_of_a_manual_copy_keeps_its_own_key(self):
        n, _, out = self.go({"why": ["comment not saved: Bumper Clips"]}, {"cmt": {"Bumper Clips": "Upper"}, "manual": [["40", "Bumper Clips", "2.50", "4", "Lower"]]})
        self.assertEqual(n, TWO + ["setcmt.mjs", "rows.mjs"], out); self.assertEqual(self.js("s2/cmt_TST1234.json"), {"Bumper Clips#1": "Upper", "Bumper Clips#2": "Lower"})
    # review 2026-12-22: "#1" was always taken for the catalogue row; a manual copy in a lower group stands before it (playbook 07) and the two comments came out swapped
    COPY = {"cmt": {"Door Striker": "Front RH", "Headlamp": "LH"}, "manual": [["50", "Door Striker", "8.80", "1", "Rear RH"]]}
    MAN_FIRST = [["Door Striker", "1", "8.80", "Bent", "Door Striker", "manual", ""], ["Door Striker [FRT & RR Same]", "1", "8.80", "Bent", "Door Striker [FRT & RR Same]", "catalogue", ""]]
    SWAPPED = {"Door Striker#1": "Rear RH", "Door Striker#2": "Front RH"}
    def test_a_manual_copy_above_its_catalogue_row_keeps_its_own_comment(self):
        n, _, out = self.go({"ok": True}, self.COPY, env={"APPLYALL": ""}, answers={"rows.mjs": json.dumps(self.MAN_FIRST)})
        self.assertEqual(self.js("s2/cmt_TST1234.json"), {**self.SWAPPED, "Headlamp": "LH"}, out)
        self.assertEqual(n.count("rows.mjs"), 3, "one after Next, one for the order, one at the end")
    def test_a_short_repair_writes_only_the_comment_that_did_not_stick(self):
        n, _, out = self.go({"why": ["comment not saved: Door Striker"], "rows": self.MAN_FIRST}, self.COPY)
        self.assertEqual(n, TWO + ["setcmt.mjs", "rows.mjs"], out); self.assertEqual(self.js("s2/cmt_TST1234.json"), self.SWAPPED)
        n, _, out = self.go({"why": ["comment not saved: Headlamp"], "rows": self.MAN_FIRST}, self.COPY); self.assertEqual(self.js("s2/cmt_TST1234.json"), {"Headlamp": "LH"}, out)
    def test_a_short_repair_writes_only_the_quantity_that_did_not_stick(self):
        _, calls, out = self.go({"why": ["qty not saved: Bumper Clips"]}, {"qty": {"Bumper Clips": "15", "Grille Clips": "4"}})
        self.assertEqual(json.loads(calls[2][4]), {"Bumper Clips": "15"}, out)
    def test_a_row_a_person_added_gets_no_planned_comment(self):
        rows = self.MAN_FIRST + [["Door Striker", "1", "9.00", "Bent", "Door Striker", "manual", "Lower"]]
        _, _, out = self.go({"ok": True}, self.COPY, env={"APPLYALL": ""}, answers={"rows.mjs": json.dumps(rows)}); self.assertEqual(self.js("s2/cmt_TST1234.json"), {**self.SWAPPED, "Headlamp": "LH"}, out)
    # review 2026-12-22: what did not land is a line of its own with the plate (mac_run makes it a note on the ready event)
    def test_a_misc_price_that_did_not_stick_is_said(self):
        for r in ({"ok": True}, {"why": ["qty not saved: Bumper Clips"]}):
            with self.subTest(r=r): _, _, out = self.go({**r, "miscOff": ["Other items 35.00"]}); self.assertIn('TST1234 MISC PRICE NOT SET: ["Other items 35.00"]', out)
        _, _, out = self.go({"why": ["no rows after save"], "miscOff": ["Other items 35.00"]}); self.assertNotIn("MISC PRICE NOT SET", out)   # the old chain sets it again and says it itself
    def test_old_chain_sets_a_misc_price_once_more_then_says_it(self):
        off = 'TST1234 set PDC=1 MISC=1\nTST1234 VERIFY PDC filled=1 empty=0\nTST1234 MISC PRICE NOT SET: ["Other items 35.00"]'; ok = "TST1234 VERIFY PDC filled=1 empty=0"
        n, _, out = self.go({"ok": True}, env={"APPLYALL": ""}, answers={"estfill.mjs": [off, ok]}); self.assertEqual(n.count("estfill.mjs"), 2); self.assertNotIn("MISC PRICE NOT SET", out)
        n, _, out = self.go({"ok": True}, env={"APPLYALL": ""}, answers={"estfill.mjs": off}); self.assertEqual(n.count("estfill.mjs"), 2); self.assertEqual(out.count('TST1234 MISC PRICE NOT SET: ["Other items 35.00"]'), 1, out)
    def test_plan_keys_with_no_row_are_said_in_full(self):
        gone = [f"qty Part Number {i} With A Long Name Front LH" for i in range(9)]
        _, _, out = self.go({"ok": True, "noRow": gone}, head="no row for: " + json.dumps(gone))   # one line each: a note is cut at 400 characters
        self.assertEqual([l for l in out.splitlines() if "no row for:" in l], [f"TST1234 no row for: {k}" for k in gone], out)
    def test_a_manual_price_that_did_not_land_is_said(self):
        man = lambda price: json.dumps([["Bumper Clips", "15", price, "Necessary", "Bumper Clips", "manual", ""]])
        plan = {"manual": [["40", "Bumper Clips", "0", "15", ""]], "cmt": {}, "qty": {}}   # the code's fixed price: 10.00
        for ap in ("1", ""):   # applyall, then the old chain: the first rows.mjs is read before the row is added
            go = lambda before, after: self.go({"ok": True, "rows": json.loads(after)}, plan, env={"MANUAL_PRICES": "on", "APPLYALL": ap}, answers={"rows.mjs": [before, after]})[2]
            with self.subTest(applyall=ap):
                self.assertIn('TST1234 MANUAL PRICE NOT SET: ["Bumper Clips 10.00"]', go(json.dumps(ROW), man("77.00")))
                self.assertNotIn("MANUAL PRICE NOT SET", go(json.dumps(ROW), man("10.00")))
                self.assertNotIn("MANUAL PRICE NOT SET", go(man("77.00"), man("77.00")), "it stood there before this run: a person's price wins")
    # review 2026-12-23: "[Black] - as above -" is a variant of the item with the same code: the pair rule saw no Headlamp Panel in it and ticked a second one
    def test_the_pair_rule_knows_the_variants_of_a_part(self):
        cat = [["10@1", "LT0033 [All] Headlamp Panel LH (1)", ""], ["10@2", "LT0033 [Black] - as above - (2)", ""], ["20@3", "LT0040 [Upper] Fender Front Inner LH (3)", ""], ["20@4", "LT0040 [All] - as above - (4)", ""]]
        def go(*cp):
            self.go({"ok": True}, {"CP": list(cp)}, cat=cat, env={"APPLYALL": ""}); json.dump({"TST1234": "PERODUA MYVI 1.3"}, open(f"{self.t}/batch/meta.json", "w")); self.again()
            return self.js("s2/apply_TST1234.json")["CP"]
        self.assertEqual(go("10@2", "20@3"), ["10@2", "20@3"]); self.assertEqual(go("10@1"), ["10@1", "20@4"], "the one without a [bracket]"); self.assertEqual(go("20@3"), ["20@3", "10@1"])
    # owner 2026-12-22 ("never stop and ask user"): a part code the catalogue does not have
    CAT = [["10@11111AAA", "LT0001 [All] Bumper Front (11111AAA)", ""]]
    def test_a_code_not_in_the_catalogue_applies_nothing_the_first_time(self):
        n, _, out = self.go({"ok": True}, {"CP": ["10@11111AAA", "20@99999ZZZ"]}, cat=self.CAT, env={"APPLYALL": ""})
        self.assertEqual(n, []); self.assertIn("TST1234 STOP: CP not in catalogue 20@99999ZZZ", out)   # the worker makes the plan again
        self.assertFalse(os.path.exists(f"{self.t}/calls.fresh"), "finish.py must not write on an estimate the plan was never applied to")
    def test_the_second_time_only_that_part_is_left_out_and_said(self):
        for ap in ("", "1"):
            with self.subTest(applyall=ap):
                n, _, out = self.go({"ok": True}, {"CP": ["10@11111AAA", "20@99999ZZZ"]}, cat=self.CAT, env={"APPLYALL": ap, "CP_LEAVE_OUT": "1"})
                self.assertEqual(n, TWO if ap else CHAIN, out); self.assertNotIn("STOP", out)
                self.assertIn('TST1234 AUTO MANUAL ROW NOT ADDED (no name in the catalogue file, left out): ["CP 20@99999ZZZ"]', out)
                self.assertEqual(self.js("s2/apply_TST1234.json")["CP"], ["10@11111AAA"])
    def test_a_manual_row_that_did_not_land_is_added_once_more_then_said(self):
        plan = {"manual": [["40", "Bumper Clips", "0", "15", ""]], "cmt": {}, "qty": {}}
        there = json.dumps(ROW + [["Bumper Clips", "15", "10.00", "Necessary", "Bumper Clips", "manual", ""]])
        go = lambda *reads: self.go({"ok": True}, plan, env={"MANUAL_PRICES": "on", "APPLYALL": ""}, answers={"rows.mjs": list(reads)})
        line = "PRICE CHECK TST1234 Bumper Clips: the manual row is not on the estimate: add it before submitting"
        n, _, out = go(json.dumps(ROW), there); self.assertEqual(n.count("addparts.mjs"), 1); self.assertNotIn(line, out)
        n, _, out = go(json.dumps(ROW), json.dumps(ROW), there); self.assertEqual(n[-4:], ["rows.mjs", "addparts.mjs", "fillempty.mjs", "rows.mjs"], out); self.assertNotIn(line, out)
        self.assertEqual(self.js("state/rows_TST1234_now.json"), json.loads(there))
        n, _, out = go(json.dumps(ROW)); self.assertEqual(n.count("addparts.mjs"), 2); self.assertEqual(out.count(line), 1)
        n, _, out = go(json.dumps(ROW), ""); self.assertEqual(n.count("addparts.mjs"), 1, "rows that could not be read prove nothing"); self.assertNotIn(line, out)
    # review 2026-12-23: a page Merimen was slow to answer left the script without its result line, and one start was all it got
    def test_a_script_that_came_to_no_result_is_started_once_more(self):
        old = {"env": {"APPLYALL": ""}}
        for s, slow, good in (("setqty.mjs", "page did not load", "set Bumper Clips=15"), ("setcmt.mjs", "page did not load", ""), ("fillempty.mjs", "Error: page.goto: Timeout 30000ms exceeded.", "empty left 0")):
            with self.subTest(s=s):
                n, _, out = self.go({"ok": True}, answers={s: [slow, good]}, **old); self.assertEqual(n.count(s), 2, out); self.assertNotIn("NOT SET", out); self.assertNotIn("not checked", out)
                n, _, out = self.go({"ok": True}, answers={s: slow}, **old); self.assertEqual(n.count(s), 2, "never a third time")
                self.assertEqual("(set" in out, s != "fillempty.mjs", out)   # QTY NOT SET Bumper Clips (setqty did not run) / APPLY comment NOT SET Headlamp (setcmt did not run)
    def test_estimate_details_without_a_result_are_said_with_the_cause(self):
        n, _, out = self.go({"ok": True}, env={"APPLYALL": ""}, answers={"estfill.mjs": "page.goto: Timeout 30000ms exceeded."}); self.assertEqual(n.count("estfill.mjs"), 2)
        self.assertIn("\nTST1234 ESTIMATE DETAILS NOT SET: estfill.mjs gave no result (page.goto: Timeout 30000ms exceeded.)\n", out)
        _, _, out = self.go({"ok": True}, env={"APPLYALL": ""}, answers={"estfill.mjs": ""}); self.assertIn("ESTIMATE DETAILS NOT SET: estfill.mjs gave no result (printed nothing)", out)
    MAN = {"manual": [["40", "Bumper Clips", "2.50", "15", ""]], "cmt": {}, "qty": {}}
    def test_what_adding_a_manual_row_did_to_the_prices_is_said(self):   # playbook 08: new rows move the price boxes of the rows below them
        go = lambda *answers: self.go({"ok": True}, self.MAN, env={"APPLYALL": ""}, answers={"addparts.mjs": list(answers)})
        ok = "added 1 of 1 (existing 0)\nVERIFY 2 rows: x"; note = "NOTE TST1234 PRICES NOT CHECKED after the manual rows were added (addparts.mjs did not finish)"
        n, _, out = go(ok); self.assertEqual(n.count("addparts.mjs"), 1); self.assertNotIn("PRICE", out); self.assertNotIn("prices put back", out)
        _, _, out = go('added 1 of 1 (existing 0)\nprices put back ["Grille Net 120.00 (page 55.00)"]\nVERIFY 2 rows: x'); self.assertIn('TST1234 prices put back ["Grille Net 120.00 (page 55.00)"]', out); self.assertNotIn("NOT", out)
        _, _, out = go('added 1 of 1 (existing 0)\nPRICE NOT PUT BACK ["Grille Net 120.00"]\nVERIFY 2 rows: x'); self.assertIn('\nTST1234 MANUAL PRICE NOT SET: ["Grille Net 120.00"]\n', out)
        # cut off after its Save: its record is still there. Started again only to put the prices back (review 2026-12-23), never with the list
        cut = {"out": "added 1 of 1 (existing 0)\nError: the price boxes did not fill", "moved": "7000001"}; healed = {"out": 'prices put back ["Grille Net 120.00 (page 55.00)"]\nVERIFY 2 rows: x', "moved": ""}
        _, calls, out = go(cut, healed); self.assertEqual(self.adds(calls), ["save", "heal"], out); self.assertIn("TST1234 prices put back [", out); self.assertNotIn(note, out)
        _, calls, out = go(cut, {"out": "", "moved": "7000001"}, healed); self.assertEqual(self.adds(calls), ["save", "heal", "heal"], out); self.assertNotIn(note, out)
        _, calls, out = go(cut, {"out": "", "moved": "7000001"}); self.assertEqual(self.adds(calls), ["save", "heal", "heal"], "never a third time"); self.assertEqual(out.count(note), 1)
        _, calls, out = go("", ok); self.assertEqual(self.adds(calls), ["save", "save"], "its tab was closed before it did anything"); self.assertNotIn(note, out)
    def test_prices_a_broken_run_moved_go_back_before_anything_reads_them(self):   # review 2026-12-23: the next run took them for right, and a copy row its price from them
        cp = ["10@1", "20@2"]; cat = [[cp[0], "LT0001 [All] Bumper Front (1)", ""], [cp[1], "LT0002 [All] Grille Net (2)", ""]]; two = [row("Bumper Front"), row("Grille Net")]; two[1][2] = "120.00"
        A, B = ({"CP": cp, "CM": [], "cmt": {}, "qty": {}, "manual": [["40", n, "", "1", ""]]} for n in ("Bumper Clips", "Grille Net")); copy = lambda n: json.dumps(two + [row(n, "manual")])
        stuck = {"out": "added 1 of 1 (existing 0)\nError: closed", "moved": "7000001"}; back = {"out": "VERIFY 3 rows: x", "moved": ""}; ok = "added 1 of 1 (existing 0)\nVERIFY 3 rows: x"
        first = lambda add: self.go({"ok": True}, A, cat=cat, env={"MANUAL_PRICES": "on", "APPLYALL": ""}, answers={**ticked(cp, []), "addparts.mjs": add, "rows.mjs": [json.dumps(two), copy("Bumper Clips")]})
        unread = lambda: json.load(open(f"{self.t}/batch/manual_prices_TST1234.json")).get("unread")
        for one_tab in ("", "1"):
            with self.subTest(applyall=one_tab):
                first(stuck); self.env["APPLYALL"] = one_tab
                n, calls, out = self.then(B, {"addparts.mjs": [back, ok], "rows.mjs": [json.dumps(two), copy("Grille Net")]}); self.assertEqual(n[:5], ["tickall.mjs", "selcheck.mjs", "gonext.mjs", "addparts.mjs", "rows.mjs"], out)
                self.assertEqual(self.adds(calls), ["heal", "save"], out); self.assertEqual(self.js("s2/man_TST1234.json")[0][2], "120.00", "a copy costs what its catalogue row does"); self.assertFalse(unread()); self.assertNotIn("PRICES NOT CHECKED", out)
        first(stuck); _, calls, out = self.then(B, {"rows.mjs": [json.dumps(two), copy("Grille Net")]}); self.assertEqual(self.adds(calls)[:2], ["heal", "heal"], out)
        self.assertNotEqual(self.js("s2/man_TST1234.json")[0][2], "120.00", "it can be the price of another row"); self.assertTrue(unread()); self.assertIn("NOTE TST1234 PRICES NOT CHECKED", out)
        first(ok); json.dump({"cid": "7000099"}, open(f"{self.t}/mrm-bot/s2/moved_TST1234.json", "w")); _, calls, out = self.again(); self.assertEqual(self.adds(calls), ["save"], "the record of another case of the plate")
    def test_finish_is_told_whose_prices_were_looked_at(self):   # review 2026-12-23: for the others a price a person typed was "not the price it was given"
        on = {"MANUAL_PRICES": "on"}; self.go({"ok": True}, self.MAN, env={**on, "APPLYALL": ""}); self.assertEqual(self.priced(), "TST1234")
        self.go({"ok": True}, self.MAN, env=on); self.assertEqual((self.priced(), self.fresh()), ("TST1234", "TST1234"))
        self.go({"ok": True}, env={**on, "APPLYALL": ""}); self.assertEqual(self.priced(), "", "no manual row"); self.go({"ok": True}, self.MAN, env={"APPLYALL": ""}); self.assertEqual(self.priced(), "", "MANUAL_PRICES off")
    def test_the_line_about_the_manual_rows(self):   # review 2026-12-23: "manual []" (the script printed nothing) also stood there for a row that was added once more
        there = ROW + [["Bumper Clips", "15", "10.00", "Necessary", "Bumper Clips", "manual", ""]]; ok = "added 1 of 1 (existing 0)\nVERIFY 2 rows: x"
        def go(added, *rows, **env):
            _, _, out = self.go({"ok": True}, self.MAN, env={"APPLYALL": "", **env}, answers={"addparts.mjs": added, "rows.mjs": [json.dumps(r) for r in rows]}); return [l.strip() for l in out.splitlines() if l.startswith("  manual ")]
        self.assertEqual(go(ok, there), ["manual ['added 1 of 1 (existing 0)']"]); self.assertEqual(go("", there), ["manual ['on the page']"]); self.assertEqual(go("", ROW), ["manual []"])
        self.assertEqual(go(["", "", ok], ROW, ROW, there, MANUAL_PRICES="on"), ["manual ['added 1 of 1 (existing 0)']"], "added once more after the first read")
    # review 2026-12-23: a Save Merimen lost was only written down when the read-back showed it
    def test_what_the_page_does_not_show_after_a_save_is_set_once_more(self):
        go = lambda **answers: self.go({"ok": True}, {"cmt": {"Headlamp": "LH", "Bumper Front": "Lower"}}, env={"APPLYALL": ""}, answers={k + ".mjs": v for k, v in answers.items()}, worker=True)
        keyed = lambda **d: "VERIFYK " + json.dumps({"Headlamp": ["LH"], "Bumper Front": ["Lower"], **{k.replace("_", " "): v for k, v in d.items()}}) + "\nVERIFY x -> y"
        lost = keyed(Headlamp=[""]); n, _, out = go(setcmt=[lost, keyed()]); self.assertEqual(n.count("setcmt.mjs"), 2, out); self.assertNotIn("NOT SET", out)
        self.assertEqual(self.js("s2/cmt_TST1234.json"), {"Headlamp": "LH", "Bumper Front": "Lower"}, "the whole file both times: a plain name alone would also go on the row of another key")
        n, _, out = go(setcmt=lost); self.assertEqual(n.count("setcmt.mjs"), 2, "never a third time"); self.assertEqual([l for l in out.splitlines() if "NOT SET" in l], ["TST1234 APPLY comment NOT SET Headlamp (not on the page after Save)"])
        n, _, out = go(setcmt=["VERIFY NOTLOADED", keyed()]); self.assertEqual(n.count("setcmt.mjs"), 2); self.assertNotIn("not checked", out)
        n, _, out = go(setcmt="NOT SET Headlamp\n" + keyed().replace('"Headlamp": ["LH"], ', "")); self.assertEqual(n.count("setcmt.mjs"), 1, "no such row: another Save finds none either"); self.assertEqual(out.count("comment NOT SET Headlamp"), 1)
        n, _, out = go(fillempty=["filled 3\nempty left 5", "empty left 0"]); self.assertEqual(n.count("fillempty.mjs"), 2); self.assertIn("  fillempty ['empty left 0']", out)
        n, _, out = go(fillempty="empty left 5"); self.assertEqual(n.count("fillempty.mjs"), 2); self.assertIn("  fillempty ['empty left 5']", out)
        paint = "TST1234 VERIFY PDC filled=1 empty=0\nTST1234 PAINT NOT SET (man=x)"
        n, _, out = go(estfill=[paint, "TST1234 VERIFY PDC filled=1 empty=0"]); self.assertEqual(n.count("estfill.mjs"), 2); self.assertNotIn("PAINT NOT SET", out)
        n, _, out = go(estfill=paint); self.assertEqual(n.count("estfill.mjs"), 2); self.assertEqual(out.count("PAINT NOT SET"), 1, out)
    def test_the_owners_own_second_run_adds_the_row_that_is_missing(self):   # addparts.mjs takes the first of a name in its list for the one that stands
        two = [["100", "Door Striker", "8.80", "1", c] for c in ("Front RH", "Rear RH")]; page = lambda *cmts: json.dumps(ROW + [["Door Striker", "1", "8.80", "Bent", "Door Striker", "manual", c] for c in cmts])
        n, _, out = self.go({"ok": True}, {**self.MAN, "manual": two}, env={"APPLYALL": "", "MANUAL_PRICES": "on"}, answers={"rows.mjs": [page("Rear RH"), page("Rear RH", "Front RH")]})
        self.assertEqual(n.count("addparts.mjs"), 1, out); self.assertEqual([m[4] for m in self.js("s2/man_TST1234.json")], ["Rear RH", "Front RH"])
    # review 2026-12-22 (finding B1): a delete done by its exact row is kept for every later run of the same plan
    def test_exact_deletes_are_kept_for_the_next_run(self):
        self.go({"ok": True, "deleted": ["Door Regulator Motor"]}, {"delete": ["Door Regulator Motor", "Roof Rack"]})
        d = self.js("state/deleted_TST1234.json"); self.assertEqual(d["names"], ["Door Regulator Motor"]); self.assertEqual(self.js("s2/applyall_TST1234.json")["deleted"], [])
        self.assertEqual(d["plan"], __import__("hashlib").sha1(open(f"{self.t}/mrm-bot/s2/final_plan_TST1234.json", "rb").read()).hexdigest()[:16])
        self.again(); self.assertEqual(self.js("s2/applyall_TST1234.json")["deleted"], ["Door Regulator Motor"])
    # review 2026-12-23: a press Merimen did not confirm is passed by the worker's second run of the same names (PASS_UNSURE=1), with a note and
    # everything after it; a page that is not there, or a Save that kept nothing, never is
    A, B = "10@11111AAA", "10@22222BBB"
    PARTS = {"CP": [A, B], "N": ["Bumper Front"], "cmt": {}, "qty": {}}
    def pressed(self, rows=None, env=None, **answers):
        cat = [[self.A, "LT0001 [All] Bumper Front (11111AAA)", ""], [self.B, "LT0001 [All] Headlamp LH (22222BBB)", ""]]
        both = [row("Bumper Front"), row("Headlamp LH")]
        return self.go({"ok": True}, self.PARTS, cat=cat, worker=True, env={"APPLYALL": "", **(env or {})},
                       answers={**ticked([self.A, self.B], ["Bumper Front"]), "rows.mjs": json.dumps(both if rows is None else rows), **answers})
    NOTE = "NOTE TST1234 Select Parts was not confirmed twice, the worker went on: check the parts and labour before submitting ("
    def test_a_press_that_was_not_confirmed_twice_is_passed_and_said(self):
        ok = ticked([self.A, self.B], ["Bumper Front"])["tickall.mjs"].replace("at x", "")
        for s, before, cause in (("tickall.mjs", ok, "Apply & Submit after Save did not finish in 30 s (Thatcham parts may not be saved)"), ("tickall.mjs", ok, "Apply & Submit still showing after 5 press(es) (x)"),
                                 ("gonext.mjs", "", "Next did not reach the estimate page in 30 s (still on Select Parts after Save & Edit Estimates)"), ("gonext.mjs", "", "Apply & Submit did not finish in 30 s (x)")):
            with self.subTest(cause=cause):
                n, _, out = self.pressed(**{s: f"{before}STOP: {cause}"}); self.assertEqual(n[-1], s, out); self.assertIn(f"\nTST1234 STOP: {cause}\n", "\n" + out); self.assertFalse(self.ran_on())
                n, _, out = self.pressed(env={"PASS_UNSURE": "1"}, **{s: f"{before}STOP: {cause}"})
                self.assertEqual(n, ["tickall.mjs", "selcheck.mjs", "gonext.mjs", "rows.mjs", "estfill.mjs", "fillempty.mjs", "rows.mjs"], out); self.assertTrue(self.ran_on())
                self.assertEqual([l for l in out.splitlines() if "NOTE " in l], [f"{self.NOTE}{cause})"]); self.assertNotRegex(out, "(?m)^TST1234 STOP")
    def test_what_was_not_there_is_never_passed(self):
        for s, cause in (("tickall.mjs", "Select Parts has no Save button (the ticks were not saved)"), ("tickall.mjs", "tickall.mjs failed: page closed"), ("gonext.mjs", "Select Parts has no Next button (page not loaded)"), ("gonext.mjs", "gonext.mjs failed: page closed")):
            with self.subTest(cause=cause): n, _, out = self.pressed(env={"PASS_UNSURE": "1"}, **{s: f"STOP: {cause}"}); self.assertEqual(n[-1], s); self.assertIn(f"TST1234 STOP: {cause}", out); self.assertNotIn("NOTE", out); self.assertFalse(self.ran_on())
        n, _, out = self.pressed(env={"PASS_UNSURE": "1"}, **{"selcheck.mjs": ""}); self.assertIn("TST1234 STOP: selcheck.mjs gave no result", out); self.assertFalse(self.ran_on())
    def test_a_passed_next_needs_the_parts_on_the_estimate(self):
        go = lambda *rows, **env: self.pressed(env=env, **{"gonext.mjs": "STOP: Next did not reach the estimate page in 30 s (x)", "rows.mjs": [r if r == "" else json.dumps(r) for r in rows]})
        gone = "TST1234 STOP: none of the ticked parts is on the estimate (Next did not go through)"
        for none in ([], [row("Bumper Clips", "manual")], [row("Grille")], ""):   # "" = nobody can read them: nothing shows then that the press went through
            with self.subTest(none=none): n, _, out = go(none, PASS_UNSURE="1"); self.assertIn(gone, out); self.assertNotIn("estfill.mjs", n); self.assertFalse(self.ran_on())
        n, _, out = go([row("Bumper Clips", "manual")], [row("Bumper Front"), row("Headlamp LH")], PASS_UNSURE="1"); self.assertEqual(n.count("gonext.mjs"), 2, "Next once more"); self.assertNotIn(gone, out); self.assertTrue(self.ran_on())
        n, _, out = go([row("Bumper Front")], PASS_UNSURE="1"); self.assertNotIn(gone, out); self.assertTrue(self.ran_on(), "one part that did not land is a note of the worker, no stop")
        n, _, out = self.pressed(env={"PASS_UNSURE": "1"}, **{"rows.mjs": ""}); self.assertNotIn(gone, out); self.assertTrue(self.ran_on(), "Next was confirmed: rows that cannot be read prove nothing")
    # review 2026-12-23: only a run after a press that was passed looked at the rows after Next; any other finished an estimate without its parts
    def test_every_run_looks_whether_the_ticked_parts_have_their_rows(self):
        A, B = row("Bumper Front"), row("Headlamp LH"); gone = "TST1234 STOP: none of the ticked parts is on the estimate (Next did not go through)"; note = "NOTE TST1234 ticked on Select Parts, but not on the estimate after Next was pressed once more: "
        go = lambda *rows: self.pressed(**{"rows.mjs": [json.dumps(r) for r in rows]})
        for none in ([], [row("Bumper Clips", "manual")]):
            with self.subTest(none=none): n, _, out = go(none); self.assertEqual(n, ["tickall.mjs", "selcheck.mjs", "gonext.mjs", "rows.mjs"] + ["gonext.mjs", "rows.mjs"], out); self.assertIn(gone, out); self.assertFalse(self.ran_on())
        n, _, out = go([A], [A, B]); self.assertEqual(n.count("gonext.mjs"), 2, "Next once more"); self.assertNotIn("NOTE", out); self.assertNotIn("STOP", out); self.assertTrue(self.ran_on())
        n, _, out = go([A]); self.assertEqual(n.count("gonext.mjs"), 2, "never a third time"); self.assertIn(note + '["Headlamp LH"]', out); self.assertTrue(self.ran_on())
        n, _, out = go([row("Grille"), row("Roof Panel")]); self.assertIn(note + '["Bumper Front", "Headlamp LH"]', out); self.assertTrue(self.ran_on(), "rows of parts are there: the page may write the names another way")
        n, _, out = go([A, B]); self.assertEqual(n.count("gonext.mjs"), 1); self.assertNotIn("NOTE", out)
    def test_an_estimate_without_a_row_at_the_end_is_not_done(self):
        both = [row("Bumper Front"), row("Headlamp LH")]; line = "TST1234 ESTIMATE DETAILS NOT SET: "; go = lambda last, **env: self.pressed(env=env, **{"rows.mjs": [json.dumps(both), last]})[2]
        self.assertTrue(go("[]").endswith(line + "the estimate shows no row\n")); self.assertTrue(self.ran_on()); self.assertTrue(go("").endswith(line + "the rows of the estimate could not be read\n"))
        self.assertNotIn(line, go("", ROWS_AT_THE_END=json.dumps(both))); self.assertNotIn(line, go(json.dumps(both)))   # checkall.py could read them
        _, _, out = self.go({"ok": True}, {"cmt": {}, "qty": {}}, env={"APPLYALL": ""}, answers={"rows.mjs": "[]"}); self.assertNotIn(line, out, "a plan without a part or a manual row")
    def test_a_long_cause_never_cuts_the_note(self):
        _, _, out = self.pressed(env={"PASS_UNSURE": "1"}, **{"gonext.mjs": "STOP: Apply & Submit did not finish in 30 s (" + "x" * 500 + ")"})
        note = [l for l in out.splitlines() if l.startswith("NOTE ")]; self.assertEqual(len(note), 1); self.assertTrue(note[0].startswith(self.NOTE + "Apply & Submit did not finish")); self.assertLessEqual(len(note[0]), 390)
    def test_the_second_run_never_uses_the_one_tab_way(self):   # applyall.mjs confirms or stops: it cannot pass
        n, _, out = self.go({"ok": True}, env={"PASS_UNSURE": "1"}); self.assertEqual(n, CHAIN, out)
    def test_a_model_without_a_catalogue_has_no_part_box_and_is_loaded(self):   # selcat2.mjs writes an empty catalogue only for a page that is there; its case stopped here in every try
        plan = {"CM": ["Paint Material"], "N": ["Bumper Front"], "manual": [["40", "Bumper Clips", "2.50", "15", ""]], "cmt": {}, "qty": {}}
        page = lambda **sel: {"selcheck.mjs": json.dumps({"sel": {**SEL, "CP": [], "CM": ["Paint Material"], **sel}, "miss": [], "gone": [], "n": 0})}
        n, _, out = self.go({"ok": True}, plan, cat=[], env={"APPLYALL": ""}, answers=page()); self.assertNotIn("STOP", out); self.assertIn("addparts.mjs", n); self.assertTrue(self.ran_on())
        _, _, out = self.go({"ok": True}, plan, cat=[], env={"APPLYALL": ""}, answers=page(CL=[], CM=[])); self.assertIn("STOP: Select Parts Save did not keep the ticks", out)
        _, _, out = self.go({"ok": True}, plan, cat=self.CAT, env={"APPLYALL": ""}, answers=page()); self.assertIn("STOP: Select Parts did not load (no part boxes on the page after Save)", out)
    def test_anything_else_is_the_whole_old_chain(self):
        for why in (["no rows after save"], ["qty not saved: Bumper Clips", "manual row not saved: Bumper Clips"], ["error: page closed"], []):
            with self.subTest(why=why): n, _, out = self.go({"why": why}); self.assertEqual(n, TWO + CHAIN, out)
        n, _, out = self.go(None); self.assertEqual(n, TWO[:1] + CHAIN, out)   # no RESULT line at all: the second stage never starts
    def test_spaces_in_a_manual_name_are_tidied_for_both_ways(self):   # "Bumper  Clips " was not found among the rows and was added again
        self.go({"why": ["no rows after save"]}, {"manual": [["40", "Bumper  Clips ", "2.50", "4", "Lower"]],
                 "cmt": {"Bumper  Clips ": "Upper", "Headlamp": "LH"}, "qty": {"Bumper  Clips #2": "4"}})
        d = self.js("s2/applyall_TST1234.json"); self.assertEqual(d["cmt"], {"Bumper Clips": "Upper", "Headlamp": "LH"}); self.assertEqual(d["qty"], {"Bumper Clips#2": "4"})
        self.assertEqual(self.js("s2/cmt_TST1234.json"), {"Bumper Clips#1": "Upper", "Bumper Clips#2": "Lower", "Headlamp": "LH"})
        self.assertEqual(d["manual"][0][1], "Bumper Clips"); self.assertEqual(self.js("s2/man_TST1234.json")[0][1], "Bumper Clips")
    def test_null_in_the_plan_file_is_empty(self):   # review 2026-12-22 (M8): the run broke, the same way in every try
        nothing = dict.fromkeys(("N", "R", "CM", "manual", "delete", "qty", "cmt")); cat = [["10@1", "Bumper Front Sensor (1)", ""]]   # a sensor row gets its quantity
        for env in ({}, {"APPLYALL": ""}, {"APPLYALL": "", "MANUAL_PRICES": "on"}):
            with self.subTest(env=env):
                _, _, out = self.go({"ok": True}, {**nothing, "CP": ["10@1"]}, env=env, cat=cat); self.assertIn("sensor Bumper Front Sensor qty 2", out)
                self.assertEqual(self.js("s2/apply_TST1234.json"), {"CP": ["10@1"], "N": [], "R": [], "CM": []})
    def test_old_chain_does_not_overwrite_the_applyall_log(self):
        self.go({"why": ["no rows after save"]}, head="added 3")
        log = lambda f: open(f"{self.t}/mrm-bot/s2/{f}_TST1234.log").read()
        self.assertIn("no rows after save", log("applyall_det")); self.assertIn("RESULT", log("applyall_sel")); self.assertEqual(log("apply"), "at x\nticked 1|1|0|0")
    def test_applyall_notes_are_shown(self):
        L = ['repair pass: {"qty":["Bumper Clips"]}', "comment from the row bracket Headlamp -> LH", "manual copy price Bumper Clips 2.50", "paint did not stick: man=x -> once more",
             "details: prices still filling after 5 s"]
        _, _, out = self.go({"ok": True}, head="\n".join(L + ["TST1234 details saved 9.1s"]))
        for l in L: self.assertIn(l, out)

# owner 2026-12-22 ("it all should be automatic, should never stop and ask user"): the photo names changed after the parts were ticked, the
# plan was made again (replan.py; what it decides row by row is in test_replan.py)
BUM, LAMP = "10@11111AAA", "10@22222BBB"
CATALOGUE = [[BUM, "LT0001 [All] Bumper Front (11111AAA)", ""], [LAMP, "LT0001 [All] Headlamp Assembly LH (22222BBB)", ""]]
row = lambda name, kind="catalogue", qty="1", cmt="": [name, qty, "100", "Dented", name, kind, cmt]
OLD = {"CP": [BUM, LAMP], "N": ["Bumper Front"], "R": [], "manual": [["10", "Bumper Clips", "1", "15", ""]], "qty": {"Headlamp Assembly LH": "2"}, "cmt": {}}
NEW = {"CP": [LAMP], "N": ["Headlamp Assembly LH"], "R": [], "manual": [["10", "Number Plate Holder", "5", "1", ""]]}
def ticked(cp, n, was=(), wasn=(), off=""):
    """what tickall.mjs and selcheck.mjs print when these are ticked in the end"""
    before = json.dumps({"CP": list(was), "N": list(wasn), "R": [], "CM": []})
    return {"tickall.mjs": f"ticked {len(cp)}|1|0|0\nbefore {before}\n{off}at x",
            "selcheck.mjs": json.dumps({"sel": {**SEL, "CP": [f"x ({v})" for v in cp], "CL": list(n)}, "miss": [], "gone": [], "n": 5, "cp": list(cp)})}
ALL = [row("Bumper Front"), row("Headlamp Assembly LH", qty="2"), row("Bumper Clips", "manual", "15"), row("Roof Rack", "manual")]
CLEAN = [row("Headlamp Assembly LH"), row("Number Plate Holder", "manual"), row("Roof Rack", "manual")]

class ChangedNames(Case):
    def first(self, plan=OLD, **kw):
        """the first run: nothing was ticked before it, Thatcham added N Fender Front LH; a person added the Roof Rack row afterwards"""
        n, _, out = self.go({"ok": True}, plan, worker=True, **{"cat": CATALOGUE, "env": {"APPLYALL": ""}, "answers": {**ticked([BUM, LAMP], ["Bumper Front", "Fender Front LH"]), "rows.mjs": json.dumps(ALL)}, **kw})
        self.assertNotIn("TAKEN OFF", out); return self.rec()
    def rec(self): return json.load(open(f"{self.t}/batch/ticked_TST1234.json"))
    def second(self, rows, **answers):
        """the plan was made again (NEW), rows.mjs answers these one after the other"""
        return self.then(NEW, {**ticked([LAMP], ["Headlamp Assembly LH"], [BUM, LAMP], ["Bumper Front", "Fender Front LH"], "off 1|2|0|0\n"), "rows.mjs": [r if r == "" else json.dumps(r) for r in rows], **answers})

    def test_the_first_run_writes_down_what_it_brought_in(self):
        r = self.first(); self.assertEqual((r["plan"], r["added"]), ({"CP": [BUM, LAMP], "N": ["Bumper Front"], "R": [], "CM": []}, {"CP": [], "N": ["Fender Front LH"], "R": [], "CM": []}))
        self.assertEqual((r["others"]["CP"], r["manual"], r["qty"]), ([], OLD["manual"], OLD["qty"])); self.assertNotIn("OFF", self.js("s2/apply_TST1234.json"))
        n, _, out = self.again(); self.assertNotIn("delrow.mjs", n); self.assertNotIn("TAKEN OFF", out); self.assertEqual(self.rec(), r, "the same plan again: nothing comes off")
        self.assertNotIn("OFF", self.js("s2/apply_TST1234.json"), "not even what Thatcham added")

    def test_only_what_the_earlier_names_needed_comes_off(self):
        self.first(); n, calls, out = self.second([ALL[1:], CLEAN[:1] + ALL[2:], CLEAN[:1] + ALL[3:], CLEAN])   # Next took the bumper's row away, its clips stayed
        self.assertEqual(self.js("s2/apply_TST1234.json"), {"CP": [LAMP], "N": NEW["N"], "R": [], "CM": [], "OFF": {"CP": [BUM], "N": ["Bumper Front", "Fender Front LH"], "R": [], "CM": []}})
        self.assertEqual(n, ["tickall.mjs", "selcheck.mjs", "gonext.mjs", "rows.mjs", "setqty.mjs", "rows.mjs", "delrow.mjs", "rows.mjs", "addparts.mjs", "estfill.mjs", "fillempty.mjs", "rows.mjs"], out)
        by = {c[0]: c for c in calls}; self.assertEqual(json.loads(by["setqty.mjs"][4]), {"Headlamp Assembly LH#1": "1"}); self.assertEqual(by["delrow.mjs"][4], "=Bumper Clips#1")
        self.assertIn("TST1234 TAKEN OFF (only the earlier photo names needed it): Bumper Front, Bumper Clips", out); self.assertNotIn("NOT TAKEN OFF", out); self.assertNotIn("STOP", out)
        r = self.rec(); self.assertEqual(r["plan"], {"CP": [LAMP], "N": ["Headlamp Assembly LH"], "R": [], "CM": []}); self.assertEqual((r["manual"], r["qty"], r["added"]["N"]), (NEW["manual"], {}, []))

    # review 2026-12-23: Select Parts writes "[inner] Name", the row "Name [inner]"; without the bracket no such part was ever found on the estimate
    def test_a_part_with_a_bracket_is_found_on_the_estimate(self):
        INN = "70@44444DDD"; cat = CATALOGUE + [["70@33333CCC", "LT0071 [outer] Lamp Assembly Rear RH (tts) (33333CCC)", ""], [INN, "LT0071 [Inner - at Tailgate] - as above - (44444DDD)", ""]]
        name = "Lamp Assembly Rear RH (tts) [Inner - at Tailgate]"; page = lambda *names: [[n[:45], "1", "100", "Dented", n, "catalogue", ""] for n in names]; now = lambda *cp: ticked(cp, NEW["N"], [BUM, LAMP, INN], NEW["N"])
        self.first({**OLD, "CP": [BUM, LAMP, INN]}, cat=cat, answers={**ticked([BUM, LAMP, INN], OLD["N"]), "rows.mjs": json.dumps(page("Bumper Front", "Headlamp Assembly LH", name) + ALL[2:])})
        n, _, out = self.then({**NEW, "manual": [], "CP": [LAMP, INN]}, {**now(LAMP, INN), "rows.mjs": json.dumps(page("Headlamp Assembly LH", name))}); self.assertEqual(n.count("gonext.mjs"), 1, "it is there: " + out); self.assertNotIn("delrow.mjs", n)
        n, calls, out = self.then({**NEW, "manual": []}, {**now(LAMP), "rows.mjs": [json.dumps(page("Headlamp Assembly LH", name)), json.dumps(page("Headlamp Assembly LH"))]})
        self.assertEqual([c[4] for c in calls if c[0] == "delrow.mjs"], [f"={name}#1"], out); self.assertIn(f"TAKEN OFF (only the earlier photo names needed it): {name}", out)

    def test_a_row_that_stays_is_deleted_once_more_then_said(self):
        self.first(); stuck = CLEAN[:1] + ALL[2:]
        n, _, out = self.second([ALL[1:], stuck, stuck, CLEAN]); self.assertEqual(n.count("delrow.mjs"), 2, out); self.assertNotIn("NOT TAKEN OFF", out)
        self.first(); n, _, out = self.second([ALL[1:], stuck, stuck, stuck]); self.assertEqual(n.count("delrow.mjs"), 2)
        self.assertIn('TST1234 NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting): ["Bumper Clips"]', out)
        self.assertIn("TAKEN OFF (only the earlier photo names needed it): Bumper Front\n", out); self.assertEqual(n[-4:], ["addparts.mjs", "estfill.mjs", "fillempty.mjs", "rows.mjs"], "the case goes on")
        self.assertEqual(self.rec()["manual"], OLD["manual"] + NEW["manual"], "the record keeps both, so the next run takes it off")
        n, _, out = self.second([stuck + CLEAN[1:2], CLEAN]); self.assertEqual(n.count("delrow.mjs"), 1); self.assertNotIn("NOT TAKEN OFF", out); self.assertEqual(self.rec()["manual"], NEW["manual"])

    def test_rows_that_cannot_be_read_prove_nothing(self):
        self.first(); n, _, out = self.second([ALL[1:], CLEAN[:1] + ALL[2:], ""]); self.assertEqual(n.count("delrow.mjs"), 1)
        self.assertIn('NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting): ["Bumper Front", "Bumper Clips", "(rows unreadable after the delete)"]', out)
        self.assertEqual(self.rec()["manual"], OLD["manual"] + NEW["manual"])

    # review 2026-12-23: with ticks from before this run on the page a lost Save never showed as "nothing is ticked": the new parts became manual rows
    # (billed twice when the Save landed later), the new labour was never saved, and the case finished
    def test_a_save_that_kept_none_of_the_new_ticks(self):
        C, D = "20@33333CCC", "20@44444DDD"; cat = CATALOGUE + [[C, "LT0002 [All] Fender Front LH (33333CCC)", ""], [D, "LT0003 [All] Grille (44444DDD)", ""]]
        new = {**NEW, "CP": [C, D], "N": ["Fender Front RH"], "manual": []}; done = [row("Fender Front LH"), row("Grille")]
        def page(cp, n, was=(BUM, LAMP), wasn=("Bumper Front",), plan=new):   # what the two scripts print with these ticked after the Save
            t = ticked(cp, n, was, wasn); s = json.loads(t["selcheck.mjs"]); s["miss"] = [f"CP {v}" for v in plan["CP"] if v not in cp] + [f"N {l}" for l in plan["N"] if l not in n]
            return t["tickall.mjs"].replace(f"ticked {len(cp)}|", f"ticked {len(plan['CP'])}|"), json.dumps(s)
        def go(*pages, plan=new, env=None):
            self.first(cat=cat); self.env.update(env or {}); return self.then(plan, {"tickall.mjs": [p[0] for p in pages], "selcheck.mjs": [p[1] for p in pages], "rows.mjs": json.dumps(done)})
        lost, landed = page([BUM, LAMP], ["Bumper Front"]), page([C, D], new["N"]); stop = "TST1234 STOP: Select Parts kept none of the new ticks (2 new part(s) not ticked after two Saves)"
        n, _, out = go(lost, landed); self.assertEqual(n[:5], ["tickall.mjs", "selcheck.mjs", "tickall.mjs", "selcheck.mjs", "gonext.mjs"], out); self.assertNotIn("STOP", out); self.assertNotIn("AUTO MANUAL", out)
        self.assertEqual(self.js("s2/apply2_TST1234.json"), {"CP": [C, D], "N": new["N"], "R": [], "CM": [], "OFF": {"CP": [BUM, LAMP], "N": ["Bumper Front", "Fender Front LH"], "R": [], "CM": []}}, "the labour too: none of it is there")
        n, _, out = go(lost); self.assertEqual(n, ["tickall.mjs", "selcheck.mjs"] * 2, out); self.assertIn(stop, out); self.assertFalse(self.ran_on()); self.assertEqual(self.rec()["plan"]["CP"], [BUM, LAMP, C, D], "the record keeps both plans")
        n, _, out = go(lost, env={"PASS_UNSURE": "1"}); self.assertNotIn(stop, out); self.assertIn(f"{ApplyPlan.NOTE}Select Parts kept none of the new ticks (", out); self.assertTrue(self.ran_on())
        self.assertIn('AUTO MANUAL ROWS (not kept on / not on Select Parts): ["CP 20@33333CCC", "CP 20@44444DDD"] -> ["Fender Front LH", "Grille"]', out, "Merimen never keeps them: the worker's second run goes on")
        # one box alone may be one Merimen never keeps: a manual row at once, and its labour is not clicked a second time
        more = {**OLD, "CP": [BUM, LAMP, C]}; n, _, out = go(page([BUM, LAMP], OLD["N"], plan=more), plan=more); self.assertNotIn("STOP", out); self.assertEqual(self.js("s2/apply2_TST1234.json"), {"CP": [C], "N": [], "R": [], "CM": []}); self.assertIn('-> ["Fender Front LH"]', out)
        # something of it is there: that Save landed
        n, _, out = go(page([LAMP], new["N"])); self.assertNotIn("STOP", out); self.assertEqual(self.js("s2/apply2_TST1234.json")["N"], [])
    def test_a_save_that_kept_nothing_beside_somebody_elses_labour_is_never_passed(self):   # no part was ticked: as an empty page, a slow Save would bill parts that are manual rows by then
        sel = ticked([], ["Roof Panel"], [], ["Roof Panel"]); s = {**json.loads(sel["selcheck.mjs"]), "miss": [f"CP {v}" for v in OLD["CP"]] + ["N Bumper Front"]}
        for env in ({}, {"PASS_UNSURE": "1"}):
            n, _, out = self.go({"ok": True}, OLD, worker=True, cat=CATALOGUE, env={"APPLYALL": "", **env}, answers={"tickall.mjs": sel["tickall.mjs"].replace("ticked 0|", "ticked 2|"), "selcheck.mjs": json.dumps(s), "rows.mjs": json.dumps(ALL)})
            self.assertIn("TST1234 STOP: Select Parts Save did not keep the ticks (2 new part(s) not ticked after two Saves)", out); self.assertEqual(n, ["tickall.mjs", "selcheck.mjs"] * 2); self.assertFalse(self.ran_on())

    def test_a_save_that_did_not_go_through_leaves_both_plans_in_the_record(self):
        self.first(); n, _, out = self.second([ALL], **{"tickall.mjs": "STOP: Save not confirmed"}); self.assertEqual(n, ["tickall.mjs"], out)
        self.assertEqual(self.rec()["plan"]["CP"], [BUM, LAMP]); self.assertEqual(self.rec()["manual"], OLD["manual"] + NEW["manual"])
        _, _, out = self.second([ALL[1:], CLEAN[:1] + ALL[2:], CLEAN[:1] + ALL[3:], CLEAN]); self.assertEqual(self.js("s2/apply_TST1234.json")["OFF"]["CP"], [BUM])
        self.assertIn("TAKEN OFF", out); self.assertEqual(self.rec()["plan"]["CP"], [LAMP])

    def test_a_run_that_stops_half_way_keeps_what_it_saw(self):
        """before Next: what Thatcham added; right after the tick: what somebody else had ticked by then"""
        self.first(); two = {**ticked([LAMP], ["Headlamp Assembly LH", "Roof Panel"], [BUM, LAMP]), "gonext.mjs": "STOP: Next did not load"}
        n, _, out = self.second([ALL], **two); self.assertEqual(n, ["tickall.mjs", "selcheck.mjs", "gonext.mjs"], out)
        self.assertEqual(self.rec()["added"]["N"], ["Fender Front LH", "Roof Panel"]); self.assertEqual(self.rec()["others"]["CP"], [])
        self.first(); self.second([ALL], **{"tickall.mjs": 'before {"CP": ["99@1"], "N": ["Bumper Front"]}\nSTOP: Save not confirmed'}); self.assertEqual(self.rec()["others"], {"CP": ["99@1"], "N": [], "R": [], "CM": []})

    def test_a_tick_that_stays_is_taken_off_once_more_then_said(self):
        self.first(); on = lambda *a: ticked(*a)["selcheck.mjs"]; both = on([BUM, LAMP], ["Bumper Front", "Headlamp Assembly LH"])
        n, _, out = self.second([ALL[1:], CLEAN[:1] + ALL[2:], CLEAN[:1] + ALL[3:], CLEAN], **{"selcheck.mjs": [both, on([LAMP], ["Headlamp Assembly LH"])]})
        self.assertEqual(self.js("s2/untick_TST1234.json"), {"CP": [], "N": [], "R": [], "CM": [], "UN": [], "OFF": {"CP": [BUM], "N": ["Bumper Front"], "R": [], "CM": []}})
        self.assertEqual(n[:5], ["tickall.mjs", "selcheck.mjs", "tickall.mjs", "selcheck.mjs", "gonext.mjs"], out); self.assertNotIn("NOT TAKEN OFF", out)
        self.first(); n, _, out = self.second([ALL, ALL, ALL[:2] + ALL[3:]], **{"selcheck.mjs": both}); self.assertEqual(n.count("tickall.mjs"), 2, "once more, never a third time")
        self.assertIn('TST1234 NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting): ["Bumper Front", "N Bumper Front"]', out)
        self.assertIn("TAKEN OFF (only the earlier photo names needed it): Bumper Clips\n", out); self.assertEqual(self.rec()["plan"]["CP"], [BUM, LAMP], "the record keeps both")

    # playbook 07: a manual row carries its own comment, and addparts.mjs looks at the names only
    REAR, FRONT = ["100", "Door Striker", "8.80", "1", "Rear RH"], ["100", "Door Striker", "8.80", "1", "Front RH"]
    def test_a_second_row_of_a_name_is_added_beside_the_one_that_stands(self):
        P = {**OLD, "manual": [self.FRONT, self.REAR], "qty": {}}; self.first(P, answers={**ticked([BUM, LAMP], ["Bumper Front"]), "rows.mjs": json.dumps(ALL[:2])})
        for one in (self.REAR, self.FRONT):   # the run was put back after it had added one of the two
            _, _, out = self.then(P, {**ticked([BUM, LAMP], ["Bumper Front"], [BUM, LAMP], ["Bumper Front"]), "rows.mjs": json.dumps(ALL[:2] + [row("Door Striker", "manual", cmt=one[4])])})
            self.assertEqual([m[4] for m in self.js("s2/man_TST1234.json")], [one[4], "Front RH" if one is self.REAR else "Rear RH"], out)
    def test_a_row_of_the_same_name_with_another_comment_is_replaced(self):
        A, B = ({**NEW, "manual": [m]} for m in (self.FRONT, self.REAR)); page = lambda m: json.dumps(CLEAN[:1] + ([row("Door Striker", "manual", cmt=m[4])] if m else []))
        now = ticked([LAMP], NEW["N"], [LAMP], NEW["N"])
        for stop in ({}, {"gonext.mjs": "STOP: Next did not load"}):   # also when the run in between was cut off before the row was changed
            with self.subTest(stop=stop):
                self.first(A, answers={**ticked([LAMP], NEW["N"]), "rows.mjs": page(self.FRONT)})
                if stop: self.then(B, {**now, **stop})
                n, calls, out = self.then(B, {**now, "gonext.mjs": "at x", "rows.mjs": [page(self.FRONT), page(None), page(self.REAR)]})
                self.assertEqual({c[0]: c for c in calls}["delrow.mjs"][4], "=Door Striker#1", out); self.assertEqual([m[4] for m in self.js("s2/man_TST1234.json")], ["Rear RH"])
                self.assertLess(n.index("delrow.mjs"), n.index("addparts.mjs")); self.assertEqual([m[4] for m in self.rec()["manual"]], ["Rear RH"])

    # review 2026-12-23: addparts.mjs goes by the name only: it took the row that is left for the new plan's, and that one was never added
    def test_a_row_a_person_changed_is_not_taken_for_the_new_plans_row(self):
        A, B = ({**NEW, "manual": [m]} for m in (self.FRONT, self.REAR)); now = ticked([LAMP], NEW["N"], [LAMP], NEW["N"]); mine = row("Door Striker", "manual", qty="3", cmt="Front RH")
        for prices in ("off", "on"):   # on: looked at again at the end, and the row that is still not there is asked for once more
            self.first(A, env={"APPLYALL": "", "MANUAL_PRICES": prices}, answers={**ticked([LAMP], NEW["N"]), "rows.mjs": json.dumps(CLEAN[:1] + [row("Door Striker", "manual", cmt="Front RH")])})
            n, _, out = self.then(B, {**now, "rows.mjs": json.dumps(CLEAN[:1] + [mine])}); self.assertNotIn("delrow.mjs", n); self.assertIn('NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting): ["Door Striker"]', out)
            self.assertEqual([[m[1], *m[3:]] for m in self.js("s2/man_TST1234.json")], [["Door Striker", "3", "Front RH"], ["Door Striker", "1", "Rear RH"]], "the one that stands comes first"); self.assertEqual(n.count("addparts.mjs"), 2 if prices == "on" else 1)
    def test_a_row_a_person_changed_is_known_after_a_run_that_had_no_reason_to_touch_it(self):   # review 2026-12-23: that run read it as its own, and the next changed names deleted it
        self.first(); mine = ALL[:2] + [row("Bumper Clips", "manual", "20")] + ALL[3:]; now = ticked([BUM, LAMP], OLD["N"], [BUM, LAMP], OLD["N"])
        _, _, out = self.then(OLD, {**now, "rows.mjs": json.dumps(mine)}); self.assertEqual(self.rec()["typed"]["rows"], [["Bumper Clips", "20", ""]], out)
        n, calls, out = self.second([mine[1:], [CLEAN[0], *mine[2:]]]); self.assertNotIn("delrow.mjs", n, out); self.assertIn('check before submitting): ["Bumper Clips"]', out)
        self.first(); self.then(OLD, {**now, "rows.mjs": json.dumps(mine), "estfill.mjs": 75}, code=75); self.assertEqual(self.rec()["typed"]["rows"], [["Bumper Clips", "20", ""]], "also when that run is cut off")

    def test_a_price_a_person_typed_goes_with_the_row_that_is_added_again(self):   # review 2026-12-22 (M6)
        A, B = ({**NEW, "manual": [m]} for m in (self.FRONT, self.REAR)); now = ticked([LAMP], NEW["N"], [LAMP], NEW["N"]); f = lambda *a: self.js("s2/man_TST1234.json")
        page = lambda cmt, price: [CLEAN[0], [*(m := row("Door Striker", "manual", cmt=cmt))[:2], price, *m[3:]]]
        self.first(A, env={"APPLYALL": "", "MANUAL_PRICES": "on"}, answers={**ticked([LAMP], NEW["N"]), "rows.mjs": json.dumps(page("Front RH", "0.00"))}); self.assertEqual(f()[0][2], "0.00")
        manual_prices.settle(f"{self.t}/batch", "TST1234", page("Front RH", "0.00"), out=lambda l: None)   # finish.py's look at the end of that run
        n, _, out = self.then(B, {**now, "rows.mjs": [json.dumps(r) for r in (page("Front RH", "95.00"), CLEAN[:1], page("Rear RH", "95.00"))]})
        self.assertIn("delrow.mjs", n, out); self.assertEqual(f(), [["100", "Door Striker", "95.00", "1", "Rear RH"]]); self.assertNotIn("PRICE NOT SET", out)

    def test_what_a_person_typed_is_not_written_over(self):
        P = {**OLD, "cmt": {"Bumper Front": "Lower"}}; mine = [row("Bumper Front", cmt="Lower"), *ALL[1:]]; self.first(P, answers={**ticked([BUM, LAMP], ["Bumper Front"]), "rows.mjs": json.dumps(mine)})
        now = ticked([BUM, LAMP], ["Bumper Front"], [BUM, LAMP], ["Bumper Front"])
        n, calls, out = self.then(P, {**now, "rows.mjs": json.dumps(mine)}); self.assertEqual((n.count("setqty.mjs"), n.count("setcmt.mjs")), (1, 1), out); self.assertNotIn("a person typed", out)
        typed = [row("Bumper Front", cmt="Lower, cracked"), row("Headlamp Assembly LH", qty="5"), *ALL[2:]]
        n, _, out = self.then(P, {**now, "rows.mjs": json.dumps(typed)}); self.assertEqual((n.count("setqty.mjs"), n.count("setcmt.mjs")), (0, 0), out)
        said = ('TST1234 kept the quantity a person typed: ["Headlamp Assembly LH 5"]', 'TST1234 kept the comment a person typed: ["Bumper Front Lower, cracked"]')
        for l in said: self.assertIn(l, out)
        self.assertEqual(self.js("state/rows_TST1234_now.json"), typed, "and that is how the worker read the rows at the end")
        for _ in range(2):   # review 2026-12-23: the run after that one took them for its own and wrote its values
            n, _, out = self.again(); self.assertEqual((n.count("setqty.mjs"), n.count("setcmt.mjs")), (0, 0), out)
            for l in said: self.assertIn(l, out)

    # review 2026-12-23: "NOT TAKEN OFF" left both plans in the record, and the same plan once more took off what Thatcham had added for it
    def test_a_row_a_person_changed_is_left_in_every_later_run_and_nothing_else_comes_off(self):
        self.first(); mine = row("Bumper Clips", "manual", "20"); left = CLEAN[:1] + [mine] + CLEAN[1:]
        named = 'TST1234 NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting): ["Bumper Clips"]'
        n, _, out = self.second([ALL[1:2] + [mine] + ALL[3:], CLEAN[:1] + [mine] + ALL[3:], left], **{"selcheck.mjs": ticked([LAMP], ["Headlamp Assembly LH", "Fender Front LH"])["selcheck.mjs"]})
        self.assertNotIn("delrow.mjs", n, out); self.assertIn(named, out)
        r = self.rec(); self.assertEqual((r["plan"]["CP"], r["added"]["N"], r["manual"]), ([LAMP], ["Fender Front LH"], OLD["manual"] + NEW["manual"]))
        now = ticked([LAMP], ["Headlamp Assembly LH", "Fender Front LH"], [LAMP], ["Headlamp Assembly LH", "Fender Front LH"])
        for _ in range(2):
            n, _, out = self.then(NEW, {**now, "rows.mjs": json.dumps(left)}); self.assertNotIn("delrow.mjs", n, out); self.assertIn(named, out)
            self.assertNotIn("OFF", self.js("s2/apply_TST1234.json")); self.assertEqual(self.rec(), r)

    def test_the_row_of_a_part_thatcham_added_goes_with_it(self):   # review 2026-12-23: N on "Door Mirror RH (tts)" ticks the mirror itself
        MIR = "50@33333CCC"; cat = CATALOGUE + [[MIR, "LT0001 [All] Door Mirror RH (33333CCC)", ""]]; mir = row("Door Mirror RH")
        go = lambda *rows, **k: (self.first(answers={**ticked([BUM, LAMP, MIR], ["Bumper Front"]), "rows.mjs": json.dumps(ALL + [mir])}), json.dump({"cat": cat}, open(f"{self.t}/mrm-bot/s2/cat_TST1234.json", "w")),
                                 self.then(NEW, {**ticked(k.get("on", [LAMP]), NEW["N"], [BUM, LAMP, MIR], ["Bumper Front"]), "rows.mjs": [json.dumps(r) for r in rows]}))[-1]
        n, calls, out = go(ALL[1:] + [mir], CLEAN[:1] + ALL[2:] + [mir], CLEAN)
        self.assertEqual({c[0]: c for c in calls}["delrow.mjs"][4], "=Bumper Clips#1|=Door Mirror RH#1", out); self.assertIn("TAKEN OFF (only the earlier photo names needed it): Bumper Front, Door Mirror RH, Bumper Clips\n", out)
        n, calls, out = go(ALL[1:] + [mir], CLEAN[:1] + ALL[2:] + [mir], CLEAN + [mir], on=[LAMP, MIR]); self.assertEqual({c[0]: c for c in calls}["delrow.mjs"][4], "=Bumper Clips#1", "it ticked the mirror again for the new parts: " + out); self.assertNotIn("NOT TAKEN OFF", out)
        _, _, out = go(ALL[1:] + [mir], CLEAN[:1] + ALL[2:] + [mir], CLEAN + [mir]); self.assertIn('check before submitting): ["Door Mirror RH"]', out)

    def test_a_row_that_stood_for_both_sides_is_one_again_when_the_other_side_has_its_own(self):   # review 2026-12-22 (M11)
        A = {**NEW, "manual": [], "qty": {}, "cmt": {}}; B = {**A, "CP": [BUM, LAMP]}
        self.first(A, answers={**ticked([LAMP], NEW["N"]), "rows.mjs": json.dumps(CLEAN[:1])}); f = f"{self.t}/batch/ticked_TST1234.json"
        rec = {**self.rec(), "pairs": {"qty": {"Headlamp Assembly LH#1": "2"}, "cmt": {"Headlamp Assembly LH#1": "Front LH & Front RH"}}}; json.dump(rec, open(f, "w"))   # finish.py wrote it
        pair = row("Headlamp Assembly LH", qty="2", cmt="Front LH & Front RH")
        n, _, out = self.then(A, {**ticked([LAMP], NEW["N"], [LAMP], NEW["N"]), "rows.mjs": json.dumps([pair])}); self.assertNotIn("setqty.mjs", n, "the same plan: " + out); self.assertEqual(self.rec(), rec)
        n, calls, out = self.then(B, {**ticked(B["CP"], NEW["N"], [LAMP], NEW["N"]), "rows.mjs": [json.dumps([row("Bumper Front"), pair]), json.dumps([row("Bumper Front"), CLEAN[0]])]})
        by = {c[0]: c for c in calls}; self.assertEqual(json.loads(by["setqty.mjs"][4]), {"Headlamp Assembly LH#1": "1"}, out); self.assertEqual(self.js("s2/cmt_TST1234.json"), {"Headlamp Assembly LH#1": ""})
        self.assertNotIn("TAKEN OFF", out); self.assertNotIn("delrow.mjs", n); self.assertEqual(self.rec()["pairs"], {})

    def test_a_tick_that_is_set_again_also_takes_the_old_ones_off_again(self):
        self.first(); two = ticked([LAMP], ["Headlamp Assembly LH"]); sc = json.loads(two["selcheck.mjs"])
        self.second([ALL[1:], CLEAN[:1] + ALL[3:], CLEAN], **{"selcheck.mjs": [json.dumps({**sc, "miss": ["CP " + LAMP]}), json.dumps(sc)]})
        self.assertEqual(self.js("s2/apply2_TST1234.json"), {"CP": [LAMP], "N": [], "R": [], "CM": [], "OFF": {"CP": [BUM], "N": ["Bumper Front", "Fender Front LH"], "R": [], "CM": []}})

    def test_a_part_without_a_row_gets_one_more_next(self):   # playbook 08: Select Parts saved a second time can lose a row
        self.first(); n, _, out = self.second([ALL[2:], CLEAN[:1] + ALL[2:], CLEAN[:1] + ALL[3:], CLEAN])
        self.assertEqual(n[:6], ["tickall.mjs", "selcheck.mjs", "gonext.mjs", "rows.mjs", "gonext.mjs", "rows.mjs"], out)
        n, _, out = self.second([CLEAN]); self.assertEqual(n.count("gonext.mjs"), 1)

    def test_what_was_ticked_before_the_worker_stays(self):
        P = {**OLD, "CP": [LAMP]}; self.first(P, answers={**ticked([BUM, LAMP], ["Bumper Front"], [BUM]), "rows.mjs": json.dumps(ALL)})
        r = self.rec(); self.assertEqual((r["plan"]["CP"], r["others"]["CP"]), ([LAMP], [BUM]))
        self.then({**NEW, "CP": [], "N": []}, {**ticked([BUM], [], [BUM, LAMP]), "rows.mjs": json.dumps(CLEAN)}); self.assertEqual(self.js("s2/apply_TST1234.json")["OFF"]["CP"], [LAMP])

    def test_a_new_plan_with_no_part_takes_nothing_off(self):
        r = self.first(); n, _, out = self.then({"CP": [], "N": [], "R": [], "manual": []}, {})
        self.assertIn("TST1234 EMPTY PLAN: the new plan has no part, what the earlier photo names put on the estimate is left there", out)
        self.assertNotIn("delrow.mjs", n); self.assertNotIn("OFF", self.js("s2/apply_TST1234.json")); self.assertEqual(self.rec(), r)
        self.second([ALL[1:], CLEAN[:1] + ALL[2:], CLEAN[:1] + ALL[3:], CLEAN]); self.assertEqual(self.js("s2/apply_TST1234.json")["OFF"]["CP"], [BUM], "a later plan with parts takes it off after all")

    def test_the_owners_own_run_keeps_no_record_and_takes_nothing_off(self):
        self.go({"ok": True}, OLD, cat=CATALOGUE, env={"APPLYALL": ""}, answers={**ticked([BUM, LAMP], ["Bumper Front"]), "rows.mjs": json.dumps(ALL)})
        n, _, out = self.second([ALL]); self.assertNotIn("delrow.mjs", n); self.assertNotIn("OFF", self.js("s2/apply_TST1234.json"))
        self.assertFalse(os.path.exists(f"{self.t}/batch/ticked_TST1234.json"))

    def test_with_applyall_on_the_changed_names_go_the_way_of_the_old_chain(self):
        self.first(env={"APPLYALL": "1"}); self.assertEqual(self.rec()["plan"]["CP"], [BUM, LAMP])
        n, _, out = self.second([ALL[1:], CLEAN[:1] + ALL[2:], CLEAN[:1] + ALL[3:], CLEAN]); self.assertNotIn("applyall.mjs", n); self.assertIn("delrow.mjs", n); self.assertIn("TAKEN OFF", out)

    def test_with_applyall_on_a_pair_stands_until_the_parts_change(self):   # review 2026-12-23: the same plan again took the whole old chain and set the pair anew
        self.first(env={"APPLYALL": "1"}); replan.note_pairs(f"{self.t}/batch/ticked_TST1234.json", {"Headlamp Assembly LH#1": "2"}, {})
        n, _, out = self.again(); self.assertEqual(n, TWO, out); self.assertEqual(self.rec()["pairs"]["qty"], {"Headlamp Assembly LH#1": "2"})

    def test_the_price_record_follows_the_new_plan(self):   # else finish.py takes the worker's own delete for a person's, and the row is never added again
        env = {"APPLYALL": "", "MANUAL_PRICES": "on"}; self.first(env=env); prices = lambda: list(json.load(open(f"{self.t}/batch/manual_prices_TST1234.json"))["rows"])
        self.assertEqual(prices(), ["manual|Bumper Clips|10"])
        self.then({**NEW, "manual": []}, {**ticked([LAMP], []), "rows.mjs": [json.dumps(r) for r in (ALL[1:], CLEAN[:1] + ALL[2:], CLEAN[:1], CLEAN[:1])]}); self.assertEqual(prices(), [])

if __name__ == "__main__": unittest.main()
