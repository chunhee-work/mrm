#!/usr/bin/env python3
"""Tests of phase_a.py: python3 tools/batch/test_phase_a.py   (nothing reaches Merimen: every read is a stub)"""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, types, unittest
from unittest import mock
_TMP = tempfile.TemporaryDirectory(); os.makedirs(os.path.join(_TMP.name, "mrm-bot", "state"))
os.environ["HOME"] = _TMP.name   # mrm.py opens ~/mrm-bot/state/run.lock at import: keep it out of the real home
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phase_a as A


class NewIdsMac(unittest.TestCase):
    """step 4 on the Mac: the case this batch made, taken from the worklist"""
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.b = self.d.name; self.sleeps = []; self.reads = 0
        self.old = A.time.sleep; A.time.sleep = self.sleeps.append

    def tearDown(self):
        A.time.sleep = self.old; self.d.cleanup()

    def before(self, p, cases):
        with open(os.path.join(self.b, f"create_before_{p}.json"), "w") as f: json.dump(cases, f)

    def go(self, plates, lists, I=None, **k):
        """lists[0] = the read s4 has already made, the others = what the next reads give (the last one repeats)"""
        def read():
            self.reads += 1; return lists[min(self.reads, len(lists) - 1)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out): I = A.new_ids_mac(plates, self.b, dict(I or {}), lists[0], read, **k)
        self.out = out.getvalue(); return I

    def test_case_that_shows_late_is_found(self):
        self.before("AAA1", ["11"])
        I = self.go(["AAA1"], ["AAA1 11 e1\nZZZ9 5 e5", "AAA1 11 e1", "AAA1 11 e1\nAAA1 12 e2"])
        self.assertEqual(I, {"AAA1": ("12", "e2")}); self.assertEqual(self.reads, 2); self.assertEqual(len(self.sleeps), 2)

    def test_case_already_there_costs_no_second_read(self):
        self.before("AAA1", []); self.before("BBB2", [])
        I = self.go(["AAA1", "BBB2"], ["AAA1 12 e2\nBBB2 13 e3"])
        self.assertEqual(I, {"AAA1": ("12", "e2"), "BBB2": ("13", "e3")}); self.assertEqual((self.reads, self.sleeps), (0, []))

    def test_earlier_claim_is_never_taken_and_the_wait_ends(self):
        self.before("AAA1", ["11"])
        self.assertEqual(self.go(["AAA1"], ["AAA1 11 e1"]), {})
        self.assertTrue(3 <= self.reads <= 8, self.reads); self.assertLessEqual(sum(self.sleeps), 30)

    def test_two_new_cases_stop_once_and_are_not_waited_for(self):
        self.before("AAA1", []); self.before("BBB2", [])
        I = self.go(["AAA1", "BBB2"], ["AAA1 12 e2\nAAA1 14 e4", "AAA1 12 e2\nAAA1 14 e4\nBBB2 13 e3"])
        self.assertEqual(I, {"BBB2": ("13", "e3")}); self.assertEqual(self.out.count("STOP: AAA1 2 new open cases"), 1, self.out); self.assertEqual(self.reads, 1)

    def test_ids_file_wins_and_a_plate_without_a_create_try_is_not_waited_for(self):
        I = self.go(["AAA1", "BBB2", "CCC3"], ["AAA1 99 e9\nBBB2 20 e0\nBBB2 21 e1"], I={"AAA1": ("12", "e2")})
        self.assertEqual(I, {"AAA1": ("12", "e2"), "BBB2": ("21", "e1")}); self.assertEqual(self.reads, 0)

    def test_no_record_and_a_second_accident_is_never_guessed(self):
        self.assertEqual(self.go(["AAA1"], ["AAA1 11 e1"], never={"AAA1"}), {})

    def test_the_case_the_create_named_is_taken_and_no_other(self):
        """review round 4 (2026-12-23): a colleague's new case of the same car was taken when it showed first, and two new ones were a STOP although the create had said which one is ours"""
        self.before("AAA1", [])
        with mock.patch.object(A, "MADE", {"AAA1": ("12", "e2")}):
            self.assertEqual(self.go(["AAA1"], ["AAA1 14 e4", "AAA1 14 e4\nAAA1 12 e2"]), {"AAA1": ("12", "e2")}); self.assertEqual(self.reads, 1)      # 14 shows first: waited for
            self.assertNotIn("STOP", self.out); self.assertIn("AAA1: case 12 is this batch's (the create named it); also new in the worklist: 14", self.out)
            self.reads = 0; self.assertEqual(self.go(["AAA1"], ["AAA1 14 e4"]), {}); self.assertNotIn("STOP", self.out)      # it never shows: main() goes on with the numbers the create gave
            self.assertEqual(self.go(["AAA1"], ["AAA1 14 e4\nZZZ9 12 e2"]), {"AAA1": ("14", "e4")})      # a number that is another plate's says nothing


class Unsure(unittest.TestCase):
    """A plate whose Next may have gone out but whose result nobody knows: phase_a must say "a case may exist" (a case without an Adjuster
    is not in the worklist, so a re-run would make a second one)."""
    def test_only_an_unknown_result_is_unsure(self):
        U = A.unsure(["TST1A: branch=1 rep=1 MSG=[] => act_clmreg caseid=?",
                      'TST1B: branch=1 MSG=["must have Handling Insurer indicated"] HINT=[] => dsp_clmreg caseid=?',
                      "TST1C: branch=1 mgr=1 adj=1 => dsp_clmheader caseid=7000001",
                      "TST1D: ERR page.goto: net::ERR_CONNECTION_RESET",
                      'TST1E: branch=1 MSG=["x"] DUPCONFIRM => dsp_clmreg caseid=?',
                      "TST1F: WAIT ceiling page after Next", "", "some other text => x"])
        self.assertEqual(sorted(U), ["TST1A", "TST1D", "TST1E"])

    def test_the_forms_own_hint_is_not_merimens_answer(self):
        """createpar2 go: something was sent and no page came back. The form's fixed hint stands in HINT=, never in MSG=: not a refusal
        (sending it again would make a second case), so the plate stops for a look."""
        l = 'TST1A: branch=1 MSG=[] HINT=["must have Handling Insurer indicated"] => dsp_clmreg caseid=?'
        self.assertFalse(A.form_refused(l)); self.assertEqual(sorted(A.unsure([l])), ["TST1A"])
        l = 'TST1A: branch=1 MSG=["must have Handling Insurer indicated"] => dsp_clmreg caseid=?'
        self.assertTrue(A.form_refused(l)); self.assertEqual(A.unsure([l]), {})

    def test_the_last_try_counts(self):
        U = A.unsure(["TST1A: MSG=[] => act_clmreg caseid=?", "TST1A: mgr=1 adj=1 => dsp_clmheader caseid=7000001",
                      'TST1B: MSG=["must have Handling Insurer"] => dsp_clmreg caseid=?', "TST1B: ERR timeout"])
        self.assertEqual(sorted(U), ["TST1B"])


