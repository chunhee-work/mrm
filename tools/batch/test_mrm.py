#!/usr/bin/env python3
"""Tests for the login check of tools/batch/mrm.py (no Merimen, no Chrome):  python3 tools/batch/test_mrm.py
playbook 00: login checks are PASSIVE only; a check that opens a page with a saved session can log the user out."""
import os, subprocess, sys, tempfile, types, unittest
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


    def test_a_check_that_cannot_tell_goes_on_unless_a_script_said_logged_out(self):
        """review 2026-12-22: a valid login with no Merimen tab open waited for ever for a login nobody needed"""
        for out, waits in (("Cannot read properties of null (reading 'value')\n", 0), ("P LOGGEDOUT: the login page\n", 1)):
            outs, asked = [out, "fine\n"], []
            def slept(n): asked.append(n); raise TimeoutError("waits for the login")
            with mock.patch.object(mrm, "run", lambda *a, **k: outs.pop(0)), mock.patch.object(mrm, "logged_in", lambda: None), \
                 mock.patch.object(mrm.subprocess, "run", lambda *a, **k: None), mock.patch.object(mrm, "_stagger", lambda: None), \
                 mock.patch.object(mrm.os.path, "getmtime", lambda f: 1.0), mock.patch.object(mrm.time, "sleep", slept), \
                 mock.patch.dict(os.environ, {"LOGIN_OK": "0"}):
                os.environ.pop("MRM_WORKER", None)
                if waits:
                    with self.assertRaises(TimeoutError): mrm.safe("rows.mjs")
                else:
                    self.assertEqual(mrm.safe("rows.mjs"), "fine\n")
            self.assertEqual(len(asked), waits, out)

    def test_only_a_script_that_said_logged_out_makes_the_run_wait_without_more(self):
        """every wait_login() with no argument stands behind a LOGOUT test (the others pass start / unsure_ok)"""
        tools = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        for d in ("batch", "step2"):
            for f in sorted(os.listdir(os.path.join(tools, d))):
                if not f.endswith(".py") or f.startswith("test_") or f == "mrm.py": continue
                with open(os.path.join(tools, d, f), encoding="utf-8") as fh: L = fh.read().splitlines()
                for i, l in enumerate(L):
                    if "wait_login()" in l.split("#")[0] and not l.lstrip().startswith("def "):
                        near = " ".join(L[max(0, i - 1):i + 1])
                        self.assertTrue("LOGOUT" in near or "out_" in near or "BaseException" in near, f"{f}:{i + 1}: {l.strip()}")


class NeverReachedChrome(unittest.TestCase):
    """2026-12-22: a page of another case that waits for Merimen holds every new connection to the same Chrome; after 30 s the script gives up. It did
    nothing yet, so it is started again (also one that saves), at most twice; every other error is the script's own answer."""
    HELD = "node:internal\n  browserType.connectOverCDP: Timeout 30000ms exceeded.\nCall log:\n"

    def go(self, *answers):
        ans, ran, said = list(answers), [], []
        def node(cmd, **k): ran.append(cmd[1:]); out, err = ans.pop(0); return types.SimpleNamespace(stdout=out, stderr=err)
        with mock.patch.object(mrm.subprocess, "run", node), mock.patch.object(mrm, "sync_session", lambda: None), mock.patch.object(mrm, "_stagger", lambda: None), \
             mock.patch.object(mrm, "_log_time", lambda *a: None), mock.patch("builtins.print", lambda *a, **k: said.append(a[0])):
            return mrm.run("setqty.mjs", "1", "2", "session_base.txt"), ran, said

    def test_it_is_started_again_with_the_same_words(self):
        out, ran, said = self.go(("", self.HELD), ("", self.HELD), ("done\n", ""))
        self.assertEqual(out, "done\n"); self.assertEqual(ran, [["setqty.mjs", "1", "2", mrm.SESSF]] * 3); self.assertEqual(len(said), 2)

    def test_the_third_time_is_the_answer(self):
        out, ran, _ = self.go(*[("", self.HELD)] * 3); self.assertIn("connectOverCDP", out); self.assertEqual(len(ran), 3)

    def test_any_other_error_is_never_run_again(self):
        for err in ("page.goto: Timeout 30000ms exceeded.", "browserType.connectOverCDP: connect ECONNREFUSED 127.0.0.1:9322", ""):
            out, ran, said = self.go(("P: half\n", err)); self.assertEqual((out, len(ran), said), ("P: half\n" + err, 1, []), err)


class OneWordForOff(unittest.TestCase):
    """a switch that brings an older way back: the same words everywhere, so LANES=off is not silently ignored (review round 4, 2026-12-23)"""
    def test_the_words(self):
        for v in ("0", "off", "OFF", "no", " off "): self.assertTrue(mrm.switched_off("X", {"X": v}), v)
        for v in ("1", "on", "yes", "3", ""): self.assertFalse(mrm.switched_off("X", {"X": v}), v)
        self.assertFalse(mrm.switched_off("X", {}))

    def test_every_script_that_has_such_a_switch_takes_every_word(self):
        """read in a new process, as the worker starts them: LANES and SETTLE_POLL are read when the file is loaded"""
        code = "import sys; sys.path.insert(0, %r); import phase_a, photos; print(phase_a.LANES, photos.POLL)" % os.path.dirname(os.path.abspath(__file__))
        for v, want in (("off", "False 0.0"), ("0", "False 0.0"), ("no", "False 0.0"), ("on", "True 3.0"), ("", "True 3.0")):
            r = subprocess.run([sys.executable, "-c", code], env={**os.environ, "LANES": v, "SETTLE_POLL": v}, capture_output=True, text=True)
            self.assertEqual(r.stdout.strip(), want, (v, r.stderr[-300:]))


class CountLine(unittest.TestCase):
    """what chkorder said about the photo list, also when something is printed after it (stderr comes last)"""
    def test_the_count_line_is_found_under_a_later_line(self):
        self.assertEqual(mrm.count_line("P MISSING 1\nP photos 2 plan 3 mismatch 1 2:B\na warning of node\n"), "P photos 2 plan 3 mismatch 1 2:B")

    def test_without_a_count_line_the_last_line_is_kept(self):
        self.assertEqual(mrm.count_line("x\nP LOGGEDOUT: the login page\n"), "P LOGGEDOUT: the login page")
        self.assertEqual(mrm.count_line(""), ""); self.assertEqual(mrm.count_line(None), "")


if __name__ == "__main__":
    unittest.main()
