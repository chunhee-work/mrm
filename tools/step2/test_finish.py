"""finish.py without Merimen: a temp HOME, a stub mrm.py that records every script call, stubs for fillprices / checkall / sync_check that
record their environment. Run: python3 tools/step2/test_finish.py
Differs from the Mac's test: finish.py ticks no planned part again here (apply_plan.py reads the ticks back after tickall and turns a part
that does not stick into a manual row), so there is no selstate.mjs / add_missing.py call; side comments use full-text "=" keys."""
import json, os, re, shutil, subprocess, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE)
P1 = "TST1234"
MRM = '''import json, os
H = os.path.join(os.environ["HOME"], "mrm-bot")
def wait_login(*a, **k): return True
def ids(f): return {l.split()[0]: tuple(l.split()[1:3]) for l in open(f)}
def par(f, l):
    for x in l: f(x)
def note(n, *a): open(os.environ["CALLS"], "a").write(json.dumps([n] + [str(x) for x in a]) + "\\n")
def safe(*a, **k):
    n = os.path.basename(str(a[0])); note(n, *a[1:])
    v = json.load(open(os.environ["ANSWERS"])).get(n, "")
    if n == "setcmt.mjs" and not v: v = "VERIFYK " + open(str(a[-1])).read()   # every comment is on the page after the Save
    if isinstance(v, list):   # one answer per call
        k = sum(1 for l in open(os.environ["CALLS"]) if json.loads(l)[0] == n); v = v[min(k, len(v)) - 1]
    return v
'''
NOTE = 'import os, sys\nsys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "batch"))\nfrom mrm import note\n'
REAL = open(f"{TOOLS}/batch/checkall.py", encoding="utf-8").read()   # the real rule and the real rows reader, without the rest
CMT_RX = "import json, os, sys, time\nfrom mrm import safe\nsys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'step2'))\nimport side_guard\n" +"".join(re.search(rx, REAL, re.M | re.S).group(0) for rx in (r"^CMT_RX = [^\n]*\n", r"^PAUSE = [^\n]*\n", r"^def read_rows.*?(?=^def )"))
STUBS = {"batch/mrm.py": MRM,
         "batch/fillprices.py": NOTE + 'print(os.environ.get("PRICES", ""), end="")\n',
         "batch/checkall.py": CMT_RX + "\nif __name__ == '__main__':\n    import os\n    print(' '.join(k + '=' + os.environ[k] for k in ('REUSE', 'ROWS_LIVE', 'SEL_STATE', 'ROWS_STATE')))\n"
                              "    n = os.path.join(os.environ['HOME'], 'broke'); k = len(open(n).read()) if os.path.exists(n) else 0; open(n, 'a').write('x')\n"
                              "    if k < int(os.environ.get('CHECKALL_BREAKS', '0')): raise KeyError('Bonnet')\n"
                              "    if os.environ.get('CHECKALL_EXIT'): print('LOGGEDOUT: x'); sys.exit(int(os.environ['CHECKALL_EXIT']))\n    print(sys.argv[2] + ': OK  TOTAL RM9,000.00')\n",
         "naming-desk/sync_check.py": "import sys\nprint(sys.argv[2] + ': OK')\n"}


def row(name, qty="1", price="100", src="catalogue", cmt="", full=None):
    return [name, qty, price, "Dented", full or name, src, cmt]


BUMPER = row("Bumper Front")
SEL = {"CP": ["Bumper Front (111)"], "CL": [], "CLR": [], "CM": [], "btns": ["Save"]}