class CreateGo(unittest.TestCase):
    """step 3 on the Mac: ONE run of the create script fills, checks and sends every form; only a plate whose form never went out is tried again (once)"""
    OK1, OK2 = "AAA1: mgr=1 adj=1 => dsp_clmheader caseid=7000001", "BBB2: mgr=1 adj=1 => dsp_clmheader caseid=7000002"
    F1, F2 = "AAA1 FILL v=next2 branch=1 rep=29709 {}", "BBB2 FILL v=next2 branch=1 rep=29709 {}"
    S1, S2 = "AAA1 SENDING", "BBB2 SENDING"

    def setUp(self):
        self.old = (A.run, A.wait_login); self.calls = []; self.logins = 0; self.started = False; A.wait_login = self._login
        p = mock.patch.object(sys, "argv", ["phase_a.py", tempfile.gettempdir()]); p.start(); self.addCleanup(p.stop)

    def tearDown(self):
        A.run, A.wait_login = self.old

    def _login(self, *a, **k):
        self.logins += 1

    def go(self, *outs):
        """outs[n] = the lines the n-th run of the script prints, or an exception it raises"""
        def run(*a, **k):
            self.calls.append(a); o = outs[min(len(self.calls), len(outs)) - 1]
            if isinstance(o, Exception): raise o
            return "\n".join(o) + "\n"
        A.run = run; buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try: r = A.create_go(["AAA1", "BBB2"], "cases.json", {"AAA1": "29709", "BBB2": None}, started=self.started)
            except SystemExit as e: r = "STOP"; self.assertNotIn(e.code, (0, None))
        self.out = buf.getvalue(); return r

    def plates(self):
        return [c[1] for c in self.calls]

    def test_one_run_when_all_is_well(self):
        res, uns, left = self.go([self.F1, self.F2, self.S1, self.S2, self.OK2, self.OK1])
        self.assertEqual(self.plates(), ["AAA1,BBB2"]); self.assertEqual(self.calls[0][3:5], ("cases.json", "go"))
        self.assertEqual(json.loads(self.calls[0][5]), {"AAA1": "29709"})      # no known workshop = nothing asked for
        self.assertEqual(sorted(res), [self.OK1, self.OK2]); self.assertEqual(uns, {})

    def test_only_the_plate_that_was_not_sent_goes_again_after_a_logout(self):
        res, uns, left = self.go([self.F1, self.S1, "BBB2: NOTSENT LOGGEDOUT", self.OK1], [self.F2, self.S2, self.OK2])
        self.assertEqual(self.plates(), ["AAA1,BBB2", "BBB2"]); self.assertEqual(self.logins, 1); self.assertEqual(uns, {})
        self.assertIn(self.OK1, res); self.assertIn(self.OK2, res)

    def test_a_sent_plate_without_a_result_is_unsure_and_never_sent_again(self):
        res, uns, left = self.go([self.F1, self.F2, self.S1, self.S2, self.OK1])
        self.assertEqual(self.plates(), ["AAA1,BBB2"]); self.assertEqual(list(uns), ["BBB2"]); self.assertIn("no result line", uns["BBB2"])

    def test_a_run_that_is_cut_off_still_counts_what_it_printed(self):
        cut = subprocess.TimeoutExpired(["node"], 2400, output="\n".join([self.F1, self.F2, self.S1, self.S2, self.OK1]).encode())
        res, uns, left = self.go(cut)
        self.assertEqual(self.plates(), ["AAA1,BBB2"]); self.assertEqual(res, [self.OK1]); self.assertEqual(list(uns), ["BBB2"])

    def test_an_old_copy_of_the_script_only_fills_and_stops(self):
        for out in ([self.F1, self.F2], [self.F1, "BBB2: ERR page.goto: Timeout"], ["AAA1: ERR x", "BBB2: ERR x"]):
            self.calls = []
            self.assertEqual(self.go(out), "STOP", out); self.assertEqual(len(self.calls), 1); self.assertIn("sync.sh install", self.out)

    def test_a_copy_that_leaves_no_mark_before_next_is_never_started(self):
        """review round 4 (2026-12-23): it knows the word "go", so nothing noticed it: a run cut off after Next left no trace and the next one made a second case"""
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mrm-bot", "createpar2_sinar.mjs")) as f: ours = f.read()
        self.assertIn(A.GO_MARK, ours)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(A, "H", d):
            for text, end in ((ours, "ran"), (ours.replace(A.GO_MARK, "WK&&process.env.BATCH_DIR"), "STOP")):
                with open(os.path.join(d, "createpar2_sinar.mjs"), "w") as f: f.write(text)
                self.calls = []; r = self.go([self.F1, self.F2, self.S1, self.S2, self.OK1, self.OK2])
                self.assertEqual(r if r == "STOP" else "ran", end); self.assertEqual(len(self.calls), int(end == "ran"))
            self.assertIn("nothing was submitted: FORCE=1 bash tools/mrm-bot/sync.sh install", self.out)

    def test_a_wrong_workshop_stops_the_batch(self):
        bad = "NOTSENT workshop not matched: BBB2 rep=88888"
        self.assertEqual(self.go(["AAA1: " + bad, "BBB2: " + bad]), "STOP"); self.assertEqual(len(self.calls), 1); self.assertIn("STOP: workshop not matched", self.out)

    def test_a_wrong_workshop_found_after_another_plate_was_sent_stops_only_its_plate(self):
        bad = "BBB2: NOTSENT workshop not matched: BBB2 rep=88888"
        res, uns, left = self.go([self.F1, self.S1, "BBB2: NOTSENT LOGGEDOUT", self.OK1], [bad])
        self.assertEqual(left, ["BBB2"]); self.assertEqual(uns, {}); self.assertIn(self.OK1, res); self.assertIn("STOP: BBB2 not created, nothing was sent: workshop not matched", self.out)
        self.calls = []; self.started = True      # the retry of a rejected form: the other cases of the batch are made already
        res, uns, left = self.go(["AAA1: " + bad[6:], bad]); self.assertEqual(left, ["AAA1", "BBB2"]); self.assertEqual(len(self.calls), 1)

    def test_a_run_cut_off_before_any_press_is_tried_again(self):
        cut = subprocess.TimeoutExpired(["node"], 2400, output=self.F1)
        res, uns, left = self.go(cut, [self.F1, self.F2, self.S1, self.S2, self.OK1, self.OK2])
        self.assertEqual(self.plates(), ["AAA1,BBB2", "AAA1,BBB2"]); self.assertEqual((uns, left), ({}, []))

    def test_waits_are_shown_but_are_no_result(self):
        w = "AAA1: WAIT ceiling model list"; res, uns, left = self.go([w, self.F1, self.F2, self.S1, self.S2, self.OK2])
        self.assertIn(w, res); self.assertEqual(list(uns), ["AAA1"]); self.assertEqual(left, [])

    def test_the_workshops_the_owner_uses(self):
        self.assertEqual(A.wanted({"workshopMatch": "Extreme Auto Car Care"}), "72619"); self.assertEqual(A.wanted({"workshopMatch": "Sinar"}), "29709")
        for c in ({}, {"workshopMatch": None}, {"workshopMatch": "Another Motor"}): self.assertIsNone(A.wanted(c))

    def test_not_sent_twice_is_reported_and_the_others_go_on(self):
        res, uns, left = self.go([self.F2, self.S2, "AAA1: NOTSENT page.goto: Timeout", self.OK2], ["AAA1: NOTSENT page.goto: Timeout"])
        self.assertEqual(self.plates(), ["AAA1,BBB2", "AAA1"]); self.assertEqual((uns, left), ({}, ["AAA1"])); self.assertIn(self.OK2, res)
        self.assertIn("STOP: AAA1 not created, nothing was sent", self.out); self.assertIn("Timeout", self.out)

    def test_a_crash_before_any_line_is_tried_again(self):
        res, uns, left = self.go(["Error: connect ECONNREFUSED"], [self.F1, self.F2, self.S1, self.S2, self.OK1, self.OK2])
        self.assertEqual(self.plates(), ["AAA1,BBB2", "AAA1,BBB2"]); self.assertEqual(uns, {}); self.assertEqual(len(res), 2)


