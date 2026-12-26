"""apply_plan.py without Merimen: a temp HOME, a stub mrm.py that records every script call, a stub finish.py that records FRESH.
Run: python3 tools/step2/test_apply_plan.py
Differs from the Mac's test: applyall.mjs runs in two stages here (STAGE=sel, then STAGE=det), it is off by default, and the old chain
reads the ticks back with selcheck.mjs."""
import json, os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
MRM = '''import json, os
OLD_COPIES_FIX = ""
def old_select_parts_copies(): return []
def wait_login(*a, **k): return True
def close_tabs_if_alone(*a, **k): pass
def safe(*a, env=None, **k):
    n = os.path.basename(str(a[0])); open(os.environ["CALLS"], "a").write(json.dumps([n] + [str(x) for x in a[1:]]) + "\\n")
    if n == "setcmt.mjs": return "VERIFY x -> y\\nVERIFYK " + open(str(a[-1])).read()   # every comment is on the page after the Save
    if n == "applyall.mjs": n += ":" + (env or {}).get("STAGE", "?")
    return json.load(open(os.environ["ANSWERS"])).get(n, "")
run = safe
'''
FIN = 'import os\nopen(os.environ["CALLS"] + ".fresh", "w").write(os.environ.get("FRESH", "?"))\n'
SEL = {"CP": ["Bumper Front (1)"], "CL": ["N Bumper Front"], "CLR": [], "CM": [], "btns": ["Save"]}
ROW = [["Bumper Front", "1", "100", "Dented", "Bumper Front", "catalogue", ""]]
TWO = ["applyall.mjs", "applyall.mjs"]   # Select Parts + Next, then the details page
CHAIN = ["tickall.mjs", "selcheck.mjs", "gonext.mjs", "estfill.mjs", "setqty.mjs", "setcmt.mjs", "fillempty.mjs", "rows.mjs"]
MODULES = ("apply_plan.py", "photo_check.py", "side_guard.py", "labour_rules.py", "manual_prices.py", "hinge_cmt.py", "labour_table.py", "labour_table.json", "tick_check.py", "cmt_verify.py")

class ApplyPlan(unittest.TestCase):
    def go(self, result, plan=None, head="", sel=None, env=None):
        """run apply_plan.py for one plate; applyall.mjs answers RESULT {ok, sel: SEL, **sel} for its first stage and `head` + RESULT
        <result> for its second. -> (script names called, all calls, printed text)"""
        t = self.t = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, t, True)
        for d in ("tools/step2", "tools/batch", "mrm-bot/s2", "mrm-bot/state", "batch/db"): os.makedirs(f"{t}/{d}")
        for f in MODULES: shutil.copy(f"{HERE}/{f}", f"{t}/tools/step2/{f}")
        open(f"{t}/tools/batch/mrm.py", "w").write(MRM); open(f"{t}/tools/step2/finish.py", "w").write(FIN)
        open(f"{t}/batch/ids.txt", "w").write("TST1234 7000001 800001\n")
        P = {"CP": [], "N": [], "R": [], "CM": [], "manual": [], "qty": {"Bumper Clips": "15"}, "cmt": {"Headlamp": "LH"}, **(plan or {})}
        json.dump(P, open(f"{t}/mrm-bot/s2/final_plan_TST1234.json", "w"))
        res = lambda d: "" if d is None else "RESULT " + json.dumps(d)
        det = None if result is None else {"ok": False, "why": [], "rows": ROW, "cmt": [["Bumper Front", ""]], "empty": [], "total": "TOTAL RM100", "priceOff": [], **result}
        one = None if result is None else {"ok": True, "sel": SEL, "cpStill": [], "notOnPage": [], **(sel or {})}
        json.dump({"applyall.mjs:sel": res(one), "applyall.mjs:det": head + "\n" + res(det), "tickall.mjs": "at x\nticked 1|1|0|0",
                   "selcheck.mjs": json.dumps({"sel": SEL, "miss": [], "gone": [], "n": 5}), "gonext.mjs": "at x", "rows.mjs": json.dumps(ROW), "estfill.mjs": "PDC filled",
                   "addparts.mjs": "added 1", "setqty.mjs": "set Bumper Clips=15", "fillempty.mjs": "empty left 0"}, open(f"{t}/answers.json", "w"))
        e = {**os.environ, "HOME": t, "BATCH_DIR": f"{t}/batch", "CALLS": f"{t}/calls", "ANSWERS": f"{t}/answers.json", "APPLYALL": "1", "FINISH": "1",
             "MANUAL_PRICES": "off", "LABOUR_TABLE": "off", **(env or {})}
        e.pop("MRM_WORKER", None)
        r = subprocess.run([sys.executable, f"{t}/tools/step2/apply_plan.py", "TST1234"], capture_output=True, text=True, cwd=t, env=e)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = [json.loads(l) for l in open(f"{t}/calls")]
        return [c[0] for c in calls], calls, r.stdout
    def js(self, f): return json.load(open(f"{self.t}/mrm-bot/{f}"))
    def fresh(self): return open(f"{self.t}/calls.fresh").read()

    def test_clean_case_runs_one_script(self):
        n, _, out = self.go({"ok": True, "priceOff": ["Bumper Front"]}); self.assertEqual(n, TWO, out)
        self.assertEqual(self.fresh(), "TST1234"); self.assertEqual(self.js("state/sel_TST1234_mine.json"), SEL); self.assertEqual(self.js("state/rows_TST1234_now.json"), ROW)
        self.assertEqual(self.js("state/fresh_TST1234.json")["priceOff"], ["Bumper Front"])   # finish.py: nothing off = no listprice.mjs
        self.assertIn("applyall done in", out)   # the worker's landing check looks for "applyall done"
    def test_off_by_default_is_the_old_chain_only(self):
        n, _, out = self.go({"ok": True}, env={"APPLYALL": ""}); self.assertEqual(n, CHAIN, out); self.assertEqual(self.fresh(), "")
    def test_a_select_parts_save_not_confirmed_stops_the_case(self):
        n, _, out = self.go({"ok": True}, sel={"ok": False, "stop": "STOP: Save not confirmed"}); self.assertEqual(n, TWO[:1], out)
        self.assertFalse(os.path.exists(f"{self.t}/calls.fresh"), "finish.py must not run on a stopped case")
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
    def test_old_chain_does_not_overwrite_the_applyall_log(self):
        self.go({"why": ["no rows after save"]}, head="added 3")
        log = lambda f: open(f"{self.t}/mrm-bot/s2/{f}_TST1234.log").read()
        self.assertIn("no rows after save", log("applyall_det")); self.assertIn("RESULT", log("applyall_sel")); self.assertEqual(log("apply"), "at x\nticked 1|1|0|0")
    def test_applyall_notes_are_shown(self):
        L = ['repair pass: {"qty":["Bumper Clips"]}', "no row for: Bumper Clips", "comment from the row bracket Headlamp -> LH", "manual copy price Bumper Clips 2.50", "paint did not stick: man=x -> once more",
             "details: prices still filling after 5 s"]
        _, _, out = self.go({"ok": True}, head="\n".join(L + ["TST1234 details saved 9.1s"]))
        for l in L: self.assertIn(l, out)

if __name__ == "__main__": unittest.main()
