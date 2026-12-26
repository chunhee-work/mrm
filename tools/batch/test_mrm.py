#!/usr/bin/env python3
"""Tests for the login check of tools/batch/mrm.py (no Merimen, no Chrome):  python3 tools/batch/test_mrm.py
playbook 00: login checks are PASSIVE only; a check that opens a page with a saved session can log the user out."""
import os, sys, tempfile, types, unittest
from unittest import mock

_TMP = tempfile.TemporaryDirectory(); os.makedirs(os.path.join(_TMP.name, "mrm-bot", "state"))
os.environ["HOME"] = _TMP.name   # mrm.py opens ~/mrm-bot/state/run.lock at import: keep it out of the real home
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mrm


class LoggedIn(unittest.TestCase):
    def check(self, answer, worker=None):
        self.ran = []
        def run(cmd, **k):
            self.ran.append(cmd[1]); return types.SimpleNamespace(stdout=answer if "passive" in cmd[1] else "OK\n")
        env = {"MRM_WORKER": worker} if worker else {}
        with mock.patch.object(mrm.subprocess, "run", run), mock.patch.object(mrm, "sync_session", lambda: None), mock.patch.dict(os.environ, env):
            if not worker: os.environ.pop("MRM_WORKER", None)
            return mrm.logged_in()

    def test_the_passive_answer_is_the_answer(self):
        self.assertIs(self.check("OK\n"), True)
        self.assertIs(self.check("LOGGEDOUT\n"), False)

    def test_no_answer_is_not_known_and_opens_no_page(self):
        for a in ("NOTAB\n", ""):
            self.assertIsNone(self.check(a)); self.assertEqual(self.ran, ["chklogin_passive.mjs"])

    def test_the_website_worker_keeps_its_own_check(self):
        self.assertIs(self.check("NOTAB\n", worker="1"), True)

    def test_a_script_starts_when_the_login_is_not_known(self):
        # each script reports a logout by itself; asking the user to log in for a missing tab would be a false alarm
        with mock.patch.object(mrm, "logged_in", lambda: None), mock.patch.object(mrm.subprocess, "run", side_effect=AssertionError("asked")), \
             mock.patch.dict(os.environ, {"LOGIN_OK": "0"}):
            mrm.wait_login(start=True)
            self.assertEqual(os.environ["LOGIN_OK"], "0")

    def wait(self, answer, changed):
        times = iter([100.0] + [200.0 if changed else 100.0] * 50); naps = []
        def nap(n):
            naps.append(n)
            if len(naps) > 20: raise TimeoutError("still waiting")
        with mock.patch.object(mrm, "logged_in", lambda: answer), mock.patch.object(mrm.subprocess, "run", lambda *a, **k: None), \
             mock.patch.object(mrm, "_stagger", lambda: None), mock.patch.object(mrm, "H", tempfile.mkdtemp()), \
             mock.patch.object(mrm.os.path, "getmtime", lambda f: next(times)), mock.patch.object(mrm.os, "remove", lambda f: None), \
             mock.patch.object(mrm.time, "sleep", nap), mock.patch.dict(os.environ, {"LOGIN_OK": "0"}):
            os.environ.pop("MRM_WORKER", None); mrm.wait_login()
        return len(naps)

    def test_a_new_login_ends_the_wait_even_without_a_merimen_tab(self):
        self.assertEqual(self.wait(None, changed=True), 1)      # the login saved its session: that is the answer

    def test_the_wait_goes_on_while_nobody_logged_in(self):
        for answer, changed in ((None, False), (False, True), (False, False)):
            with self.assertRaisesRegex(TimeoutError, "still waiting"): self.wait(answer, changed)



class NoWindow(unittest.TestCase):
    """WYP5152 test 2026-12-26: the Chrome window was closed in the middle of a case; every script failed, one after the other"""
    GONE = "browserType.connectOverCDP: Protocol error (Browser.setDownloadBehavior): Browser context management is not supported.\nNode.js v24.20.0\n"

    def go(self, answers):
        ran = []; A = iter(answers)
        def run(cmd, **k):
            ran.append(cmd[1]); return types.SimpleNamespace(stdout="" if cmd[1] == "ensurewin.mjs" else next(A), stderr="")
        with mock.patch.object(mrm.subprocess, "run", run), mock.patch.object(mrm, "sync_session", lambda: None), mock.patch.object(mrm, "_stagger", lambda: None), \
             mock.patch.object(mrm, "_log_time", lambda *a: None), mock.patch.object(mrm, "NEED", "/nonexistent/x", create=True):
            return mrm.run("rows.mjs", "1"), ran

    def test_the_window_is_opened_again_and_the_script_runs_once_more(self):
        self.assertEqual(self.go([self.GONE, "[]"]), ("[]", ["rows.mjs", "ensurewin.mjs", "rows.mjs"]))   # it never connected: nothing was written

    def test_only_once(self):
        self.assertEqual(self.go([self.GONE, self.GONE])[1], ["rows.mjs", "ensurewin.mjs", "rows.mjs"])

    def test_other_errors_are_not_run_again(self):
        self.assertEqual(self.go(["TypeError: x"])[1], ["rows.mjs"])


class CountLine(unittest.TestCase):
    """what chkorder said about the photo list, also when something is printed after it (stderr comes last)"""
    def test_the_count_line_is_found_under_a_later_line(self):
        self.assertEqual(mrm.count_line("P MISSING 1\nP photos 2 plan 3 mismatch 1 2:B\na warning of node\n"), "P photos 2 plan 3 mismatch 1 2:B")

    def test_without_a_count_line_the_last_line_is_kept(self):
        self.assertEqual(mrm.count_line("x\nP LOGGEDOUT: the login page\n"), "P LOGGEDOUT: the login page")
        self.assertEqual(mrm.count_line(""), ""); self.assertEqual(mrm.count_line(None), "")


if __name__ == "__main__":
    unittest.main()