class Step3(unittest.TestCase):
    """main() on the Mac up to step 4 with stubs: what is sent to Merimen, what is written to ids.txt, what is said"""
    class Reached(Exception):
        """step 5 was reached: the test ends here"""

    def main(self, creates, lists, plates=("AAA1", "BBB2"), worker=False, marks=None, cut=0, cut_read=0, beside=None):
        """creates[n] = the lines of the n-th create run; lists[n] = the n-th worklist read (the last one repeats); marks = files an earlier run left in the batch folder
        (None = an empty file, a text = as it is); beside = the same for another website case's batch (folder web_other); cut / cut_read = the whole run is killed in that create run / that worklist read"""
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d); self.b = b = os.path.join(d, "batch"); H = os.path.join(d, "h"); runs, reads, sleeps = [], [], []
        for x in (os.path.join(b, "data"), os.path.join(b, "report"), os.path.join(H, "s2")): os.makedirs(x)
        with open(os.path.join(H, "model_opts_sinar.json"), "w") as f: json.dump({"TOYOTA": [{"v": "1", "t": "VIOS"}]}, f)
        for p in plates:
            with open(os.path.join(b, "data", p + ".json"), "w") as f: json.dump({"case": {"veh": {"make": "TOYOTA"}, "workshopMatch": "Sinar"}, "report": {"veh": {}}}, f)
            open(os.path.join(b, "report", f"rows_{p}.json"), "w").close()
        if beside: os.makedirs(os.path.join(d, "web_other"))
        for folder, files in ((b, marks), (os.path.join(d, "web_other"), beside)):
            for name, what in (files or {}).items():
                with open(os.path.join(folder, name), "w") as f: f.write("" if what is None else what if isinstance(what, str) else json.dumps(what))
        def safe(name, *a, **k):
            if name == "createpar2_sinar.mjs": return run(name, *a)
            if name != "wl.mjs": raise self.Reached(name)
            reads.append(1)
            if len(reads) == cut_read: raise KeyboardInterrupt
            return "\n".join(lists[min(len(reads), len(lists)) - 1]) + "\n"
        def run(name, *a, **k):
            if worker and a[-1] == "submit":      # the create script's own mark, written the moment before it presses Next
                for p in a[0].split(","): open(os.path.join(b, "create_next_" + p), "w").close()
            runs.append((a[0],) + a[3:]); out = creates[min(len(runs), len(creates)) - 1]
            for l in out:      # ... and on the Mac (word "go"), in the folder phase_a names
                if l.endswith(" SENDING"): open(os.path.join(k["env"]["BATCH_DIR"], "create_next_" + l.split()[0]), "w").close()
            if len(runs) == cut: raise KeyboardInterrupt
            return "\n".join(out) + "\n"
        stubs = {"H": H, "safe": safe, "run": run, "wait_login": lambda *a, **k: None, "pick": lambda *a: {"pick": "1", "status": "OK", "text": "VIOS", "top": []},
                 "UNSURE": {}, "MADE": {}, "NOT_SENT": set(), "T": {}, "LANES": False, "WORKER": worker, "CREATE_NOTE": {}}
        jev = types.ModuleType("judgments"); jev.ask = jev.answer = None      # never the outside service
        with contextlib.ExitStack() as st:
            for k, v in stubs.items(): st.enter_context(mock.patch.object(A, k, v, create=True))
            st.enter_context(mock.patch.object(A.time, "sleep", sleeps.append))
            st.enter_context(mock.patch.dict(sys.modules, {"judgments": jev}))
            st.enter_context(mock.patch.object(sys, "argv", ["phase_a.py", b, *plates])); out = io.StringIO(); st.enter_context(contextlib.redirect_stdout(out))
            try: A.main(); end = "ended"
            except self.Reached as e: end = "step 5"
            except KeyboardInterrupt: end = "killed"
            except SystemExit as e: end = f"exit {e.code}"
            except OSError as e: end = e.strerror
        self.runs, self.reads, self.sleeps, self.out = runs, len(reads), sleeps, out.getvalue()
        self.marks = sorted(x for x in os.listdir(b) if x.startswith(("create_next_", "create_unsure_")))
        self.ids = None
        if os.path.exists(os.path.join(b, "ids.txt")):
            with open(os.path.join(b, "ids.txt")) as f: self.ids = f.read().split("\n")[:-1]
        return end

    G = CreateGo; OTHER = "ZZZ9 6000000 e0"; W1, W2 = "AAA1 7000001 e1", "BBB2 7000002 e2"
    FULL = [G.F1, G.F2, G.S1, G.S2, G.OK1, G.OK2]
    NO = "BBB2: mgr=? adj=? MSG=[must have Handling Insurer indicated] => dsp_clmreg caseid=?"

    def test_two_plates_one_run_of_the_create_script(self):
        self.assertEqual(self.main([self.FULL], [[self.OTHER], [self.OTHER, self.W1, self.W2]]), "step 5")
        self.assertEqual(self.runs, [("AAA1,BBB2", "go", '{"AAA1": "29709", "BBB2": "29709"}')]); self.assertEqual(self.ids, [self.W1, self.W2]); self.assertEqual(self.reads, 2)

    def test_a_form_merimen_did_not_accept_goes_again_alone_after_20_s(self):
        end = self.main([[self.G.F1, self.G.F2, self.G.S1, self.G.S2, self.G.OK1, self.NO], [self.G.F2, self.G.S2, self.G.OK2]], [[self.OTHER], [self.OTHER, self.W1, self.W2]])
        self.assertEqual(end, "step 5"); self.assertEqual([r[0] for r in self.runs], ["AAA1,BBB2", "BBB2"]); self.assertEqual(self.sleeps, [20]); self.assertEqual(self.ids, [self.W1, self.W2]); self.assertNotIn("STOP", self.out)

    def test_nothing_sent_ends_the_run_without_waiting_for_the_worklist(self):
        no = [p + ": NOTSENT page.goto: Timeout" for p in ("AAA1", "BBB2")]
        self.assertEqual(self.main([no], [[self.OTHER]]), "exit 1"); self.assertEqual(len(self.runs), 2); self.assertEqual(self.reads, 2); self.assertEqual(self.ids, [])
        for p in ("AAA1", "BBB2"): self.assertIn(f"STOP: {p} not created, nothing was sent: page.goto: Timeout", self.out)

    def test_a_form_that_went_out_without_an_answer_is_never_sent_again(self):
        end = self.main([[self.G.F1, self.G.F2, self.G.S1, self.G.S2, self.G.OK1]], [[self.OTHER], [self.OTHER, self.W1]])
        self.assertEqual(end, "step 5"); self.assertEqual(len(self.runs), 1); self.assertEqual(self.ids, [self.W1]); self.assertIn("STOP: BBB2 a case may exist", self.out)

    def test_a_logout_after_the_forms_went_out_sends_nothing_again(self):
        end = self.main([[self.G.F1, self.G.F2, self.G.S1, self.G.S2, self.G.OK1, "BBB2: ERR LOGGEDOUT"]], [[self.OTHER], [self.OTHER, self.W1, self.W2]])
        self.assertEqual(end, "step 5"); self.assertEqual(len(self.runs), 1); self.assertEqual(self.ids, [self.W1, self.W2])

    # website worker: Merimen's worklist shows a case only once it has an Adjuster, and the name saved on the website was not in its list
    DRY, NOADJ = "AAA1 FILL v=next2 rep=29709 {}", "AAA1: mgr=1 adj=0 => dsp_clmheader caseid=7000001"

    def test_website_worker_a_case_the_worklist_does_not_show_goes_on_with_the_numbers_the_create_gave(self):
        self.assertEqual(self.main([[self.DRY], [self.NOADJ + " extid=88"]], [[self.OTHER]], ("AAA1",), worker=True), "step 5")
        self.assertEqual((self.ids, len(self.runs), self.reads, self.sleeps), (["AAA1 7000001 88"], 2, 3, [8])); self.assertNotIn("STOP", self.out)
        # the run was cut off right after the create: the next one finds both numbers in its mark and makes no second case
        self.assertEqual(self.main([["never"]], [[self.OTHER]], ("AAA1",), worker=True, marks={"create_submitted_AAA1": {"before": [], "made": "7000001", "ext": "88"}, "create_next_AAA1": 1}), "step 5")
        self.assertEqual((self.ids, self.runs), (["AAA1 7000001 88"], [])); self.assertIn("AAA1: case 7000001 made by this batch, not created again", self.out)

    def test_on_the_mac_too_a_case_the_worklist_does_not_show_goes_on_and_is_never_made_twice(self):
        S = [self.G.F1, self.G.S1]
        self.assertEqual(self.main([S + [self.NOADJ + " extid=88"]], [[self.OTHER]], ("AAA1",)), "step 5"); self.assertEqual((self.ids, len(self.runs)), (["AAA1 7000001 88"], 1)); self.assertNotIn("STOP", self.out)
        # one number only, or a number that is another plate's: nobody can go on with it, and the next run of the batch does not send the form again
        for said, lists, why in ((self.NOADJ, [[self.OTHER]], "case 7000001 was made, its second number was not on the page"),
                                 (self.NOADJ.replace("7000001", "6000000 extid=5"), [[self.OTHER]], "case 6000000, which was open before this create"),
                                 (self.NOADJ + " extid=88", [[self.OTHER], [self.OTHER, "YYY8 7000001 88"]], "case 7000001, which is the one of YYY8")):
            self.assertEqual(self.main([S + [said]], lists, ("AAA1",)), "exit 1", self.out); self.assertEqual(self.ids, []); self.assertIn("STOP: AAA1 a case may exist", self.out); self.assertIn(why, self.out)
            self.assertTrue(os.path.exists(os.path.join(self.b, "create_unsure_AAA1")))

    CUT = {"create_submitted_AAA1": None, "create_next_AAA1": 1}      # Next was pressed, then the disk was full: the mark is there and empty

    def test_website_worker_a_mark_nobody_can_read_never_leads_to_a_second_submit(self):
        """review round 4 (2026-12-23): the next run read it as "nothing was ever submitted", wrote a new mark whose list "before" held the new
        case already, and sent the form again: two cases of one claim"""
        for marks, size in ((self.CUT, 0), ({**self.CUT, "create_submitted_AAA1": '{"before": ["6'}, 14), ({**self.CUT, "create_submitted_AAA1": '"x"'}, 3), ({"create_next_AAA1": 1}, None)):
            for lists in ([[self.OTHER]], [[self.OTHER, self.W1]]):      # its case shows or not: nobody knows which rows were there before
                self.assertEqual(self.main([[self.DRY], [self.G.OK1]], lists, ("AAA1",), worker=True, marks=marks), "exit 1", self.out); self.assertEqual((self.runs, self.ids or []), ([], []))
                self.assertIn("STOP: AAA1 not created again: an earlier submit of this batch did not report its result and the record of it cannot be read: a case may exist (playbook 02)", self.out)
                self.assertEqual(self.marks, ["create_next_AAA1"]); f = os.path.join(self.b, "create_submitted_AAA1")
                self.assertEqual(os.path.getsize(f) if os.path.exists(f) else None, size)      # and it is not written anew

    def test_website_worker_a_mark_of_another_case_nobody_can_read_holds_the_plate(self):
        go = lambda beside, lists=([self.OTHER], [self.OTHER, self.W1]): self.main([[self.DRY], [self.G.OK1]], lists, ("AAA1",), worker=True, beside=beside)
        self.assertEqual(go(self.CUT), "exit 1"); self.assertEqual(self.runs, []); self.assertIn("STOP: AAA1 not created: another website case (web_other) pressed Create for this plate and its result is not known", self.out)
        self.assertEqual(go({**self.CUT, "ids.txt": "AAA1 6500000 e9\n"}), "step 5", self.out); self.assertEqual((len(self.runs), self.ids), (2, [self.W1]))      # that batch has its case, and it is not open any more
        self.assertEqual(go({**self.CUT, "ids.txt": "AAA1 6500000 e9\n"}, [["AAA1 6500000 e9"]]), "exit 1"); self.assertIn("another website case already made open case 6500000 (web_other)", self.out)
        self.assertEqual(go({"create_submitted_AAA1": None}), "step 5", self.out); self.assertEqual((len(self.runs), self.ids), (2, [self.W1]))      # it never pressed Next

    def test_website_worker_an_open_case_of_the_car_that_nobody_here_made_is_looked_at_before_anything_is_created(self):
        """review round 4 (2026-12-23; owner 2026-12-15: nothing is created while a case of the plate is open, whoever made it): the worker read the
        row, wrote it down as "before" and pressed Create, through Merimen's own warning. A second case of one claim cannot be undone"""
        OLD, OLD2 = "AAA1 6500000 e9", "AAA1 6500001 e8"; stop = "STOP: AAA1 not created: another Merimen case of this plate is open already: "
        for rows, said in (([OLD], "6500000"), ([OLD2, self.OTHER, OLD], "6500001, 6500000")):
            self.assertEqual(self.one([["never"]], [rows]), "exit 1", self.out); self.assertEqual((self.runs, self.ids, self.marks), ([], [], [])); self.assertIn(stop + said + " (playbook 02)", self.out)
        # somebody on our side compared the two and wrote the number down: another accident of the car
        go = lambda ok, *rows, **k: self.one([[self.DRY], [self.G.OK1]], [list(rows), [*rows, self.W1]], marks={"create_ok_AAA1": ok}, **k)
        self.assertEqual(go("6500000\n", OLD), "step 5", self.out); self.assertEqual((len(self.runs), self.ids), (2, [self.W1])); self.assertNotIn("STOP", self.out)
        self.assertEqual(go("6500000", OLD, OLD2), "exit 1"); self.assertEqual(self.runs, []); self.assertIn(stop + "6500001 (", self.out)      # only that one
        for ok in ("", "650000", "65000001"): self.assertEqual(go(ok, OLD), "exit 1", ok); self.assertEqual(self.runs, [])      # no number, or not the whole of it
        # the same for a case that another website case made
        beside = {"ids.txt": "AAA1 6500000 e9\n"}
        self.assertEqual(go("", OLD, beside=beside), "exit 1"); self.assertIn("another website case already made open case 6500000 (web_other)", self.out)
        self.assertEqual(go("6500000", OLD, beside=beside), "step 5", self.out); self.assertEqual((len(self.runs), self.ids), (2, [self.W1]))

    def test_website_worker_a_row_is_this_batchs_case_only_when_next_was_pressed(self):
        """a run that was cut off while it filled the form left its list "before" and nothing else: a case of the car that shows since then is
        somebody else's, and the worker went on in it"""
        marks = {"create_submitted_AAA1": {"before": []}}
        self.assertEqual(self.one([["never"]], [[self.OTHER, self.W1]], marks=marks), "exit 1", self.out); self.assertEqual((self.runs, self.ids), ([], []))
        self.assertIn("STOP: AAA1 not created: another Merimen case of this plate is open already: 7000001", self.out); self.assertNotIn("made by this batch", self.out)
        self.assertEqual(self.one([[self.DRY], [self.G.OK1]], [[self.OTHER], [self.OTHER, self.W1]], marks=marks), "step 5"); self.assertEqual((len(self.runs), self.ids), (2, [self.W1]))
        self.assertEqual(self.one([["never"]], [[self.OTHER, self.W1]], marks={**marks, "create_next_AAA1": 1}), "step 5"); self.assertEqual((self.runs, self.ids), ([], [self.W1]))

    def test_website_worker_merimens_own_warning_is_said_in_every_run_of_the_case(self):
        """the list shows no case without an Adjuster and none that was handed in; Merimen's page "already an active claim" does"""
        dup = self.G.OK1.replace("mgr=", "DUPCONFIRM mgr=", 1); self.assertIn("DUPCONFIRM", dup); note = "NOTE AAA1: Merimen said that this car has an active claim already"
        self.assertEqual(self.one([[self.DRY], [dup]], [[self.OTHER], [self.OTHER, self.W1]]), "step 5"); self.assertIn(note, self.out); self.assertNotIn("STOP", self.out)
        with open(os.path.join(self.b, "create_submitted_AAA1")) as f: mark = json.load(f)
        self.assertEqual(self.one([["never"]], [[self.OTHER, self.W1]], marks={"create_submitted_AAA1": mark, "create_next_AAA1": 1, "ids.txt": self.W1 + "\n"}), "step 5"); self.assertIn(note, self.out)
        self.assertEqual(self.one([[self.DRY], [self.G.OK1]], [[self.OTHER], [self.OTHER, self.W1]]), "step 5"); self.assertNotIn("NOTE", self.out)

    def test_website_worker_a_disk_too_full_for_the_mark_sends_nothing(self):
        with mock.patch.object(A.os, "fsync", side_effect=OSError(28, "No space left on device")):
            self.assertEqual(self.main([[self.DRY], [self.G.OK1]], [[self.OTHER]], ("AAA1",), worker=True), "No space left on device")
        self.assertEqual([r for r in self.runs if "submit" in r], []); self.assertEqual([x for x in os.listdir(self.b) if "create_" in x], [])

    def test_a_file_is_written_whole_or_stays_as_it_was(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "x"); A.put(f, "one"); A.put(f, "two")
            for broken in ("fsync", "replace"):
                with mock.patch.object(A.os, broken, side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError): A.put(f, "three")
                with open(f) as g: self.assertEqual((g.read(), os.listdir(d)), ("two", ["x"]))

    def test_marks_go_in_the_order_that_says_nothing_wrong_when_it_is_cut_off(self):
        """create_next_ alone means "a case may exist, nobody can say": a refused form that takes both away takes that one first"""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sys, "argv", ["phase_a.py", d]):
            for x in ("create_submitted_AAA1", "create_next_AAA1"):
                with open(os.path.join(d, x), "w") as f: f.write('{"before": []}')
            real, gone = os.remove, []
            def remove(p):
                if gone: raise KeyboardInterrupt      # killed between the two
                gone.append(p); real(p)
            with mock.patch.object(A.os, "remove", remove), self.assertRaises(KeyboardInterrupt): A.submit_result("AAA1", ['AAA1: mgr=? adj=? MSG=["bad date"] HINT=[] => dsp_clmreg caseid=?'])
            self.assertEqual(os.listdir(d), ["create_submitted_AAA1"])

    def test_website_worker_the_worklists_own_numbers_come_first(self):
        self.assertEqual(self.main([[self.DRY], [self.NOADJ + " extid=88"]], [[self.OTHER], [self.OTHER, self.W1]], ("AAA1",), worker=True), "step 5")
        self.assertEqual((self.ids, self.sleeps), ([self.W1], []))

    def test_website_worker_without_the_second_number_the_run_stops_and_asks_for_nothing(self):
        self.assertEqual(self.main([[self.DRY], [self.NOADJ]], [[self.OTHER]], ("AAA1",), worker=True), "exit 1"); self.assertEqual(self.ids, [])
        self.assertIn("   STOP: AAA1 case 7000001 was made by this batch, but the worklist does not show it", self.out); self.assertNotIn("by hand", self.out)


    ERRORS = ("page.goto: Page crashed", "page.evaluate: Target crashed", "    at file:///Users/x/mrm-bot/wl.mjs:3:24 {", "    at name (node:internal/modules/esm:85)")

    def test_on_the_mac_a_worklist_that_was_not_read_is_no_list(self):
        for l in self.ERRORS:
            self.assertEqual(self.main([["never"]], [[l]]), "exit 1", l); self.assertEqual(self.runs, []); self.assertIn("AAA1, BBB2 not created: " + self.BAD, self.out)

    def test_on_the_mac_a_run_that_was_cut_off_after_next_sends_nothing_again(self):
        S = [self.G.F1, self.G.F2, self.G.S1, self.G.S2]
        self.assertEqual(self.main([S], [[self.OTHER]], cut=1), "killed"); self.assertEqual(self.marks, ["create_next_AAA1", "create_next_BBB2"])      # in the create script itself
        self.assertEqual(self.main([S + [self.G.OK1]], [[self.OTHER]], cut_read=3), "killed"); self.assertEqual(self.marks, ["create_next_AAA1", "create_next_BBB2", "create_unsure_BBB2"])      # while step 4 looks for the cases
        # the next run of the batch: only a plate that shows in the worklist goes on
        self.assertEqual(self.main([["never"]], [[self.OTHER, self.W1]], marks={"create_next_AAA1": 1, "create_next_BBB2": 1, "create_before_AAA1.json": []}), "step 5")
        self.assertEqual((self.runs, self.ids, self.marks), ([], [self.W1], ["create_next_BBB2"])); self.assertIn("STOP: BBB2 not created again", self.out); self.assertIn("create_next_BBB2 and run again", self.out)
        # a known result leaves no mark: made, or refused by Merimen
        self.assertEqual(self.main([self.FULL], [[self.OTHER], [self.OTHER, self.W1, self.W2]]), "step 5"); self.assertEqual(self.marks, [])
        no = self.NO.replace("must have Handling Insurer indicated", "bad date"); self.main([S + [self.G.OK1, no], [self.G.F2, self.G.S2, no]], [[self.OTHER], [self.OTHER, self.W1]]); self.assertEqual((self.ids, self.marks), ([self.W1], []))

    SILENT, NOWS = "AAA1: ERR the workshop Lookup did not answer (still loading)", 'AAA1 FILL v=next2 branch=1 ws_rows=["Motor Repairer - A1"] ws=no rep= {}'
    BAD = "the worklist could not be read"

    def one(self, creates, lists, **k):
        return self.main(creates, lists, ("AAA1",), worker=True, **k)

    def test_website_worker_a_form_without_a_workshop_is_filled_once_more_before_anybody_is_told(self):
        for first in (self.SILENT, self.NOWS, "Error: connect ECONNREFUSED"):
            self.assertEqual(self.one([[first], [self.DRY], [self.G.OK1]], [[self.OTHER], [self.OTHER, self.W1]]), "step 5", self.out)
            self.assertEqual((self.runs, self.ids), ([("AAA1",), ("AAA1",), ("AAA1", "submit")], [self.W1])); self.assertNotIn("STOP", self.out); self.assertNotIn(": ERR ", self.out)
        self.assertEqual(self.one([[self.DRY], [self.G.OK1]], [[self.OTHER], [self.OTHER, self.W1]]), "step 5"); self.assertEqual(len(self.runs), 2)

    def test_website_worker_only_a_lookup_that_answered_twice_without_the_name_asks_for_another_workshop(self):
        self.assertEqual(self.one([[self.NOWS]], [[self.OTHER]]), "exit 1"); self.assertEqual(self.runs, [("AAA1",)] * 2); self.assertIn("STOP: workshop not matched -> ['AAA1 FILL", self.out)
        for creates in ([[self.SILENT]], [[self.NOWS], [self.SILENT]]):
            self.assertEqual(self.one(creates, [[self.OTHER]]), "exit 1"); self.assertEqual(self.runs, [("AAA1",)] * 2); self.assertNotIn("workshop not matched", self.out)
            self.assertIn("STOP: AAA1 not created: the form could not be filled in the dry run (AAA1: ERR the workshop Lookup did not answer (still loading)), nothing was submitted", self.out)

    def test_website_worker_a_firm_without_an_open_case_gets_its_first_one(self):
        E = ["EMPTY: the worklist page shows no case"]
        self.assertEqual(self.one([[self.DRY], [self.G.OK1]], [E, E, [self.W1]]), "step 5"); self.assertEqual((self.ids, self.sleeps), ([self.W1], [8]))
        # said once only, or not at all: nobody knows, so no create. An error's text has lines of three words, as a row of the list has
        for lists in ([E, [""]], [[""]], [E, ["Error: the page crashed"]], *([[l]] for l in self.ERRORS)):
            self.assertEqual(self.one([["never"]], lists), "exit 1", lists); self.assertEqual(self.runs, []); self.assertIn(self.BAD, self.out)
        self.assertEqual(self.main([["never"]], [E]), "exit 1"); self.assertEqual(self.runs, []); self.assertIn(self.BAD, self.out)      # the owner's account always has open cases

    def test_website_worker_a_number_that_is_somebody_elses_case_is_never_taken(self):
        said = "AAA1: mgr=1 adj=1 => dsp_maindtl caseid=6000000 extid=5"; why = "STOP: AAA1 no case in the worklist after the submit: the page after Next named case 6000000, which is "
        self.assertEqual(self.one([[self.DRY], [said]], [[self.OTHER], [self.OTHER, self.W1]]), "step 5"); self.assertEqual(self.ids, [self.W1])      # its own new row counts
        self.assertEqual(self.one([[self.DRY], [said]], [[self.OTHER]]), "exit 1"); self.assertEqual(self.ids, []); self.assertIn(why + "the one of ZZZ9 (a case may exist", self.out)
        self.assertEqual(self.one([[self.DRY], [said]], [["AAA1 6000000 e0"]], marks={"create_ok_AAA1": "6000000"}), "exit 1"); self.assertIn(why + "an older one of this plate (a case may exist", self.out)
        self.assertEqual(self.one([[self.DRY], [said]], [["YYY8 5000000 e0"], ["YYY8 5000000 e0", self.OTHER]]), "exit 1"); self.assertEqual(self.ids, []); self.assertIn(why + "the one of ZZZ9", self.out)      # it shows only after the submit
        # the next run looks and never sends the form again
        self.assertEqual(self.one([["never"]], [[self.OTHER]], marks={"create_submitted_AAA1": {"before": []}, "create_next_AAA1": 1}), "exit 1"); self.assertEqual(self.runs, []); self.assertIn("AAA1 not created again", self.out)

    def test_a_create_without_a_known_result_is_not_sent_again_by_the_next_run_of_the_batch(self):
        self.main([[self.G.F1, self.G.F2, self.G.S1, self.G.S2, self.G.OK1]], [[self.OTHER], [self.OTHER, self.W1]]); f = "create_unsure_BBB2"; self.assertTrue(os.path.exists(os.path.join(self.b, f)))
        self.assertFalse(os.path.exists(os.path.join(self.b, "create_unsure_AAA1")))
        self.assertEqual(self.main([["never"]], [[self.OTHER]], ("BBB2",), marks={f: "x", "create_before_BBB2.json": []}), "exit 1"); self.assertEqual(self.runs, []); self.assertIn("STOP: BBB2 not created again", self.out)
        self.assertEqual(self.main([[self.G.F1, self.G.S1, self.G.OK1]], [[self.OTHER], [self.OTHER, self.W1]], marks={f: "x", "create_before_BBB2.json": []}), "step 5")      # the other plate goes on
        self.assertEqual(([r[0] for r in self.runs], self.ids), (["AAA1"], [self.W1]))
        self.assertEqual(self.main([["never"]], [[self.OTHER, self.W2]], ("BBB2",), marks={f: "x", "create_before_BBB2.json": []}), "step 5"); self.assertEqual((self.runs, self.ids), ([], [self.W2]))
        self.assertFalse(os.path.exists(os.path.join(self.b, f)))


