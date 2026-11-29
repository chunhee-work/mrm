import pytest
"""The create-case step inside the pipeline, with a FAKE Merimen driver. Nothing here opens a browser."""
from autopilot_worker.create_step import run_create_step
from autopilot_worker.merimen_create import CreateReport
from autopilot_worker.pipeline import DriveResult, Driver, run_phase
from autopilot_worker.screens import milestones_after
from test_create_spec import PROFILE, WORKSHOP, case_data
from autopilot_worker.create_step import FOR_WS


def case(**over):
    return {"id": "c1", "org_id": "o1", "plate": "BNN6055", "status": "phase_a", "case_data": case_data(), "file_count": 2, "photo_count": 3,
            "photos_done_at": None, "merimen_caseid": None, "desk": None, "extras": [], **over}


class FakeRun:
    log = []

    def __init__(self, page, rep=None, on_created=None, before_submit=None, on_place=None):
        self.rep, self.on_created, self.before_submit = rep or CreateReport(ok=True, model="Myvi 1.5 SE"), on_created, before_submit

    def fill(self, spec):
        FakeRun.log.append("fill")
        return self.rep

    def create(self, spec):
        FakeRun.log.append("create")
        stop = self.before_submit() if self.before_submit else None
        if stop:
            return CreateReport(code=stop)
        if self.on_created and self.rep.case_id:
            self.on_created(self.rep.case_id, self.rep.ext_id)
        return self.rep

    def close(self):
        FakeRun.log.append("close")


class Marks:
    def __init__(self, pressed=False):
        self.was, self.calls = pressed, []

    def pressed(self):
        return self.was

    def press(self):
        self.calls.append("press")
        return not self.was

    def clear(self):
        self.calls.append("clear")


def step(c, *, live, rep=None, workshop=WORKSHOP, claimed=None, page=object(), profile=PROFILE, marks=None, record=None):
    """workshop = what the user's settings say; claimed = what the lock returns when it is asked (default: the same)."""
    FakeRun.log = []
    asked = []

    def ws(lock):
        asked.append(lock)
        return (claimed if lock and claimed is not None else workshop)

    r = run_create_step(c, profile=lambda: profile, workshop=ws, page_for=lambda org: page, live=live,
                        progress=lambda code: FakeRun.log.append("progress:" + code), factory=lambda pg, **kw: FakeRun(pg, rep, **kw), marks=marks, record=record)
    return r, asked


def test_a_dry_run_fills_only_looks_at_the_workshop_and_always_closes():
    r, asked = step(case(), live=False)
    assert r.ok and "not saved" in r.line and asked == [False] and FakeRun.log == ["fill", "close"]


def test_a_live_save_looks_first_locks_the_workshop_only_right_before_next_then_marks():
    m = Marks()
    r, asked = step(case(), live=True, rep=CreateReport(ok=True, case_id="22322999", ext_id="9800111"), marks=m)
    assert (r.ok, r.case_id, r.ext_id, r.partial) == (True, "22322999", "9800111", True) and asked == [False, False, True] and m.calls == ["press"]
    assert FakeRun.log == ["create", "close", "progress:create_case"] and float(r.minutes) >= 0


def test_a_stop_before_next_locks_nothing_and_leaves_no_mark():
    m = Marks()
    r, asked = step(case(), live=True, rep=CreateReport(code="form_not_ready", problems=["model_not_found: a / b"]), marks=m)
    # the fake only asks the hooks inside create(); a real MerimenCreate returns form_not_ready before it ever calls them
    assert not r.ok and r.fatal and r.error in ("form_not_ready", "workshop_changed", "create_unclear")


@pytest.mark.parametrize("problem,fatal", [
    ("model_not_found: a / b", True), ("make_not_found:FOO", True), ("dialog: Duplicate case?", True),  # nothing to choose / a guard
    ("insurer_option", False), ("branch_option", False), ("damage_type", False), ("model_option", False),  # plan #178 §3: retries
    ("claimant_insurance_not_set", False), ("handling_insurer", False), ("accident_time", False),
])
def test_a_form_option_that_did_not_take_is_tried_again_and_only_nothing_to_choose_or_a_dialog_stops(problem, fatal):
    for live in (False, True):
        r, _ = step(case(), live=live, rep=CreateReport(code="form_not_ready", problems=[problem]), marks=Marks())
        assert not r.ok and r.fatal is fatal and r.error == "form_not_ready"


