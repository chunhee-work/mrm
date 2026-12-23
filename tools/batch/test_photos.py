#!/usr/bin/env python3
"""Tests for photos.py `upload` (no Merimen, no Chrome, no node, a virtual clock):  python3 tools/batch/test_photos.py

Every call of uploadphotos.mjs / chkorder.mjs is replaced by a small fake Merimen that holds a photo list per case.
What must hold:  normal case / slow upload / a photo that never arrives / a logout during the upload / no photo sent twice / 30 per window,
one window per case.   (2026-12-22: ONE run of uploadphotos.mjs sends all windows of a case; the window size is its last argument.)   NEW (speed job 2026-12-22): phase_b.py has already read "0 photos" twice and says so in the environment variable
PHOTOS_ZERO_READ (comma list of plates); photos.py then starts the first upload at once (its own first read stays) instead of waiting
~20 s for two more reads. Without the variable, or when its own first read is not 0, nothing changes.
"""
import io, json, os, sys, tempfile, threading, time as _real, types, unittest
from contextlib import redirect_stdout

TMP = tempfile.mkdtemp(prefix="photos_test_")
os.environ["HOME"] = TMP                       # mrm.py makes ~/mrm-bot/state/run at import: keep it out of the real home
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photos                                  # noqa: E402

VAR = "PHOTOS_ZERO_READ"
LOGOUT_TEXT = "P batch 0 {}\nLOGGEDOUT: the upload page shows the Merimen login\n"


class World:
    """Merimen's photo list per plate + a clock that only moves when the code sleeps."""
    def __init__(self, plans, held=None):
        self.plans = plans; self.lab = {p: list((held or {}).get(p, [])) for p in plans}
        self.t = 0.0; self.lock = threading.Lock(); self.events = []
        self.drop = set()          # names that are never stored (and nobody says so)
        self.cut = {}              # {n-th upload call: (photos that landed, output text)}
        self.slow = {}             # {plate: (photos visible at the first read after an upload, more per read)}
        self.wins = []; self.timeouts = []      # window size and time limit of every upload call
        self.max_s = []            # the time limit the script itself was told (MAX_S)
        self.show = {}; self.step = {}; self.nup = 0; self.active = {}; self.maxactive = {}; self.logins = 0

    # --- replacements for photos.time / run / safe / wait_login
    def sleep(self, s):
        with self.lock: self.t += s
    def now(self): return self.t
    def wait_login(self, start=False): self.logins += 1; self.starts = getattr(self, "starts", []) + [start]

    def run(self, script, p, c, e, frm, to, win=None, timeout=0, env=None):
        assert script == "uploadphotos.mjs", script
        with self.lock:
            i = self.nup; self.nup += 1
            self.events.append((self.t, "up", p, (int(frm), int(to)))); self.wins.append(win); self.timeouts.append(timeout); self.max_s.append(int((env or {}).get("MAX_S", 0)))
            self.active[p] = self.active.get(p, 0) + 1; self.maxactive[p] = max(self.maxactive.get(p, 0), self.active[p])
        _real.sleep(0.01)          # let a second plate's thread overlap, if the code ever allowed it
        names = self.plans[p][int(frm):int(to)]; land, out = names, None
        if i in self.cut:
            n, out = self.cut[i]; land = names[:n]
        if out == "OVER": self.lab[p] += land; raise photos.subprocess.TimeoutExpired("node", timeout)   # killed at its time limit; its tab may go on
        with self.lock:
            self.lab[p] += [n for n in land if n not in self.drop]
            if p in self.slow: self.show[p], self.step[p] = self.slow[p]
            self.active[p] -= 1
            if out is None: out = f"{p} batch {frm} ok\ndocs now {self.show.get(p, len(self.lab[p]))}\nThumbnail\n"
        return out

    def safe(self, script, p, c, e, **kw):
        assert script == "chkorder.mjs", script
        with self.lock:
            L = list(self.lab[p]); self.events.append((self.t, "read", p, len(L)))
            if p in self.show:
                n = self.show[p]; self.show[p] = n + self.step[p]; L = L[:n]
        P = self.plans[p]
        bad = [f"{i + 1}:{n}≠{L[i] if i < len(L) else None}" for i, n in enumerate(P) if n != (L[i] if i < len(L) else None)]
        miss, j = [], 0
        for i, n in enumerate(P):
            if j < len(L) and L[j] == n: j += 1
            else: miss.append(i)
        out = "(node:1234) ExperimentalWarning: noise on stderr\n"
        if len(L) < len(P): out += f"{p} MISSING {','.join(map(str, miss))}\n"
        return out + f"{p} photos {len(L)} plan {len(P)} mismatch {len(bad)} {' | '.join(bad[:5])}\n"

    # --- views
    def ups(self, p): return [e[3] for e in self.events if e[1] == "up" and e[2] == p]
    def reads_before_first_up(self, p):
        n = 0
        for e in self.events:
            if e[2] != p: continue
            if e[1] == "up": return n
            n += 1
        return n
    def t_first_up(self, p): return next(e[0] for e in self.events if e[1] == "up" and e[2] == p)