class Model(unittest.TestCase):
    """Step 1 on the website worker: a car whose name is not in Merimen's list takes the closest option and the case goes on (owner 2026-12-22)."""
    LIST = {"TOYOTA": [{"v": "11", "t": "Vios 2019 To 2023 4 Dr Sal 1.5 G (A) [01/19-12/23]"}, {"v": "12", "t": "Hilux 2016 On 4 Dr Pickup 2.4 G (A) [05/16-]"}], "SUZUKI": [{"v": "", "t": "--"}]}

    INSURERS = ["34=Lonpac Insurance Bhd", "61=Liberty General Insurance", "18=AIG Malaysia"]

    def main(self, make, name, dump="", case=None, place="", votes=None, worker=True, **veh):
        """-> how main() ended: the script it asked for after step 1, or its exit code. `dump` = what dumpmodels_sinar.mjs prints; case = more of
        the case data, place = the accident place; votes = {question: (answer, how sure)} of the second check on the insurers"""
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d); b = os.path.join(d, "batch"); H = os.path.join(d, "h"); asked = []
        for x in (os.path.join(b, "data"), os.path.join(b, "report"), H): os.makedirs(x)
        with open(os.path.join(H, "model_opts_sinar.json"), "w") as f: json.dump({**self.LIST, "__ins3": self.INSURERS}, f)
        with open(os.path.join(b, "data", "AAA1.json"), "w") as f: json.dump({"case": {"veh": {"make": make, "rcModel": name, **veh}, **(case or {})}, "report": {"veh": {}, "accPlace": place}}, f)
        open(os.path.join(b, "report", "rows_AAA1.json"), "w").close()
        def safe(script, *a, **k):
            asked.append(script)
            if script != "dumpmodels_sinar.mjs": raise Step3.Reached(script)
            return dump
        jev = types.ModuleType("judgments"); jev.ask = (lambda state, qs: votes) if votes else None; jev.answer = lambda r, k: r[k]      # never the outside service
        with contextlib.ExitStack() as st:
            for k, v in {"H": H, "safe": safe, "run": safe, "wait_login": lambda *a, **k: None, "WORKER": worker, "T": {}, "LANES": False}.items(): st.enter_context(mock.patch.object(A, k, v, create=True))
            st.enter_context(mock.patch.dict(sys.modules, {"judgments": jev}))
            st.enter_context(mock.patch.object(sys, "argv", ["phase_a.py", b, "AAA1"])); out = io.StringIO(); st.enter_context(contextlib.redirect_stdout(out))
            try: A.main(); end = "ended"
            except Step3.Reached as e: end = str(e)
            except SystemExit as e: end = f"exit {e.code}"
        self.out, self.dumps = out.getvalue(), asked.count("dumpmodels_sinar.mjs"); self.veh = {}
        if os.path.exists(os.path.join(H, "cases_batch.json")):
            with open(os.path.join(H, "cases_batch.json")) as f: self.veh = json.load(f)["AAA1"]["veh"]
        return end

    def test_a_misread_name_takes_the_family_of_nearly_that_name(self):
        self.assertEqual(self.main("TOYOTA", "TOYOTA / NEW VI0S 1.5G", cc="1496", body="4 DR SALOON", year="2020"), "wl.mjs")
        self.assertEqual((self.veh["modelValue"], self.veh["modelStatus"]), ("11", "CLOSEST")); self.assertIn("AAA1: closest match (name) Vios 2019", self.out)
        self.assertNotIn("STOP", self.out); self.assertNotIn("NOT IN MERIMEN'S LIST", self.out)
        note = '   NOTE AAA1: the car model is not certain: the RC says "TOYOTA / NEW VI0S 1.5G", the closest was used (Vios 2019 To 2023 4 Dr Sal 1.5 G (A) [01/19-12/23]): check the model in Merimen before submitting\n'
        self.assertIn(note, self.out)
        self.main("TOYOTA", "TOYOTA / NEW VI0S 1.5G", worker=False, cc="1496", body="4 DR SALOON", year="2020"); self.assertNotIn("NOTE", self.out)      # the Mac: its car-model report says it

    def test_a_car_merimen_does_not_list_takes_the_option_that_fits_best_and_says_so(self):
        self.assertEqual(self.main("TOYOTA", "TOYOTA / FORTUNER 2.4 VRZ", cc="2393", body="PICKUP", year="2018"), "wl.mjs")
        self.assertEqual(self.veh["modelValue"], "12"); self.assertEqual(self.veh["modelText"], "TOYOTA " + self.LIST["TOYOTA"][1]["t"])
        self.assertIn('   AAA1 MODEL NOT IN MERIMEN\'S LIST: the RC says "TOYOTA / FORTUNER 2.4 VRZ", the closest TOYOTA was used (Hilux 2016', self.out); self.assertNotIn("STOP", self.out)

    def test_a_second_check_that_reads_another_insurer_or_branch_is_a_note_and_the_case_goes_on(self):
        """review round 2 (2026-12-22): on the worker the line reached nobody, and Merimen locks both after the save"""
        case = {"insName": "LONPAC INS", "insCOID": "34", "client": {"insName": "TUNE", "insCOID": "18"}}; car = ("TOYOTA", "VIOS 1.5G")
        votes = {"ins": ("Liberty General Insurance", 0.93), "cli": ("__none__", 0.81)}
        self.assertEqual(self.main(*car, case=case, votes=votes), "wl.mjs"); self.assertNotIn("Jev", self.out)
        self.assertIn("   NOTE AAA1: the at-fault insurer 'LONPAC INS' was entered as Lonpac Insurance Bhd, a second check reads Liberty General Insurance: check it in Merimen before submitting\n", self.out)
        self.assertIn("   NOTE AAA1: the client insurer 'TUNE' was entered as AIG Malaysia, a second check reads none of Merimen's insurers: check it in Merimen before submitting\n", self.out)
        self.main(*car, case=case, votes=votes, worker=False)                 # the owner's Mac: re-read before the create
        self.assertNotIn("NOTE", self.out); self.assertIn("AAA1: ⚠️ Jev at-fault insurer 'LONPAC INS' = Liberty General Insurance (0.93), ours Lonpac", self.out)
        self.main(*car, case=case, votes={"ins": ("Lonpac Insurance Bhd", 0.99), "cli": ("Liberty General Insurance", 0.79)})      # agrees / is not sure
        self.assertNotIn("NOTE", self.out); self.assertIn("   AAA1: Jev agrees on insurer\n", self.out)
        # the branch is a pattern: what create_spec.py sends ("^" + re.escape(region)), or the Mac's own words
        case = {"insName": "LIBERTY", "insCOID": "61"}; yes = ("Liberty General Insurance", 0.99)
        for ours, said, words in (("^East\\ Coast", "Klang Valley", "East Coast"), ("^East\\ Coast", "East Malaysia", "East Coast"), ("Johor", "Klang Valley", "Johor"), ("", "Southern", "HQ")):
            self.main(*car, case={**case, "branchMatch": ours}, place="JALAN AMPANG", votes={"ins": yes, "br": (said, 0.95)})
            self.assertIn(f"   NOTE AAA1: the Liberty branch for 'JALAN AMPANG' was entered as {words}, a second check reads {said}: check it in", self.out)
        for ours, said in (("^Klang\\ Valley", "Klang Valley"), ("KL|Klang", "Klang Valley"), ("^East\\ Coast", "East Coast"), ("^Northern", "Northern")):
            self.main(*car, case={**case, "branchMatch": ours}, place="JALAN AMPANG", votes={"ins": yes, "br": (said, 0.95)}); self.assertNotIn("NOTE", self.out)
        self.main(*car, case=case); self.assertIn("   AAA1: Jev option check skipped: ", self.out)      # no answer: nothing is said about the insurer

    def test_a_make_without_options_is_said_as_what_it_is(self):
        self.assertEqual(self.main("BUGATTI", "VEYRON", dump="NOOPTION BUGATTI\n"), "exit 1"); self.assertEqual(self.dumps, 1)
        self.assertIn("   STOP: AAA1 not created: the car make BUGATTI is not in Merimen's list of makes\n", self.out)
        self.assertEqual(self.main("SUZUKI", "SWIFT"), "exit 1"); self.assertEqual(self.dumps, 2)      # the list did not load: tried again by the worker
        self.assertIn("   STOP: AAA1 the Merimen model list of SUZUKI did not load (tried twice)\n", self.out)


