"""checkall.py without Merimen: a temp HOME and a stub mrm.py that records every page read with its start and end time.
Run: python3 tools/batch/test_checkall.py"""
import json, os, shutil, subprocess, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE)
P1 = "TST1234"
MRM = '''import json, os, time
H = os.path.join(os.environ["HOME"], "mrm-bot")
def wait_login(*a, **k): return True
def close_tabs_if_alone(): pass
def ids(f): return {l.split()[0]: tuple(l.split()[1:3]) for l in open(f)}
def par(f, l): return [f(x) for x in l]
def safe(*a, **k):
    n = os.path.basename(str(a[0])); t = time.time(); time.sleep(0.25)
    with open(os.environ["CALLS"], "a") as f: f.write(json.dumps([n, t, time.time()]) + "\\n")
    v = json.load(open(os.environ["ANSWERS"])).get(n, "")
    if isinstance(v, list):   # one answer per call
        k = sum(1 for l in open(os.environ["CALLS"]) if json.loads(l)[0] == n); v = v[min(k, len(v)) - 1]
    return v
'''


def row(name, qty="1", price="100", cond="Dented", src="catalogue", cmt=""):
    return [name[:45], qty, price, cond, name, src, cmt]


ROWS = [row("Door Mirror LH"), row("Bumper Rear Sensor [Outer]", "2", cmt="Rear LH & Rear RH")]
SEL = {"CP": ["Door Mirror LH (111)"], "CL": [], "CLR": [], "CM": [], "btns": ["Save"]}