def names(n, tag="Photo"): return [f"{tag} {i}" for i in range(n)]


def go(world, env=None, b=None):
    """photos.upload for every plate of the world (in batch folder b, default a new one); returns what it printed."""
    b = b or tempfile.mkdtemp(dir=TMP)
    open(os.path.join(b, "ids.txt"), "w").write("".join(f"{p} {i}1 {i}2\n" for i, p in enumerate(world.plans)))
    json.dump({p: [[f"/x/{n}.jpg", "Photographs of Damaged Parts", n] for n in ns] for p, ns in world.plans.items()},
              open(os.path.join(photos.H, "photoplan.json"), "w"))
    keep = {k: getattr(photos, k) for k in ("run", "safe", "wait_login", "close_tabs_if_alone", "time")}
    photos.run, photos.safe, photos.wait_login, photos.close_tabs_if_alone = world.run, world.safe, world.wait_login, lambda: None
    photos.time = types.SimpleNamespace(sleep=world.sleep, time=world.now)
    old = {k: os.environ.get(k) for k in ("FORCE", "MRM_WORKER", "PAR", "UPLOAD_CHUNK", "UPLOAD_SPLIT", VAR)}
    for k in old: os.environ.pop(k, None)
    os.environ.update(env or {})
    buf = io.StringIO()
    try:
        with redirect_stdout(buf): photos.upload(b, list(world.plans))
    finally:
        for k, v in keep.items(): setattr(photos, k, v)
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    return buf.getvalue()