class Finish(unittest.TestCase):
    def go(self, rows, plan=None, fresh=True, sel=SEL, answers=None, env=None, off=(), page=None, record=None, cat=(), ticked=None, names=()):
        """run finish.py for one plate. rows = applyall's read-back (fresh) and, unless `page` is given, what rows.mjs reads;
        record = the rows of manual_prices_<P>.json; cat = the parts catalogue [[value, label], ...]; ticked = ticked_<P>.json (replan.py); names = the photo names.
        -> (names of the scripts called, all calls, printed text)"""
        t = self.t = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, t, True)
        for d in ("tools/step2", "tools/batch", "tools/naming-desk", "mrm-bot/s2", "mrm-bot/state", "batch/db"): os.makedirs(f"{t}/{d}")
        for f in ("finish.py", "side_guard.py", "hinge_cmt.py", "manual_prices.py", "cmt_verify.py", "replan.py"): shutil.copy(f"{HERE}/{f}", f"{t}/tools/step2/{f}")
        for f, s in STUBS.items(): open(f"{t}/tools/{f}", "w").write(s)
        open(f"{t}/batch/ids.txt", "w").write(f"{P1} 7000001 800001\n"); open(f"{t}/calls", "w").close()
        js = lambda f, d: json.dump(d, open(f"{t}/mrm-bot/{f}", "w"))
        js(f"s2/final_plan_{P1}.json", {"CP": ["1@111"], "N": [], "R": [], "CM": [], "manual": [], "qty": {}, "cmt": {}, **(plan or {})})
        cmt = [[x[0], x[6] if len(x) > 6 else ""] for x in rows]
        if cat: js(f"s2/cat_{P1}.json", {"cat": [[v, l, ""] for v, l in cat]})
        if ticked: json.dump(ticked, open(f"{t}/batch/ticked_{P1}.json", "w"))
        if names: os.makedirs(f"{t}/batch/report"); json.dump([{"name": n} for n in names], open(f"{t}/batch/report/final_{P1}.json", "w"))
        if record: json.dump({"case_id": "7000001", "rows": record}, open(f"{t}/batch/manual_prices_{P1}.json", "w"))
        if fresh:
            js(f"state/rows_{P1}_now.json", rows); js(f"state/sel_{P1}_now.json", sel)
            js(f"state/fresh_{P1}.json", {"t": time.time(), "cmt": cmt, "empty": [], "total": "TOTAL RM100", **({} if off is None else {"priceOff": list(off)})})
        json.dump({"rows.mjs": json.dumps(page or rows), "cmtread.mjs": json.dumps(cmt), "setqty.mjs": "set ok",
                   "listprice.mjs": 'prices {"set":0,"after_mismatch":0}', **(answers or {})}, open(f"{t}/answers.json", "w"))
        self.env = {**os.environ, "HOME": t, "BATCH_DIR": f"{t}/batch", "CALLS": f"{t}/calls", "ANSWERS": f"{t}/answers.json", "FRESH": P1 if fresh else "", "NAMES_DIR": "", **(env or {})}
        return self.run_it()
    def run_it(self):
        r = subprocess.run([sys.executable, f"{self.t}/tools/step2/finish.py", P1], capture_output=True, text=True, cwd=self.t, env=self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertNotIn("Traceback", r.stdout + r.stderr)
        calls = [json.loads(l) for l in open(f"{self.t}/calls")]
        return [c[0] for c in calls], calls, r.stdout
    def again(self):
        """finish.py once more on the same case (the finish-only run): nothing is fresh, it reads what `page` shows"""
        open(f"{self.t}/calls", "w").close(); self.env["FRESH"] = ""
        return self.run_it()
    def plan(self, d):
        json.dump({"CP": ["1@111"], "N": [], "R": [], "CM": [], "manual": [], "qty": {}, "cmt": {}, **d}, open(f"{self.t}/mrm-bot/s2/final_plan_{P1}.json", "w"))
    def js(self, f): return json.load(open(f"{self.t}/mrm-bot/{f}"))
    def reused(self, out): return f"REUSE={P1} ROWS_LIVE= " in out
    def changed(self, out, ticks=True):
        """checkall reads the rows again; the saved ticks still count unless rows were deleted or ticked"""
        self.assertIn(f"REUSE= ROWS_LIVE={P1} SEL_STATE={P1 if ticks else ''} ", out)

    def test_clean_fresh_case_opens_no_page(self):
        n, _, out = self.go([BUMPER]); self.assertEqual(n, [], out); self.assertIn("nothing to fix", out); self.assertTrue(self.reused(out), out)
    def test_prices_are_checked_when_applyall_did_not_say(self):
        n, _, out = self.go([BUMPER], off=None); self.assertEqual(n, ["listprice.mjs"], out); self.assertTrue(self.reused(out), out)
    def test_prices_are_checked_when_applyall_saw_one_off(self):
        n, _, out = self.go([BUMPER], off=["Bumper Front"], answers={"listprice.mjs": 'x {"set":1,"after_mismatch":0}'})
        self.assertEqual(n, ["listprice.mjs"], out); self.assertIn("catalogue prices put back: 1 rows", out); self.changed(out)
    def test_all_quantities_and_comments_in_one_save_each(self):
        R = [BUMPER, row("Bumper Clips"), row("Cowl Grille Clips"), row("Bumper Rear Sensor"), row("Tailgate Hinge LH")]
        n, calls, out = self.go(R); self.assertEqual(n, ["setqty.mjs", "setcmt.mjs"], out)
        self.assertEqual(json.loads(calls[0][4]), {"Bumper Clips": "15", "Cowl Grille Clips": "9", "Bumper Rear Sensor": "2", "Tailgate Hinge LH": "2"})
        self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Bumper Rear Sensor#1": "Rear LH & Rear RH", "=Tailgate Hinge LH#1": "Rear LH & Rear RH"}); self.changed(out)
        for l in ("sensor qty 2", "clips qty 15", "cowl clips qty 9", "hinge/strut qty 2"): self.assertIn(l, out)
    # review 2026-12-22 (M9): playbook 07 / 10 (Jazz): 3 or 4 = the number of damaged sensors, not a pair
    def test_a_sensor_row_at_3_or_4_keeps_its_quantity(self):
        n, _, out = self.go([BUMPER, row("Bumper Rear Sensor", "4", cmt="Rear LH & Rear RH (Inner & Outer)")]); self.assertEqual(n, [], out)
        for q in ("", "1"):
            _, calls, out = self.go([BUMPER, row("Bumper Rear Sensor", q)]); self.assertEqual(json.loads(calls[0][4]), {"Bumper Rear Sensor": "2"}, out)
    def test_the_bracket_of_a_sensor_row_says_one_side_or_both(self):   # review 2026-12-23: "[LH/RH]" stood for a side, "Bumper Rear Sensor Bracket" for a sensor
        for names, want in ((["Bumper Rear Sensor [LH/RH]"], "Bumper Rear Sensor"), (["Bumper Rear Sensor", "Bumper Rear Sensor Bracket"], "Bumper Rear Sensor"), (["Bumper Rear Sensor [RH]"], None),
                            (["Bumper Rear Sensor", "Bumper Rear Sensor [RH]"], None), (["Bumper Rear Sensor Bracket"], None), (["Bumper Rear Sensor", "Bumper Rear Proximity Sensor LH"], None)):
            with self.subTest(names=names):
                n, calls, out = self.go([BUMPER, *(row(x) for x in names)]); self.assertEqual([json.loads(c[4]) for c in calls if c[0] == "setqty.mjs"], [{want: "2"}] if want else [], out)
                if want: self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {f"={names[0]}#1": "Rear LH & Rear RH"})
    # review 2026-12-22 (M11): one row stands for both sides now; the next plan can have the other side's own row
    def test_what_one_row_for_both_sides_got_is_noted_before_it_is_written(self):
        R = [BUMPER, row("Bumper Rear Sensor"), row("Tailgate Hinge LH"), row("Bumper Clips")]; W = {"MRM_WORKER": "1"}; rec = {"plan": {"CP": ["1@111"]}, "since": 1}
        self.go(R, env=W, ticked=rec); got = json.load(open(f"{self.t}/batch/ticked_{P1}.json"))
        pair = {k: "Rear LH & Rear RH" for k in ("Bumper Rear Sensor#1", "Tailgate Hinge LH#1")}
        self.assertEqual(got, {**rec, "pairs": {"qty": {k: "2" for k in pair}, "cmt": pair}}, "the clips are no pair")
        for kw in ({"env": W}, {"ticked": rec}):   # no record of this case, or the owner's own run
            self.go(R, **kw); f = f"{self.t}/batch/ticked_{P1}.json"; self.assertEqual(json.load(open(f)) if os.path.exists(f) else None, kw.get("ticked"))
    # review 2026-12-22 (M4): fillprices.py runs inside finish.py, and its lines went into the one-line summary nobody reads
    def test_a_price_to_check_of_fillprices_is_a_line_of_its_own(self):
        line = f"PRICE CHECK {P1} Bonnet: only 2 reference rows, 900.00 on the estimate: check it before submitting"
        _, _, out = self.go([BUMPER], env={"PRICES": f"{P1}  Bonnet -> 900.00  (price_lookup median of 2)  FLAG <5 refs\n{line}\n"})
        self.assertEqual(out.splitlines().count(line), 1, out); self.assertEqual(out.count(line), 1); self.assertIn("  prices: " + f"{P1}  Bonnet -> 900.00", out)
    # review 2026-12-22: a checkall.py that broke left no word on the case
    def test_a_final_check_that_broke_runs_once_more_on_pages_read_afresh_then_says_why(self):
        ran = lambda: len(open(f"{self.t}/broke").read())
        _, _, out = self.go([BUMPER]); self.assertEqual(ran(), 1); self.assertIn(f"{P1}: OK  TOTAL", out); self.assertNotIn("DID NOT RUN", out)
        _, _, out = self.go([BUMPER], env={"CHECKALL_BREAKS": "1"}); self.assertEqual(ran(), 2)
        self.assertIn("checkall.py broke (KeyError: 'Bonnet'): once more", out); self.assertIn("REUSE= ROWS_LIVE= SEL_STATE= ROWS_STATE=0", out)
        self.assertIn(f"{P1}: OK  TOTAL", out); self.assertNotIn("DID NOT RUN", out)
        _, _, out = self.go([BUMPER], env={"CHECKALL_BREAKS": "2"}); self.assertEqual(ran(), 2)
        self.assertIn(f"\nFINAL CHECK {P1}: DID NOT RUN (KeyError: 'Bonnet')\n", out); self.assertIn(f"FULL CHECK {P1}: ran", out)
        for code in ("75", "76"):   # logged out, Chrome went away: the run is put back, no second try here
            _, _, out = self.go([BUMPER], env={"CHECKALL_EXIT": code}); self.assertEqual(ran(), 1); self.assertIn("\nLOGGEDOUT: x", out)
    def test_front_panel_upper_comment_off_then_read_again(self):
        n, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="LH")]); self.assertEqual(n, ["setcmt.mjs"], out)
        self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Front Panel Upper#1": ""}); self.assertIn("side comment taken off: Front Panel Upper", out); self.changed(out)
    def test_cowl_clips_alone_are_read_again(self):
        n, _, out = self.go([BUMPER, row("Cowl Grille Clips")]); self.assertEqual(n, ["setqty.mjs"], out); self.changed(out)
    def test_no_saved_ticks_leaves_the_ticks_to_checkall(self):
        n, _, out = self.go([BUMPER], sel={"CP": []}); self.assertEqual(n, [], out); self.assertIn("SEL_STATE= ", out)
    def test_case_that_is_not_fresh_is_read_live(self):
        n, _, out = self.go([BUMPER], fresh=False); self.assertEqual(n, ["rows.mjs", "listprice.mjs"], out)   # the comments are in the rows
        self.assertIn("REUSE= ROWS_LIVE= SEL_STATE= ", out)
    def test_short_rows_are_read_once_before_anything_changes(self):
        full = [BUMPER, row("Bumper Clips"), row("Mirror Cover LH", src="manual")]
        n, calls, out = self.go([x[:4] for x in full], {"manual": [["40", "Mirror Cover LH", "100", "1", "Lower"]]}, page=full)
        self.assertEqual(n, ["rows.mjs", "setqty.mjs", "setcmt.mjs"], out); self.assertEqual(json.loads(calls[1][4]), {"Bumper Clips": "15"})
        self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Mirror Cover LH#1": "Lower"})
    def test_comment_that_found_no_row_is_shown(self):
        _, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="LH")], answers={"setcmt.mjs": "NOT SET =Front Panel Upper#1\nVERIFYK {}"})
        self.assertIn("comment NOT SET Front Panel Upper", out); self.assertNotIn("side comment taken off", out)
    def test_comment_still_on_the_page_after_the_save_is_shown(self):
        _, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="LH")], answers={"setcmt.mjs": 'VERIFYK {"=Front Panel Upper#1": ["LH"]}'})
        self.assertIn("comment NOT SET Front Panel Upper (side comment not taken off)", out); self.assertNotIn("side comment taken off", out)
    def test_page_not_loaded_after_the_comment_save_is_unknown_not_lost(self):
        _, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="LH")], answers={"setcmt.mjs": "VERIFY NOTLOADED"})
        self.assertIn("comment not checked Front Panel Upper", out); self.assertNotIn("NOT SET", out)
    def test_deleted_rows_make_the_ticks_a_live_read(self):
        n, _, out = self.go([BUMPER, row("Tyre")], {"delete": ["Tyre"]}, answers={"delrow.mjs": 'deleted rows ["Tyre"]'}, page=[BUMPER])
        self.assertEqual(n, ["delrow.mjs", "rows.mjs", "listprice.mjs"], out); self.changed(out, ticks=False); self.assertNotIn("NOT DELETED", out)
    def test_a_row_still_there_is_deleted_once_more_and_then_a_note(self):
        R = [BUMPER, row("Tyre")]
        n, _, out = self.go(R, {"delete": ["Tyre"]}); self.assertEqual(n, ["delrow.mjs", "rows.mjs", "delrow.mjs", "rows.mjs", "listprice.mjs"], out); self.assertIn(f"{P1} NOT DELETED", out)
    # review 2026-12-22 (B1): the delete took its exact row; a later run found no exact row any more and took the bracketed twin, a part the plan wants
    MOTOR, TWIN = row("Door Regulator Motor", src="manual"), row("Door Regulator Motor [LHF & RHR same]")
    def test_a_delete_done_by_its_exact_row_never_takes_the_bracketed_twin_later(self):
        plan = {"delete": ["Door Regulator Motor"]}
        n, calls, out = self.go([BUMPER, self.MOTOR, self.TWIN], plan, page=[BUMPER, self.TWIN], answers={"delrow.mjs": 'deleted rows ["2:Door Regulator Motor"]'})
        self.assertEqual(n.count("delrow.mjs"), 1, out); self.assertNotIn("NOT DELETED", out); self.assertEqual(self.js(f"state/deleted_{P1}.json")["names"], ["Door Regulator Motor"])
        n, _, out = self.again(); self.assertNotIn("delrow.mjs", n, out)   # the finish-only run of the same plan (FINISH_FROM_APPLY is not set there)
        self.plan({**plan, "qty": {"Bumper Front": "1"}}); n, _, out = self.again(); self.assertIn("delrow.mjs", n, "another plan: its delete is looked at afresh: " + out)
    def test_a_delete_with_only_a_bracketed_row_takes_that_row(self):
        n, _, out = self.go([BUMPER, self.TWIN], {"delete": ["Door Regulator Motor"]}, page=[BUMPER]); self.assertEqual(n.count("delrow.mjs"), 1, out); self.assertNotIn("NOT DELETED", out)
    def test_an_exact_delete_is_kept_when_the_rows_could_not_be_read_before_it(self):
        R = [BUMPER, self.TWIN]
        n, _, out = self.go(R, {"delete": ["Door Regulator Motor"]}, fresh=False, env={"ROWS_PAUSE": "0"},
                            answers={"rows.mjs": ["", "", ""] + [json.dumps(R)] * 3, "delrow.mjs": 'deleted rows ["2:Door Regulator Motor"]'})
        self.assertEqual(self.js(f"state/deleted_{P1}.json")["names"], ["Door Regulator Motor"], out)
    # review 2026-12-22 (M4): the plan made again for changed photo names has another id, so nothing says any more that its delete is done
    KEEP = {"plan": {"CP": ["50@1"], "delete": ["Door Regulator Motor"]}, "cat": [["50@1", "LE0048 [LHF & RHR same] Door Regulator Motor (111)"]]}
    def test_a_delete_never_takes_a_part_the_plan_ticks(self):
        n, _, out = self.go([BUMPER, self.TWIN], **self.KEEP); self.assertNotIn("delrow.mjs", n, out); self.assertNotIn("NOT DELETED", out)
        n, calls, out = self.go([BUMPER, self.MOTOR, self.TWIN], page=[BUMPER, self.TWIN], answers={"delrow.mjs": 'deleted rows ["2:Door Regulator Motor"]'}, **self.KEEP)
        self.assertEqual([c[4] for c in calls if c[0] == "delrow.mjs"], ["Door Regulator Motor"], "its own row still goes: " + out); self.assertNotIn("NOT DELETED", out)
        other = row("Door Regulator Motor [RHF & LHR same]")
        n, calls, out = self.go([BUMPER, self.TWIN, other], page=[BUMPER, self.TWIN], answers={"delrow.mjs": 'deleted rows ["3:' + other[0] + '"]'}, **self.KEEP)
        self.assertEqual([c[4] for c in calls if c[0] == "delrow.mjs"], [other[0]], "the other bracket is no part of the plan: " + out)
    def test_the_inner_lamp_thatcham_added_goes_by_its_whole_name(self):   # the first field is cut at 45 characters: delrow.mjs found no such row
        lamp = lambda b: row(f"Lamp Assembly Rear RH (tts) [{b}]"[:45], full=f"Lamp Assembly Rear RH (tts) [{b}]"); outer, inner = lamp("Outer - at Quarter panel"), lamp("Inner - at Tailgate"); self.assertNotEqual(inner[0], inner[4])
        cat = [["70@1", "LT0071 [Outer - at Quarter panel] Lamp Assembly Rear RH (tts) (81551BZ120)"], ["70@2", "LT0071 [Inner - at Tailgate] - as above - (81580BZ120)"]]
        n, calls, out = self.go([BUMPER, outer, inner], {"CP": ["70@1"]}, cat=cat, names=["Rear Lamp RH"], page=[BUMPER, outer], answers={"delrow.mjs": 'deleted rows ["3:' + inner[4] + '"]'})
        self.assertEqual([c[4] for c in calls if c[0] == "delrow.mjs"], [inner[4]], out); self.assertNotIn("NOT DELETED", out)
        n, _, out = self.go([BUMPER, outer, inner], {"CP": ["70@1", "70@2"]}, cat=cat, names=["Rear Lamp RH"]); self.assertNotIn("delrow.mjs", n, "the plan ticked it: " + out)
        n, _, out = self.go([BUMPER, outer], {"CP": []}, cat=cat, names=["Rear Lamp RH"]); self.assertNotIn("delrow.mjs", n, "the outer one is no inner lamp: " + out)
    def test_a_delete_that_could_hit_a_part_of_the_plan_is_not_sent_blind(self):
        blind = lambda after: self.go([BUMPER], fresh=False, env={"ROWS_PAUSE": "0"}, answers={"rows.mjs": ["", "", ""] + [json.dumps(after)] * 3}, **self.KEEP)
        n, _, out = blind([BUMPER, self.MOTOR, self.TWIN]); self.assertNotIn("delrow.mjs", n, out); self.assertIn(f'{P1} NOT DELETED after the automatic second delete (left on the estimate, check before submitting): ["Door Regulator Motor"]', out)
    def test_a_planned_comment_wins_over_taking_the_comment_off(self):
        R = [BUMPER, row("Front Panel Upper", cmt="LH", src="manual")]
        _, _, out = self.go(R, {"manual": [["40", "Front Panel Upper", "100", "1", "Lower"]]}); self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Front Panel Upper#1": "Lower"}, out)
    def test_a_planned_side_comment_never_goes_back_on_front_panel_upper(self):
        m = {"manual": [["40", "Front Panel Upper", "100", "1", "LH"]]}   # user 2026-12-11 (JMS1491): one part, no side comment
        n, _, out = self.go([BUMPER, row("Front Panel Upper", src="manual")], m); self.assertEqual(n, [], out)
        _, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="LH", src="manual")], m); self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Front Panel Upper#1": ""}, out)
    def test_two_front_panel_rows_one_planned_comment(self):
        R = [BUMPER, row("Front Panel Upper", cmt="LH"), row("Front Panel Upper", cmt="RH", src="manual")]
        _, _, out = self.go(R, {"manual": [["40", "Front Panel Upper", "100", "1", "Lower"]]}); self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Front Panel Upper#1": "", "=Front Panel Upper#2": "Lower"}, out)
    # review 2026-12-22 (D-N2): only a SIDE comment comes off Front Panel Upper; what a person wrote there stays, on a second row of the name too
    def test_a_persons_comment_on_front_panel_upper_stays(self):
        n, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="used part")]); self.assertEqual(n, [], out)
        _, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="used part"), row("Front Panel Upper", cmt="RH")])
        self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Front Panel Upper#2": ""}, out)
        n, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="used part", src="manual")], {"manual": [["40", "Front Panel Upper", "100", "1", "Lower"]]}); self.assertEqual(n, [], out)
    # (D-N3) a plan name with a double space or a [bracket] is still that row
    def test_a_plan_name_is_compared_without_double_spaces_and_bracket(self):
        m = {"manual": [["40", "Door  Striker [FRT & RR Same]", "8.80", "1", "Front LH"]]}
        _, _, out = self.go([BUMPER, row("Door Striker [FRT & RR Same]", src="manual")], m); self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Door Striker [FRT & RR Same]#1": "Front LH"}, out)
    # review 2026-12-22 (N3): the manual copy and the catalogue row "Name [..]" have one base name; its comment goes to the row with its own text
    def test_the_comment_of_a_manual_copy_never_goes_to_the_catalogue_row(self):
        R = [BUMPER, row("Grille Front [Upper]"), row("Grille Front", src="manual")]
        _, _, out = self.go(R, {"manual": [["40", "Grille Front", "8.80", "1", "Lower"]]}); self.assertEqual(self.js(f"s2/autocmt_{P1}.json"), {"=Grille Front#1": "Lower"}, out)
    # review 2026-12-23: a manual row with quantity 2 whose own comment is written again also had a key of the pair rule: setcmt.mjs takes the exact
    # one and says NOT SET for the other, so the case said a comment was missing that was there
    def test_a_row_has_one_comment_key(self):
        B = "Bumper Front Bracket"; W = {"MRM_WORKER": "1"}; man = lambda *c: {"manual": [["40", B, "8.80", "2", x] for x in c]}; cmts = lambda: self.js(f"s2/autocmt_{P1}.json")
        pairs = lambda: (json.load(open(f"{self.t}/batch/ticked_{P1}.json")).get("pairs") or {}).get("cmt")
        self.go([BUMPER, row(B, "2", src="manual")], man("Front LH & Front RH (Upper)"), env=W, ticked={"plan": {}}); self.assertEqual(cmts(), {f"={B}#1": "Front LH & Front RH (Upper)"}); self.assertFalse(pairs(), "the plan's comment is no pair's")
        self.go([BUMPER, row(f"{B} [Outer]", "2"), row(B, "2", src="manual")], man("Front LH & Front RH (Upper)"), env=W, ticked={"plan": {}})
        self.assertEqual(cmts(), {f"={B} [Outer]#1": "Front LH & Front RH", f"={B}#1": "Front LH & Front RH (Upper)"}, "the catalogue row still needs the plain one"); self.assertEqual(pairs(), {f"{B}#1": "Front LH & Front RH"})
        S = "Bumper Rear Sensor"; pos = {f"{S}#1": "Rear LH & Rear RH (Inner)", f"{S}#2": "Rear LH & Rear RH (Outer)"}
        self.go([BUMPER, row(S, "2"), row(S, "2")], {"cmt": pos}); self.assertEqual(cmts(), {"=" + k: v for k, v in pos.items()})
        H = "Door Front Hinge LH"; self.go([BUMPER, row(H, "2", src="manual")], {"manual": [["40", H, "8.80", "2", "both"]]}); self.assertEqual(cmts(), {f"={H}": "Upper LH & Lower LH"}, "the hinge rule's own")
    def test_quantities_that_were_not_set_are_tried_once_more(self):   # its page had not loaded: one start was all it got
        n, _, out = self.go([BUMPER, row("Bumper Clips")], answers={"setqty.mjs": ["page did not load", "set Bumper Clips=15"]}); self.assertEqual(n.count("setqty.mjs"), 2, out); self.assertNotIn("NOT SET", out)
        n, _, out = self.go([BUMPER, row("Front Panel Upper", cmt="LH")], answers={"setcmt.mjs": ["page did not load", 'VERIFYK {"=Front Panel Upper#1": [""]}']}); self.assertEqual(n.count("setcmt.mjs"), 2, out); self.assertNotIn("NOT SET", out); self.assertNotIn("not checked", out)
    # review 2026-12-23: once more also when the page does not show it after the Save (a lost Save), not only when the script broke
    def test_what_the_page_does_not_show_after_the_save_is_set_once_more(self):
        R, ok = [BUMPER, row("Front Panel Upper", cmt="LH")], 'VERIFYK {"=Front Panel Upper#1": [""]}'; lost = 'VERIFYK {"=Front Panel Upper#1": ["LH"]}'
        n, calls, out = self.go(R, answers={"setcmt.mjs": [lost, ok]}); C = [c for c in calls if c[0] == "setcmt.mjs"]
        self.assertEqual(len(C), 2, out); self.assertEqual(C[0], C[1], "the whole file both times"); self.assertIn("side comment taken off: Front Panel Upper", out); self.assertNotIn("NOT SET", out)
        n, _, out = self.go(R, answers={"setcmt.mjs": lost}); self.assertEqual(n.count("setcmt.mjs"), 2, "never a third time"); self.assertIn("comment NOT SET Front Panel Upper", out)
        n, _, out = self.go(R, answers={"setcmt.mjs": "NOT SET =Front Panel Upper#1\nVERIFYK {}"}); self.assertEqual(n.count("setcmt.mjs"), 1, "no such row: another Save finds none either")
        n, _, out = self.go(R, answers={"setcmt.mjs": ["VERIFY NOTLOADED", ok]}); self.assertEqual(n.count("setcmt.mjs"), 2, out); self.assertNotIn("comment not checked", out)
    def test_catalogue_prices_that_stay_off_are_set_once_more(self):
        lp = lambda n, off: 'x ' + json.dumps({"set": n, "after_mismatch": off}); OFF = ["Bonnet 100 (page 66)"]
        n, _, out = self.go([BUMPER], off=None, answers={"listprice.mjs": [lp(1, OFF), lp(1, [])]}); self.assertEqual(n, ["listprice.mjs"] * 2, out); self.assertNotIn("STILL OFF", out); self.assertIn("catalogue prices put back: 1 rows", out)
        n, _, out = self.go([BUMPER], off=None, answers={"listprice.mjs": ["", lp(0, [])]}); self.assertEqual(n, ["listprice.mjs"] * 2, out); self.assertNotIn("NOT CHECKED", out); self.changed(out)   # the first one may have saved
        n, _, out = self.go([BUMPER], off=None, answers={"listprice.mjs": lp(1, OFF)}); self.assertEqual(n, ["listprice.mjs"] * 2, out); self.assertIn(f"{P1} CATALOGUE PRICES STILL OFF: ['Bonnet 100 (page 66)']", out)
        n, _, out = self.go([BUMPER], off=None, answers={"listprice.mjs": ""}); self.assertEqual(n, ["listprice.mjs"] * 2, out); self.assertIn(f"{P1} CATALOGUE PRICES NOT CHECKED", out)
    # review 2026-12-23: the comment went by the plain name: also on a row of that name with another [bracket], and it was left out when any row of the name had one
    def test_the_comment_for_both_sides_goes_to_the_row_that_stands_for_both(self):
        B = "Bumper Front Bracket"; cmts = lambda: self.js(f"s2/autocmt_{P1}.json")
        self.go([BUMPER, row(f"{B} [Outer]", "2"), row(f"{B} [Inner]")]); self.assertEqual(cmts(), {f"={B} [Outer]#1": "Front LH & Front RH"})
        _, _, out = self.go([BUMPER, row(f"{B} [Outer]", "2"), row(f"{B} [Inner]", cmt="used part")]); self.assertEqual(cmts(), {f"={B} [Outer]#1": "Front LH & Front RH"}, out)
        H = "Tailgate Hinge"   # the row a person set to 0 is not the one that stands for both sides
        _, calls, out = self.go([BUMPER, row(H, "0", cmt="not this one"), row(H)]); self.assertEqual(cmts(), {f"={H}#2": "Rear LH & Rear RH"}, out)
    # review 2026-12-23: a value a person typed was noted only by the run that would have written over it; a run in between took it for the worker's own
    def test_what_a_person_typed_is_noted_in_a_run_of_only_the_last_checks(self):
        W = {"MRM_WORKER": "1"}; plan = {"qty": {"Bonnet": "2"}, "cmt": {"Bonnet": "ours"}}; rec = {"plan": {"CP": ["1@111"]}, **plan, "since": time.time() - 60}
        typed = lambda: json.load(open(f"{self.t}/batch/ticked_{P1}.json")).get("typed")
        self.go([BUMPER, row("Bonnet", "2", cmt="ours"), row("Fender Front LH")], plan, env=W, ticked=rec); self.assertIsNone(typed(), "nobody typed anything")
        page = [row("Bumper Front", "3"), row("Bonnet", "2", cmt="ours, painted"), row("Fender Front LH")]
        json.dump({**json.load(open(f"{self.t}/answers.json")), "rows.mjs": json.dumps(page)}, open(f"{self.t}/answers.json", "w"))
        self.again(); self.assertEqual(typed(), {"qty": {"Bumper Front": ["3"]}, "cmt": {"Bonnet": ["ours, painted"]}, "rows": []})
        self.again(); self.assertEqual(typed()["qty"], {"Bumper Front": ["3"]}, "and it stays noted")
    def test_what_this_script_wrote_itself_is_no_persons_in_the_next_run(self):   # cut off right after its Save: the rows file showed the values from before it
        W = {"MRM_WORKER": "1"}; rec = {"plan": {"CP": ["1@111"]}, "since": time.time() - 60}; rows = [BUMPER, row("Bumper Clips"), row("Front Panel Upper", cmt="used LH")]
        self.go(rows, env={**W, "CHECKALL_EXIT": "75"}, ticked=rec)
        page = [BUMPER, row("Bumper Clips", "15"), row("Front Panel Upper", cmt="")]
        json.dump({**json.load(open(f"{self.t}/answers.json")), "rows.mjs": json.dumps(page)}, open(f"{self.t}/answers.json", "w"))
        self.env.pop("CHECKALL_EXIT"); self.again(); self.assertIsNone(json.load(open(f"{self.t}/batch/ticked_{P1}.json")).get("typed"))
    # (D-N4) what could not be set or read is said with the plate: only then the worker shows it on the case
    def test_what_could_not_be_done_names_the_case(self):
        _, _, out = self.go([BUMPER[:4]], fresh=False, page=[BUMPER[:4]], answers={"cmtread.mjs": "NOTLOADED"}); self.assertIn(f"\n{P1} comment not checked", "\n" + out)
        _, _, out = self.go([BUMPER, row("Tailgate Hinge LH", "2", cmt="left one")]); self.assertIn(f"\n{P1} comment NOT SET Tailgate Hinge LH", "\n" + out); self.assertIn("'left one'", out)
        _, _, out = self.go([BUMPER, row("Bumper Clips")], answers={"setqty.mjs": "set \nNOT SET Bumper Clips"}); self.assertIn(f"\n{P1} quantity NOT SET Bumper Clips", "\n" + out)
        _, _, out = self.go([BUMPER, row("Bumper Clips")], answers={"setqty.mjs": "page did not load"}); self.assertIn(f"\n{P1} quantity NOT SET Bumper Clips (setqty did not run)", "\n" + out)
    def test_long_name_with_a_comment_gets_no_second_one(self):
        nm = "Bumper Rear Bracket Reinforcement Support Upper Outer Long"   # rows.mjs cuts the name at 45
        n, _, out = self.go([BUMPER, row(nm[:45], "2", cmt="Rear RH", full=nm)], fresh=False); self.assertNotIn("setcmt.mjs", n, out)
    def test_rows_that_come_back_empty_are_read_again(self):
        n, _, out = self.go([BUMPER], fresh=False, env={"ROWS_PAUSE": "0"}, answers={"rows.mjs": ["", json.dumps([BUMPER])]}); self.assertEqual(n.count("rows.mjs"), 2, out); self.assertIn("nothing to fix", out)
    def test_short_rows_everywhere_fall_back_to_the_comment_page(self):
        n, _, out = self.go([BUMPER[:4]], fresh=False, page=[BUMPER[:4]]); self.assertIn("cmtread.mjs", n, out)


    # owner 2026-12-22 ("never stop and ask user"): a price to check is one line per run, also at the end of the run that wrote it
    CLIPS = row("Grille Net", price="0.00", src="manual")
    REC = {"manual|Grille Net|10": {"written": "0.00", "count": 1, "check": "no price for this car"}}
    LINE = f"PRICE CHECK {P1} Grille Net: no price for this car, 0.00 on the estimate: type its price before submitting"
    def test_a_price_to_check_is_said_at_the_end_of_an_apply_and_again_until_it_is_typed(self):
        n, _, out = self.go([BUMPER, self.CLIPS], record=self.REC, env={"FINISH_FROM_APPLY": P1})
        self.assertEqual(out.count(self.LINE), 1, out); self.assertNotIn("rows.mjs", n, "applyall read the rows in this run"); self.assertNotIn("STOP", out)
        self.env.pop("FINISH_FROM_APPLY"); _, _, out = self.again(); self.assertEqual(out.count(self.LINE), 1, out)
        json.dump({**json.load(open(f"{self.t}/answers.json")), "rows.mjs": json.dumps([BUMPER, row("Grille Net", price="66.00", src="manual")])}, open(f"{self.t}/answers.json", "w"))
        _, _, out = self.again(); self.assertNotIn("PRICE CHECK", out)
        self.assertEqual(json.load(open(f"{self.t}/batch/manual_prices_{P1}.json"))["rows"]["manual|Grille Net|10"]["applied"], "66.00")
    # review 2026-12-23: a price that moved while this run added rows was taken for one a person had typed
    def test_another_price_at_the_end_of_an_apply_is_not_a_persons(self):
        rec = {"manual|Grille Net|10": {"written": "66.00", "count": 1, "check": None, "seen": ["66.00"]}}; R = [BUMPER, row("Grille Net", price="1510.00", src="manual")]
        got = lambda: json.load(open(f"{self.t}/batch/manual_prices_{P1}.json"))["rows"]["manual|Grille Net|10"].get("applied")
        _, _, out = self.go(R, record=rec, env={"FINISH_FROM_APPLY": f"TST9999,{P1}"}); self.assertIn(f"PRICE CHECK {P1} Grille Net: not the price it was given (66.00), 1510.00 on the estimate: check it before submitting", out); self.assertIsNone(got())
        _, _, out = self.go(R, record=rec); self.assertNotIn("PRICE CHECK", out); self.assertEqual(got(), "1510.00", "a finish-only run: typed since the last look")
        # review 2026-12-23: an apply run that never looked at this plate's prices (an EMPTY PLAN) is no reason either
        _, _, out = self.go(R, record=rec, env={"FINISH_FROM_APPLY": "TST9999"}); self.assertNotIn("PRICE CHECK", out); self.assertEqual(got(), "1510.00")
    def test_an_unclear_hinge_side_is_a_line_to_check(self):
        n, _, out = self.go([BUMPER, row("Door Front Hinge [RH Upper,LH Lower]")])
        self.assertIn(f"HINGE CHECK {P1} Door Front Hinge [RH Upper,LH Lower]: the door's side is unclear: write Upper / Lower and the side in its comment before submitting", out)
        self.assertNotIn("STOP", out)
    # review 2026-12-23: one plate that breaks took the checks of every other plate of the batch with it
    def test_a_plate_that_breaks_does_not_take_the_others(self):
        self.go([BUMPER]); open(f"{self.t}/batch/ids.txt", "a").write("TST5678 7000002 800002\n")   # the second one has no plan file
        r = subprocess.run([sys.executable, f"{self.t}/tools/step2/finish.py", P1, "TST5678"], capture_output=True, text=True, cwd=self.t, env=self.env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr); self.assertIn("Traceback", r.stderr); self.assertIn("TST5678 broke in finish.py", r.stderr)
        for l in (f"== {P1}", f"{P1}: OK", f"FULL CHECK {P1}: ran", "SHEET ROWS"): self.assertIn(l, r.stdout)
        self.assertNotIn(f"{P1} broke", r.stderr); self.assertNotIn("== TST5678", r.stdout)

if __name__ == "__main__": unittest.main()