class Redo(unittest.TestCase):
    """The website worker's second try (REDO=5,6,7 ...): steps 1-4 find the case and make none, then only the steps named run."""
    GOOD = "AAA1: PD=10.00 SP=0.00 L=30/30/30/30 | Betterment=5 yr(s) - 15%"

    def main(self, redo, out=None, lanes=True, safe=None, files=(), made=True, before=None, plan=None, typed=lambda b: b, python=None, report='{"AAA1": {"veh": {}}}', plates=("AAA1",)):
        """out = {script: its output}; safe(name, ...) answers before it (None = it does not); files = PDFs in the case folder; made = an earlier
        run made the case (its ids.txt line is there from the start); before = {name: text} of files an earlier run left in the batch folder;
        plan = the photo plan of the case [[file, type, name]]; typed(b) = the batch folder as it stands on the command line; report = the report
        file step 5 of the first run wrote; python = stand-in for the Python programs it starts -> how main() ended"""
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d); self.b = b = os.path.join(d, "batch"); H = os.path.join(d, "h"); self.ran = ran = []
        for x in (os.path.join(b, "data"), os.path.join(b, "report"), *(os.path.join(b, p) for p in plates), os.path.join(H, "s2")): os.makedirs(x)
        for path, what in ((os.path.join(H, "model_opts_sinar.json"), {"TOYOTA": [{"v": "1", "t": "VIOS"}]}), *((os.path.join(b, "report", f"rows_{p}.json"), []) for p in plates),
                           *((os.path.join(b, "data", p + ".json"), {"case": {"veh": {"make": "TOYOTA", "modelValue": "1"}, "acc": {}}, "report": {"veh": {}}}) for p in plates)):
            with open(path, "w") as f: json.dump(what, f)
        with open(os.path.join(H, "report_batch.json"), "w") as f: f.write(report)
        rows = "".join(f"{p} 700000{n} e{n}\n" for n, p in enumerate(plates, 1))
        def write(name, text):
            with open(os.path.join(b, name), "w") as f: f.write(text)
        def pick(*a):      # step 1: after main() has read which cases an earlier run made
            write("ids.txt", rows); return {"pick": "1", "status": "OK", "text": "VIOS", "top": []}
        if made: pick()
        for x in files: write(os.path.join("AAA1", x), "%PDF-1.4")
        for x, text in (before or {}).items(): write(x, text)
        if plan:
            with open(os.path.join(H, "photoplan.json"), "w") as f: json.dump({p: plan for p in plates}, f)
        said = {"wl.mjs": rows, "disclabourpar.mjs": self.GOOD, "reportpar.mjs": "AAA1: dsp_selection ✅\nAAA1: names mgr=1 adj=1", **(out or {})}
        first = safe
        def safe(name, *a, **k):
            ran.append(name); r = first and first(name, *a, **k); return said.get(name, "") if r is None else r
        stubs = {"H": H, "safe": safe, "wait_login": lambda *a, **k: None, "pick": pick,
                 "WORKER": True, "REDO": redo, "LANES": lanes, "T": {}}
        jev = types.ModuleType("judgments"); jev.ask = jev.answer = None      # never the outside service
        done = types.SimpleNamespace(returncode=0, stdout="", stderr="")
        with contextlib.ExitStack() as st:
            for k, v in stubs.items(): st.enter_context(mock.patch.object(A, k, v, create=True))
            st.enter_context(mock.patch.object(A.subprocess, "run", python or (lambda *a, **k: ran.append("python") or done)))
            st.enter_context(mock.patch.dict(sys.modules, {"judgments": jev}))
            st.enter_context(mock.patch.object(sys, "argv", ["phase_a.py", typed(b), *plates])); o = io.StringIO(); st.enter_context(contextlib.redirect_stdout(o))
            try: A.main(); end = "ended"
            except SystemExit as e: end = f"exit {e.code}"
        self.out = o.getvalue(); return end

    def test_photos_without_a_name_are_left_for_phase_b(self):
        """review round 2 (2026-12-22): sent without a name, a photo cannot be told apart in Merimen later, so the user's name never reached it"""
        for worker in ("1", ""):
            with mock.patch.dict(os.environ, {"MRM_WORKER": worker, "DONE_PLATES": ""}):
                self.assertEqual(self.main(["10"], plan=[["/x/1.jpg", "T", "Hood"], ["/x/2.jpg", "T", ""], ["/x/3.jpg", "T", None]]), "ended")
                self.assertEqual(self.ran, ["wl.mjs"]); self.assertIn("   AAA1: 2 photo(s) have no name yet — left for phase_b.py (all go up with the final names)\n", self.out)
                self.main(["10"], plan=[["/x/1.jpg", "T", "Hood"], ["/x/2.jpg", "T", "Hood 2"]]); self.assertEqual(self.ran, ["wl.mjs", "chkorder.mjs", "python"])

    def test_the_head_start_during_phase_a_stops_with_every_word_for_off(self):
        """review round 4 (2026-12-23): HEADSTART_EARLY=0 changed nothing, only the word "off" was known"""
        given = []
        def run(cmd, *a, **k):
            given.append("head start" if "mac_headstart" in str(cmd) else "other"); return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        for v, starts in (("", 1), ("on", 1), ("off", 0), ("0", 0), ("no", 0)):
            given.clear()
            with mock.patch.dict(os.environ, {"MRM_WORKER": "1", "DONE_PLATES": "", "HEADSTART_EARLY": v}):
                self.assertEqual(self.main(["12"], python=run), "ended", self.out)
            self.assertEqual(given.count("head start"), starts, (v, given, self.out))

    def test_the_names_phase_b_kept_go_when_phase_a_writes_its_own_again(self):
        self.assertEqual(self.main([], lanes=False, before={os.path.join("report", "before_AAA1.json"): "[]"}), "ended", self.out)
        self.assertFalse(os.path.exists(os.path.join(self.b, "report", "before_AAA1.json")))
        self.main(["10"], before={os.path.join("report", "before_AAA1.json"): "[]"}); self.assertTrue(os.path.exists(os.path.join(self.b, "report", "before_AAA1.json")))      # step 9 did not run

    def test_a_report_file_a_full_disk_left_empty_is_written_anew(self):
        """review round 4 (2026-12-23): every later run of the case crashed on it"""
        for text in ("", '{"AAA1": {"ve'):
            self.assertEqual(self.main(["5"], report=text), "ended", self.out); self.assertIn("reportpar.mjs", self.ran)

    def test_one_plate_without_names_does_not_take_the_others_with_it(self):
        """review round 4 (2026-12-23), the owner's batches: naming.py was asked for all plates at once, and one it could not do ended the run for all"""
        for what in ("final", "plan"):
            asked, sent = [], []
            def run(cmd, *a, **k):
                cmd = [str(x) for x in cmd]; asked.append(cmd); bad = "naming.py" in cmd[1] and cmd[2] == what and "BBB2" in cmd
                if "photos.py" in cmd[1]: sent.extend(cmd[4:])
                return types.SimpleNamespace(returncode=int(bad), stdout="", stderr="Traceback\nKeyError: 'BBB2'" if bad else "")
            class Popen:      # photos.py in a lane
                def __init__(self, cmd, **k): run(cmd); self.stdout = []
                def wait(self): pass
            looked = []
            def safe(name, *a, **k):
                if name in ("chkorder.mjs", "selcat2.mjs"): looked.append((name, a[0]))
            for lanes in (False, True):
                asked.clear(); sent.clear(); looked.clear()
                with mock.patch.dict(os.environ, {"MRM_WORKER": "", "DONE_PLATES": ""}), mock.patch.object(A.subprocess, "Popen", Popen):
                    self.assertEqual(self.main([], lanes=lanes, safe=safe, python=run, plates=("AAA1", "BBB2"), plan=[["/x/1.jpg", "T", "Hood"]]), "exit 1", self.out)
                self.assertIn(f"STOP: BBB2 naming.py {what} failed (exit 1): KeyError: 'BBB2'", self.out); self.assertNotIn("STOP: AAA1", self.out)
                self.assertIn("BBB2: no head start and no photo upload in this run, the other plates go on", self.out)
                self.assertEqual(sent, ["AAA1"]); self.assertEqual(sorted(looked), [("chkorder.mjs", "AAA1"), ("selcat2.mjs", "7000001")]); self.assertIn("TIMING", self.out)
        with mock.patch.dict(os.environ, {"MRM_WORKER": "", "DONE_PLATES": ""}):      # one plate: the run ends there, as before
            self.assertEqual(self.main([], lanes=False, plates=("BBB2",), python=run), "exit 1"); self.assertNotIn("TIMING", self.out)

    def test_a_batch_folder_typed_as_a_relative_path_is_given_whole_to_the_page_scripts(self):
        """they run in ~/mrm-bot: photos, PDFs and lists under a relative path are not found there"""
        given = []
        def safe(name, *a, **k):
            given.extend(x for x in a if isinstance(x, str) and "_ids_ok" in x)
            if name == "uploadpar.mjs":
                with open(a[2]) as f: given.extend(x["path"] for x in json.load(f)["AAA1"]["files"])
        self.assertEqual(self.main([], lanes=False, safe=safe, files=["AAA1 GERAN.pdf"], typed=os.path.relpath), "ended", self.out)
        self.assertTrue(len(given) >= 2 and all(os.path.isabs(x) for x in given), given)

    def test_only_the_steps_named_run_in_the_order_of_lane_1(self):
        for redo, want in ((["7"], ["wl.mjs", "narrpar.mjs"]), (["6", "7"], ["wl.mjs", "disclabourpar.mjs", "narrpar.mjs"]),
                           (["7", "12", "6", "5"], ["wl.mjs", "reportpar.mjs", "pinkchk.mjs", "disclabourpar.mjs", "selcat2.mjs", "python", "narrpar.mjs"]),
                           (["10"], ["wl.mjs", "chkorder.mjs", "python"])):
            self.assertEqual(self.main(redo), "ended"); self.assertEqual([x for x in self.ran if x != "python" or "python" in want], want, self.out)
            self.assertIn("already in ids.txt, not created again", self.out); self.assertIn("TIMING", self.out)

    def test_rates_that_stay_wrong_are_said_and_the_run_goes_on(self):
        self.assertEqual(self.main(["6", "7"], {"disclabourpar.mjs": "AAA1: PD=? SP=0 L=30/30/30/30 | Betterment=5 yr(s) - 15%"}), "ended")
        self.assertEqual(self.ran, ["wl.mjs", "disclabourpar.mjs", "disclabourpar.mjs", "narrpar.mjs"]); self.assertNotIn("STOP", self.out)
        self.assertIn("AAA1 rates still not as playbook 05 after two tries\n", self.out)
        with open(os.path.join(os.path.dirname(self.b), "h", "report_batch.json")) as f: self.assertEqual(json.load(f)["AAA1"]["betterment"], "5 yr(s) - 15%")

    def test_what_merimen_said_to_a_report_it_did_not_save_names_the_case(self):
        rounds = "".join(f'\n   [{n}] {what} should be specified. -> []' for n, what in enumerate(("A", "B", "C", "JPJ Log Book No")))
        self.assertEqual(self.main(["5"], {"reportpar.mjs": "AAA1: dsp_estmain ⛔" + rounds}), "ended")
        self.assertIn("   AAA1: Merimen said: [1] B should be", self.out); self.assertIn("[3] JPJ Log Book No should be specified. -> []\n", self.out)