class Checkall(unittest.TestCase):
    def go(self, rows=ROWS, env=None, answers=None, fresh=None, sel=SEL):
        """run checkall.py for one plate. rows = what the page shows and what state/rows_<P>_now.json holds -> (page reads, printed text)"""
        t = self.t = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, t, True)
        for d in ("tools/step2", "tools/batch", "mrm-bot/state", "batch"): os.makedirs(f"{t}/{d}")
        shutil.copy(f"{HERE}/checkall.py", f"{t}/tools/batch/checkall.py"); shutil.copy(f"{TOOLS}/step2/side_guard.py", f"{t}/tools/step2/side_guard.py")
        put = lambda f, s: open(f"{t}/{f}", "w").write(s if isinstance(s, str) else json.dumps(s))
        put("tools/batch/mrm.py", MRM); put("batch/ids.txt", f"{P1} 7000001 800001\n"); put("calls", "")
        put(f"mrm-bot/state/rows_{P1}_now.json", [row("Old Row")] if (env or {}).get("ROWS_LIVE") else rows)
        put(f"mrm-bot/state/sel_{P1}_now.json", {"CP": ["saved"]})
        if fresh is not None: put(f"mrm-bot/state/fresh_{P1}.json", {"t": time.time(), "cmt": [["Bumper Rear Sensor", "Rear LH & Rear RH"]], "empty": [], "total": "9,000.00", **fresh})
        put("answers", {"rows.mjs": json.dumps(rows), "selstate.mjs": json.dumps(sel), "emptycond.mjs": f"{P1} []", "cmtread.mjs": "[]", "adjtotal.mjs": f'{P1} 8,500.00 ["8,500.00"]', **(answers or {})})
        r = subprocess.run([sys.executable, f"{t}/tools/batch/checkall.py", f"{t}/batch", P1], capture_output=True, text=True, cwd=t,
                           env={**{k: v for k, v in os.environ.items() if k not in ("REUSE", "ROWS_STATE", "ROWS_LIVE", "SEL_STATE")}, "HOME": t, "CALLS": f"{t}/calls", "ANSWERS": f"{t}/answers", **(env or {})})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertNotIn("Traceback", r.stdout + r.stderr)
        self.calls = [json.loads(l) for l in open(f"{t}/calls")]
        return sorted(c[0] for c in self.calls), r.stdout
    def saved(self, n): return json.load(open(f"{self.t}/mrm-bot/state/{n}_{P1}_now.json"))

    def test_a_plate_whose_check_breaks_does_not_take_the_other_lines_with_it(self):
        """a half-written catalogue file: finish.py sees that the plate has no line (and runs this once more); the other plate keeps its own"""
        Q = "TST5678"; real = subprocess.run
        def run(cmd, **k):
            t = k["cwd"]; open(f"{t}/batch/ids.txt", "a").write(f"{Q} 7000002 800002\n"); os.makedirs(f"{t}/mrm-bot/s2", exist_ok=True); open(f"{t}/mrm-bot/s2/cat_{P1}.json", "w").write('{"cat": [["a", ')
            shutil.copy(f"{t}/mrm-bot/state/rows_{P1}_now.json", f"{t}/mrm-bot/state/rows_{Q}_now.json"); self.r = real([*cmd, Q], **k); return subprocess.CompletedProcess(cmd, 0, "", "")
        subprocess.run = run
        try: self.go()
        finally: subprocess.run = real
        self.assertEqual(self.r.returncode, 1); self.assertIn("JSONDecodeError", self.r.stderr); self.assertNotIn(f"{P1}: ", self.r.stdout); self.assertRegex(self.r.stdout, rf"(?m)^{Q}: .*TOTAL RM")

    def test_reused_case_opens_no_page(self):
        n, out = self.go(env={"REUSE": P1, "ROWS_STATE": "1"}, fresh={}); self.assertEqual(n, [], out); self.assertIn("TOTAL RM9,000.00", out)
    def test_comments_come_from_the_rows(self):
        n, out = self.go(env={"ROWS_STATE": "1", "SEL_STATE": P1}); self.assertEqual(n, ["adjtotal.mjs", "emptycond.mjs"], out)
        self.assertNotIn("QTY2 NO CMT", out); self.assertIn(f"{P1}: OK", out); self.assertEqual(self.saved("sel"), {"CP": ["saved"]})
    def test_a_missing_comment_is_still_found(self):
        _, out = self.go([ROWS[0], row("Bumper Rear Sensor", "2")], env={"ROWS_STATE": "1", "SEL_STATE": P1}); self.assertIn("QTY2 NO CMT Bumper Rear Sensor", out)
    def test_short_rows_still_need_the_comment_page(self):
        n, out = self.go([x[:4] for x in ROWS], env={"ROWS_STATE": "1", "SEL_STATE": P1}, answers={"cmtread.mjs": '[["Bumper Rear Sensor","LH & RH"]]'})
        self.assertEqual(n, ["adjtotal.mjs", "cmtread.mjs", "emptycond.mjs"], out); self.assertNotIn("QTY2 NO CMT", out)
    def test_everything_live_is_read_at_the_same_time(self):
        n, out = self.go(); self.assertEqual(n, ["adjtotal.mjs", "emptycond.mjs", "rows.mjs", "selstate.mjs"], out)
        self.assertLess(max(c[1] for c in self.calls), min(c[2] for c in self.calls), "the four reads must overlap")
        self.assertEqual(self.saved("sel"), SEL); self.assertEqual(self.saved("rows"), ROWS); self.assertIn("TOTAL RM8,500.00", out)
    def test_rows_live_reads_the_rows_again(self):
        n, out = self.go(env={"ROWS_STATE": "1", "ROWS_LIVE": P1, "SEL_STATE": P1}); self.assertEqual(n, ["adjtotal.mjs", "emptycond.mjs", "rows.mjs"], out); self.assertEqual(self.saved("rows"), ROWS)
    def test_rows_that_come_back_empty_are_read_again(self):
        n, out = self.go(env={"ROWS_PAUSE": "0"}, answers={"rows.mjs": ["", "Error: page closed [x", json.dumps(ROWS)]}); self.assertEqual(n.count("rows.mjs"), 3, out)
        self.assertEqual(self.saved("rows"), ROWS); self.assertIn(f"{P1}: OK", out)
    def test_no_rows_at_all_is_not_ok(self):
        _, out = self.go(env={"ROWS_PAUSE": "0"}, answers={"rows.mjs": ""}); self.assertIn("ROWS NOT READ", out); self.assertNotIn(f"{P1}: OK", out)
    def test_empty_condition_and_low_total_are_shown(self):   # a locked row ("(readonly)") cannot take a condition: not shown (website rule)
        _, out = self.go(answers={"emptycond.mjs": f'{P1} ["Door Mirror LH", "Bumper Rear Sensor (readonly)"]', "adjtotal.mjs": f'{P1} 5,000.00 []'})
        self.assertIn('EMPTY COND ["Door Mirror LH"]', out); self.assertIn("TOTAL RM5,000.00  < 6000 !", out)
    # review 2026-12-22: a page that was slow once went on the case as "please check"
    SLOW = {"emptycond.mjs": f"{P1} NOT READ (the page did not load)", "selstate.mjs": "NOTLOADED", "adjtotal.mjs": f"{P1} ? (no RM total on the page)"}
    GOOD = {"emptycond.mjs": f"{P1} []", "selstate.mjs": json.dumps(SEL), "adjtotal.mjs": f'{P1} 8,500.00 ["8,500.00"]'}
    def test_a_page_that_did_not_load_is_read_once_more(self):
        n, out = self.go(answers={k: [v, self.GOOD[k]] for k, v in self.SLOW.items()})
        self.assertEqual(n, ["adjtotal.mjs"] * 2 + ["emptycond.mjs"] * 2 + ["rows.mjs"] + ["selstate.mjs"] * 2, out)
        self.assertIn(f"{P1}: OK  TOTAL RM8,500.00", out); self.assertEqual(self.saved("sel"), SEL)
    def test_a_page_that_did_not_load_twice_is_said_and_nothing_is_not_clean(self):
        for slow in (self.SLOW, {k: "" for k in self.SLOW}, {k: "page.goto: Timeout 30000ms exceeded." for k in self.SLOW}):
            n, out = self.go(answers=slow); self.assertEqual(len(n), 7, out)
            for x in ("EMPTY COND NOT READ", "SELECT PARTS NOT READ", "TOTAL RM?  NOT READ !"): self.assertIn(x, out)
            self.assertRaises(ValueError, self.saved, "sel")   # the ticks of an earlier run are not left behind as if they were these
    def test_a_line_of_an_error_beside_the_answer_changes_nothing(self):
        n, out = self.go(answers={k: "(node:12) Warning: x\n" + v + "\nWarning: y" for k, v in self.GOOD.items()}); self.assertEqual(len(n), 4, out)
        self.assertIn(f"{P1}: OK  TOTAL RM8,500.00", out); self.assertEqual(self.saved("sel"), SEL)


if __name__ == "__main__": unittest.main()