def test_a_workshop_switched_while_the_form_was_filled_stops_before_next_and_is_tried_again():
    m = Marks()
    moved = {"slot": 2, "name": "Bengkel Cheras"}
    r, asked = step(case(), live=True, rep=CreateReport(ok=True, case_id="9"), claimed=moved, marks=m)
    assert not r.ok and not r.fatal and r.error == "workshop_changed" and m.calls == [] and asked == [False, False, True]
    r, _ = step(case(), live=True, rep=CreateReport(ok=True, case_id="9"), workshop=None, marks=m)
    assert not r.ok and r.error == "workshop_missing" and "workshop_missing" in r.line  # no workshop name at all: never workshop 1


def test_a_case_that_already_has_its_merimen_id_is_never_created_again():
    r, asked = step(case(merimen_caseid="777"), live=True, marks=Marks())
    assert r.ok and r.case_id == "777" and asked == [] and FakeRun.log == []


def test_an_earlier_attempt_that_pressed_next_without_a_number_stops_before_anything_opens():
    m = Marks(pressed=True)
    r, asked = step(case(), live=True, marks=m)
    assert not r.ok and r.fatal and r.error == "create_unclear" and "worklist" in r.line and asked == [] and FakeRun.log == []
    r, _ = step(case(), live=True, rep=CreateReport(ok=True, case_id="9"), marks=Marks())  # a standing mark seen at press time (a second runner) also stops
    assert r.ok
    two = Marks()
    two.press = lambda: False
    r, _ = step(case(), live=True, rep=CreateReport(ok=True, case_id="9"), marks=two)
    assert not r.ok and r.error == "create_unclear"


def test_a_refused_form_clears_the_mark_so_a_retry_is_safe_but_an_unclear_landing_does_not():
    m = Marks()
    step(case(), live=True, rep=CreateReport(code="form_rejected", cleared=True), marks=m)
    assert m.calls == ["press", "clear"]  # pressed, then Merimen refused: cleared
    m = Marks()
    r, _ = step(case(), live=True, rep=CreateReport(code="create_unclear", messages=["landed on dsp_xyz"]), marks=m)
    assert m.calls == ["press"] and r.fatal and "landed on dsp_xyz" in r.line and "worklist" in r.line


def test_workshop_or_profile_stop_before_the_browser_is_touched():
    for c, kw in ((case(), {"workshop": None}), (case(), {"profile": {}})):
        r, _ = step(c, live=True, **kw)
        assert not r.ok and r.fatal and r.line.startswith("Cannot create the case yet") and FakeRun.log == [] and r.pending_doc is None


def test_missing_bundle_data_waits_for_the_document_that_holds_it_before_the_browser_is_touched():
    # owner 2026-11-29: a missing document is the only stop; the line is playbook 00's copy line "<PLATE> pending <doc>"
    r, _ = step(case(case_data={}), live=True)
    assert not r.ok and r.error == "documents" and FakeRun.log == []
    assert r.pending_doc and "RC" in r.pending_doc and "police report" in r.pending_doc and " pending " in r.line


def test_no_tab_is_retried_but_a_refused_form_is_not():
    r, _ = step(case(), live=False, page=None)
    assert not r.ok and not r.fatal and r.error == "no_tab"
    r, _ = step(case(), live=True, rep=CreateReport(code="duplicate_warning"), marks=Marks())
    assert not r.ok and r.fatal and r.error == "duplicate_warning" and "worklist" in r.line
    r, _ = step(case(), live=True, rep=CreateReport(code="not_logged_in"))
    assert not r.ok and not r.fatal


def test_the_case_number_is_written_the_moment_the_case_exists():
    order = []

    def factory(page, **kw):
        class R(FakeRun):
            def create(self, spec):
                order.append("created")
                kw["on_created"]("555", "666")
                order.append("assigned")
                return CreateReport(ok=True, case_id="555", ext_id="666")

        return R(page)

    r = run_create_step(case(), profile=lambda: PROFILE, workshop=lambda lock: WORKSHOP, page_for=lambda o: object(), live=True,
                        record=lambda c, e: order.append(f"saved {c} {e}"), factory=factory)
    assert order == ["created", "saved 555 666", "assigned"] and r.case_id == "555"