class Upload(unittest.TestCase):
    def test_normal_case_30_per_window_in_order_none_twice(self):
        N = names(65); w = World({"P1": N}); out = go(w)
        self.assertEqual((w.ups("P1"), w.wins), ([(0, 999)], ["30"]), out)       # one run, 30 per window (one after the other inside the run)
        self.assertGreaterEqual(w.timeouts[0], 3 * 3600)                         # the time limit grows with the number of windows
        self.assertEqual(w.lab["P1"], N)                                         # all there, in plan order, none twice
        self.assertEqual(w.maxactive["P1"], 1)
        self.assertIn("photos 65 plan 65 mismatch 0", out)
        self.assertNotIn("skipped", out); self.assertNotIn("hand", out)

    def test_the_check_at_the_top_does_not_ask_for_a_login_when_it_is_only_not_known(self):
        w = World({"P1": names(3)}); go(w)
        self.assertEqual(w.starts, [True])      # start=True: no Merimen tab to read = go on (mrm.wait_login)

    def test_two_cases_at_once_each_one_window_at_a_time(self):
        w = World({"P1": names(45, "A"), "P2": names(31, "B")}); out = go(w)
        self.assertEqual([w.maxactive["P1"], w.maxactive["P2"]], [1, 1])
        self.assertEqual(w.ups("P1"), [(0, 999)]); self.assertEqual(w.ups("P2"), [(0, 999)]); self.assertEqual(w.wins, ["30", "30"])
        self.assertEqual((w.lab["P1"], w.lab["P2"]), (names(45, "A"), names(31, "B")))

    def test_slow_upload_is_waited_for_and_nothing_is_sent_again(self):
        N = names(40); w = World({"P1": N}); w.slow["P1"] = (25, 15)    # after the upload the list shows 25, then all 40
        out = go(w)
        self.assertEqual(w.ups("P1"), [(0, 999)], out)                     # no re-upload round for photos that were only late
        self.assertEqual(w.lab["P1"], N)
        self.assertIn("photos 40 plan 40 mismatch 0", out)

    def test_a_photo_that_does_not_arrive_is_resent_once_and_never_counted_as_uploaded(self):
        N = names(10); w = World({"P1": N}); w.drop = {"Photo 3"}
        out = go(w)
        self.assertEqual(w.ups("P1"), [(0, 999), (3, 4)], out)               # one window, then ONE re-upload of position 3
        self.assertEqual(w.wins, [None, None])                               # 10 photos fit in one window: no window size
        self.assertIn("re-uploaded missing photos 3", out)
        self.assertIn("photos still short (playbook 06)", out)
        self.assertNotIn("nothing to upload", out)
        self.assertEqual(len(w.lab["P1"]), 9)

    def test_a_logout_during_the_upload_resumes_from_what_is_there(self):
        N = names(65); w = World({"P1": N}); w.cut = {0: (12, LOGOUT_TEXT)}   # first window: 12 land, then the login page
        out = go(w)
        self.assertEqual((w.ups("P1"), w.wins), ([(0, 999), (12, 999)], ["30", "30"]), out)   # goes on after the 12, never the same photos again
        self.assertEqual(w.logins, 2)      # one at the start, one after the cut
        self.assertEqual(w.lab["P1"], N)                                    # no photo twice
        self.assertIn("photos 65 plan 65 mismatch 0", out)

    def test_what_phase_b_needs_to_know_is_in_the_batch_folder(self):
        """the plan Merimen was given (before the first photo goes out), and the photos of a run that went over its time limit"""
        read = lambda b, k: json.load(open(os.path.join(b, f"photos_{k}_P1.json"))) if os.path.exists(os.path.join(b, f"photos_{k}_P1.json")) else None
        b = tempfile.mkdtemp(dir=TMP); N = names(40); w = World({"P1": N}, {"P1": N}); go(w, {"FORCE": "1"}, b); self.assertEqual((read(b, "plan"), read(b, "over")), (None, None))   # nothing sent
        w = World({"P1": N}); w.cut = {0: (12, "OVER")}; out = go(w, b=b); self.assertIn("ran over its time limit", out)
        self.assertEqual([x[2] for x in read(b, "plan")], N); self.assertEqual(read(b, "over"), [f"/x/{n}.jpg" for n in N]); self.assertEqual(w.ups("P1"), [(0, 999)])
        b = tempfile.mkdtemp(dir=TMP); w = World({"P1": names(5)}); w.drop = {"Photo 3"}; w.cut = {1: (0, "OVER")}; go(w, b=b)      # the second send of a dropped photo
        self.assertEqual((w.ups("P1"), read(b, "over")), ([(0, 999), (3, 4)], ["/x/Photo 3.jpg"]))

    def test_the_script_is_told_to_end_a_minute_before_it_would_be_killed(self):
        """review round 4 (2026-12-23): a killed run left its page open, and that page went on sending"""
        w = World({"P1": names(65)}); w.drop = {"Photo 3"}; go(w)
        self.assertEqual(w.ups("P1"), [(0, 999), (3, 4)]); self.assertEqual(w.max_s, [t - 60 for t in w.timeouts])

    def test_an_upload_that_closed_its_page_at_the_limit_is_finished_by_the_next_run(self):
        """nothing of it is on its way any more, so nothing has to be left out for good. This run sends no more: its hours are used up"""
        b = tempfile.mkdtemp(dir=TMP); N = ["Tailgate"] * 20 + names(20) + ["Tailgate"] * 5; w = World({"P1": N})
        w.cut = {0: (12, "uploadphotos: P1 not done after 7140 s, its page is closed and nothing more is sent\nuploadphotos: P1 finished in order: 12\nABORT batch (time limit reached, page closed)\n")}
        out = go(w, {"MRM_WORKER": "1"}, b); self.assertEqual((w.ups("P1"), w.lab["P1"]), ([(0, 999)], N[:12]), out)
        self.assertIn("reached its time limit and closed its page: the rest is NOT re-sent in this run", out); self.assertFalse(os.path.exists(os.path.join(b, "photos_over_P1.json")))
        out = go(w, {"MRM_WORKER": "1"}, b); self.assertEqual((w.ups("P1"), w.lab["P1"]), ([(0, 999), (12, 999)], N), out); self.assertIn("photos 45 plan 45 mismatch 0", out)

    def test_photos_of_a_killed_run_are_not_sent_by_a_later_run_either(self):
        """its tab may still be sending them: photos.py wrote the list and only phase_b.py looked at it (playbook 06)"""
        b = tempfile.mkdtemp(dir=TMP); N = names(40); w = World({"P1": N}); w.cut = {0: (12, "OVER")}; go(w, {"MRM_WORKER": "1"}, b)
        out = go(w, {"MRM_WORKER": "1"}, b); self.assertEqual((w.ups("P1"), w.lab["P1"]), ([(0, 999)], N[:12]), out); self.assertIn("may still be sending: the rest is NOT re-sent (playbook 06)", out)
        os.remove(os.path.join(b, "photos_over_P1.json")); go(w, {"FORCE": "1"}, b); self.assertEqual((w.ups("P1")[1:], w.lab["P1"]), ([(12, 999)], N))      # the owner closed that tab

    def repeated(self, says, held=None):
        """TBD5045: the names of the photos that landed come again later in the plan; the upload stops after 9 of them."""
        N = ["Tailgate"] * 20 + names(20) + ["Tailgate"] * 5
        w = World({"P1": N}, held); w.cut = {0: (9, "uploadphotos: window 0: 21 of 30 photos were never sent\n" + says)}   # what the script prints when it stops
        return N, w, go(w)

    def test_a_cut_upload_with_repeated_names_goes_on_when_the_page_says_the_same_count(self):
        N, w, out = self.repeated("uploadphotos: P1 finished in order: 9\n")
        self.assertIn("window 0: 21 of 30 photos were never sent", out)      # why it stopped is in the log
        self.assertEqual(w.ups("P1"), [(0, 999), (9, 999)], out); self.assertEqual(w.lab["P1"], N)
        self.assertIn("photos 45 plan 45 mismatch 0", out)

    def test_a_cut_upload_with_repeated_names_stops_when_the_page_does_not_say_which_landed(self):
        for says in ("", "uploadphotos: P1 finished in order: 7\n"):     # nothing said / another count than Merimen's list
            N, w, out = self.repeated(says)
            self.assertEqual(w.ups("P1"), [(0, 999)], out); self.assertIn("NOT uploaded", out)

    def test_a_logout_ends_the_worker_run_and_the_next_one_goes_on_although_the_names_repeat(self):
        N = ["Tailgate"] * 20 + names(20) + ["Tailgate"] * 5; b = tempfile.mkdtemp(dir=TMP); W = {"MRM_WORKER": "1"}
        for says, ups in (("uploadphotos: P1 finished in order: 9\n", [(0, 999), (9, 999)]), ("", [(0, 999)])):   # nothing said = a guess, as before
            w = World({"P1": N}); w.cut = {0: (9, says + LOGOUT_TEXT)}
            def exit75(start=False):
                if not start: raise SystemExit(75)
            w.wait_login = exit75
            with self.assertRaises(SystemExit): go(w, W, b)
            out = go(w, W, b)                                                # the worker logged in and put the job back
            self.assertEqual(w.ups("P1"), ups, out); self.assertEqual(w.lab["P1"], N if says else N[:9])
            self.assertFalse([f for f in os.listdir(b) if f.startswith("photos_own")])   # the count is used once

    def test_a_logout_then_a_list_that_reads_0_is_not_resent(self):
        N = names(65); w = World({"P1": N}); w.cut = {0: (0, LOGOUT_TEXT)}
        out = go(w)
        self.assertEqual(w.ups("P1"), [(0, 999)], out)                      # stops: a 0 after an upload is a page blip, never "upload from 0"
        self.assertIn("NOT re-sent", out)

    def test_a_second_logout_after_a_whole_window_resumes_again(self):
        N = names(100); w = World({"P1": N}); w.cut = {0: (40, LOGOUT_TEXT), 1: (33, LOGOUT_TEXT)}
        out = go(w)                                                          # before: every window of 30 had its own one resume
        self.assertEqual(w.ups("P1"), [(0, 999), (40, 999), (73, 999)], out); self.assertEqual(w.lab["P1"], N)
        self.assertEqual(w.logins, 3); self.assertIn("photos 100 plan 100 mismatch 0", out)

    def test_a_second_logout_without_a_whole_window_in_between_stops(self):
        N = names(100); w = World({"P1": N}); w.cut = {0: (40, LOGOUT_TEXT), 1: (5, LOGOUT_TEXT)}
        out = go(w)
        self.assertEqual(w.ups("P1"), [(0, 999), (40, 999)], out); self.assertEqual(w.lab["P1"], N[:45])
        self.assertIn("the resumed upload stopped again", out); self.assertIn("NOT re-sent", out)

    def test_a_run_that_ends_early_without_docs_now_goes_on_from_what_is_there(self):
        # the upload page did not load twice, or no photo finished for 15 min: uploadphotos.mjs ends with an error, no logout text
        N = names(65); w = World({"P1": N})
        w.cut = {0: (30, "P1 batch 0 {}\nuploadphotos: window 30: the upload page failed before anything was sent, the run ends here: x\nError: net\n")}
        out = go(w)
        self.assertEqual(w.ups("P1"), [(0, 999), (30, 999)], out); self.assertEqual(w.lab["P1"], N)
        self.assertIn("window 30: the upload page failed", out)              # the reason is in the log
        self.assertIn("photos 65 plan 65 mismatch 0", out)

    def test_a_list_that_shows_fewer_photos_than_before_the_run_is_never_resumed(self):
        N = names(65); w = World({"P1": N}, held={"P1": N[:40]}); w.cut = {0: (0, LOGOUT_TEXT)}; w.slow["P1"] = (10, 0)
        out = go(w, {"FORCE": "1"})                                          # 40 were there; after the cut the list shows 10, twice
        self.assertEqual(w.ups("P1"), [(40, 999)], out)                      # going on from 10 would store 30 photos twice
        self.assertIn("fewer photos than before", out); self.assertEqual(w.lab["P1"], N[:40])

    def test_UPLOAD_CHUNK_0_is_one_window(self):
        N = names(65); w = World({"P1": N}); go(w, {"UPLOAD_CHUNK": "0"})
        self.assertEqual((w.ups("P1"), w.wins), ([(0, 999)], [None])); self.assertEqual(w.lab["P1"], N)

    def after_upload(self, w, p="P1"):
        """seconds from the (first) upload to the first read of the list after it"""
        i = next(i for i, e in enumerate(w.events) if e[1] == "up"); return next(e[0] for e in w.events[i:] if e[1] == "read" and e[2] == p) - w.events[i][0]

    def test_the_first_check_comes_at_once_when_the_run_itself_counted_every_photo(self):
        w = World({"P1": names(40)}); out = go(w)
        self.assertLess(self.after_upload(w), 1, out); self.assertIn("photos 40 plan 40 mismatch 0", out)

    def test_the_first_check_waits_as_before_when_the_run_counted_less(self):
        w = World({"P1": names(40)}); w.slow["P1"] = (25, 15); go(w)
        self.assertGreaterEqual(self.after_upload(w), 3)

    def test_the_log_says_how_long_each_window_took(self):
        w = World({"P1": names(40)})
        w.cut = {0: (40, "P1 batch 0 {}\nP1 batch 30 {}\ndocs now 40\nuploadphotos: P1 window 0: 30 photos in 21.3 s\nuploadphotos: P1 window 30: 10 photos in 9.0 s\n")}
        self.assertRegex(go(w), r"UPLOAD_SPEED .*30 in 21\.3 s, 10 in 9\.0 s")

    def test_photos_already_there_are_skipped_without_FORCE(self):
        N = names(10); w = World({"P1": N}, held={"P1": N[:5]}); out = go(w)
        self.assertEqual(w.ups("P1"), []); self.assertIn("already has 5 photos -> skipped", out)


