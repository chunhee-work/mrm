"""add_missing.py without Merimen: a temp HOME, a stub mrm.py that records every script call, stubs of price_lookup.py and fillprices.py.
Run: python3 tools/step2/test_add_missing.py"""
import json, os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
MRM = '''import json, os
OLD_COPIES_FIX = ""
def old_select_parts_copies(): return []
def wait_login(*a, **k): return True
def safe(*a, **k):
    n = os.path.basename(str(a[0])); open(os.environ["CALLS"], "a").write(json.dumps([n] + [str(x) for x in a[1:]]) + "\\n")
    if n == "caselist.mjs": open(a[2], "w").write(os.environ["LIST"])
    return json.load(open(os.environ["ANSWERS"])).get(n, "")
'''
PRICE = 'import sys\nif sys.argv[2] != "Door Striker": print("REF x RM12.00  <- median of 5 rows, same model")\n'   # no reference price for the striker
FILL = 'import os, sys\nprint("TST1234 filled Bumper Clips 12.00")\nif os.environ.get("FILL_BREAKS"): sys.exit("KeyError: 77")\n'
ADDED = "added 1 of 1 (existing 0)\nVERIFY 1 rows: Bumper Clips"


class AddMissing(unittest.TestCase):
    def go(self, *out, answers=None, st=1, **env):
        """out = the agent's decisions -> (scripts called, all calls, printed text)"""
        t = self.t = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, t, True)
        for d in ("tools/step2", "tools/batch", "mrm-bot/s2", "mrm-bot/state", "audit"): os.makedirs(f"{t}/{d}")
        shutil.copy(f"{HERE}/add_missing.py", f"{t}/tools/step2/add_missing.py")
        for f, text in (("tools/batch/mrm.py", MRM), ("tools/price_lookup.py", PRICE), ("tools/batch/fillprices.py", FILL), ("mrm-bot/caselist.mjs", "")): open(f"{t}/{f}", "w").write(text)
        json.dump({"cid": "7000001", "ext": "800001", "catalogue": [["10@1111", "Bumper Front Cover (1111)"]]}, open(f"{t}/audit/TST1234.json", "w"))
        json.dump(list(out), open(f"{t}/audit/out_TST1234.json", "w"))
        json.dump({"tickall.mjs": "ticked 1|0|0|0\nat x", "gonext.mjs": "at x", "addparts.mjs": ADDED, "rows.mjs": "[]", **(answers or {})}, open(f"{t}/answers.json", "w"))
        e = {**os.environ, "HOME": t, "CALLS": f"{t}/calls", "ANSWERS": f"{t}/answers.json", "LIST": json.dumps({"7000001": {"st": st}}), **env}
        r = subprocess.run([sys.executable, f"{t}/tools/step2/add_missing.py", f"{t}/audit", "TST1234"], capture_output=True, text=True, env=e, cwd=t)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = [json.loads(l) for l in open(f"{t}/calls")]
        return [c[0] for c in calls], calls, r.stdout

    TICK, CLIPS = {"decision": "add", "value": "10@1111"}, {"decision": "manual", "manual_name": "Bumper Clips"}

    def test_a_tick_and_a_manual_row(self):
        n, calls, out = self.go(self.TICK, self.CLIPS)
        self.assertEqual(n, ["caselist.mjs", "tickall.mjs", "gonext.mjs", "addparts.mjs", "fillempty.mjs", "rows.mjs"], out)
        self.assertEqual(json.load(open(f"{self.t}/mrm-bot/s2/addman_TST1234.json")), [["10", "Bumper Clips", "12.00", "1", ""]])
        self.assertIn("TST1234 filled Bumper Clips 12.00", out); self.assertNotIn("failed", out); self.assertNotIn("did not finish", out)

    # review 2026-12-23: only the line `added n of m` was shown, not a row or a price that did not go in
    def test_what_addparts_could_not_do_is_said(self):
        said = ["Bumper Clips ERR no such group 77", 'prices put back ["Bonnet"]', 'PRICE NOT PUT BACK ["Fender Front LH"]']
        n, _, out = self.go(self.CLIPS, answers={"addparts.mjs": "\n".join(["added 0 of 1 (existing 0)", *said, "VERIFY 0 rows: "])})
        for l in said: self.assertIn("TST1234 " + l, out)
        self.assertNotIn("did not finish", out); self.assertNotIn("tickall.mjs", n, "nothing to tick")

    def test_a_cut_off_between_its_two_saves_is_said(self):   # the next run puts the prices back before it adds anything (addparts.mjs, moved_<P>.json)
        for cut in ("", "added 1 of 1 (existing 0)", "added 1 of 1 (existing 0)\nConnection closed"):
            with self.subTest(cut=cut):
                n, _, out = self.go(self.CLIPS, answers={"addparts.mjs": cut})
                self.assertIn("TST1234: addparts.mjs did not finish: the prices of other rows may have moved -> run add_missing.py again for TST1234", out)
                self.assertEqual(n[-2:], ["fillempty.mjs", "rows.mjs"], "the rest is done all the same")

    def test_a_price_step_that_broke_is_said(self):
        _, _, out = self.go(self.CLIPS, FILL_BREAKS="1")
        self.assertIn("TST1234: fillprices.py failed (KeyError: 77): check the rows without a price", out); self.assertIn("TST1234 filled Bumper Clips 12.00", out)

    def test_a_manual_row_without_a_price_is_said_and_not_added(self):
        _, _, out = self.go({"decision": "manual", "manual_name": "Door Striker"}, self.CLIPS)
        self.assertIn("NOT ADDED (no price) Door Striker", out); self.assertEqual([m[1] for m in json.load(open(f"{self.t}/mrm-bot/s2/addman_TST1234.json"))], ["Bumper Clips"])

    def test_a_press_that_was_not_confirmed_ends_this_plate(self):
        for answers in ({"tickall.mjs": "STOP: Apply & Submit after Save did not finish in 30 s"}, {"tickall.mjs": ""}, {"gonext.mjs": "STOP: Next did not reach the estimate page in 30 s"}):
            with self.subTest(answers=answers):
                n, _, out = self.go(self.TICK, self.CLIPS, answers=answers); self.assertNotIn("addparts.mjs", n); self.assertNotIn("fillempty.mjs", n)
                self.assertIn("TST1234 STOP: ", out); self.assertIn("run add_missing.py again for TST1234", out); self.assertIn("the manual rows ['Bumper Clips']", out)

    def test_a_submitted_case_is_not_touched(self):
        n, _, out = self.go(self.TICK, self.CLIPS, st=3); self.assertEqual(n, ["caselist.mjs"]); self.assertIn("SUBMITTED (pending approval) -> not touched", out)


if __name__ == "__main__":
    unittest.main()