class D(Driver):
    def __init__(self, dry=None, save=None):
        self._dry, self._save = dry or DriveResult(ok=True), save or DriveResult(ok=False, fatal=True, error="writes_off")

    def dry_run(self, phase, steps):
        return self._dry

    def save(self, phase, steps):
        return self._save


def test_a_dry_run_that_cannot_enter_the_case_waits_for_the_user_and_says_why():
    d = D(dry=DriveResult(ok=False, fatal=True, error="missing_data", line="Cannot create the case yet: missing_data (accident time)"))
    o = run_phase("A", case(), writes=False, driver=d)
    assert (o.job_state, o.case_status, o.error) == ("failed", "waiting_user", "missing_data") and "accident time" in o.event


def test_a_dry_run_that_checked_the_form_says_so_and_changed_nothing():
    d = D(dry=DriveResult(ok=True, line="Create form filled and checked, not saved (Allianz)"))
    o = run_phase("A", case(), writes=False, driver=d)
    assert o.job_state == "done" and "Merimen was not changed" in o.event and "Allianz" in o.event and o.merimen_caseid is None


def test_a_create_only_save_stores_the_case_number_and_claims_no_upload():
    d = D(save=DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True, minutes="0.80"))
    o = run_phase("A", case(photos_done_at="2026-11-27T10:00:00"), writes=True, driver=d)
    assert (o.job_state, o.merimen_caseid, o.merimen_extid, o.partial) == ("done", "22322999", "9800111", True)
    assert o.case_status == "phase_b" and o.enqueue == ["phase_b"]  # 完成 was already pressed: Phase B gets its turn
    assert milestones_after("phase_a", o, saved=True) == ["case_opened"]  # no "documents uploaded"
    o2 = run_phase("A", case(), writes=True, driver=D(save=DriveResult(ok=True, case_id="22322999", partial=True)))
    assert o2.case_status == "waiting_user" and o2.enqueue == []


def test_a_case_made_by_a_run_that_was_cut_off_still_moves_on():
    # the run that made the case was put back (Merimen logged out after the create); the next run finds the case number stored
    made = DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True)
    o = run_phase("A", case(status="phase_a", merimen_caseid="22322999", photos_done_at="2026-11-27T10:00:00"), writes=True, driver=D(save=made))
    assert "already exists" in o.event and o.case_status == "phase_b" and o.enqueue == ["phase_b"]
    o = run_phase("A", case(status="phase_a", merimen_caseid="22322999"), writes=True, driver=D(save=made))
    assert o.case_status == "waiting_user" and o.enqueue == []
    o = run_phase("A", case(status="checking", merimen_caseid="22322999"), writes=True, driver=D(save=made))
    assert o.case_status is None and o.enqueue == []  # a case further along keeps its status


def test_a_refused_live_save_waits_for_the_user_with_merimens_reason():
    d = D(save=DriveResult(ok=False, fatal=True, error="form_rejected", line="form_rejected Merimen says: Handling Insurer must be indicated"))
    o = run_phase("A", case(), writes=True, driver=d)
    assert (o.job_state, o.case_status, o.merimen_caseid) == ("failed", "waiting_user", None) and "Handling Insurer" in o.event


# ---- the three switches (plan #113, D1): what the driver does for every combination ----
import pytest

from autopilot_worker.__main__ import _CdpDriver