class Documents(unittest.TestCase):
    """step 8 on the website worker: only what Merimen's list lacks is sent, what is still missing is sent once more, and the last line of
    every case says what its list holds (the worker makes a short or unread list a note: worker/autopilot_worker/mac_run.py _checks_a)."""
    FILES = ("AAA1 GERAN.pdf", "AAA1 POLICE REPORT.pdf", "JPJ SEARCH AAA1.pdf")      # sent as RC, P.REPORT, JPJ SEARCH

    def step8(self, lists, uploads=("",), files=FILES, made=False, before=None):
        """lists = what each read of the document list prints (the last one repeats), uploads = what each uploadpar.mjs run prints (an
        exception is raised) -> [the names each upload sent] (self.paths: the files); made / before: see Redo.main"""
        t = Redo(); self.addCleanup(t.doCleanups); lists, uploads, self.sent, self.paths, self.reads = list(lists), list(uploads), [], [], 0
        def safe(name, *a, **k):
            if name == "listdocs_pdf.mjs":
                self.reads += 1; return lists.pop(0) if len(lists) > 1 else lists[0]
            if name == "uploadpar.mjs":
                with open(a[2]) as f: up = json.load(f)[a[0]]["files"]
                self.sent.append([x["fdesc"] for x in up]); self.paths.append([os.path.basename(x["path"]) for x in up])
                r = uploads.pop(0) if len(uploads) > 1 else uploads[0]
                if isinstance(r, Exception): raise r
                return r
            return None
        with mock.patch.dict(os.environ, {"MRM_WORKER": "1", "TEST": ""}):
            self.assertEqual(t.main([], lanes=False, safe=safe, files=files, made=made, before=before), "ended", t.out)
        said = [l.strip() for l in t.out.splitlines() if "PDF rows in Merimen = " in l]
        self.assertEqual(len(said), 1, t.out); self.last = said[0].split("AAA1: PDF rows in Merimen = ")[1]; self.out = t.out
        return self.sent

    @staticmethod
    def rows(*names):
        return "".join(f"ROW: {i} 22/12/2026 {n} Load PDF\n" for i, n in enumerate(names, 1)) + f"{len(names)}\n"

    def test_a_complete_list_sends_nothing(self):
        self.assertEqual(self.step8([self.rows("RC", "P.REPORT", "JPJ SEARCH")]), []); self.assertEqual((self.last, self.reads), ("3 of 3", 1))

    def test_a_new_case_sends_all_and_the_list_after_it_is_said(self):
        self.assertEqual(self.step8(["0\n", self.rows("RC", "P.REPORT", "JPJ SEARCH")]), [["RC", "P.REPORT", "JPJ SEARCH"]]); self.assertEqual(self.last, "3 of 3")

    def test_only_the_missing_one_is_sent_and_once_more_when_it_does_not_arrive(self):
        short = self.rows("RC", "JPJ SEARCH")
        self.assertEqual(self.step8([short, short, self.rows("RC", "JPJ SEARCH", "P.REPORT")]), [["P.REPORT"], ["P.REPORT"]]); self.assertEqual(self.last, "3 of 3")
        self.assertEqual(self.step8([short]), [["P.REPORT"], ["P.REPORT"]]); self.assertEqual(self.last, "2 of 3, missing P.REPORT   [not blocking, carrying on]")

    def test_an_upload_that_left_nothing_is_sent_again_only_after_a_second_read(self):
        full = self.rows("RC", "P.REPORT", "JPJ SEARCH")
        self.assertEqual(self.step8(["0\n", "0\n", "0\n", full]), [["RC", "P.REPORT", "JPJ SEARCH"]] * 2); self.assertEqual(self.last, "3 of 3")
        self.assertEqual(self.step8(["0\n", "0\n", full]), [["RC", "P.REPORT", "JPJ SEARCH"]]); self.assertEqual(self.last, "3 of 3")   # the second read shows them
        self.step8(["0\n"]); self.assertEqual((len(self.sent), self.last), (2, "0 of 3, missing RC, P.REPORT, JPJ SEARCH   [not blocking, carrying on]"))

    def test_an_upload_that_ran_over_is_never_sent_again(self):
        for up in (subprocess.TimeoutExpired("uploadpar.mjs", 2400), "AAA1 RANOVER: the upload run passed its 2200 s limit"):
            self.assertEqual(len(self.step8(["0\n", self.rows("RC")], [up])), 1)
            self.assertEqual(self.last, "1 of 3, missing P.REPORT, JPJ SEARCH, the upload ran over its time   [not blocking, carrying on]")
            self.step8(["0\n", "-1\n"], [up]); self.assertEqual(self.last, "? of 3, the upload ran over its time   [not blocking, carrying on]")
            self.step8(["0\n", self.rows("RC", "P.REPORT", "JPJ SEARCH")], [up]); self.assertEqual(self.last, "3 of 3")      # all came
        # the second upload, with only the missing one
        self.step8([self.rows("RC", "JPJ SEARCH")], ["AAA1: uploaded 0/1 docsInList=2", "AAA1 RANOVER: the upload run passed its 2200 s limit"])
        self.assertEqual((len(self.sent), self.last), (2, "2 of 3, missing P.REPORT, the upload ran over its time   [not blocking, carrying on]"))

    def test_a_list_nobody_could_read_sends_nothing_and_says_so(self):
        self.assertEqual(self.step8(["-1\n"]), []); self.assertEqual((self.last, self.reads), ("? of 3, nothing was sent   [not blocking, carrying on]", 2))
        self.assertEqual(self.step8(["0\n", "-1\n"]), [["RC", "P.REPORT", "JPJ SEARCH"]]); self.assertEqual(self.last, "? of 3   [not blocking, carrying on]")

    def test_the_worker_can_ask_for_this_step_alone(self):
        """review round 4 (2026-12-23): a list that did not load in the first run was never looked at again, and the case ended without a document"""
        t = Redo(); self.addCleanup(t.doCleanups); lists = ["0\n", "0\n", self.rows("RC", "P.REPORT", "JPJ SEARCH")]
        def safe(name, *a, **k):
            return lists.pop(0) if name == "listdocs_pdf.mjs" else "AAA1: uploaded 3/3 docsInList=3\n" if name == "uploadpar.mjs" else None
        with mock.patch.dict(os.environ, {"MRM_WORKER": "1", "TEST": ""}):
            self.assertEqual(t.main(["8"], safe=safe, files=self.FILES), "ended", t.out)
        self.assertEqual(t.ran, ["wl.mjs", "listdocs_pdf.mjs", "listdocs_pdf.mjs", "uploadpar.mjs", "listdocs_pdf.mjs"])      # an empty list is read twice first
        self.assertIn("   AAA1: PDF rows in Merimen = 3 of 3\n", t.out)

    def test_rows_that_match_no_file_leave_it_open_which_one_is_missing(self):
        self.assertEqual(self.step8([self.rows("SCAN")]), []); self.assertEqual(self.last, "1 of 3   [not blocking, carrying on]")
        # a row under another name can be either of the two: a wrong guess puts a document there twice
        self.assertEqual(self.step8([self.rows("JPJ SEARCH", "SCAN")]), []); self.assertEqual(self.last, "2 of 3   [not blocking, carrying on]")

    # --- review round 2 (2026-12-22): two PDFs under one name, and the names themselves
    TWO = ("AAA1 GERAN.pdf", "AAA1 part 1.pdf", "AAA1 part 2.pdf")      # RC, DOC (AAA1_DOC.pdf), DOC (AAA1_DOC_2.pdf)

    def step8_two(self, *a, **k):
        self.step8(*a, files=self.TWO, **k); return self.sent

    def test_of_two_files_with_one_name_the_one_that_did_not_land_is_sent_again(self):
        said = "AAA1: uploaded 2/3 docsInList=2 UNCONFIRMED DOC\nAAA1 NOT CONFIRMED FILES {}\n"
        for lost in ("AAA1_DOC.pdf", "AAA1_DOC_2.pdf"):
            self.assertEqual(self.step8_two(["0\n", self.rows("RC", "DOC"), self.rows("RC", "DOC", "DOC")], [said.format(lost), "AAA1: uploaded 1/1 docsInList=3\n"]),
                             [["RC", "DOC", "DOC"], ["DOC"]])
            self.assertEqual((self.last, self.paths[-1]), ("3 of 3", [lost]))
        # both came in the end (one landed late): nothing is sent a second time
        self.assertEqual(len(self.step8_two(["0\n", self.rows("RC", "DOC", "DOC")], [said.format("AAA1_DOC.pdf")])), 1); self.assertEqual(self.last, "3 of 3")

    def test_of_two_files_with_one_name_nobody_knows_which_is_missing(self):
        self.assertEqual(self.step8_two([self.rows("RC", "DOC")]), []); self.assertEqual(self.last, "2 of 3   [not blocking, carrying on]")
        # what is known to be missing beside them still goes up
        self.assertEqual(self.step8_two([self.rows("DOC"), self.rows("DOC", "RC")]), [["RC"]]); self.assertEqual(self.last, "2 of 3   [not blocking, carrying on]")

    def test_the_run_after_a_logout_knows_which_file_did_not_land(self):
        self.assertEqual(self.step8_two([self.rows("RC", "DOC"), self.rows("RC", "DOC", "DOC")], before={"docs_lost_AAA1.txt": "AAA1_DOC_2.pdf"}), [["DOC"]])
        self.assertEqual((self.last, self.paths), ("3 of 3", [["AAA1_DOC_2.pdf"]]))

    def test_a_list_with_a_row_too_many_is_said(self):
        self.assertEqual(self.step8([self.rows("RC", "P.REPORT", "JPJ SEARCH", "DOC")]), []); self.assertEqual(self.last, "4 of 3")

    def test_as_many_rows_as_files_with_one_twice_says_the_missing_one_and_sends_nothing(self):
        self.assertEqual(self.step8([self.rows("RC", "RC", "P.REPORT")]), []); self.assertEqual(self.last, "3 of 3, missing JPJ SEARCH")
        self.assertEqual(self.step8([self.rows("RC", "RC", "P.REPORT", "P.REPORT")]), []); self.assertEqual(self.last, "4 of 3, missing JPJ SEARCH")
        self.assertEqual(self.step8([self.rows("RC", "SCAN", "P.REPORT")]), []); self.assertEqual(self.last, "3 of 3")      # a name nobody knows can be it

    def test_an_empty_list_of_a_case_an_earlier_run_worked_on_is_read_twice(self):
        full = self.rows("RC", "P.REPORT", "JPJ SEARCH")
        self.assertEqual(self.step8(["0\n", full], made=True), []); self.assertEqual((self.last, self.reads), ("3 of 3", 2))
        self.assertEqual(len(self.step8(["0\n", "0\n", full], made=True)), 1); self.assertEqual((self.last, self.reads), ("3 of 3", 3))

    def test_the_document_names_are_the_ones_of_playbook_06(self):
        for f, name in (("BNN6055 GERAN.pdf", "RC"), ("bnn6055 rc.pdf", "RC"), ("BNN6055 POLICY.pdf", "INS"), ("BNN6055 INS.pdf", "INS"), ("POLIS INSURANS BNN6055.pdf", "INS"),
                        ("BNN6055 POLICE REPORT.pdf", "P.REPORT"), ("BNN6055 P.REPORT.pdf", "P.REPORT"), ("LAPORAN POLIS.pdf", "P.REPORT"), ("AMENDED KEPUTUSAN KES BNN6055.pdf", "P.REPORT"),
                        ("JPJ SEARCH WXY1234.pdf", "JPJ SEARCH"), ("BNN6055 TP INS.pdf", "JPJ SEARCH"), ("BNN6055 TP INSURANCE.pdf", "JPJ SEARCH"),
                        ("BNN6055_RC.pdf", "RC"), ("RC_2.pdf", "RC"), ("INS_2.pdf", "INS"), ("POLIS_INSURANS.pdf", "INS"), ("BNN6055_TP_INS.pdf", "JPJ SEARCH"), ("LAPORAN POLIS PENGERANG.pdf", "P.REPORT"),
                        ("BNN6055.pdf", "DOC"), ("BNN6055 COVER NOTE.pdf", "DOC"), ("TOPINS scan.pdf", "DOC"), ("MARCH.pdf", "DOC")):
            self.assertEqual(A.doc_name(f), name, f)


if __name__ == "__main__":
    unittest.main()