class ZeroReadHandOver(unittest.TestCase):
    def test_without_the_hand_over_two_more_reads_come_first(self):
        w = World({"P1": names(10)}); go(w)
        self.assertEqual(w.reads_before_first_up("P1"), 3)                  # own first read + two settled reads (unchanged)
        self.assertGreaterEqual(w.t_first_up("P1"), 20)

    def test_with_the_hand_over_the_first_upload_starts_after_its_own_first_read(self):
        w = World({"P1": names(10)}); out = go(w, {VAR: "P1"})
        self.assertEqual(w.reads_before_first_up("P1"), 1, out)
        self.assertLess(w.t_first_up("P1"), 5, out)
        self.assertEqual(w.ups("P1"), [(0, 999)]); self.assertEqual(w.lab["P1"], names(10))

    def test_the_hand_over_is_for_the_plates_named_only(self):
        w = World({"P1": names(10, "A"), "P2": names(10, "B")}); go(w, {VAR: "P1", "PAR": "1"})
        self.assertEqual(w.reads_before_first_up("P1"), 1); self.assertEqual(w.reads_before_first_up("P2"), 3)

    def test_the_hand_over_never_overrides_photos_that_are_there(self):
        N = names(10); w = World({"P1": N}, held={"P1": N[:5]})
        out = go(w, {VAR: "P1"})                                           # own first read is 5, not 0: skipped as always
        self.assertEqual(w.ups("P1"), []); self.assertIn("already has 5 photos -> skipped", out)
        w = World({"P1": N}, held={"P1": N[:5]}); go(w, {VAR: "P1", "FORCE": "1"})   # FORCE resumes after the 5, after two agreeing reads
        self.assertEqual(w.ups("P1")[0], (5, 999)); self.assertGreaterEqual(w.reads_before_first_up("P1"), 3)
        self.assertEqual(w.lab["P1"], N)

    def test_the_handed_over_case_still_checks_everything_after_the_upload(self):
        N = names(10); w = World({"P1": N}); w.drop = {"Photo 3"}; out = go(w, {VAR: "P1"})
        self.assertEqual(w.ups("P1"), [(0, 999), (3, 4)], out)              # same re-upload round and the same final word
        self.assertIn("photos still short (playbook 06)", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