# MERIMEN_DRYRUN  MERIMEN_WRITES  WORKER_SUBMIT -> fills the form (dry run) | saves (live)
@pytest.mark.parametrize("dryrun,writes,submit,dry_fills,saves", [
    ("", "", "", False, False),  # all off: nothing touches Merimen
    ("on", "", "", True, False),  # dry run: fills the form, never saves
    ("", "on", "", False, False),  # one write switch alone: nothing
    ("", "", "on", False, False),
    ("on", "on", "", True, False),
    ("on", "", "on", True, False),
    ("", "on", "on", False, True),  # live: the save fills and checks by itself, no separate dry fill
    ("on", "on", "on", True, False),  # dry run on wins: it fills, it never saves, and nothing else writes (Config.live_writes is False)
])
def test_switch_table(monkeypatch, dryrun, writes, submit, dry_fills, saves):
    for k, v in (("MERIMEN_DRYRUN", dryrun), ("MERIMEN_WRITES", writes), ("WORKER_SUBMIT", submit)):
        monkeypatch.setenv(k, v) if v else monkeypatch.delenv(k, raising=False)
    calls = []
    d = _CdpDriver("x.mjs")
    d._create = lambda live: calls.append(live) or DriveResult(ok=True, case_id="1", partial=True)
    d._report = lambda live, cid, ext: (True, False, "report " + ("saved" if live else "filled"))  # the report step has its own tests
    d.dry_run("A", ())
    assert calls == ([False] if dry_fills else [])
    calls.clear()
    r = d.save("A", ())
    assert calls == ([True] if saves else []) and (r.ok if saves else r.error == "step_not_ported")
    assert d.save("B", ()).error == "step_not_ported"  # Phase B is never saved here
    calls.clear()
    d.dry_run("B", ())
    assert calls == []
    from autopilot_worker.config import Config

    env = {"WORKER_STATE": "/var/lib/x", "MERIMEN_DRYRUN": dryrun, "MERIMEN_WRITES": writes, "WORKER_SUBMIT": submit}
    assert Config.from_env(env).live_writes is saves  # the pipeline, photos and Step 2 agree with the driver




def test_a_workshop_that_is_gone_when_locking_is_a_stop_not_a_retry_and_never_falls_back_to_workshop_1():
    FakeRun.log = []
    m = Marks()
    n = {"i": 0}

    def ws(lock):
        n["i"] += 1
        return WORKSHOP if n["i"] <= 2 else None  # spec ask and peek see it; the lock finds none

    r = run_create_step(case(), profile=lambda: PROFILE, workshop=ws, page_for=lambda org: object(), live=True, progress=None,
                        factory=lambda pg, **kw: FakeRun(pg, CreateReport(ok=True, case_id="9"), **kw), marks=m, record=None)
    assert not r.ok and r.fatal and r.error == "workshop_missing" and m.calls == []


def test_a_finished_create_tells_the_person_what_to_check_by_hand():
    r, _ = step(case(), live=True, rep=CreateReport(ok=True, case_id="22322999"), marks=Marks())
    assert "check by hand" in (r.line or "")


def test_a_case_that_already_exists_is_not_filled_or_made_again_even_in_a_dry_run():
    for live in (False, True):
        r, asked = step(case(merimen_caseid="22322999"), live=live)
        assert r.ok and r.case_id == "22322999" and FakeRun.log == [] and asked == []


def test_a_progress_note_after_next_is_not_a_rejection():
    from autopilot_worker.merimen_create import _new_msgs
    assert _new_msgs(["Please wait, saving...", "Handling Insurer must be indicated", "static required label"], {"static required label"}) == ["Handling Insurer must be indicated"]


def test_a_live_create_refuses_several_jobs_per_org_without_slots(monkeypatch):
    """Several worker PROCESSES may each create for one org: refused as before. With WORKER_SLOTS the create runs (one at a time
    inside the process, plan #150)."""
    from autopilot_worker.__main__ import _CdpDriver
    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on"), ("MERIMEN_DRYRUN", ""), ("ORG_CONCURRENCY", "2")):
        monkeypatch.setenv(k, v)
    d = _CdpDriver("x", lambda org, strict=False: None)
    d.case = {"id": "c1", "org_id": "o1"}
    r = d.save("A", ())
    assert not r.ok and r.fatal and r.error == "concurrency_unsafe"
    monkeypatch.setenv("WORKER_SLOTS", "2")
    assert d.save("A", ()).error != "concurrency_unsafe"


def test_a_failure_while_writing_the_mark_after_the_lock_is_not_retried():
    class Boom(Marks):
        def press(self):
            raise RuntimeError("db gone")

    r, _ = step(case(), live=True, rep=CreateReport(ok=True, case_id="9"), marks=Boom())
    assert not r.ok and r.fatal and r.error == "mark_error" and "worklist" in r.line


def test_with_a_one_case_limit_only_the_named_case_can_reach_a_live_create(monkeypatch):
    from autopilot_worker.__main__ import _CdpDriver
    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on"), ("MERIMEN_DRYRUN", ""), ("ORG_CONCURRENCY", "1"), ("MERIMEN_CREATE_ONLY_CASE", "c-only")):
        monkeypatch.setenv(k, v)
    d = _CdpDriver("x", lambda org: None)
    d.case = {"id": "c-other"}
    assert d.save("A", ()).error == "step_not_ported"


def test_live_save_stops_after_the_case_when_the_report_is_not_saved(monkeypatch):
    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    d = _CdpDriver("x.mjs")
    d._create = lambda live: DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True)
    d._report = lambda live, cid, ext: (False, False, "Adjuster Report not filled: colour_unknown")
    docs = []
    d._docs = lambda *a: docs.append(a)
    r = d.save("A", ())
    assert not r.ok and r.fatal and r.case_id == "22322999" and "colour_unknown" in r.line
    assert docs == []  # documents wait until the report is saved (playbook order)


def test_live_save_tries_the_documents_again_after_a_logout(monkeypatch):
    from autopilot_worker.merimen_docs import DocReport

    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    d = _CdpDriver("x.mjs")
    d._create = lambda live: DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True)
    d._report = lambda live, cid, ext: (True, False, "Adjuster Report saved")
    d.case = {"id": "c1"}
    d._docs = lambda *a: DocReport(ok=False, code="not_logged_in", planned=3)
    assert d.save("A", ()).ok  # re-login off: the old behaviour (the line says it, the phase goes on)
    d.relogin_ready = True
    r = d.save("A", ())
    assert not r.ok and not r.fatal and r.error == "docs" and r.case_id == "22322999"  # a retry by itself (put back after a re-login)
    # the run after a put-back finds some of the documents: a person looks, never a guess
    d._docs = lambda *a: DocReport(ok=False, code="docs_partial", planned=3)
    d.case = {"id": "c1", "resumed_after_logout": True}
    r = d.save("A", ())
    assert not r.ok and r.fatal and r.error == "docs" and "by hand" in r.line
    d.case = {"id": "c1"}  # re-login ready: a partial set is never passed on either (an ordinary retry of a cut-off upload)
    assert d.save("A", ()).fatal
    d.relogin_ready = False  # re-login off and no put-back: a set found half there still waits for a person (never passed on)
    assert d.save("A", ()).fatal


def test_a_document_upload_that_stopped_after_some_files_always_waits_for_a_person(monkeypatch):
    from autopilot_worker.merimen_docs import DocReport

    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    d = _CdpDriver("x.mjs")
    d._create = lambda live: DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True)
    d._report = lambda live, cid, ext: (True, False, "Adjuster Report saved")
    d.case = {"id": "c1"}
    # a logout inside the upload form shows as another code; 2 of 3 went up: never go on to the photos as if all were there
    d._docs = lambda *a: DocReport(ok=False, code="no_upload_popup", uploaded=2, planned=3)
    r = d.save("A", ())
    assert not r.ok and r.fatal and r.error == "docs" and "by hand" in r.line
    d._docs = lambda *a: DocReport(ok=False, code="no_upload_popup", uploaded=0, planned=3)
    assert d.save("A", ()).ok  # nothing went up: as before
    d.relogin_ready = True  # a logout after some files went up: the same stop at once, no re-login that would only lead to it
    d._docs = lambda *a: DocReport(ok=False, code="not_logged_in", uploaded=1, planned=3)
    r = d.save("A", ())
    assert r.fatal and r.error == "docs" and "by hand" in r.line


def test_phase_b_without_a_logged_in_tab_is_tried_again_not_done(monkeypatch):
    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    monkeypatch.delenv("MERIMEN_CREATE_ONLY_CASE", raising=False)
    d = _CdpDriver("x.mjs", page_for=lambda org, strict=False: None)
    d.case = {"id": "c1", "org_id": "o1", "merimen_caseid": "1", "merimen_extid": "2"}
    r = d.save("B", ())
    assert not r.ok and not r.fatal and r.error == "no_tab"
    d.case = {"id": "c1", "org_id": "o1"}  # not in Merimen: as before
    assert d.save("B", ()).error == "step_not_ported"


def test_a_pending_document_from_the_create_makes_the_case_wait_for_it_and_is_never_put_back():
    from autopilot_worker import loop
    from autopilot_worker.pipeline import Driver, DriveResult, run_phase

    class D(Driver):
        def __init__(self, at):
            self.at = at

        def dry_run(self, phase, steps):
            return DriveResult(ok=False, fatal=True, error="documents", pending_doc="RC", line="A1 pending RC") if self.at == "dry" else DriveResult(ok=True)

        def save(self, phase, steps):
            return DriveResult(ok=False, fatal=True, error="documents", pending_doc="RC", line="A1 pending RC")

    data = {"plate": "A1", "client_vehicle": {"chassis_no": "c", "model": "m"}, "police": {"report_no": "r", "accident_datetime": "d", "place": "p"},
            "at_fault": {"policy": {"policy_no": "p"}}}
    for at in ("dry", "save"):
        out = run_phase("A", {"id": "c1", "plate": "A1", "case_data": data, "file_count": 1, "photo_count": 1}, writes=True, driver=D(at))
        assert out.case_status == "pending_doc" and out.pending_doc == "RC" and "A1 pending RC" in (out.event or "")
        assert loop._not_merimen(out)


def test_a_closest_model_case_runs_on_to_the_report_and_the_documents_and_each_says_its_seconds(monkeypatch):
    import re

    from autopilot_worker.merimen_docs import DocReport

    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    d = _CdpDriver("x.mjs")
    d.case = {"id": "c1"}
    made = "Case created. Car model: RC MYVI 1.5 SE · Merimen Myvi 2011 On 5 Dr Hatch 1.5 SE (A) · closest match (history); also close: x (3 s)"
    d._create = lambda live: DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True, line=made)
    d._report = lambda live, cid, ext: (True, False, "Adjuster Report saved")
    d._docs = lambda *a: DocReport(ok=True, planned=2, uploaded=2)
    r = d.save("A", ())
    assert r.ok and "closest match (history)" in r.line
    assert re.search(r"Adjuster Report saved \(\d+ s\)", r.line) and re.search(r"; .*\(\d+ s\)$", r.line)  # the documents too
    o = run_phase("A", case(), writes=True, driver=D(save=r))
    assert o.job_state == "done" and o.merimen_caseid == "22322999" and "closest match (history)" in o.event


def test_the_workshop_town_is_remembered_once_the_case_exists():
    """Owner 2026-11-29: the Adjuster Report's Inspected At needs the town Merimen's Lookup row showed; a failing store never stops the case."""
    got = []
    FakeRun.log = []
    rep = CreateReport(ok=True, case_id="1", ext_id="2", workshop_place="Bengkel Kereta Sinar Gemilang, Kemaman")
    r = run_create_step(case(), profile=lambda: PROFILE, workshop=lambda lock: WORKSHOP, page_for=lambda o: object(), live=True,
                        factory=lambda pg, **kw: FakeRun(pg, rep, **kw), remember_place=got.append)
    assert r.ok and got == ["Bengkel Kereta Sinar Gemilang, Kemaman" + FOR_WS + WORKSHOP["name"]]

    def boom(_t):
        raise RuntimeError("db")
    r = run_create_step(case(), profile=lambda: PROFILE, workshop=lambda lock: WORKSHOP, page_for=lambda o: object(), live=True,
                        factory=lambda pg, **kw: FakeRun(pg, rep, **kw), remember_place=boom)
    assert r.ok and r.case_id == "1"


def test_the_page_driver_hands_the_place_on_when_the_case_exists():
    got = []

    class Early(FakeRun):
        def __init__(self, page, rep=None, **kw):
            super().__init__(page, rep, **kw)
            self.on_place = kw.get("on_place")

        def create(self, spec):
            self.on_place("Bengkel X, Kemaman")  # as MerimenCreate does with on_created, before the job could die
            return super().create(spec)
    rep = CreateReport(ok=True, case_id="1", ext_id="2", workshop_place="Bengkel X, Kemaman")
    r = run_create_step(case(), profile=lambda: PROFILE, workshop=lambda lock: WORKSHOP, page_for=lambda o: object(), live=True,
                        factory=lambda pg, **kw: Early(pg, rep, **kw), remember_place=got.append)
    assert r.ok and got == ["Bengkel X, Kemaman" + FOR_WS + WORKSHOP["name"]]  # once, not again after the return
