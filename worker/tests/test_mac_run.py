"""mac_run / mac_plan / mac_phase: the Mac batch scripts run with a fake runner (no Merimen, no subprocess)."""

import json
import os
import re
import shutil
import time
from pathlib import Path

import pytest

from autopilot_worker import mac_phase, mac_plan, mac_run, store
from test_create_spec import PROFILE, WORKSHOP
from test_merimen_report import report_case

A_OUT = """
== 1 model variant
   BNN6055: OK PERODUA MYVI 1.5 AV
== 3 create
   BNN6055 => caseid=22549300 ext=998877
== 7 narratives
   BNN6055 VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T
   OTHER1 VERIFY: 500:✗0
== 8 DOC upload
   BNN6055: PDF rows in Merimen = 3 of 3
"""


RATES = "   BNN6055: names mgr=1 adj=1\n   BNN6055: PD=10.00 SP=0.00 L=30.00/30.00/30.00/30.00 | Betterment=5 yr(s) - 15%\n"
SAVED = '   BNN6055: dsp_selection ✅\n   BNN6055 {"pink":[]}\n'
B_OK = """4 BNN6055: new names ['Bonnet'] | removed -
   BNN6055 photos 3 plan 3 mismatch 0
BNN6055: OK
BNN6055: OK
PHOTO ITEMS NOT ON THE ESTIMATE (resolve every line):
  none
FULL CHECK BNN6055: ran
BNN6055 tick ['ticked 3|1|1|0']
  manual ['added 1 of 1 (existing 0)']
  est ['PDC filled=3 empty=0 | PW[] | PaintMan=? custom= consum=0']
  fillempty ['empty left 0']
"""


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    """~/mrm-bot as apply_plan.py leaves it: the case's plan (3 parts) in s2/"""
    home = tmp_path / "_home"
    (home / "mrm-bot" / "s2").mkdir(parents=True)
    (home / "mrm-bot" / "s2" / "final_plan_BNN6055.json").write_text(json.dumps({"CP": ["a", "b", "c"]}))
    monkeypatch.setenv("HOME", str(home))


def _batch(tmp_path, ids=True):
    b = tmp_path / "c1"
    b.mkdir()
    if ids:
        (b / "ids.txt").write_text("BNN6055 22549300 998877\n")
    (b / "phase_a_timing.json").write_text(json.dumps({"TOTAL": 222.0}))
    (b / "report").mkdir()
    (b / "report" / "final_BNN6055.json").write_text('[{"name": "Bonnet"}]')  # what phase_b.py's naming.py final writes
    return str(b)


def test_parse_keeps_this_cases_lines_ids_and_timing(tmp_path):
    b = _batch(tmp_path)
    run = mac_run.parse("A", "BNN6055", 0, A_OUT, b)
    assert run.ok and run.case_id == "22549300" and run.ext_id == "998877" and run.timing["TOTAL"] == 222.0
    assert not any("OTHER1" in l for l in run.lines) and any(l.startswith("== 3 create") for l in run.lines)


def test_parse_stops_on_a_stop_line_and_never_on_a_short_document_list(tmp_path):
    b = _batch(tmp_path)
    # owner 2026-12-14: documents never stop a case
    assert mac_run.parse("A", "BNN6055", 0, A_OUT.replace("Merimen = 3 of 3", "Merimen = 1 of 3, missing DOC, P.REPORT   [not blocking, carrying on]"), b).ok
    run = mac_run.parse("A", "BNN6055", 1, "   STOP: workshop not matched -> ['BNN6055 FILL rep=1']\n", b)
    assert not run.ok and run.stops[0].startswith("STOP: workshop")


def test_parse_a_photo_list_that_was_not_finished_is_a_stop(tmp_path):
    out = "BNN6055 photos already there are not a clean start of the plan: NOT uploaded (playbook 06)\n"
    run = mac_run.parse("B", "BNN6055", 0, out, _batch(tmp_path))
    assert not run.ok and "NOT uploaded" in run.stops[0]


def test_parse_a_nonzero_exit_is_a_stop_even_without_a_line(tmp_path):
    run = mac_run.parse("B", "BNN6055", 2, "", _batch(tmp_path))
    assert not run.ok and "ended with code 2" in run.stops[0]


def test_phase_a_passes_the_mac_environment(tmp_path):
    b = _batch(tmp_path)
    seen = {}

    def runner(cmd, env, timeout):
        seen.update(cmd=cmd, env=env)
        return 0, A_OUT

    run = mac_run.phase_a(b, "BNN6055", account="NVISSAC", test=True, done=True, manager="M", adjuster="A", runner=runner)
    assert run.ok and seen["cmd"][-2:] == [b, "BNN6055"]
    e = seen["env"]
    assert e["BATCH_DIR"] == b and e["MRM_ACCOUNT"] == "NVISSAC" and e["TEST"] == "1" and e["DONE_PLATES"] == "BNN6055"
    assert e["MGR"] == "M" and e["ADJ"] == "A" and e["PAR"] == "1"


def test_phase_b_runs_the_planner_then_apply_and_stops_when_no_plan(tmp_path):
    b = _batch(tmp_path)
    calls = []

    def runner(cmd, env, timeout):
        calls.append(os.path.basename(cmd[1]))
        return 0, B_OK

    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "12 parts, 3 labour, 0 manual"), runner=runner)
    assert run.ok and calls == ["phase_b.py", "apply_plan.py"] and any("Step 2 plan: 12 parts" in l for l in run.lines)
    calls.clear()
    (tmp_path / "f").mkdir()
    run = mac_run.phase_b(_batch(tmp_path / "f"), "BNN6055", planner=lambda *a, **k: (False, "the planning agent wrote no final plan"), runner=runner)
    assert not run.ok and calls == ["phase_b.py"] and "Step 2 plan not written" in run.stops[0]
    calls.clear()
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), test=True, runner=runner)
    assert run.ok and calls == ["phase_b.py"]  # TEST: the plan is not applied


def test_phase_a_guesses_reach_the_ready_event_but_not_the_plan_notes(tmp_path):
    """review r18/r19: phase_a_notes_<P>.json is added to the Phase B ready event (after the Step 2 notes), never stored as a plan note."""
    b = _batch(tmp_path)
    g = "BNN6055 REPORT FIELD GUESSED: ddlbLABTYPE (left empty)"
    with open(os.path.join(b, "phase_a_notes_BNN6055.json"), "w") as f:
        json.dump([g], f)
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda cmd, env, timeout: (0, B_OK))
    assert run.ok and g in run.notes
    pn = os.path.join(b, "plan_notes_BNN6055.json")
    assert not os.path.exists(pn) or g not in open(pn).read()


def test_planner_is_ok_only_when_it_wrote_the_plan_file(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path))
    (tmp_path / "s2").mkdir()
    out = tmp_path / "s2" / "final_plan_BNN6055.json"

    class R:
        returncode, stdout, stderr = 0, "plan written\n12 parts, 3 labour, 0 manual, flags: none\n", ""

    def writes(cmd, **k):
        assert "-p" in cmd and "--allowedTools" in cmd and "acceptEdits" in cmd
        prompt_ = cmd[cmd.index("-p") + 1]
        # the dev-machine literal in brief.md (mac_plan._brief) must be gone, replaced by THIS host's own repo path -
        # not "no /Users/ substring survives": on a real Mac host (2026-12-02) that replacement is itself a /Users/ path
        assert "BNN6055" in prompt_ and "/Users/chunhee/Documents/VS Code/gacha-smm-playbook/mrm" not in prompt_
        own = mac_plan.private_path(str(out))   # review r11: the planner writes only its private copy; plan() moves it
        assert own in prompt_ and str(out) not in prompt_.replace(own, "")
        os.makedirs(os.path.dirname(own), exist_ok=True)
        open(own, "w").write('{"CP": []}')
        return R()

    ok, note = mac_plan.plan("/b", "BNN6055", runner=writes)
    assert out.read_text() == '{"CP": []}'
    assert ok and note.startswith("12 parts")
    ok, note = mac_plan.plan("/b", "BNN6055", runner=lambda cmd, **k: R(), now=lambda: 4e9)  # the file is older than this run
    assert not ok and "no final plan" in note
    # review r13: the live plan was just written (dated now) and the run writes nothing: its private copy is dated before the run,
    # so this is still "no final plan", never the old plan passed off as new
    out.write_text('{"old": 1}')
    ok, note = mac_plan.plan("/b", "BNN6055", runner=lambda cmd, **k: R())
    assert not ok and "no final plan" in note and out.read_text() == '{"old": 1}'
    assert not os.path.exists(os.path.dirname(mac_plan.private_path(str(out))))  # the run folder is removed



@pytest.mark.parametrize("text, why", [
    ('{"CP": ["100@A1",], "manual": []}', "no valid JSON ("),                     # one comma too many
    ('{"CP": ["100@A1"], "manual": [["70", "Wheel [16"X6JJ]", "0"]]}', "no valid JSON ("),   # the inch mark of a catalogue label
    ("[]", "no JSON object"),
    ("{}", 'it has no "CP"'),   # apply_plan.py would take it for an estimate without parts (review 2026-12-23)
    ('{"BNN6055": {"CP": ["100@A1"], "manual": []}}', 'it has no "CP"'),
    ('{"CP": ["100@A1"], "manual": [{"name": "Bumper Clips"}]}', '"manual" has another form than the brief asks for'),
    ('{"CP": ["100@A1"], "manual": [["70", "Bumper Clips"], ["Bumper Clips"]]}', '"manual" has another form than the brief asks for'),
    ('{"CP": "100@A1"}', '"CP" has another form than the brief asks for'),
    ('{"CP": [], "qty": [["Bumper Clips", 15]]}', '"qty" has another form than the brief asks for'),
    ('{"CP": ["100@A1"], "N": null, "CM": null, "manual": null, "qty": null, "cmt": null, "delete": null}', ""),   # null = empty
    ('{"CP": null}', ""),   # and no part at all, when the planner says so
])
def test_a_plan_file_step_2_cannot_work_with_is_no_plan(tmp_path, monkeypatch, text, why):
    """review round 2 (2026-12-22): such a file broke apply_plan.py the same way in every try over 12 hours; now the plan is made again."""
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path))
    (tmp_path / "s2").mkdir()
    out = tmp_path / "s2" / "final_plan_BNN6055.json"
    out.write_text('{"old": 1}')

    class R:
        returncode, stdout, stderr = 0, "BNN6055 ok CP 1 N 0 R 0 CM 0 manual 0\n", ""

    ok, note = mac_plan.plan("/b", "BNN6055", runner=lambda cmd, **k: open(mac_plan.private_path(str(out)), "w").write(text) and R())
    assert (ok, out.read_text()) == ((False, '{"old": 1}') if why else (True, text)), note
    assert note.startswith(f"the planning agent's plan file cannot be used: {why}" if why else "BNN6055 ok")


def test_planner_failure_says_why_from_stdout(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path))

    class R:
        returncode, stdout, stderr = 1, "Invalid API key · Please run /login\n", ""

    ok, note = mac_plan.plan("/b", "BNN6055", runner=lambda cmd, **k: R())
    assert not ok and note.endswith("code 1: Invalid API key · Please run /login")

class FakeDriver:
    def __init__(self):
        self.recorded = []
        self.profile = lambda: PROFILE
        self.workshop = lambda lock: WORKSHOP
        self.record = lambda cid, ext: self.recorded.append((cid, ext))
        self.fetch_bytes = lambda url: b"%PDF-1.4 " + url.encode()
        self.cdp_port_for = lambda org: 9223


def _case(**k):
    d = report_case()
    d["client_vehicle"]["colour"] = "Silver"
    d["client_vehicle"]["odometer"] = "12345"
    return {"id": "c1", "org_id": "o1", "plate": "BNN 6055", "status": "phase_a", "case_data": d,
            "files": [{"id": 1, "name": "POLICE REPORT.pdf", "url": "u1"}, {"id": 2, "name": "x.zip", "url": "u2"}],
            "desk": [{"id": "p1", "src_name": "a.jpg", "model_name": "Bonnet", "final_name": None, "blob_path": "b/a.jpg"}],
            "extras": [], **k}


def test_mac_phase_a_lays_out_the_batch_runs_and_stores_the_new_case(tmp_path):
    seen = {}

    def runner(batch, plate, **k):
        seen.update(batch=batch, plate=plate, **k)
        assert os.path.exists(os.path.join(batch, "BNN6055", "POLICE REPORT.pdf")) and not os.path.exists(os.path.join(batch, "BNN6055", "x.zip"))
        assert os.path.exists(os.path.join(batch, "data", "BNN6055.json")) and os.path.exists(os.path.join(batch, "BNN6055", "p1_a.jpg"))
        return mac_run.parse("A", plate, 0, A_OUT, _batch_ids(batch))

    drv = FakeDriver()
    o = mac_phase.phase_a(_case(), writes=True, driver=drv, base=str(tmp_path), runner=runner)
    assert seen["plate"] == "BNN6055" and seen["account"] == "NVISSAC" and seen["test"] is False and seen["done"] is False
    assert o.job_state == "done" and o.case_status == "waiting_user" and o.merimen_caseid == "22549300" and o.browser_minutes == "3.7"
    assert drv.recorded == [("22549300", "998877")] and o.script_lines and len(o.script_lines) <= mac_phase.TIMELINE_LINES


def _batch_ids(batch):
    with open(os.path.join(batch, "ids.txt"), "w") as f:
        f.write("BNN6055 22549300 998877\n")
    with open(os.path.join(batch, "phase_a_timing.json"), "w") as f:
        f.write(json.dumps({"TOTAL": 222.0}))
    return batch


def test_mac_phase_a_done_already_queues_phase_b_and_a_stop_waits_for_a_person(tmp_path):
    ok = lambda batch, plate, **k: mac_run.parse("A", plate, 0, A_OUT, _batch_ids(batch))  # noqa: E731
    o = mac_phase.phase_a(_case(photos_done_at="2026-11-29T10:00:00"), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=ok)
    assert o.case_status == "phase_b" and o.enqueue == ["phase_b"]
    stop = lambda batch, plate, **k: mac_run.parse("A", plate, 1, "   STOP: BNN6055 at-fault insurer = Lonpac -> reuse case\n", batch)  # noqa: E731
    o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path / "s"), runner=stop)
    assert o.job_state == "failed" and o.case_status == "waiting_user" and "Lonpac" in o.event


def test_a_guessed_report_field_is_told_on_phase_a_and_kept_for_the_ready_event(tmp_path):
    """review r18: REPORT FIELD GUESSED (reportpar, Phase A) is a row beside the Phase A event and in phase_a_notes_<P>.json for Phase B."""
    line = "BNN6055 REPORT FIELD GUESSED: ddlbLABTYPE (no match, the first option was picked: check in Merimen)"
    out = A_OUT + f"   {line}\n"
    seen = {}

    def ok(batch, plate, **k):
        seen["b"] = batch
        return mac_run.parse("A", plate, 0, out, _batch_ids(batch))

    o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=ok)
    assert o.job_state == "done" and o.event.endswith(" 1 to check in Merimen before submitting, one line each.")
    assert o.script_lines[-1] == f"NOTE {line}" and line not in o.script_lines
    assert "ddlbLABTYPE" in open(os.path.join(seen["b"], "phase_a_notes_BNN6055.json")).read()
    assert all(mac_phase.KEEP_AFTER_DONE.match(n) for n in ("phase_a_notes_BNN6055.json", "plan_done_BNN6055.txt", "final_plan_BNN6055_done.json",
                                                            "plan_notconfirmed_BNN6055.txt", "plan_cpcat_BNN6055.txt", "ticked_BNN6055.json"))
    # a second Phase A finds the field filled (no line): the note is kept, never shrunk
    plain = lambda batch, plate, **k: mac_run.parse("A", plate, 0, A_OUT, _batch_ids(batch))  # noqa: E731
    o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=plain)
    assert o.job_state == "done" and o.event.endswith(" 1 to check in Merimen before submitting, one line each.")
    assert o.script_lines[-1] == f"NOTE {line}" and line not in o.script_lines
    assert "ddlbLABTYPE" in open(os.path.join(seen["b"], "phase_a_notes_BNN6055.json")).read()



@pytest.mark.parametrize("say", [
    "BNN6055 MODEL NOT IN MERIMEN'S LIST: the RC says \"{}\", the closest TOYOTA was used (Vios 2019): check the model in Merimen before submitting",
    "NOTE BNN6055: the car model is not certain: the RC says \"{}\", the closest was used (Vios 2019): check the model in Merimen before submitting",
    "NOTE BNN6055: the at-fault insurer '{}' was entered as Lonpac Insurance Bhd, a second check reads AIG Malaysia: check it in Merimen before submitting",
    "NOTE BNN6055: the Liberty branch for '{}' was entered as Johor, a second check reads Klang Valley: check it in Merimen before submitting"])
def test_what_step_1_doubts_is_told_until_the_run_that_makes_the_case_and_kept_from_then_on(tmp_path, say):
    """Owner 2026-12-22: the closest option of the make is used and the case goes on. Step 1 picks again until the case is made; after that the case
    keeps its model, insurer and branch and the script does not say it again, so the note stays for the ready event."""
    notes = tmp_path / "c1" / "phase_a_notes_BNN6055.json"

    def go(out, code=0, made=True):
        run = lambda batch, plate, **k: mac_run.parse("A", plate, code, out, _batch_ids(batch) if made else batch)  # noqa: E731
        return mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=run), json.loads(notes.read_text())

    line = lambda x: f"   {say.format(x)}\n"  # noqa: E731
    row = "" if say.startswith("NOTE ") else "NOTE "
    o, kept = go(line("FIRST") + "STOP: BNN6055 not created: Merimen did not accept the form: x\n", code=1, made=False)
    assert o.job_state == "failed" and kept == [say.format("FIRST")]
    o, kept = go(line("SECOND") + A_OUT)       # the paper was replaced: the first pick's note is gone with it
    assert o.job_state == "done" and o.script_lines[-1] == row + say.format("SECOND") and kept == [say.format("SECOND")]
    o, kept = go(A_OUT)
    assert o.job_state == "done" and o.script_lines[-1] == row + say.format("SECOND") and kept == [say.format("SECOND")]


def test_a_make_merimen_does_not_offer_is_said_at_once_as_ours(tmp_path):
    d = FakeDriver()
    d.attempts = 1
    line = "STOP: BNN6055 not created: the car make BUGATTI is not in Merimen's list of makes"
    o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path), runner=lambda *a, **k: mac_run.MacRun(phase="A", code=1, stops=[line]))
    assert (o.job_state, o.case_status) == ("failed", "waiting_user") and o.event == f"Phase A stopped on our side. {line}"


def test_what_phase_a_could_not_do_is_told_on_its_event_and_kept_for_the_ready_event_until_a_clean_run(tmp_path):
    """owner 2026-12-22 (never stop and ask): a Phase A step off after its second try is a note of the case, also on the ready event."""
    off, seen = "BNN6055: the narratives (500-540) were not confirmed: check this in Merimen before submitting", {}
    guess = "   BNN6055 REPORT FIELD GUESSED: ddlbLABTYPE (no match, the first option was picked: check in Merimen)\n"

    def run(out, code=0, left=(), **outcome):
        def runner(batch, plate, **k):
            seen["b"] = batch
            r = mac_run.parse("A", plate, code, out, _batch_ids(batch))
            r.left = list(left)
            r.notes += r.left
            return r
        o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=runner)
        with open(os.path.join(seen["b"], "phase_a_notes_BNN6055.json"), encoding="utf-8") as f:
            return o, json.load(f)
    o, kept = run(A_OUT + guess, left=[off])
    assert o.job_state == "done" and "2 to check" in o.event and f"NOTE {off}" in o.script_lines and [n for n in kept if n == off] and "ddlbLABTYPE" in kept[0] and len(kept) == 2
    (tmp_path / "b").mkdir()
    b = _batch(tmp_path / "b")
    shutil.copy(os.path.join(seen["b"], "phase_a_notes_BNN6055.json"), b)
    ready = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda cmd, env, timeout: (0, B_OK))
    assert ready.ok and off in ready.notes and any("ddlbLABTYPE" in n for n in ready.notes)
    # a run that broke says nothing about the step: the note stays; the next whole run without it takes it away, the guess stays
    o, kept = run("== 5 Adjuster Report\n", code=1)
    assert o.job_state != "done" and off in kept
    o, kept = run(A_OUT)
    assert o.job_state == "done" and f"NOTE {off}" not in o.script_lines and "1 to check" in o.event and len(kept) == 1 and "ddlbLABTYPE" in kept[0]


def test_mac_phase_a_missing_field_waits_for_its_document(tmp_path):
    case = _case()
    case["case_data"]["client_vehicle"]["chassis_no"] = ""
    o = mac_phase.phase_a(case, writes=True, driver=FakeDriver(), base=str(tmp_path), runner=lambda *a, **k: 1 / 0)
    assert o.case_status in ("pending_doc", "waiting_user") and o.job_state == "failed"


def test_mac_phase_a_test_mode_never_moves_the_case(tmp_path):
    o = mac_phase.phase_a(_case(), writes=False, driver=FakeDriver(), base=str(tmp_path),
                          runner=lambda batch, plate, **k: (k["test"] is True or 1 / 0) and mac_run.parse("A", plate, 0, A_OUT, batch))
    assert o.job_state == "done" and o.case_status is None and "TEST" in o.event


def test_mac_phase_b_runs_on_a_made_case_and_moves_it_to_checks(tmp_path):
    case = _case(merimen_caseid="22549300", merimen_extid="998877", photos_done_at="x", photos_snapshot="snap")
    seen = {}

    def runner(batch, plate, **k):
        seen.update(k)
        assert open(os.path.join(batch, "ids.txt")).read().split() == ["BNN6055", "22549300", "998877"]
        return mac_run.MacRun(phase="B", code=0, lines=["4 BNN6055: new names - | removed -"])

    o = mac_phase.phase_b(case, writes=True, driver=FakeDriver(), base=str(tmp_path), runner=runner, planner=lambda *a, **k: (True, "ok"))
    assert o.case_status == "checking" and o.enqueue == ["checks"] and o.require_snapshot == "snap" and "planner" in seen
    o = mac_phase.phase_b(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=runner)
    assert o.job_state == "failed" and "not in Merimen" in o.event


def test_model_text_from_phase_a_is_kept_for_phase_b(tmp_path):
    b = tmp_path / "c1"
    (b / "data").mkdir(parents=True)
    (b / "data" / "BNN6055.json").write_text(json.dumps({"case": {"veh": {"modelValue": "77", "modelText": "PERODUA MYVI 1.5 AV"}}}))
    mac_phase.build(_case(merimen_caseid="1", merimen_extid="2"), driver=FakeDriver(), lock=False, base=str(tmp_path))
    veh = json.load(open(b / "data" / "BNN6055.json"))["case"]["veh"]
    assert veh["modelValue"] == "77" and veh["modelText"] == "PERODUA MYVI 1.5 AV"


def test_switch_reads_the_env():
    assert mac_phase.enabled({"WORKER_MAC_SCRIPTS": "on"}) and not mac_phase.enabled({})
    assert all(mac_phase.enabled({"WORKER_MAC_SCRIPTS": v}) for v in ("On", "1", "true")) and not mac_phase.enabled({"WORKER_MAC_SCRIPTS": "off"})


def test_a_test_run_on_a_new_case_does_not_stop_on_the_worklist_line(tmp_path):
    out = "== 4 ids\n   not in the worklist (create failed?): ['BNN6055']\n"
    assert mac_run.parse("A", "BNN6055", 0, out, _batch(tmp_path, ids=False), test=True).ok
    assert not mac_run.parse("A", "BNN6055", 0, out, str(tmp_path / "c1")).ok  # a live create that is not in the worklist stops


def _phase_a_runs(b, *outs, code=(0, 0), **k):
    """mac_run.phase_a with a fake phase_a.py: the n-th run prints outs[n] and ends with code[n]. -> (the MacRun, the REDO of each run)"""
    redo = []

    def runner(cmd, env, timeout):
        n = len(redo)
        assert cmd[1].endswith("phase_a.py") and n < len(outs), redo
        redo.append(env.get("REDO"))
        return code[n], outs[n]

    return mac_run.phase_a(b, "BNN6055", runner=runner, **k), redo


GOOD_A = A_OUT + SAVED + RATES


def test_the_remarks_behind_a_verify_line(tmp_path):
    """narrpar.mjs (review 2026-12-22) says behind the five slots what else it saw. A text Merimen stored a little differently is saved; another
    title than ours is not (review 2026-12-23: the report went out under Merimen's own title and nobody was told)."""
    b = _batch(tmp_path)
    said = GOOD_A.replace("540:✓T\n", "540:✓T (reads back changed: 500, 540)\n", 1)
    run, redo = _phase_a_runs(b, said)
    assert run.ok and redo == [None] and run.left == []
    title = "== 7 narratives\n   BNN6055 VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T (not our title: 530)\n"
    run, redo = _phase_a_runs(b, GOOD_A.replace("540:✓T\n", "540:✓T (not our title: 530)\n", 1), title)
    assert run.ok and redo == [None, "7"]
    assert run.left == ["BNN6055: Merimen kept another title on narrative 530: check this in Merimen before submitting"]
    run, redo = _phase_a_runs(b, said.replace("510:✓T", "510:✓0", 1), "== 7 narratives\n   BNN6055 VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T\n")
    assert run.ok and redo == [None, "7"] and run.left == []


@pytest.mark.parametrize("bad, steps, words", [
    (A_OUT + '   BNN6055: dsp_estmain ⛔\n   BNN6055 {"pink":["sleX"]}\n   BNN6055: Merimen said: [0] Postcode should be specified. -> ["a=-"] | [1] JPJ Log Book No should be specified. -> []\n' + RATES,
     "5,6,12,7", "the Adjuster Report was not saved (Merimen said: JPJ Log Book No should be specified.)"),
    (A_OUT + "   BNN6055: ERR page closed\n" + RATES.split("\n", 1)[1], "5,6,12,7", "the Adjuster Report was not saved"),
    (GOOD_A.replace('"pink":[]', '"pink":["sleX","sleTINTBRAND"]'), "5,6,7", "Adjuster Report fields are still empty (sleX)"),
    (GOOD_A.replace('   BNN6055 {"pink":[]}\n', ""), "5,6,7", "the check for empty Adjuster Report fields did not run"),
    (GOOD_A.replace("540:✓T", "540:✓0"), "7", "the narratives (500-540) were not confirmed"),
    (GOOD_A.replace("   BNN6055 VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T\n", "   BNN6055: ERR page closed\n"), "7", "the narratives (500-540) were not confirmed"),
    (GOOD_A.replace("   BNN6055 VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T\n", ""), "7", "the narratives (500-540) were not confirmed"),
    (GOOD_A.replace("BNN6055 VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T", "BNN6055: STOP no betterment read from Merimen (narratives not saved)"),
     "6,7", "the narratives (500-540) were not saved, Merimen showed no betterment"),
])
def test_a_phase_a_step_that_did_not_go_through_is_done_once_more_then_it_is_a_note(tmp_path, bad, steps, words):
    """Owner 2026-12-06 ("try for 1 time only, if can't then just pass") and 2026-12-22 ("never stop and ask user"): only the steps that did
    not go through run again, at once; when they still do not, the case goes on and the note says what to look at."""
    b = _batch(tmp_path)
    run, redo = _phase_a_runs(b, bad, GOOD_A)
    assert run.ok and redo == [None, steps] and run.left == [] and any(l == f"BNN6055: {words}: the worker does it once more" for l in run.lines)
    assert run.timing["TOTAL"] == 444.0 and run.case_id == "22549300"
    note = f"BNN6055: {words}: check this in Merimen before submitting"
    run, redo = _phase_a_runs(b, bad, bad)
    assert run.ok and redo == [None, steps] and run.left == [note]
    # the second try breaks: the case has the step from the first run or it is a note, never a stop
    run, redo = _phase_a_runs(b, bad, "Traceback (most recent call last):\n  File x\nKeyError: 'x'\n", code=(0, 1))
    assert run.ok and run.left == [note]


def test_rates_that_merimen_did_not_keep_are_a_note_without_a_third_try(tmp_path):
    """phase_a.py's rates step sets them twice by itself."""
    b, names = _batch(tmp_path), "   BNN6055: names mgr=1 adj=1\n   BNN6055: "
    for line, shown in (("PD=? SP=0 L=30/30/30/30 | Betterment=5 yr(s) - 15%", " (Merimen shows PD=? SP=0 L=30/30/30/30)"),
                        ("PD=0.00 SP=0.00 L=30/30/30/30 | Betterment=5 yr(s) - 15%", " (Merimen shows PD=0.00 SP=0.00 L=30/30/30/30)"),
                        ("ERR page closed", "")):
        run, redo = _phase_a_runs(b, A_OUT + SAVED + names + line + "\n")
        assert run.ok and redo == [None]
        assert run.left == [f"BNN6055: the discount and labour rates were not confirmed{shown}: check this in Merimen before submitting"]


@pytest.mark.parametrize("line, words", [
    ("PDF rows in Merimen = 1 of 3, missing DOC, P.REPORT   [not blocking, carrying on]", "only 1 of 3 PDF documents are in Merimen (missing DOC, P.REPORT)"),
    ("PDF rows in Merimen = 2 of 3   [not blocking, carrying on]", "only 2 of 3 PDF documents are in Merimen"),  # it is not known which one
    ("PDF rows in Merimen = 0 of 1, missing DOC   [not blocking, carrying on]", "only 0 of 1 PDF documents are in Merimen (missing DOC)"),
    # an upload that ran over may still go on: what it sent is not sent a second time at once
    ("PDF rows in Merimen = 1 of 3, missing DOC, INS, the upload ran over its time   [not blocking, carrying on]",
     "only 1 of 3 PDF documents are in Merimen (missing DOC, INS), the upload ran over its time"),
    ("PDF rows in Merimen = ? of 3, the upload ran over its time   [not blocking, carrying on]", "Merimen's list of documents could not be read, the upload ran over its time"),
    ("the second upload ran over 2400 s", "Merimen's list of documents could not be read"),  # no count: the check did not run
    ("PDF rows in Merimen = 3 of 3", ""),
    ("PDF rows in Merimen = 4 of 3", "4 PDF documents are in Merimen, this case has 3: one may be there twice"),
    ("PDF rows in Merimen = 3 of 3, missing INS", "3 PDF documents are in Merimen, this case has 3: one may be there twice (missing INS)"),
])
def test_a_document_that_did_not_arrive_is_a_note_without_a_third_try(tmp_path, line, words):
    """Owner 2026-12-14 (a short list never stops a case) and 2026-11-30 (never skip silently). phase_a.py sends what is missing once more by itself."""
    run, redo = _phase_a_runs(_batch(tmp_path), GOOD_A.replace("PDF rows in Merimen = 3 of 3", line))
    assert run.ok and redo == [None] and run.left == ([f"BNN6055: {words}: check this in Merimen before submitting"] if words else [])
    assert run.unfinished == (["documents"] if words and not words.endswith("one may be there twice") else [])   # the website's tick


def test_a_document_list_that_did_not_load_is_looked_at_once_more(tmp_path):
    """review 2026-12-23: with a list that did not load before the upload nothing is sent at all (owner 2026-12-14: an unread list is not
    uploaded again), and no later step looks at the documents: the case ended without one."""
    line = "   BNN6055: PDF rows in Merimen = {}\n".format
    unread, sent = line("? of 3, nothing was sent   [not blocking, carrying on]"), line("? of 3   [not blocking, carrying on]")
    first = lambda said: GOOD_A.replace(line("3 of 3"), said)  # noqa: E731
    b = _batch(tmp_path)
    none, nobody = "Merimen's list of documents did not load, this run sent no PDF document", "Merimen's list of documents could not be read"
    for said, more, words, left in ((unread, line("3 of 3"), none, ""), (unread, unread, none, none), (sent, line("3 of 3"), nobody, ""), (sent, unread, nobody, nobody),
                                    (unread, line("2 of 3, missing RC   [not blocking, carrying on]"), none, "only 2 of 3 PDF documents are in Merimen (missing RC)")):
        run, redo = _phase_a_runs(b, first(said), more)
        assert run.ok and redo == [None, "8"] and f"BNN6055: {words}: the worker does it once more" in run.lines
        assert run.left == ([f"BNN6055: {left}: check this in Merimen before submitting"] if left else [])


def test_a_phase_a_that_left_no_document_in_merimen_is_put_back_twice_then_goes_on_with_the_note(tmp_path):
    """review 2026-12-23. "A case is not done until BOTH its documents and its photos are in Merimen" (playbook 06), and nobody is shown the
    note of a finished case. It is never a stop (owner 2026-12-14)."""
    case = "BNN6055: "
    for words, back in (("Merimen's list of documents did not load, this run sent no PDF document", True),
                        ("only 0 of 1 PDF documents are in Merimen (missing DOC)", True),
                        ("only 0 of 1 PDF documents are in Merimen (missing DOC), the upload ran over its time", False),
                        ("only 1 of 2 PDF documents are in Merimen (missing DOC)", False),
                        ("Merimen's list of documents could not be read", False)):
        note = f"{case}{words}: check this in Merimen before submitting"
        for tries in (1, 2, 3, None):
            d = FakeDriver()
            if tries:
                d.attempts = tries
            run = mac_run.MacRun(phase="A", code=0, lines=[f"line {i}" for i in range(20)], case_id="22549300", ext_id="1", left=[note])
            o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path), runner=lambda *a, _r=run, **k: _r)
            assert o.merimen_caseid == "22549300"
            if back and tries in (1, 2):
                assert o.job_state == "requeue" and o.case_status is None, (words, tries, o)
                assert o.event == f"Phase A interrupted ({case}{words}). It runs again by itself from where it stopped."
                assert len([x for x in o.script_lines if x.startswith("line ")]) == (20 if tries == 1 else mac_phase.AGAIN_LINES)
            else:
                assert o.job_state == "done" and o.event.endswith(" 1 to check in Merimen before submitting, one line each."), (words, tries, o)
                assert f"NOTE {note}" in o.script_lines and "line 0" in o.script_lines


def test_the_line_of_a_finished_phase_a_names_the_jobs_that_are_not_whole_in_merimen(tmp_path):
    """The website's step window ticks its jobs from this line (web step-tasks.ts merimenDone): one that was left gets no tick."""
    READY = "Phase A done by the batch scripts. 照片命名台 ready."
    for unfinished, said in (([], ""), (["documents"], " Not complete in Merimen yet: documents."), (["report", "photos"], " Not complete in Merimen yet: report, photos.")):
        run = mac_run.MacRun(phase="A", code=0, case_id="22549300", ext_id="1", left=["BNN6055: x"], unfinished=unfinished)
        o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=lambda *a, **k: run)
        assert o.job_state == "done" and o.event == f"{READY}{said} 1 to check in Merimen before submitting, one line each."


def test_the_document_line_of_the_first_run_counts_when_other_steps_run_again(tmp_path):
    b, short = _batch(tmp_path), GOOD_A.replace("Merimen = 3 of 3", "Merimen = 2 of 3, missing RC   [not blocking, carrying on]")
    run, redo = _phase_a_runs(b, short.replace("540:✓T", "540:✓0"), "== 7 narratives\n   BNN6055 VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T\n")
    assert run.ok and redo == [None, "7"]
    assert run.left == ["BNN6055: only 2 of 3 PDF documents are in Merimen (missing RC): check this in Merimen before submitting"]


def test_a_photo_list_that_is_not_finished_after_phase_a_is_left_to_phase_b(tmp_path):
    b = _batch(tmp_path)
    short = GOOD_A + "BNN6055 photos 2 plan 3 mismatch 0\nBNN6055 photos still short (playbook 06)\n"
    run, redo = _phase_a_runs(b, short, "BNN6055 re-uploaded missing photos 3 (once)\nBNN6055 photos 3 plan 3 mismatch 0\n")
    assert run.ok and redo == [None, "10"] and not run.left and not run.unfinished and not any("Phase B finishes" in l for l in run.lines)
    run, redo = _phase_a_runs(b, short, short)
    assert run.ok and redo == [None, "10"] and not run.left and run.lines[-1] == "BNN6055: the photo list in Merimen is not finished: Phase B finishes it after 完成"
    assert run.unfinished == ["photos"]


def test_a_phase_a_that_broke_or_was_cut_off_is_not_judged(tmp_path):
    b = _batch(tmp_path)
    run, redo = _phase_a_runs(b, "== 5 Adjuster Report\nTraceback (most recent call last):\n  File x\nKeyError: 'x'\n", code=(1,))
    assert not run.ok and redo == [None] and "crashed: KeyError" in run.stops[0] and not run.left
    for code, what in ((mac_run.LOGGED_OUT, "logged_out"), (mac_run.CHROME_CHANGED, "chrome_changed"), (-15, "cut")):
        run, redo = _phase_a_runs(b, "== 5 Adjuster Report\n", code=(code,))
        assert not run.ok and redo == [None] and getattr(run, what) and not run.left
        # the same while a step is done once more: the job is put back, nothing is said about the step
        run, redo = _phase_a_runs(b, GOOD_A.replace("540:✓T", "540:✓0"), "== 7 narratives\n", code=(0, code))
        assert not run.ok and redo == [None, "7"] and getattr(run, what) and not run.left


def test_apply_lines_that_did_not_land_stop_the_case(tmp_path):
    b = _batch(tmp_path)
    for line in ("  manual []", "  est []", "  Bonnet RH ADD? (photo item not on the estimate)"):
        assert not mac_run.parse("B", "BNN6055", 0, line + "\n", b).ok, line
    assert mac_run.parse("B", "BNN6055", 0, "  Chassis Number ADD?\n  manual ['Clip']\n", b).ok


def test_a_run_over_its_time_is_stopped_with_its_children(tmp_path):
    import sys
    code, out = mac_run._run([sys.executable, "-c", "import time; print('x', flush=True); time.sleep(30)"], dict(os.environ), 1)
    assert code == 124 and "ran over 1 s" in out


# what the page scripts do on SIGTERM: they close the page they upload with (closeOnTerm in tools/mrm-bot/waitready.mjs)
_CLOSES = ("import signal, sys, time\n"
           "def end(*_):\n    time.sleep(float(sys.argv[2])); open(sys.argv[1], 'w').close(); sys.exit(1)\n"
           "signal.signal(signal.SIGTERM, end)\nprint('ready', flush=True)\ntime.sleep(30)\n")
# the batch script beside it: it starts the page script and is gone at once when the group gets SIGTERM
_BATCH = ("import subprocess, sys, time\n"
          "c = subprocess.Popen([sys.executable, '-c', sys.argv[1], *sys.argv[2:4]])\ntime.sleep(float(sys.argv[4]))\nsys.exit(int(sys.argv[5]))\n")


def _batch_with_a_page(tmp_path, takes, lasts=30, code=0, timeout=2):
    import sys
    closed = tmp_path / "page closed"
    t0 = time.monotonic()
    r = mac_run._run([sys.executable, "-c", _BATCH, _CLOSES, str(closed), str(takes), str(lasts), str(code)], dict(os.environ), timeout)
    return r[0], closed, time.monotonic() - t0


def test_a_page_script_may_close_its_page_before_it_is_killed(tmp_path):
    """Review 2026-12-23: its page is a tab of the shared Chrome. Killed at once, it left the page there, which went on uploading while the
    next run counted the photos."""
    code, closed, _ = _batch_with_a_page(tmp_path, 0.5)  # over its time
    assert code == 124 and closed.exists()
    closed.unlink()
    code, closed, _ = _batch_with_a_page(tmp_path, 0.5, lasts=1.5, code=mac_run.LOGGED_OUT, timeout=20)  # another plate's thread met a logout
    assert code == mac_run.LOGGED_OUT and closed.exists()


def test_a_script_that_does_not_end_is_killed_after_a_few_seconds(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_run, "TERM_WAIT", 0.5)
    code, closed, took = _batch_with_a_page(tmp_path, 25, timeout=1)
    assert code == 124 and took < 10
    time.sleep(0.2)
    assert not closed.exists()


def test_an_org_without_a_known_chrome_is_never_run_in_another_account(tmp_path):
    drv = FakeDriver()
    drv.cdp_port_for = lambda org: None
    o = mac_phase.phase_a(_case(), writes=True, driver=drv, base=str(tmp_path), runner=lambda *a, **k: 1 / 0)
    assert o.job_state == "failed" and o.error == "no_account"


def test_a_test_run_never_stores_a_case_id(tmp_path):
    drv = FakeDriver()
    o = mac_phase.phase_a(_case(), writes=False, driver=drv, base=str(tmp_path),
                          runner=lambda batch, plate, **k: mac_run.parse("A", plate, 0, A_OUT, _batch_ids(batch), test=True))
    assert o.merimen_caseid is None and drv.recorded == []


def test_only_the_supervised_case_is_created_live(tmp_path, monkeypatch):
    monkeypatch.setenv("MERIMEN_CREATE_ONLY_CASE", "other")
    seen = {}
    o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path),
                          runner=lambda batch, plate, **k: seen.update(k) or mac_run.parse("A", plate, 0, A_OUT, batch, test=True))
    assert seen["test"] is True and o.merimen_caseid is None


def test_a_desk_edit_undone_is_not_kept_in_the_db_dump(tmp_path):
    case = _case(merimen_caseid="1", merimen_extid="2")
    case["desk"][0]["final_name"] = "Bumper Front"
    mac_phase.build(case, driver=FakeDriver(), lock=False, base=str(tmp_path))
    names = tmp_path / "c1" / "db" / "names"
    assert len(os.listdir(names)) == 1
    case["desk"][0]["final_name"] = "Bonnet"  # back to the model's name
    mac_phase.build(case, driver=FakeDriver(), lock=False, base=str(tmp_path))
    assert os.listdir(names) == []


def test_a_photo_that_cannot_be_read_puts_the_job_back(tmp_path):
    drv = FakeDriver()
    drv.attempts = 1
    drv.fetch_bytes = lambda url: None if url.startswith("b/") else b"%PDF"
    o = mac_phase.phase_a(_case(), writes=True, driver=drv, base=str(tmp_path), runner=lambda *a, **k: 1 / 0)
    assert o.job_state == "requeue" and "a.jpg" in o.event


def test_photo_plan_lines_that_skip_photos_stop_the_case(tmp_path):
    b = _batch(tmp_path)
    for line in ("BNN6055 photos still short (playbook 06)", "BNN6055 not in photoplan.json: skipped", "original photos not found: BNN6055", "4 BNN6055: new names - | removed - | NO head-start catalogue"):
        assert not mac_run.parse("B", "BNN6055", 0, line + "\n", b).ok, line


def test_a_test_phase_b_uses_its_own_photo_plan_and_plan_file(tmp_path, monkeypatch):
    b = _batch(tmp_path)
    seen = {}

    def runner(cmd, env, timeout):
        seen.setdefault("env", env)
        return 0, ""

    mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (seen.update(k) or True, "ok"), test=True, runner=runner)
    assert seen["env"]["PHOTOPLAN"] == os.path.join(b, "photoplan_test.json") and seen["test"] is True
    monkeypatch.setattr(mac_plan, "MRM_BOT", "/x")
    assert mac_plan.plan_path("BNN6055", True) == "/x/s2/final_plan_BNN6055_test.json"


def test_a_logout_puts_the_job_back_and_keeps_a_made_case(tmp_path):
    from autopilot_worker import login_seen

    out = A_OUT.split("== 7")[0] + "LOGGEDOUT: Merimen logged out (the worker logs in again and goes on)\n"
    o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path),
                          runner=lambda batch, plate, **k: mac_run.parse("A", plate, 75, out, _batch_ids(batch)))
    assert o.job_state == "requeue" and o.merimen_caseid == "22549300" and login_seen.seen() and o.case_status is None
    login_seen._SEEN.on = False


def test_the_scripts_are_told_they_run_under_the_worker(tmp_path):
    seen = {}
    mac_run.phase_a(_batch(tmp_path), "BNN6055", runner=lambda cmd, env, t: seen.update(env) or (0, ""))
    assert seen["MRM_WORKER"] == "1"


def test_a_put_back_phase_b_applies_the_same_plan_again_not_a_new_one(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "mrm-bot" / "s2").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    b = _batch(tmp_path)
    os.makedirs(os.path.join(b, "report"), exist_ok=True)
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
    made = []

    def planner(*a, **k):
        made.append(1)
        (home / "mrm-bot" / "s2" / "final_plan_BNN6055.json").write_text(json.dumps({"CP": ["a", "b", "c"]}))
        return True, "ok"

    runner = lambda cmd, env, t: (0, B_OK)  # noqa: E731
    mac_run.phase_b(b, "BNN6055", planner=planner, runner=runner)
    mac_run.phase_b(b, "BNN6055", planner=planner, runner=runner)
    assert made == [1]
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bumper Front"}]')  # the user changed a name
    calls = []
    applied = B_OK.replace("empty left 0", "empty left 1")
    open(os.path.join(b, "ticked_BNN6055.json"), "w").write("{}")   # apply_plan.py's record of what it ticked for "Bonnet"
    run = mac_run.phase_b(b, "BNN6055", planner=planner, runner=lambda cmd, env, t: (calls.append(cmd), (0, applied if "apply_plan" in " ".join(cmd) else B_OK))[1])
    # the parts were already ticked for "Bonnet": owner 2026-12-22 ("should never stop and ask user") -> the new names get a plan of their own
    # and apply_plan.py takes off what only the old ones needed (tools/step2/replan.py); the case says so and nobody has to do anything
    assert made == [1, 1] and any("apply_plan" in " ".join(c) for c in calls) and run.ok and not run.stops
    assert any(x == "Step 2 plan: made again for the changed photo names, what only the earlier names needed is taken off" for x in run.lines)
    # PDC not filled: owner 2026-12-06 ("try 1 time, then pass") -> no stop, a note on the ready event
    assert any("did not fully land" in x and "went on" in x for x in run.notes)
    # a cause that repeats must not tick back a person's fix or add a manual row again: the next 完成 only runs the checks
    # a person fixed the estimate by hand and pressed 完成 again with the same names: only finish.py runs, nothing is ticked again
    calls.clear()
    run = mac_run.phase_b(b, "BNN6055", planner=planner, runner=lambda cmd, env, t: (calls.append(cmd), (0, B_OK))[1])
    assert made == [1, 1] and not any("apply_plan" in " ".join(c) for c in calls) and any("finish.py" in " ".join(c) for c in calls)


def test_names_changed_there_and_back_apply_the_plan_again_when_the_run_in_between_was_cut_off(tmp_path):
    """review round 2 (2026-12-22): H1 done, a name changed (H2), that run was cut off after it ticked, the name changed back: the done
    mark still said H1, so only the final checks ran and the case kept the parts of H2."""
    b = _batch(tmp_path)
    name = lambda n: open(os.path.join(b, "report", "final_BNN6055.json"), "w").write(json.dumps([{"name": n}]))  # noqa: E731

    def go(code=0):
        calls = []
        run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                              runner=lambda c, e, t: (calls.append(os.path.basename(c[1])), (code if "apply_plan" in " ".join(c) else 0, B_OK))[1])
        return run, calls

    name("Bonnet")
    assert go()[1] == ["phase_b.py", "apply_plan.py"] and go()[1] == ["phase_b.py", "finish.py"]
    name("Bumper Front")
    run, calls = go(mac_run.LOGGED_OUT)
    assert run.logged_out and calls == ["phase_b.py", "apply_plan.py"]
    name("Bonnet")
    assert go()[1] == ["phase_b.py", "apply_plan.py"] and go()[1] == ["phase_b.py", "finish.py"]


def test_names_changed_there_and_back_before_the_new_plan_was_applied_use_the_first_plan_again(tmp_path, monkeypatch):
    """review 2026-12-23: names A finished, a plan for names B was made and never applied, then A again. A third plan was made for A and the
    done mark said it was in Merimen: only the final checks ran, with the doubts and the deletes of a plan that was never applied."""
    home = tmp_path / "home"
    (home / "mrm-bot" / "s2").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    live = home / "mrm-bot" / "s2" / "final_plan_BNN6055.json"
    b = _nc_batch(tmp_path)
    name = lambda n: open(os.path.join(b, "report", "final_BNN6055.json"), "w").write(json.dumps([{"name": n}]))  # noqa: E731
    made = []

    def planner(*a, **k):
        made.append(1)
        live.write_text(json.dumps({"CP": ["a", "b", "c"], "flags": [f"plan {len(made)}"]}))
        return True, "ok"

    def go(guard=lambda: True):
        calls = []
        run = mac_run.phase_b(b, "BNN6055", planner=planner, runner=lambda c, e, t: (calls.append(os.path.basename(c[1])), (0, B_OK))[1], guard=guard)
        return run, calls

    def back_and_forth():
        name("Bumper Front")
        asked = iter((True, True, False))   # 完成 is taken back while the plan is made: before the photos, before the plan, before the ticks
        run, calls = go(lambda: next(asked))
        assert run.undone and "apply_plan.py" not in calls
        name("Bonnet")
        return go()

    assert go()[1][-1] == "apply_plan.py" and made == [1]
    run, calls = back_and_forth()
    assert made == [1, 1] and calls == ["phase_b.py", "finish.py"] and "Step 2 plan to check: plan 1" in run.lines and json.loads(live.read_text())["flags"] == ["plan 1"]
    # finished by a version that did not keep the plan: the new one is applied (apply_plan.py knows what is ticked), never only checked
    os.remove(os.path.join(b, "final_plan_BNN6055_done.json"))
    run, calls = back_and_forth()
    assert made == [1] * 4 and calls == ["phase_b.py", "apply_plan.py"] and run.ok
    assert go()[1] == ["phase_b.py", "finish.py"] and made == [1] * 4


def test_labour_that_was_not_ticked_is_told_again_when_only_the_final_checks_run(tmp_path):
    """review round 2 (2026-12-22): the website reads the lines of the run that finished the case, and that run did not tick."""
    b, line = _nc_batch(tmp_path), 'BNN6055 LABOUR NOT TICKED (Merimen took it off again): ["N Bonnet"]'
    go = lambda out: mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda c, e, t: (0, out if "apply_plan" in " ".join(c) else B_OK))  # noqa: E731
    for _ in range(3):
        assert [x for x in go(line + "\n" + B_OK).lines if "LABOUR" in x] == [line]


def test_what_is_left_of_the_earlier_photo_names_is_a_note_that_stays_until_the_next_apply(tmp_path):
    """apply_plan.py could not take a row off (tried twice): the case goes on and says so, also when 完成 is pressed again for the same names."""
    b = _batch(tmp_path)
    os.makedirs(os.path.join(b, "report"), exist_ok=True)
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
    left = 'BNN6055 NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting): ["Fender LH"]\n'
    go = lambda out: mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda c, e, t: (0, out if "apply_plan" in " ".join(c) else B_OK))  # noqa: E731
    for _ in range(2):   # the second run only does the final checks
        run = go(B_OK + left)
        assert run.ok and not run.stops and any("Fender LH" in x for x in run.notes), run.notes
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bumper Front"}]')
    run = go(B_OK + "BNN6055 TAKEN OFF (only the earlier photo names needed it): Fender LH\n")
    assert run.ok and not run.notes and any("TAKEN OFF" in x for x in run.lines)


def test_the_planners_doubts_are_lines_of_the_case(tmp_path, monkeypatch):
    """review 2026-12-22: the planner writes its doubts only into the plan file (`flags`) and replies one line of counts; each doubt is
    a short line of the case's record. A run that uses the plan again says them again: the record of a finished case is what the run that
    finished it said. "misc: ... combined" is what the plan did, not a doubt."""
    home = tmp_path / "home"
    (home / "mrm-bot" / "s2").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    b = _batch(tmp_path)
    os.makedirs(os.path.join(b, "report"), exist_ok=True)
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')

    def planner(flags):
        def go(*a, **k):
            (home / "mrm-bot" / "s2" / "final_plan_BNN6055.json").write_text(json.dumps({"CP": ["a", "b", "c"], "flags": flags}))
            return True, "BNN6055 ok CP 3 N 0 R 0 CM 0 manual 0"
        return go

    told = lambda run: [x for x in run.lines if x.startswith("Step 2 plan to check: ")]  # noqa: E731
    runner = lambda cmd, env, t: (0, B_OK)  # noqa: E731
    flags = ["price Grille Clips 3 rows", "  misc: front +\n rear combined ", "", "Claude is not sure of the side " + "x" * 200]
    run = mac_run.phase_b(b, "BNN6055", planner=planner(flags), runner=runner)
    assert run.ok and told(run)[0] == "Step 2 plan to check: price Grille Clips 3 rows"
    assert len(told(run)) == 2 and all(len(x) <= 120 for x in told(run)) and "Claude" not in " ".join(told(run))
    assert told(mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: 1 / 0, runner=runner)) == told(run)   # the same plan, used again
    # many doubts: ten lines at most, and the last one says how many are left out; a plan without the key, or a wrong kind, adds none
    for n, (flags, want) in enumerate((([f"doubt {i}" for i in range(14)], 10), (None, 0), ("one doubt", 1), ({"a": 1}, 0))):
        d = tmp_path / str(n)
        d.mkdir()
        c = _batch(d)
        os.makedirs(os.path.join(c, "report"), exist_ok=True)
        open(os.path.join(c, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
        run = mac_run.phase_b(c, "BNN6055", planner=planner(flags), runner=runner)
        assert run.ok and len(told(run)) == want, (flags, told(run))
        assert want < 10 or told(run)[-1] == "Step 2 plan to check: 5 more doubts"


def test_a_report_saved_by_an_old_copy_of_the_script_is_a_stop_on_our_side(tmp_path):
    run, redo = _phase_a_runs(_batch(tmp_path), A_OUT + SAVED + RATES.split("\n", 1)[1])  # a report saved, nobody named
    assert not run.ok and redo == [None] and "old copy" in run.stops[0] and not mac_phase._USER.search(run.stops[0])


def test_what_fails_on_our_side_is_put_back_until_the_last_try_and_then_asks_the_user_for_nothing(tmp_path, monkeypatch):
    """Owner 2026-12-22 ("it all should be automatic, should never stop and ask user"): a script that was killed, crashed, ran out of time
    or met a step that did not go through runs again by itself; only after the last try the case says that our side stopped."""
    for n, (code, line, why) in enumerate((
            (-15, "phase_a.py ended with code -15", "a script was stopped from outside"),
            (1, "BNN6055: phase_a.py crashed: AttributeError: 'NoneType'", "crashed"),
            (124, "phase_a.py: narrpar.mjs ran over 1800 s", "ran over 1800 s"),
            (1, "STOP: BNN6055 not created: the worklist could not be read", "(BNN6055 not created: the worklist could not be read)"),
            (0, "STOP: createpar2_sinar.mjs in ~/mrm-bot is an old copy", "old copy"))):
        d = FakeDriver()
        for d.attempts in (1, 8):
            o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / str(n)), runner=lambda *a, **k: mac_run.MacRun(phase="A", code=code, stops=[line]))
            assert o.job_state == "requeue" and o.event.startswith("Phase A interrupted") and why in o.event and o.case_status is None and o.error is None
        d.attempts = 9
        o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / str(n)), runner=lambda *a, **k: mac_run.MacRun(phase="A", code=code, stops=[line]))
        assert (o.job_state, o.case_status, o.error) == ("failed", "waiting_user", "mac_phase_a")
        assert o.event.startswith("Phase A stopped on our side after 9 tries over about 12 hours. ") and "press" not in o.event
    # the worker itself stopped the script (a deploy): never a try, also on the last claim, and the case's error is left alone
    monkeypatch.setattr(mac_run, "STOPPING", True)
    d = FakeDriver()
    d.attempts = 9
    killed = mac_run.MacRun(phase="A", code=-15, stops=["phase_a.py ended with code -15"])
    o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / "k"), runner=lambda *a, **k: killed)
    assert o.job_state == "requeue" and o.error == "worker_restart" and o.error in store.WAITS
    monkeypatch.setattr(mac_run, "STOPPING", False)


def test_a_create_whose_answer_is_not_known_is_looked_for_again_and_never_made_twice(tmp_path):
    """The next run only looks in the worklist (phase_a.py create_submitted_<PLATE>); after the fourth look a person looks in Merimen."""
    for line in ("STOP: BNN6055 not created again: an earlier submit of this batch did not report its result",
                 "STOP: BNN6055 no case in the worklist after the submit: no answer (a case may exist, look in Merimen)",
                 "STOP: BNN6055 not created: another website case (c9) pressed Create for this plate and its result is not known"):
        d = FakeDriver()
        for d.attempts, want in ((1, "requeue"), (3, "requeue"), (4, "failed")):
            o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / "u"), runner=lambda *a, **k: mac_run.MacRun(phase="A", code=1, stops=[line]))
            assert o.job_state == want and line[6:60] in o.event, (d.attempts, o.event)
        assert o.case_status == "waiting_user" and o.event.startswith("Phase A stopped. STOP: BNN6055")


def test_a_create_without_an_answer_late_in_the_job_is_looked_for_as_often(tmp_path):
    """review round 2 (2026-12-22): the tries were counted from the job's first one, so from try 4 on nobody looked for the case again."""
    line = "STOP: BNN6055 not created again: an earlier submit of this batch did not report its result"
    d = FakeDriver()
    go = lambda name: mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / name),  # noqa: E731
                                        runner=lambda *a, **k: mac_run.MacRun(phase="A", code=1, plate="BNN6055", stops=[line])).job_state
    for d.attempts, want in ((5, "requeue"), (6, "requeue"), (7, "requeue"), (8, "failed")):
        assert go("late") == want, d.attempts
    for d.attempts, want in ((8, "requeue"), (9, "failed")):   # never past the job's last try
        assert go("last") == want, d.attempts


def test_what_only_the_user_can_answer_shows_at_once_and_before_anything_else(tmp_path):
    for line in ("STOP: workshop not matched -> ['BNN6055 FILL rep=0']",
                 "BNN6055: Merimen's list has no Manager with the name saved on the Details page",
                 "STOP: BNN6055 not created: another website case already made open case 1 of this plate",
                 "STOP: BNN6055 not created: another Merimen case of this plate is open already: 6500000 (playbook 02)",
                 "STOP: BNN6055 not created: 2 new open cases of this plate since this batch's submit"):
        d = FakeDriver()
        d.attempts = 1
        run = mac_run.MacRun(phase="A", code=1, stops=["BNN6055: phase_a.py crashed: KeyError: 'x'", line])
        o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / "s"), runner=lambda *a, **k: run)
        assert (o.job_state, o.case_status) == ("failed", "waiting_user") and o.event == f"Phase A stopped. {line}"


def test_a_later_try_that_fails_too_adds_only_its_last_lines_to_the_timeline(tmp_path):
    """The case page reads the newest rows of a case: nine tries of forty lines each would push everything else out."""
    d = FakeDriver()
    lines = [f"== {i} step" for i in range(30)]
    for d.attempts, n in ((1, 30), (2, mac_phase.AGAIN_LINES)):
        run = mac_run.MacRun(phase="A", code=1, lines=list(lines), stops=["BNN6055: phase_a.py crashed: KeyError: 'x'"])
        o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / "s"), runner=lambda *a, **k: run)
        got = [x for x in o.script_lines if x.startswith("== ")]
        assert len(got) == n and got[-1] == "== 29 step"


def test_a_later_phase_b_that_puts_itself_back_adds_only_its_last_lines_too(tmp_path):
    """Its scripts ended clean (code 0, no stop), so it did not count as a failed run: up to 36 rows for each of nine tries."""
    d = FakeDriver()
    for d.attempts, n in ((1, 30), (2, mac_phase.AGAIN_LINES)):
        run = mac_run.MacRun(phase="B", code=0, lines=[f"== {i} step" for i in range(30)], again=True, again_why="the Select Parts page did not load")
        o = mac_phase.phase_b(_case(merimen_caseid="22549300", merimen_extid="998877", photos_done_at="2026-11-29T10:00:00"), writes=True, driver=d,
                              base=str(tmp_path / "s"), runner=lambda *a, **k: run)
        assert o.job_state == "requeue" and "the Select Parts page did not load" in o.event
        got = [x for x in o.script_lines if x.startswith("== ")]
        assert len(got) == n and got[-1] == "== 29 step"


def test_only_the_run_that_finishes_its_phase_writes_the_notes():
    """The note count of the 10-case run reads the NOTE rows of the finishing run; a run that was put back said the same ones before it."""
    run = lambda **k: mac_run.MacRun(phase="B", **{"code": 0, "lines": ["== 1 x", "NOTE BNN6055 a", "NOTE BNN6055 b"], **k})  # noqa: E731
    assert mac_phase._lines(run(code=1)) == ["== 1 x"] and mac_phase._lines(run(again=True)) == ["== 1 x"]
    assert mac_phase._lines(run(), notes=["NOTE BNN6055 a"]) == ["== 1 x", "NOTE BNN6055 b"]  # `a` has its own row, `b` is nobody's yet
    assert mac_phase._lines(run(), notes=[]) == ["== 1 x", "NOTE BNN6055 a", "NOTE BNN6055 b"]


def test_a_case_that_is_not_in_merimen_yet_or_a_worker_without_its_chrome_waits_by_itself(tmp_path):
    d = FakeDriver()
    d.attempts = 1
    o = mac_phase.phase_b({**_case(), "photos_done_at": "x"}, writes=True, driver=d, base=str(tmp_path), runner=lambda *a, **k: 1 / 0)
    assert o.job_state == "requeue" and "not in Merimen yet" in o.event
    d.cdp_port_for = lambda org: None
    o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path), runner=lambda *a, **k: 1 / 0)
    assert o.job_state == "requeue" and "no worker Chrome" in o.event


CRASH = "Traceback (most recent call last):\n  File \"x.py\", line 1\nIndexError: list index out of range\n"
B_START = "1 final names: ok\n2 photoplan: ok\n4 BNN6055: new names - | removed -\n3 photos: start\n"   # phase_b.py up to its first write to Merimen


def _photo_runs(tmp_path, *photos, planner=lambda *a, **k: (True, "ok"), guard=lambda: True):
    """Phase B on a case whose phase_b.py answers these (code, output) in turn; what the other scripts print is all right."""
    b, calls, left = _batch(tmp_path), [], list(photos)

    def runner(cmd, env, timeout):
        calls.append(os.path.basename(cmd[1]))
        return left.pop(0) if calls[-1] == "phase_b.py" else (0, B_OK)

    return mac_run.phase_b(b, "BNN6055", planner=planner, runner=runner, guard=guard), calls


def _photo_line(n, plan, bad):
    return B_START + f"   BNN6055 photos {n} plan {plan} mismatch {bad}\n"


def test_photos_that_are_not_right_are_done_once_more_by_itself(tmp_path):
    """Owner 2026-12-06 and 2026-12-22 ("it all should be automatic, should never stop and ask user"): phase_b.py goes on from the list
    Merimen shows, so the worker runs it once more, and the case goes on."""
    for i, (first, said) in enumerate((((0, _photo_line(2, 3, 1)), "only 2 of 3 photos are in Merimen"),
                                       ((0, _photo_line(3, 3, 2)), "2 of 3 photos in Merimen differ from the naming page"),
                                       ((0, _photo_line(4, 3, 1)), "4 photos in Merimen for 3 files"),
                                       ((0, B_START), "the photo list in Merimen could not be checked"),
                                       ((0, B_START + "BNN6055 a missing photo shares its name with another: NOT re-uploaded (playbook 06)\n"
                                         + _photo_line(2, 3, 1)), "only 2 of 3 photos are in Merimen"),
                                       ((1, B_START + CRASH), "the photos in Merimen could not be finished"))):
        (tmp_path / str(i)).mkdir()
        run, calls = _photo_runs(tmp_path / str(i), first, (0, _photo_line(3, 3, 0)))
        assert run.ok and not run.notes and calls == ["phase_b.py", "phase_b.py", "apply_plan.py"], (i, run)
        line = next(l for l in run.lines if "once more" in l)
        assert said in line and "before submitting" not in line, line   # it is dealt with: nobody has to look


def test_photos_that_stay_off_are_one_note_and_the_case_goes_on(tmp_path):
    for i, (second, said) in enumerate((((0, _photo_line(2, 3, 1)), "only 2 of 3 photos are in Merimen, check the photos before submitting"),
                                        ((1, B_START + CRASH), "the photos in Merimen could not be finished, check them before submitting"),
                                        ((0, B_START + "BNN6055 photos still short (playbook 06)\n" + _photo_line(2, 3, 1)), "only 2 of 3 photos"))):
        (tmp_path / str(i)).mkdir()
        run, calls = _photo_runs(tmp_path / str(i), (0, _photo_line(2, 3, 1)), second)
        assert run.ok and calls == ["phase_b.py", "phase_b.py", "apply_plan.py"], (i, run)
        assert said in run.notes[0] and len(run.notes) == 1, run.notes
    o = mac_phase.phase_b({**_case(), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}, writes=True, driver=FakeDriver(),
                          base=str(tmp_path / "pb"), runner=lambda *a, **k: run)
    assert o.job_state == "done" and o.case_status == "checking" and o.script_lines[-1].startswith("NOTE BNN6055: only 2 of 3 photos")


def test_photo_lines_on_the_way_do_not_matter_when_the_list_is_right_at_the_end(tmp_path):
    out = B_START + "BNN6055 photo list unreadable or still moving: NOT uploaded (playbook 06)\n" + _photo_line(3, 3, 0)
    run, calls = _photo_runs(tmp_path, (0, out))
    assert run.ok and not run.notes and calls == ["phase_b.py", "apply_plan.py"]


def test_the_photos_are_not_done_again_once_done_is_taken_back(tmp_path):
    asked = []
    run, calls = _photo_runs(tmp_path, (0, _photo_line(2, 3, 1)), guard=lambda: asked.append(1) or len(asked) < 2)
    assert run.undone and calls == ["phase_b.py"] and not run.stops


def test_a_phase_b_cut_off_in_its_photo_work_runs_again_by_itself(tmp_path):
    """Its record of what Merimen holds (oldplan_<P>.json) is written before every write, so the next run goes on from there. A logout, a
    kill, the account's Chrome going away and a script that broke before the photo work are not judged as photos."""
    case = {**_case(), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}
    d = FakeDriver()
    d.attempts = 1
    for i, first in enumerate(((1, CRASH), (1, "1 final names: ok\n2 photoplan: ok\n" + CRASH), (-15, B_START), (75, B_START), (76, B_START),
                               (0, "4 BNN6055: new names - | removed - | NO head-start catalogue\n" + _photo_line(3, 3, 1)))):
        (tmp_path / str(i)).mkdir()
        run, calls = _photo_runs(tmp_path / str(i), first, planner=lambda *a, **k: pytest.fail("no plan"))
        assert not run.ok and calls == ["phase_b.py"], (i, run)
        o = mac_phase.phase_b(case, writes=True, driver=d, base=str(tmp_path / f"pb{i}"), runner=lambda *a, **k: run)
        assert o.job_state == "requeue" and "by hand" not in o.event and "press" not in o.event, (i, o.event)


def test_no_script_is_started_once_the_worker_is_stopping(tmp_path, monkeypatch):
    monkeypatch.setattr(mac_run, "STOPPING", True)
    code, out = mac_run._run(["/bin/sh", "-c", "echo ran"], {}, 5)
    assert code < 0 and "ran" not in out and mac_run.NOT_STARTED in out


def test_phase_b_stops_writing_once_done_is_taken_back(tmp_path):
    """The website cancels only a queued Phase B and counts on the running one to ask before each write (photos, plan, ticking)."""
    for ask_no_at, ran in ((1, []), (2, ["phase_b.py"]), (3, ["phase_b.py"])):
        (tmp_path / str(ask_no_at)).mkdir()
        b, calls, asked = _batch(tmp_path / str(ask_no_at)), [], []

        def runner(cmd, env, timeout):
            calls.append(os.path.basename(cmd[1]))
            return 0, B_OK

        def guard():
            asked.append(1)
            return len(asked) < ask_no_at

        planned = []
        run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (planned.append(1), (True, "ok"))[1], runner=runner, guard=guard)
        assert run.undone and not run.ok and not run.stops and calls == ran, (ask_no_at, calls)
        assert bool(planned) == (ask_no_at == 3)  # the plan is only made while 完成 still stands; it is never ticked after
    # a test run asks nobody (it writes nothing)
    (tmp_path / "t").mkdir()
    assert mac_run.phase_b(_batch(tmp_path / "t"), "BNN6055", planner=lambda *a, **k: (True, "ok"), test=True,
                           runner=lambda c, e, t: (0, B_OK), guard=lambda: False).ok


def _who(out, line):
    """The report's names line of one run, as reportpar.mjs prints it behind the answer to Save."""
    assert out.count("names mgr=1 adj=1") == 1
    return out.replace("names mgr=1 adj=1", f"names {line}")


def test_live_phase_a_stops_when_merimen_has_no_manager_or_adjuster_of_that_name(tmp_path):
    """Owner 2026-11-30: a name typed on the Details page that Merimen's list does not have must stop the case, never be skipped."""
    b = _batch(tmp_path)
    assert _phase_a_runs(b, GOOD_A)[0].ok
    for line, who in (("mgr=0 adj=1", "Manager"), ("mgr=1 adj=0", "Adjuster"), ("mgr=0 adj=0", "Manager or Adjuster"), ("mgr=0 adj=?", "Manager")):
        for out in (GOOD_A, GOOD_A.replace("dsp_selection ✅", "dsp_estmain ⛔"), GOOD_A.replace("dsp_selection ✅", "undefined ⛔"),
                    GOOD_A.replace("540:✓T", "540:✓0")):
            run, redo = _phase_a_runs(b, _who(out, line))   # at once, also beside a step that did not go through
            assert not run.ok and redo == [None] and f"no {who} with the name" in run.stops[0] and "Details page" in run.stops[0]
            assert mac_phase._USER.search(run.stops[0])


def test_a_manager_and_adjuster_list_that_did_not_load_is_nobodys_wrong_name(tmp_path):
    """Review 2026-12-22: "?" = the page had no list to look in. The report is done once more; still none = a note, never the stop that asks
    the firm's user to correct a name that is right."""
    b = _batch(tmp_path)
    saved = _who(GOOD_A, "mgr=? adj=?")
    refused = saved.replace("dsp_selection ✅", "dsp_estmain ⛔")
    again = SAVED + RATES
    for first in (saved, refused, _who(GOOD_A, "mgr=1 adj=?")):
        run, redo = _phase_a_runs(b, first, again)
        assert run.ok and redo == [None, "5,6,12,7"] and run.left == [], (first, run)
    run, redo = _phase_a_runs(b, saved, _who(again, "mgr=? adj=?"))
    assert run.ok and redo == [None, "5,6,12,7"] and not run.stops
    assert [x.split(": ", 1)[1] for x in run.left] == ["the Adjuster Report was saved without its Manager and Adjuster (their list did not load): "
                                                       "check this in Merimen before submitting"]
    run, _ = _phase_a_runs(b, refused, _who(again, "mgr=? adj=?").replace("dsp_selection ✅", "undefined ⛔"))
    assert run.ok and not run.stops and "the Adjuster Report was not saved" in run.left[0] and run.unfinished == ["report"]
    no_name = _who(again, "mgr=0 adj=1")   # the list did load the second time and has no such name; also when Merimen refused that Save
    for first, then in ((refused, no_name), (saved, no_name), (saved, no_name.replace("dsp_selection ✅", "undefined ⛔"))):
        run, _ = _phase_a_runs(b, first, then)
        assert not run.ok and "no Manager with the name" in run.stops[0], (first, then)


def test_a_report_that_was_saved_once_stays_saved(tmp_path):
    """The second run is only for the boxes that were still empty: a Save it could not finish changes nothing in the report that is there."""
    b = _batch(tmp_path)
    pink = GOOD_A.replace('"pink":[]', '"pink":["sleX"]')
    again = _who(SAVED + RATES, "mgr=? adj=?").replace("dsp_selection ✅", "undefined ⛔").replace('"pink":[]', '"pink":["sleX"]')
    run, redo = _phase_a_runs(b, pink, again)
    assert run.ok and redo == [None, "5,6,7"] and len(run.left) == 1 and "Adjuster Report fields are still empty (sleX)" in run.left[0]


def test_live_phase_b_needs_the_final_photos_and_clean_final_checks(tmp_path):
    b = _batch(tmp_path)
    ok = lambda *a, **k: (True, "ok")  # noqa: E731
    run = mac_run.phase_b(b, "BNN6055", planner=ok, runner=lambda c, e, t: (0, B_OK.replace("mismatch 0", "mismatch 2")))
    assert run.ok and "2 of 3 photos in Merimen differ" in run.notes[0]   # owner 2026-12-22: done once more, then a note, no stop
    run = mac_run.phase_b(b, "BNN6055", planner=ok, runner=lambda c, e, t: (0, B_OK.replace("BNN6055: OK\nBNN6055: OK\n", "BNN6055:   EMPTY COND Bonnet\nBNN6055: OK\n")))
    assert run.ok and "EMPTY COND" in run.notes[-1]   # owner 2026-12-06: a final check is a note on the ready event, no stop
    run = mac_run.phase_b(b, "BNN6055", planner=ok, runner=lambda c, e, t: (0, B_OK.replace("BNN6055: OK\nBNN6055: OK\n", "")))
    assert run.ok and "did not run" in run.notes[-1]
    run = mac_run.phase_b(b, "BNN6055", planner=ok, runner=lambda c, e, t: (0, B_OK.replace("PHOTO ITEMS NOT ON THE ESTIMATE (resolve every line):\n  none\nFULL CHECK BNN6055: ran\n", "")))
    assert run.ok and "photo-vs-estimate" in run.notes[-1]


def test_fields_that_never_save_do_not_count_as_pink(tmp_path):
    from autopilot_worker.merimen_report import NEVER_SAVES

    f = sorted(NEVER_SAVES)[0]
    run, redo = _phase_a_runs(_batch(tmp_path), GOOD_A.replace('"pink":[]', '"pink":["%s"]' % f))
    assert run.ok and redo == [None] and not run.left


def test_mac_phase_a_stops_on_no_pdf_and_puts_back_an_unreadable_file_with_its_own_error(tmp_path):
    never = lambda *a, **k: pytest.fail("the scripts must not run")  # noqa: E731
    o = mac_phase.phase_a(_case(files=[]), writes=True, driver=FakeDriver(), base=str(tmp_path), runner=never)
    assert o.job_state == "failed" and o.case_status == "pending_doc" and o.pending_doc == "documents"
    drv = FakeDriver()
    drv.attempts = 1
    drv.fetch_bytes = lambda url: None if url == "u1" else b"x"
    o = mac_phase.phase_a(_case(), writes=True, driver=drv, base=str(tmp_path / "d"), runner=never)
    assert o.job_state == "requeue" and o.error is None and "document" in o.event
    drv.fetch_bytes = lambda url: None if url == "b/a.jpg" else b"x"
    o = mac_phase.phase_a(_case(), writes=True, driver=drv, base=str(tmp_path / "p"), runner=never)
    assert o.job_state == "requeue" and "photo" in o.event and "a.jpg" in o.event
    drv.attempts = 9
    o = mac_phase.phase_a(_case(), writes=True, driver=drv, base=str(tmp_path / "p"), runner=never)
    assert o.job_state == "failed" and o.error == "mac_file_read" and "photo" in o.event and "a.jpg" in o.event
    assert not o.error.startswith("photos")  # followup_steps would let Phase B start on a Phase A that never ran


def test_phase_a_takes_only_the_worklist_row_new_since_its_own_submit(tmp_path, monkeypatch):
    import importlib.util
    import sys

    tb = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "batch")
    monkeypatch.syspath_prepend(tb)
    spec = importlib.util.spec_from_file_location("phase_a_t", os.path.join(tb, "phase_a.py"))
    try:
        pa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pa)
    except Exception as e:  # noqa: BLE001  (needs the scripts' own imports)
        if os.environ.get("CI"):  # review r12: in CI a broken phase_a.py fails, never a silent skip
            raise
        pytest.skip(f"phase_a.py does not import here: {e}")
    tmp_path = tmp_path / "c1"
    tmp_path.mkdir()
    monkeypatch.setattr(sys, "argv", ["phase_a.py", str(tmp_path), "BNN6055"])
    wl = "BNN6055 111 9001\nVGL7278 222 9002\n"
    rows = pa.wl_rows(wl)
    assert rows == {"BNN6055": {"111": "9001"}, "VGL7278": {"222": "9002"}}
    assert pa.new_rows("BNN6055", rows) is None  # never submitted: an older open case of the plate is not ours
    json.dump(["111"], open(tmp_path / "create_submitted_BNN6055", "w"))
    assert pa.new_rows("BNN6055", rows) is None  # Next was not pressed yet: nothing went out ...
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) is None  # ... so a row new since then is somebody else's
    # cut off after Next was pressed (createpar2 leaves create_next_<P>): a case may exist with no adjuster yet, so a re-run must
    # stop for a person and never submit again; cut off while the form was filled (no file): nothing was sent, a resubmit is safe
    assert not pa.next_pressed("BNN6055")
    open(tmp_path / "create_next_BNN6055", "w").write("x")
    assert pa.next_pressed("BNN6055") and pa.new_rows("BNN6055", rows) == []
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == ["333"]
    pa.submit_result("BNN6055", ["BNN6055: ws=clicked => dsp_clmreg caseid=? MSG=bad date", "VGL7278: x => dsp_x caseid=555"])
    assert pa.new_rows("BNN6055", rows) is None  # every try rejected: a case of the plate that shows up later is not ours
    assert not pa.next_pressed("BNN6055")  # a clear rejection also clears the Next mark
    json.dump({"before": ["111"]}, open(tmp_path / "create_submitted_BNN6055", "w"))
    pa.submit_result("BNN6055", ["BNN6055: ws=clicked => dsp_clmreg caseid=? MSG=bad", "BNN6055: retry => dsp_estmain caseid=444"])
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == ["444"]  # the printed id, not any new row
    # another website case's batch of the plate: its case is never ours, and its open submit makes a new row ambiguous
    json.dump({"before": ["111"]}, open(tmp_path / "create_submitted_BNN6055", "w"))
    open(tmp_path / "create_next_BNN6055", "w").write("x")
    other = tmp_path.parent / "c2"
    other.mkdir()
    (other / "ids.txt").write_text("BNN6055 333 9003\n")
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == []
    json.dump({"before": []}, open(other / "create_submitted_BNN6055", "w"))
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 666 9006\n" + wl)) == ["666"]  # it never pressed Next: nothing of it went out
    open(other / "create_next_BNN6055", "w").write("1")
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 666 9006\n" + wl)) == ["666", "?"]
    json.dump({"before": [], "acc": "OTHER"}, open(other / "create_submitted_BNN6055", "w"))  # another Merimen account: another worklist
    pa.ACCOUNT = "MINE"
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 666 9006\n" + wl)) == ["666"]
    assert pa.sibling_cases("BNN6055", {}) == {}
    pa.ACCOUNT = ""
    json.dump({"before": []}, open(other / "create_submitted_BNN6055", "w"))
    os.remove(other / "create_next_BNN6055")
    # the same claim uploaded twice: the other website case's open case of the plate is reported, so s3 stops instead of creating
    assert pa.sibling_cases("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == {"333": "c2"}
    assert pa.sibling_cases("BNN6055", rows) == {}
    # the other website case pressed Next and its result is not known: its new row, or a case still on the way, is a sibling too
    (other / "ids.txt").write_text("")
    open(other / "create_next_BNN6055", "w").write("1")
    json.dump({"before": ["111"]}, open(other / "create_submitted_BNN6055", "w"))
    assert pa.sibling_cases("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == {"333": "c2"}
    assert pa.sibling_cases("BNN6055", {}) == {"?": "c2"}
    old = time.time() - 4 * 86400
    os.utime(other / "create_next_BNN6055", (old, old))
    assert pa.sibling_cases("BNN6055", {}) == {}  # held back for 3 days, not for ever
    assert pa.sibling_cases("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == {"333": "c2"}  # a case that shows always counts
    # the other case was made, but nobody knows its second number (no ids.txt line) and the worklist does not show it: held the same way
    open(other / "create_next_BNN6055", "w").write("1")
    json.dump({"before": [], "made": "333"}, open(other / "create_submitted_BNN6055", "w"))
    assert pa.sibling_cases("BNN6055", {}) == {"?": "c2"}
    assert pa.sibling_cases("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == {"333": "c2"}
    os.utime(other / "create_next_BNN6055", (old, old))
    assert pa.sibling_cases("BNN6055", {}) == {}
    os.remove(other / "create_next_BNN6055")
    (other / "ids.txt").write_text("BNN6055 333 9003\n")
    assert pa.sibling_cases("BNN6055", {}) == {}  # both numbers were known, so it was worked on: closed since then
    # ... unless it never showed there: made without an Adjuster, its batch went on with the numbers the create gave
    json.dump({"before": [], "made": "333", "ext": "9003", "hidden": 1}, open(other / "create_submitted_BNN6055", "w"))
    open(other / "create_next_BNN6055", "w").write("1")
    assert pa.sibling_cases("BNN6055", {}) == {"?": "c2"}
    assert pa.sibling_cases("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) == {"333": "c2"}
    os.utime(other / "create_next_BNN6055", (old, old))
    assert pa.sibling_cases("BNN6055", {}) == {}
    os.remove(other / "create_next_BNN6055")
    json.dump({"before": []}, open(other / "create_submitted_BNN6055", "w"))
    # ... also when this batch's own submit stopped BEFORE Next (mark written, Next not pressed): it would be submitted now
    os.remove(tmp_path / "create_next_BNN6055")
    assert pa.new_rows("BNN6055", pa.wl_rows("BNN6055 333 9003\n" + wl)) is None
    assert pa.creates_now(None) and not pa.creates_now(["333"])
    open(tmp_path / "create_next_BNN6055", "w").write("1")
    assert pa.new_rows("BNN6055", rows) == [] and not pa.creates_now([])  # Next went out: never submitted again (a person looks)
    json.dump({"before": []}, open(tmp_path / "create_submitted_BNN6055", "w"))
    pa.submit_result("BNN6055", ["BNN6055: a => dsp_clmreg caseid=? MSG=bad", "BNN6055:: ERR timeout"])
    assert pa.new_rows("BNN6055", rows) is not None  # a retry that ended in ERR may have saved: the mark stays
    # the website worker: a form Merimen answered with a message made no case -> the marks go, the next run submits afresh;
    # a page still loading (MSG=[]) or one that went through the duplicate warning may have made the case -> the marks stay
    for line, kept in (('BNN6055: a => dsp_clmreg caseid=? MSG=["Branch is required"]', False), ("BNN6055: a => dsp_clmreg caseid=? MSG=[]", True),
                       ('BNN6055: a DUPCONFIRM => dsp_clmreg caseid=? MSG=["please"]', True)):
        json.dump({"before": []}, open(tmp_path / "create_submitted_BNN6055", "w"))
        open(tmp_path / "create_next_BNN6055", "w").write("1")
        pa.submit_result("BNN6055", [line])
        assert (pa.new_rows("BNN6055", rows) is not None) is kept, line


def test_apply_counts_must_show_the_steps_landed():
    plan, rows = {"CP": ["a", "b", "c"], "manual": [["130", "Bumper Clip", "10"]]}, [["Bumper Clip", "1", "10", "30"]]
    assert mac_run._apply_clean("BNN6055", B_OK, plan, rows)
    for bad in (B_OK.replace("ticked 3|1|1|0", "ticked 0|0|0|0"), B_OK.replace("ticked 3|1|1|0", "ticked 2|1|1|0"),
                B_OK.replace("empty left 0", "empty left 2"), B_OK.replace("PDC filled=3 empty=0", "set PDC=3 MISC=1"),
                B_OK.replace("  fillempty ['empty left 0']\n", ""),
                B_OK.replace("BNN6055 tick ['ticked 3|1|1|0']", "BNN6055 tick []")):
        assert not mac_run._apply_clean("BNN6055", bad, plan, rows)
    assert not mac_run._apply_clean("BNN6055", B_OK, plan, [["Bonnet", "1", "900", "30"]])  # the manual row never landed
    assert not mac_run._apply_clean("BNN6055", B_OK, plan, None)
    # a second apply: everything already ticked (only the found part boxes count); a plan with no part at all fills no PDC
    assert mac_run._apply_clean("BNN6055", B_OK.replace("ticked 3|1|1|0", "ticked 3|0|0|0"), plan, rows)
    long = "Bumper Front Lower Grille Moulding Chrome LH and RH"  # its 45th character is a space: rows.mjs keeps "...LH"
    assert mac_run._apply_clean("BNN6055", B_OK, {"CP": ["a", "b", "c"], "manual": [["130", long, "1"]]}, [[long[:44], "1", "1", ""]])
    assert mac_run._apply_clean("BNN6055", B_OK.replace("empty=0", "empty=1"), plan, rows)  # estfill's count is before fillempty
    twice = B_OK.replace("  fillempty ['empty left 0']\n", "  fillempty ['empty left 4']\n  fillempty ['empty left 0']\n")
    assert mac_run._apply_clean("BNN6055", twice, plan, rows)   # a row filled in between: only the last look counts
    assert not mac_run._apply_clean("BNN6055", twice.replace("empty left 0", "?"), plan, rows)
    labour = B_OK.replace("ticked 3|1|1|0", "ticked 0|0|0|0").replace("PDC filled=3", "PDC filled=0")
    assert mac_run._apply_clean("BNN6055", labour, {"CP": [], "N": ["x"]}, None)


def test_the_pair_rule_partner_counts_from_apply_json(tmp_path):
    b = _batch(tmp_path)
    os.makedirs(os.path.join(b, "report"), exist_ok=True)
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
    s2 = os.path.join(os.environ["HOME"], "mrm-bot", "s2")

    def runner(cmd, env, t):
        if "apply_plan" in " ".join(cmd):  # apply_plan.py's pair rule added a fourth part to what tickall got
            open(os.path.join(s2, "apply_BNN6055.json"), "w").write(json.dumps({"CP": ["a", "b", "c", "d"]}))
            return 0, B_OK.replace("ticked 3|1|1|0", "ticked 4|1|1|0")
        return 0, B_OK

    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=runner)
    assert run.ok and os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))


def test_a_select_parts_page_that_never_loaded_is_applied_again(tmp_path):
    def batch(name):
        (tmp_path / name).mkdir()
        b = _batch(tmp_path / name)
        os.makedirs(os.path.join(b, "report"), exist_ok=True)
        open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
        return b

    ok = lambda *a, **k: (True, "ok")  # noqa: E731
    only_apply = lambda out: lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK)  # noqa: E731
    b = batch("u")
    # review 2026-12-23: a finished case says "done" and nothing else, so an estimate without its parts is never passed. The job is put back
    # every time (its nine tries are the limit: mac_phase), never with a done mark
    for _ in range(3):
        run = mac_run.phase_b(b, "BNN6055", planner=ok, runner=only_apply(B_OK.replace("ticked 3|1|1|0", "ticked 0|0|0|0")))
        assert run.ok and run.again and not run.stops and not os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))
        assert run.again_why == "the Select Parts page did not load, the parts were not ticked"
    run = mac_run.phase_b(b, "BNN6055", planner=ok, runner=only_apply(B_OK))
    assert run.ok and not run.again and run.notes == [] and os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))
    # the page loaded but showed none of the plan's codes (labour ticked): not "did not load"
    run = mac_run.phase_b(batch("p"), "BNN6055", planner=ok, runner=only_apply(B_OK.replace("ticked 3|1|1|0", "ticked 0|1|1|0")))
    assert run.ok and not run.again and "did not fully land" in run.notes[0]
    # nothing ticked because the plan's boxes are not on the page at all: the read-back saw the page -> "did not fully land" at once
    gone = B_OK.replace("ticked 3|1|1|0", "ticked 0|0|0|0") + 'BNN6055 planned but not on the page: ["CP 1@1"]\n'
    run = mac_run.phase_b(batch("g"), "BNN6055", planner=ok, runner=only_apply(gone))
    assert run.ok and not run.again and "did not fully land" in run.notes[0]
    # only a labour item is not on the page: that says nothing about the parts, of which not one box was found (review 2026-12-23)
    run = mac_run.phase_b(batch("l"), "BNN6055", planner=ok, runner=only_apply(gone.replace("CP 1@1", "N Bumper Front")))
    assert run.ok and run.again and run.again_why == "the Select Parts page did not load, the parts were not ticked"
    crash = B_OK + "Traceback (most recent call last):\n  File x\nsubprocess.TimeoutExpired: node\n"
    run = mac_run.phase_b(batch("c"), "BNN6055", planner=ok, runner=lambda c, e, t: (1, crash) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert "apply_plan.py ended with code 1" in run.stops[0]
    run = mac_run.phase_b(batch("e"), "BNN6055", planner=ok, runner=only_apply(B_OK.replace("est ['PDC filled=3", "est []\n  x ['PDC filled=3")))
    assert run.ok and "did not fully land" in run.notes[0]


def test_an_estimate_details_page_that_never_loaded_is_never_passed(tmp_path, monkeypatch):
    """review round 2 (2026-12-22): conditions, misc prices and paint were not written and the done mark kept it so. Until 2026-12-23 the second
    time was a note; the website shows a finished case as done only, so the job goes on trying (mac_phase: nine tries)."""
    shut = B_OK.replace("  est ['PDC filled=3 empty=0 | PW[] | PaintMan=? custom= consum=0']\n",
                        "  est []\nBNN6055 ESTIMATE DETAILS NOT SET: STOP the estimate details page did not load\n")
    ok = lambda *a, **k: (True, "ok")  # noqa: E731
    go = lambda b, out, code=0: mac_run.phase_b(b, "BNN6055", planner=ok, runner=lambda c, e, t: (code, out) if "apply_plan" in " ".join(c) else (0, B_OK))  # noqa: E731
    b = _nc_batch(tmp_path, "d")
    done = os.path.join(b, "plan_done_BNN6055.txt")
    for code in (0, mac_run.LOGGED_OUT, 0, 0):
        run = go(b, shut, code)
        assert run.logged_out is (code != 0) and run.again is (code == 0) and not run.stops and not os.path.exists(done)
        assert not run.again or run.again_why == "the estimate details page did not load (conditions, misc prices and paint are not written)"
    run = go(b, B_OK)
    assert run.ok and not run.again and run.notes == [] and os.path.exists(done)
    # review 2026-12-23: every step before it looks right, and still the estimate has no row at the end (or nobody could read it): never done
    for why in ("the estimate shows no row", "the rows of the estimate could not be read"):
        n = _nc_batch(tmp_path, why[-4:].strip())
        run = go(n, B_OK + f"BNN6055 ESTIMATE DETAILS NOT SET: {why}\n")
        assert run.ok and run.again and run.again_why == why and not run.stops and not os.path.exists(os.path.join(n, "plan_done_BNN6055.txt"))
    # a plan with no part and no manual row: an estimate without a row has no such page, whatever is tried
    home = tmp_path / "home"
    (home / "mrm-bot" / "s2").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    (home / "mrm-bot" / "s2" / "final_plan_BNN6055.json").write_text(json.dumps({"CP": [], "N": ["x"]}))
    run = go(_nc_batch(tmp_path, "e"), shut.replace("ticked 3|1|1|0", "ticked 0|1|0|0"))
    assert run.ok and not run.again and any("ESTIMATE DETAILS NOT SET" in x for x in run.notes)


def test_no_final_names_never_starts_step2(tmp_path):
    b = _batch(tmp_path)
    os.remove(os.path.join(b, "report", "final_BNN6055.json"))
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: pytest.fail("no plan without names"), runner=lambda c, e, t: (0, B_OK))
    assert not run.ok and "no final photo names" in run.stops[-1]


def test_traceback_is_kept_and_named_in_the_stop(tmp_path):
    out = ("NCH5773 tick ['ticked 29|0|7|0']\n"
           "Traceback (most recent call last):\n"
           '  File "apply_plan.py", line 70, in one\n'
           "    json.dump(C, open(x, 'w'))\n"
           "KeyError: 'Door Rear LH'\n")
    run = mac_run.parse("B", "NCH5773", 1, out, str(tmp_path), script="apply_plan.py")
    assert any("KeyError: 'Door Rear LH'" in l for l in run.lines)
    assert any('File "apply_plan.py", line 70' in l for l in run.lines)
    assert run.stops == ["NCH5773: apply_plan.py crashed: KeyError: 'Door Rear LH'"]
    logs = list((tmp_path / "logs").iterdir())
    assert len(logs) == 1 and "KeyError" in logs[0].read_text()


def test_lease_keeper_says_why_a_renewal_failed(capsys):
    from autopilot_worker.loop import LeaseKeeper

    class Repo:
        def touch_job(self, *a):
            raise TimeoutError("call took over 90 s")

    k = LeaseKeeper(Repo(), 81, "worker", 900, every=0.01)
    with k:
        import time as _t
        _t.sleep(0.05)
    err = capsys.readouterr().err
    assert err.count("lease renewal failed: TimeoutError: call took over 90 s") == 1  # once a minute, not every 10 ms


def test_every_finding_of_the_final_checks_is_a_note_of_its_own():
    """checkall.py joins its findings with " | " and adds the total; sync_check.py says "N to check" and lists them under it. One row
    each: no finding is cut off at 400 characters."""
    end = "PHOTO ITEMS NOT ON THE ESTIMATE\n  none\nFULL CHECK XX1: ran\n"
    many = [f"  ADD?    'Part {i}' has a photo but no estimate row" for i in range(12)]
    out = ("XX1:   NO PRICE Bonnet, Fender LH | DUP ROW Grille x2 at 90.00 (node dedup_rows.mjs) | TOTAL RM9,000.00\n"
           "XX1: 13 to check\n" + "\n".join(many) + "\n  REMOVE? 'BONNET' no photo any more, still selected: ['Bonnet']\n\n" + end)
    said = mac_run._checks_b_finish("XX1", out)
    assert said[:2] == ["XX1: final check: NO PRICE Bonnet, Fender LH", "XX1: final check: DUP ROW Grille x2 at 90.00 (node dedup_rows.mjs)"]
    # the ADD? lines are not told here: parse() has made a note of each (told twice until review round 2, 2026-12-22)
    assert said[2:] == ["XX1: final check: REMOVE? 'BONNET' no photo any more, still selected: ['Bonnet']"]
    assert len([x for x in mac_run.parse("B", "XX1", 0, out, "", script="finish.py").stops if "ADD?" in x]) == 12
    # one of the two checks printed nothing (it broke): said beside what the other one found
    assert mac_run._checks_b_finish("XX1", "XX1:   EMPTY COND Bonnet\n" + end) == ["XX1: final check: EMPTY COND Bonnet", "XX1: the final checks did not run (finish.py)"]
    why = "FINAL CHECK XX1: DID NOT RUN (KeyError: 'Bonnet')\nXX1: OK\n"   # checkall.py broke twice: finish.py says why
    assert mac_run._checks_b_finish("XX1", why + end) == ["XX1: the final checks did not run (KeyError: 'Bonnet')"]
    # a total under RM6,000 is a finding, the plain total is not; a line that says only the number of findings is kept as it is
    assert mac_run._checks_b_finish("XX1", "XX1:   TOTAL RM5,100.00  < 6000 !\nXX1: OK\n" + end) == ["XX1: final check: TOTAL RM5,100.00  < 6000 !"]
    assert mac_run._checks_b_finish("XX1", "XX1: OK  TOTAL RM9,000.00\nXX1: 1 to check\n" + end) == ["XX1: final check: 1 to check"]
    assert mac_run._checks_b_finish("XX1", "XX1: OK  TOTAL RM9,000.00\nXX1: OK\n" + end) == []


def test_rules_that_cannot_be_refreshed_never_run_a_script(tmp_path, monkeypatch):
    """egm r4: rules.RulesMissing (no checkout, or ~/mrm-bot not brought to its commit) never runs a script: the job is tried again by
    itself (a mended checkout is picked up without anybody pressing a button); after the last try the case says so."""
    from autopilot_worker import rules

    def broken():
        raise rules.RulesMissing("sync.sh skipped a script")
    monkeypatch.setattr(rules, "refresh", broken)
    boom = lambda *a, **k: 1 / 0  # noqa: E731  (a script start would fail the test)
    d, case = FakeDriver(), _case(status="phase_b", merimen_caseid="22549300")
    for d.attempts, want in ((1, "requeue"), (9, "failed")):
        o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / "a"), runner=boom)
        assert o.job_state == want and "sync.sh skipped" in o.event and o.error == (None if want == "requeue" else "rules_missing")
        o = mac_phase.phase_b(case, writes=True, driver=d, base=str(tmp_path / "b"), runner=boom, planner=boom)
        assert o.job_state == want and o.event.startswith("Phase B interrupted (" if want == "requeue" else "Phase B stopped on our side after 9 tries")


def test_an_odometer_cost_shows_on_any_outcome_of_the_phase(tmp_path, monkeypatch):
    """egm r6: a stop before the scripts (no account here) still shows the odometer read's cost, and it is not kept for later."""
    mac_phase._photo_cost["c1"] = "Odometer photo read a second time (agent cost US$0.05)"
    drv = FakeDriver()
    drv.cdp_port_for = lambda org: None
    o = mac_phase.phase_a(_case(), writes=True, driver=drv, base=str(tmp_path), runner=lambda *a, **k: 1 / 0)
    assert o.script_lines[0].startswith("Odometer photo read a second time") and "c1" not in mac_phase._photo_cost


def test_a_crashed_worker_s_scripts_are_ended_by_the_next_worker_but_a_live_head_start_s_are_not(tmp_path, monkeypatch):
    """egm r9: under KillMode=process a crash leaves the batch scripts and planner runs going; the next worker ends them before
    it takes a job, and leaves a still-running head-start process's runs alone."""
    import json as _j
    import os as _os
    import signal as _s
    import subprocess as _sp
    import sys as _sys

    from autopilot_worker import mac_run

    d = tmp_path / "locks"
    d.mkdir()
    monkeypatch.setenv("WORKER_LOCK_DIR", str(d))
    orphan = _sp.Popen([_sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    live = _sp.Popen([_sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    owner_live = _sp.Popen([_sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        uid = _os.getuid()
        (d / f"mrm-running-{uid}-999999.json").write_text(_j.dumps(
            {"owner": "1", "groups": {str(orphan.pid): mac_run._started(orphan.pid)}}))  # its owner is gone
        (d / f"mrm-running-{uid}-{owner_live.pid}.json").write_text(_j.dumps(
            {"owner": mac_run._started(owner_live.pid), "groups": {str(live.pid): mac_run._started(live.pid)}}))
        assert mac_run.reap_leftovers(sleep=lambda s: None) == 1
        assert orphan.wait(timeout=10) in (-_s.SIGTERM, -_s.SIGKILL)
        assert live.poll() is None
        assert not (d / f"mrm-running-{uid}-999999.json").exists()
    finally:
        for p in (orphan, live, owner_live):
            p.kill()
            p.wait()


def test_each_printed_line_of_a_script_is_a_sign_of_life(monkeypatch):
    """egm r9: the stuck mail rests on this: every line the script prints ticks the running job (progress.py)."""
    import sys

    from autopilot_worker import progress

    t = [0.0]
    progress.clear()
    progress.start(7, clock=lambda: t[0])
    ticks = []
    real = progress.tick
    monkeypatch.setattr(progress, "tick", lambda job=None, **k: (ticks.append(job), real(job, clock=lambda: t[0])))
    code, out = mac_run._run([sys.executable, "-c", "print('a'); print('b'); print('c')"], dict(os.environ), 30)
    assert code == 0 and out.split() == ["a", "b", "c"]
    assert ticks.count(7) >= 4  # one at the start, one per line
    progress.clear()


def test_a_planner_that_changes_ids_txt_or_a_mark_is_put_back_and_the_plan_is_made_again(tmp_path):
    """egm r11: ids.txt picks the Merimen case apply_plan.py ticks, and the marks decide what runs; the planner may write in the
    batch folder, so an injected instruction could aim the ticking at another case. Changed files are put back and that plan is not used:
    the plan is made once more; when that one does it too nothing is ticked and the job runs again by itself (owner 2026-12-22)."""
    for bad_times in (1, 2):
        (tmp_path / str(bad_times)).mkdir()
        b = _batch(tmp_path / str(bad_times))
        ids = os.path.join(b, "ids.txt")
        calls, plans = [], []

        def runner(cmd, env, timeout):
            calls.append(os.path.basename(cmd[1]))
            return 0, B_OK

        def planner(*a, **k):
            plans.append(open(ids).read())
            if len(plans) <= bad_times:
                open(ids, "w").write("BNN6055 11111111 222222\n")
                open(os.path.join(b, "plan_done_BNN6055.txt"), "w").write("forged")
            return True, "ok"

        run = mac_run.phase_b(b, "BNN6055", planner=planner, runner=runner)
        assert plans == ["BNN6055 22549300 998877\n"] * 2 and open(ids).read() == plans[0]
        assert any("made again" in l and "ids.txt" in l and "plan_done_BNN6055.txt" in l for l in run.lines)
        if bad_times == 1:
            assert run.ok and calls == ["phase_b.py", "apply_plan.py"]
            continue
        assert calls == ["phase_b.py"] and not run.ok and not os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))
        assert "ids.txt" in run.stops[-1] and "plan_done_BNN6055.txt" in run.stops[-1] and "by hand" not in run.stops[-1]
        d = FakeDriver()
        d.attempts = 1
        o = mac_phase.phase_b({**_case(), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}, writes=True, driver=d,
                              base=str(tmp_path / "pb"), runner=lambda *a, **k: run)
        assert o.job_state == "requeue"


def test_the_planner_runs_the_price_script_only_by_its_path_in_the_rules_checkout(tmp_path, monkeypatch):
    """egm r11: a relative allow rule also matched a tools/price_lookup.py the agent wrote into its batch folder and cd'd into."""
    from autopilot_worker import agent, rules

    monkeypatch.setattr(rules, "root", lambda: "/opt/mrm-rules")
    assert "Bash(python3 /opt/mrm-rules/tools/price_lookup.py:*)" in mac_plan.tools().split(",")
    assert "tools/price_lookup.py:*)" not in mac_plan.tools().replace("/opt/mrm-rules/tools/price_lookup.py:*)", "")
    seen = {}
    monkeypatch.setattr(agent, "run", lambda task, **k: seen.update(k) or agent.Result(1, "", None, "x"))
    mac_plan.plan(str(tmp_path / "B"), "BNN6055", out=str(tmp_path / "s2" / "p.json"), text="t")
    deny = seen["extra_deny"]
    assert seen["writes"] is True  # the plan file is written, so Write and Edit are not taken away (egm r17)
    for f in ("ids.txt", "plan_*", "final_plan_*", "data/**", "report/**", "headstart_*"):
        assert f"Write(/{tmp_path}/B/{f})" in deny and f"Edit(/{tmp_path}/B/{f})" in deny
    # egm r12 / review r11: only the run's private folder is a working folder; the batch and the shared plan folder are not
    assert seen["add_dirs"] == (str(tmp_path / "s2_runs" / "run_p"),)
    assert f"Write(/{tmp_path}/s2/*)" in deny and f"Edit(/{tmp_path}/s2/*)" in deny


def test_the_workers_own_chrome_port_reaches_the_scripts(tmp_path, monkeypatch):
    # 2026-12-02 mrm-bot Mac: the owner's Chrome keeps 9222, the worker's own Chrome serves TC0607 on 9322 (MRM_PORT_ACCOUNTS)
    assert mac_run._extra_ports("9322:TC0607, 9323:NVISSAC,bad,:x") == {"9322": "TC0607", "9323": "NVISSAC"}
    monkeypatch.setattr(mac_run, "EXTRA_PORTS", {"9322": "TC0607"})
    monkeypatch.setenv("MRM_CDP", "http://127.0.0.1:1")
    seen = {}

    def runner(cmd, env, timeout):
        seen.setdefault("env", []).append(env)
        return 0, GOOD_A

    b = _batch(tmp_path)
    mac_run.phase_a(b, "BNN6055", account="TC0607", runner=runner)
    mac_run.phase_a(b, "BNN6055", account="NVISSAC", runner=runner)
    assert seen["env"][0]["MRM_CDP"] == "http://127.0.0.1:9322"
    assert "MRM_CDP" not in seen["env"][1]


def test_parse_a_delete_left_on_the_page_is_a_note_not_a_stop(tmp_path):
    # finish.py 2026-12-06: a delete still there after the automatic second delrow; owner 14:40 ("try 1 time, then pass"): a note
    out = 'BNN6055 NOT DELETED after the automatic second delete (left on the estimate, check before submitting): ["Windscreen Front"]\n'
    run = mac_run.parse("B", "BNN6055", 0, out, _batch(tmp_path))
    assert run.stops == [] and any("NOT DELETED" in s for s in run.notes)


def _nc_batch(tmp_path, name="n"):
    (tmp_path / name).mkdir()
    b = _batch(tmp_path / name)
    os.makedirs(os.path.join(b, "report"), exist_ok=True)
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
    return b


def test_a_next_that_did_not_go_through_runs_once_more_by_itself(tmp_path):
    # owner 2026-12-06 ("try for 1 time only"): no "press Try again": the job is put back once by itself (run.again), no done mark
    b = _nc_batch(tmp_path)
    out = ("BNN6055 tick ['ticked 3|1|1|0']\n"
           "BNN6055 STOP: Next did not reach the estimate page (Save & Edit Estimates did not go through)\n")
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                          runner=lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert run.ok and run.again and not run.stops and any("Save & Edit Estimates" in x for x in run.lines)
    assert not os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))
    seen = []

    def again(c, e, t):
        seen.append(os.path.basename(c[1]))
        return 0, B_OK

    mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=again)
    assert "apply_plan.py" in seen  # the run put back applies the plan again, not only the final checks


def test_every_select_parts_stop_puts_the_job_back_and_only_a_press_is_passed_the_next_time(tmp_path):
    """Round 7 + owner 2026-12-06, and review 2026-12-23: each STOP text gonext.mjs / tickall.mjs / apply_plan.py can print puts the job back.
    A press Merimen did not confirm, or a changed plan of which no new tick stayed beside the older ones, is passed by the next run of these
    names (PASS_UNSURE=1); a page that was not there, or a Save that kept nothing, never is."""
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    js = open(os.path.join(root, "tools", "mrm-bot", "gonext.mjs"), encoding="utf-8").read()
    js += open(os.path.join(root, "tools", "mrm-bot", "tickall.mjs"), encoding="utf-8").read()
    texts = [m[1].split("${")[0].strip() for m in re.findall(r"stop\(\s*([`'])(.*?)\1", js)]
    assert "tickall.mjs failed:" in texts
    assert "gonext.mjs failed:" in texts
    py = open(os.path.join(root, "tools", "step2", "apply_plan.py"), encoding="utf-8").read()
    texts += [t[1].split("{")[0].strip() for t in re.findall(r"""(['"])STOP: (.+?)\1""", py) if not t[1].startswith("CP not")]
    texts = [t for t in texts if t and t != "Select Parts"]
    how = re.search(r"how='([^']+)' if .+ else '([^']+)'", py)   # one line, two texts: `Select Parts {how} (…)`
    texts += [f"Select Parts {h} (2 new part(s) not ticked after two Saves)" for h in how.groups()]
    assert any(t.startswith("Select Parts Save did not keep the ticks") for t in texts)  # round 11 read-back, round 12
    assert any(t.startswith("Apply & Submit after Save") for t in texts)  # tickall's time-out, round 9
    assert len(texts) >= 8 and any(t.startswith("Apply & Submit did not finish") for t in texts)
    passed = []
    for n, t in enumerate(texts):
        b, told = _nc_batch(tmp_path, str(n)), []
        out = f"BNN6055 tick ['ticked 3|1|1|0']\nBNN6055 STOP: {t}\n"
        for _ in range(2):
            run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                                  runner=lambda c, e, tm: (told.append(e.get("PASS_UNSURE")), (0, out))[1] if "apply_plan" in " ".join(c) else (0, B_OK))
            assert run.again and run.ok and run.again_why == t.strip()[:160], t
            assert not os.path.exists(os.path.join(b, "plan_done_BNN6055.txt")), t
        assert told[0] is None
        passed += [t] if told[1] else []
    assert passed == [t for t in texts if t.startswith(("Apply & Submit", "Next did not reach", "Select Parts kept none"))] and len(passed) >= 6, passed
    # apply_plan.py passes the same ones (its UNSURE looks at the whole line)
    assert f"UNSURE=re.compile(r'STOP: (?:{mac_run._UNSURE.pattern})')" in py


def test_not_confirmed_twice_goes_on_with_a_note(tmp_path):
    """Round 11 + owner 2026-12-06 ("if can't then just pass"): never a loop of re-applies and never a hand fix. The second run is told to pass
    the press (apply_plan.py says it, does everything after it and starts finish.py); the case ends ready to submit with that note."""
    b = _nc_batch(tmp_path)
    mark, done = (os.path.join(b, f"plan_{k}_BNN6055.txt") for k in ("notconfirmed", "done"))
    cause = "Apply & Submit did not finish in 30 s (Thatcham parts may not be saved)"
    note = f"NOTE BNN6055 Select Parts was not confirmed twice, the worker went on: check the parts and labour before submitting ({cause})"
    seen = []

    def runner(c, e, t):
        if "apply_plan" not in " ".join(c):
            return 0, B_OK
        seen.append(e.get("PASS_UNSURE"))
        return 0, note + "\n" + B_OK if e.get("PASS_UNSURE") else f"BNN6055 tick ['ticked 3|1|1|0']\nBNN6055 STOP: {cause}\n"

    go = lambda: mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=runner)  # noqa: E731
    first = go()
    assert first.again and first.notes == [] and os.path.exists(mark) and not os.path.exists(done)
    second = go()
    assert seen == [None, "1"] and second.ok and not second.again and not second.stops and second.notes == [note]
    assert os.path.exists(done) and not os.path.exists(mark)   # round 21: a later re-apply starts at "first"
    assert go().notes == [note] and len(seen) == 2   # a finish-only run of the same names says it again


def test_a_run_in_between_clears_the_not_confirmed_mark(tmp_path):
    """Round 16: the mark only counts the next run; a run in between that went through removes it, so the next STOP is a first one."""
    b = _batch(tmp_path)
    os.makedirs(os.path.join(b, "report"), exist_ok=True)
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
    stop = "BNN6055 tick ['ticked 3|1|1|0']\nBNN6055 STOP: Next did not reach the estimate page in 30 s\n"
    res = {"out": stop, "code": 0}
    go = lambda: mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),  # noqa: E731
                                 runner=lambda c, e, t: (res["code"], res["out"]) if "apply_plan" in " ".join(c) else (0, B_OK))
    go()
    mark = os.path.join(b, "plan_notconfirmed_BNN6055.txt")
    assert os.path.exists(mark)
    res.update(out="BNN6055 tick ['ticked 3|1|1|0']\nTraceback: boom\n", code=1)
    go()
    assert os.path.exists(mark)   # review round 11: a crash run never reached a Save: it does not count as "in between"
    res.update(out=B_OK, code=0)
    go()
    assert not os.path.exists(mark)   # a run that went through clears it
    os.remove(os.path.join(b, "plan_done_BNN6055.txt"))   # a forced re-apply of the same names
    res.update(out=stop, code=0)
    assert go().again   # a first "not confirmed" again: put back by itself, not the "twice" note


def test_old_select_parts_copies(tmp_path, monkeypatch):
    """Round 22: the node scripts come from ~/mrm-bot; old copies (no PRESS_AS) are named, an absent folder is not judged."""
    h = str(tmp_path / "mrm-bot")
    assert mac_run.old_select_parts_copies(h) == []
    os.makedirs(h)
    for f in ("waitready.mjs", "tickall.mjs", "gonext.mjs"):
        open(os.path.join(h, f), "w").write("export const PRESS_AS = 1" if f != "gonext.mjs" else "old")
    assert mac_run.old_select_parts_copies(h) == ["gonext.mjs", "selcheck.mjs (missing)"]
    open(os.path.join(h, "selcheck.mjs"), "w").write("x")
    monkeypatch.delenv("APPLYALL", raising=False)
    assert mac_run.old_select_parts_copies(h) == ["gonext.mjs"]
    monkeypatch.setenv("APPLYALL", "1")
    assert mac_run.old_select_parts_copies(h) == ["gonext.mjs", "applyall.mjs (missing)"]


def test_old_copies_stop_before_anything_is_ticked(tmp_path, monkeypatch):
    b = _batch(tmp_path)
    os.makedirs(os.path.join(b, "report"), exist_ok=True)
    open(os.path.join(b, "report", "final_BNN6055.json"), "w").write('[{"name": "Bonnet"}]')
    monkeypatch.setattr(mac_run, "old_select_parts_copies", lambda home=None: ["tickall.mjs"])
    ran = []
    r = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                        runner=lambda c, e, t: (ran.append(" ".join(c)), (0, B_OK))[1])
    assert not any("apply_plan" in c for c in ran)
    assert any("old copies (tickall.mjs)" in s and "RULES_DIR is set" in s for s in r.stops)


def test_an_applyall_run_counts_as_landed_when_its_manual_rows_are_on_the_page():
    # APPLYALL=1 prints no tick / est / fillempty lines; "applyall done" comes only after its own clean read-back
    plan = {"CP": ["10@1"], "manual": [["10", "Bumper Clips", "1.00", "15", ""]]}
    out = "BNN6055 applyall all ticked 1|0|0|0\nBNN6055 applyall done in 21 s\n"
    assert mac_run._apply_clean("BNN6055", out, plan, [["Bumper Clips", "15", "1.00", "A"]])
    assert not mac_run._apply_clean("BNN6055", out, plan, [["Bumper Front Cover", "1", "100.00", "A"]])
    # applyall not clean -> the old chain ran: its own lines decide, as before
    assert not mac_run._apply_clean("BNN6055", "BNN6055 applyall not clean -> the old chain: ['x']\n", plan, [])


def test_an_old_apply_plan_printing_a_part_not_on_the_page_fails_the_landing():
    # guard for an older apply_plan.py copy (rules repo lag): the current one never prints CP / CM on this line (manual rows / misc line)
    plan, rows = {"CP": ["a", "b", "c"], "manual": [["130", "Bumper Clip", "10"]]}, [["Bumper Clip", "1", "10", "30"]]
    for gone in ('["CM Fogging"]', '["CP 100@123"]'):
        assert not mac_run._apply_clean("BNN6055", B_OK + f"BNN6055 planned but not on the page: {gone}\n", plan, rows)
        done = f"BNN6055 applyall done in 21 s\nBNN6055 planned but not on the page: {gone}\n"
        assert not mac_run._apply_clean("BNN6055", done, plan, rows)
    # a labour line not on the page is reported only
    assert mac_run._apply_clean("BNN6055", B_OK + 'BNN6055 planned but not on the page: ["N Bonnet"]\n', plan, rows)


def test_parts_that_do_not_stick_become_manual_rows_and_land_without_a_hand_step(tmp_path):
    # owner 2026-12-06 ("all automated"): apply_plan.py adds a part that does not stick / is not on Select Parts as a manual row
    # (s2/automan_<P>.json); the landing check then counts the boxes without the gone part and wants the new manual row on the page
    b = _batch(tmp_path)
    s2 = os.path.join(os.environ["HOME"], "mrm-bot", "s2")
    state = os.path.join(os.environ["HOME"], "mrm-bot", "state")
    os.makedirs(state, exist_ok=True)

    def runner(rows):
        def go(cmd, env, t):
            if "apply_plan" in " ".join(cmd):
                open(os.path.join(s2, "apply_BNN6055.json"), "w").write(json.dumps({"CP": ["a", "b", "c", "x"]}))
                open(os.path.join(s2, "automan_BNN6055.json"), "w").write(json.dumps(
                    {"items": ["CP x"], "manual": [["100", "Door Mirror RH", "300.00", "1", ""]], "gone": ["x"]}))
                open(os.path.join(s2, "man_BNN6055.json"), "w").write(json.dumps([["100", "Door Mirror RH", "300.00", "1", ""]]))
                open(os.path.join(state, "rows_BNN6055_now.json"), "w").write(json.dumps(rows))
                return 0, B_OK + 'BNN6055 AUTO MANUAL ROWS (not kept on / not on Select Parts): ["CP x"] -> ["Door Mirror RH"]\n'
            return 0, B_OK
        return go

    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=runner([["Door Mirror RH", "1", "300.00", "A"]]))
    assert run.ok and os.path.exists(os.path.join(b, "plan_done_BNN6055.txt")), run.stops
    assert not any("by hand" in s for s in run.stops)
    (tmp_path / "d").mkdir()
    b2 = _batch(tmp_path / "d")
    run = mac_run.phase_b(b2, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=runner([["Bonnet", "1", "900.00", "A"]]))
    assert run.ok and "did not fully land" in run.notes[0]   # the auto row is not on the estimate: not landed, a note (owner 2026-12-06)


def _rows_now(rows):
    state = os.path.join(os.environ["HOME"], "mrm-bot", "state")
    os.makedirs(state, exist_ok=True)
    open(os.path.join(state, "rows_BNN6055_now.json"), "w").write(json.dumps(rows))


def test_the_manual_rows_the_run_worked_with_must_be_on_the_page_not_the_plans(tmp_path):
    """review round 2 (2026-12-22): apply_plan.py leaves a manual row out when no photo supports it or a person deleted it in Merimen;
    the landing check still wanted it, and the case said "did not fully land" for nothing. What counts is man_<P>.json of this run."""
    s2 = os.path.join(os.environ["HOME"], "mrm-bot", "s2")
    man = os.path.join(s2, "man_BNN6055.json")
    plan = {"CP": ["a", "b", "c"], "manual": [["130", "Bumper Clip", "10", "1", ""], ["100", "Mirror Bracket LH", "20", "1", ""]]}
    clip, both = [["Bumper Clip", "1", "10", "A"]], [["Bumper Clip", "1", "10", "A"], ["Mirror Bracket LH", "1", "20", "A"]]

    def go(name, sent, rows, old=False):
        (tmp_path / name).mkdir()
        open(os.path.join(s2, "final_plan_BNN6055.json"), "w").write(json.dumps(plan))
        if os.path.exists(man):
            os.remove(man)

        def runner(cmd, env, t):
            if "apply_plan" in " ".join(cmd):
                _rows_now(rows)
                if sent is not None:
                    open(man, "w").write(json.dumps(sent))
                if old:   # the file of an earlier run of the plate says nothing about this one
                    os.utime(man, (time.time() - 60,) * 2)
            return 0, B_OK
        return mac_run.phase_b(_nc_batch(tmp_path / name), "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=runner)

    assert go("left", plan["manual"][:1], clip).notes == []                                  # the bracket was left out: nothing is missing
    assert "did not fully land" in go("miss", plan["manual"], clip).notes[0]                 # sent and not on the page
    assert go("all", plan["manual"], both).notes == []
    assert go("none", None, []).notes == [] and go("old", plan["manual"], [], old=True).notes == []   # no manual row was sent in this run


def test_parse_keeps_the_thatcham_delete_line_on_the_timeline(tmp_path):
    out = '== BNN6055\n  Thatcham add with no photo ["Door Rear LH"]; deleted rows [...]\nBNN6055 THATCHAM DELETED (no photo): ["Door Rear LH"]\n'
    run = mac_run.parse("B", "BNN6055", 0, out, _batch(tmp_path))
    assert any("THATCHAM DELETED" in l for l in run.lines)
    assert not any("THATCHAM" in s for s in run.stops)


def test_phase_b_puts_a_run_back_until_the_last_try_and_says_each_note_beside_the_ready_event(tmp_path):
    """Owner 2026-12-06 14:40 ("never stop at a step ... try for 1 time only, if can't then just pass")."""
    case = {**_case(), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}
    again = mac_run.MacRun(phase="B", code=0, plate="BNN6055", again=True, again_why="the Select Parts page did not load, the parts were not ticked")
    drv = FakeDriver()
    for drv.attempts in (1, mac_phase.MAX_TRIES - 1):
        o = mac_phase.phase_b(case, writes=True, driver=drv, base=str(tmp_path / "a"), runner=lambda *a, **k: again)
        assert o.job_state == "requeue" and o.error is None
        assert o.event == "Phase B interrupted (the Select Parts page did not load, the parts were not ticked). It runs again by itself from where it stopped."
    drv.attempts = mac_phase.MAX_TRIES   # the job's last try: a stop on our side with the reason, no promise of another run
    o = mac_phase.phase_b(case, writes=True, driver=drv, base=str(tmp_path / "last"), runner=lambda *a, **k: again)
    assert o.job_state == "failed" and "again" not in o.event
    assert o.event.startswith("Phase B stopped on our side after 9 tries over about 12 hours. the Select Parts page did not load")
    nd = "BNN6055 NOT DELETED after the automatic second delete: [\"Door Rear RH\"]"
    noted = mac_run.MacRun(phase="B", code=0, plate="BNN6055", lines=["== 9 finish", nd, "BNN6055: OK"], notes=["BNN6055: only 2 of 3 photos are in Merimen", nd])
    o = mac_phase.phase_b(case, writes=True, driver=FakeDriver(), base=str(tmp_path / "b"), runner=lambda *a, **k: noted)
    ready = "Ready to submit in Merimen by hand (Phase B done by the batch scripts)."
    assert o.job_state == "done" and o.event == ready + " 2 to check in Merimen before submitting, one line each."
    # one row per note, in their order, after the run's own lines; the script's copy of a note is not told twice
    assert o.script_lines[-4:] == ["== 9 finish", "BNN6055: OK", "NOTE BNN6055: only 2 of 3 photos are in Merimen", "NOTE " + nd]
    clean = mac_run.MacRun(phase="B", code=0, plate="BNN6055", lines=["BNN6055: OK"])
    o = mac_phase.phase_b(case, writes=True, driver=FakeDriver(), base=str(tmp_path / "ok"), runner=lambda *a, **k: clean)
    assert o.event == ready and not any(l.startswith("NOTE") for l in o.script_lines)
    stop = mac_run.MacRun(phase="B", code=0, plate="BNN6055", stops=["BNN6055: something only a person can answer"])
    assert mac_phase.phase_b(case, writes=True, driver=FakeDriver(), base=str(tmp_path / "c"), runner=lambda *a, **k: stop).job_state == "failed"


def test_a_photo_name_put_on_the_other_side_is_noted_beside_the_ready_event(tmp_path):
    """review round 3: the worker moved a lone RH name between LH names to the other side and no line of the case said so."""
    names = ("Door Rear LH", "Quarter Panel LH", "Rear Lamp RH", "Quarter Liner LH", "Rear Bumper LH Bracket")
    desk = [{"id": f"p{i}", "src_name": f"{i}.jpg", "model_name": n, "final_name": None, "blob_path": f"b/{i}.jpg", "touched": False} for i, n in enumerate(names, 1)]
    case = {**_case(desk=desk), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}
    note = "BNN6055: only 2 of 3 photos are in Merimen"
    run = lambda *a, **k: mac_run.MacRun(phase="B", code=0, plate="BNN6055", lines=["BNN6055: OK"], notes=[note])  # noqa: E731
    ready = "Ready to submit in Merimen by hand (Phase B done by the batch scripts). "
    o = mac_phase.phase_b(case, writes=True, driver=FakeDriver(), base=str(tmp_path / "a"), runner=run)
    assert o.event == ready + "2 to check in Merimen before submitting, one line each."
    assert o.script_lines[-2:] == ['NOTE BNN6055: photo names put in Merimen with the other side, the side of the photos next to them: '
                                   '"Rear Lamp RH" as "Rear Lamp LH": check the photos before submitting', f"NOTE {note}"]
    desk[2]["touched"] = True   # the user confirmed the name: it stays, and there is nothing to say
    o = mac_phase.phase_b(case, writes=True, driver=FakeDriver(), base=str(tmp_path / "b"), runner=run)
    assert o.event == ready + "1 to check in Merimen before submitting, one line each." and o.script_lines[-1] == f"NOTE {note}"


def test_final_checks_are_read_and_kept_as_notes_next_to_a_soft_line(tmp_path):
    # review round 11: an ADD? / est [] line no longer hides the final check results: all of them become notes
    b = _nc_batch(tmp_path)
    out = B_OK.replace("BNN6055: OK\nBNN6055: OK\n", "BNN6055:   EMPTY COND Bonnet\n") + "  ADD? Fog Lamp Front LH\n"
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                          runner=lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert run.ok and any("ADD?" in n for n in run.notes) and any("EMPTY COND" in n for n in run.notes)


def test_notes_come_back_on_the_finish_only_run_of_the_same_names(tmp_path):
    b = _nc_batch(tmp_path)
    out = B_OK.replace("est ['PDC filled=3", "est []\n  x ['PDC filled=3")
    first = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                            runner=lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert "did not fully land" in first.notes[0] and any("printed nothing (estfill)" in n for n in first.notes)
    again = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda c, e, t: (0, B_OK))
    assert any("did not fully land" in n for n in again.notes)   # finish-only run of the same names keeps the earlier notes


def test_a_cp_not_in_the_catalogue_writes_no_done_mark(tmp_path):
    b = _nc_batch(tmp_path)
    out = "BNN6055 STOP: CP not in catalogue 10@9 candidates []\n"
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                          runner=lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert run.again and not run.stops   # review round 15: first time plans again by itself
    assert not os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))   # the next run applies the plan, nothing was applied


def test_finish_off_does_not_fail_a_run_that_is_put_back(tmp_path, monkeypatch):
    monkeypatch.setenv("FINISH", "0")
    b = _nc_batch(tmp_path)
    out = "BNN6055 tick ['ticked 3|1|1|0']\nBNN6055 STOP: Next did not reach the estimate page\n"
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                          runner=lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert run.again and run.ok


def test_finish_off_is_a_note(tmp_path, monkeypatch):
    # owner 2026-12-22: the switch that leaves out the final checks is said on the ready event, it does not stop the case
    b = _nc_batch(tmp_path)
    ok = lambda: mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda c, e, t: (0, B_OK))  # noqa: E731
    monkeypatch.setenv("FINISH", "0")
    for run in (ok(), ok()):   # the apply, then the finish-only run of the same names
        assert run.ok and any("FINISH=0" in n for n in run.notes)


def test_a_stop_event_does_not_carry_the_notes(tmp_path):
    # review round 12: the web reads the stop kind from the event's words; a note ("check the estimate", ADD?) would change it
    case = {**_case(), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}
    stop = mac_run.MacRun(phase="B", code=0, plate="BNN6055", stops=["BNN6055: something only a person can answer"],
                          notes=["BNN6055: Step 2 did not fully land in Merimen, check the estimate before submitting"])
    o = mac_phase.phase_b(case, writes=True, driver=FakeDriver(), base=str(tmp_path), runner=lambda *a, **k: stop)
    assert o.job_state == "failed" and "only a person" in o.event and "did not fully land" not in o.event


def test_finish_notes_do_not_come_back_on_a_clean_finish_only_run(tmp_path):
    # review round 12: the finish-only run did the delete and the checks again: their old notes are replaced, not carried
    b = _nc_batch(tmp_path)
    nd = 'BNN6055 NOT DELETED after the automatic second delete (left on the estimate, check before submitting): ["Door Rear RH"]\n'
    out = B_OK.replace("est ['PDC filled=3", "est []\n  x ['PDC filled=3") + nd
    first = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                            runner=lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert any("NOT DELETED" in n for n in first.notes)
    again = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda c, e, t: (0, B_OK))
    assert any("did not fully land" in n for n in again.notes) and not any("NOT DELETED" in n for n in again.notes)
    third = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda c, e, t: (0, B_OK))
    assert not any("NOT DELETED" in n for n in third.notes)


def test_a_price_to_check_does_not_keep_a_not_confirmed_save_from_its_second_try(tmp_path):
    # owner 2026-12-22: a price to check is a note, so the run is put back once like any other
    b = _nc_batch(tmp_path)
    line = "PRICE CHECK BNN6055 Door Striker: no price for this car, 0.00 on the estimate: type its price before submitting\n"
    out = "BNN6055 tick ['ticked 3|1|1|0']\n" + line + "BNN6055 STOP: Next did not reach the estimate page\n"
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                          runner=lambda c, e, t: (0, out) if "apply_plan" in " ".join(c) else (0, B_OK))
    assert run.ok and run.again and os.path.exists(os.path.join(b, "plan_notconfirmed_BNN6055.txt"))
    # the run that goes through carries it as a note, without the script's tag
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                          runner=lambda c, e, t: (0, B_OK + line) if "apply_plan" in " ".join(c) else (0, B_OK))
    note = "BNN6055: Door Striker: no price for this car, 0.00 on the estimate: type its price before submitting"
    assert run.ok and not run.again and run.notes == [note]
    assert not any(x.startswith("PRICE CHECK") for x in run.lines)


def test_a_finish_failure_names_its_cause_in_the_stop(tmp_path):
    # review round 12: finish.py's own stop line goes into the stop, not only "ended with code 124"
    b = _nc_batch(tmp_path)
    mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=lambda c, e, t: (0, B_OK))   # writes the done mark
    assert os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))
    run = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                          runner=lambda c, e, t: (124, "BNN6055 STOP: finish.py ran over 600 s\n") if "finish.py" in " ".join(c) else (0, B_OK))
    assert not run.ok and "finish.py ended with code 124" in run.stops[0] and "ran over 600 s" in run.stops[0]


def test_a_cp_not_in_the_catalogue_plans_again_once_by_itself(tmp_path):
    # review round 15: the same plan would repeat the stop on every press: the plan is dropped and made again, once automatically
    b = _nc_batch(tmp_path)
    out, seen = "BNN6055 STOP: CP not in catalogue 10@9 candidates []\n", []
    run = lambda: mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"),
                                  runner=lambda c, e, t: (seen.append(dict(e)), (0, out))[1] if "apply_plan" in " ".join(c) else (0, B_OK))
    open(os.path.join(b, "headstart_snap_BNN6055.json"), "w").write("{}")
    first = run()
    assert "CP_LEAVE_OUT" not in seen[0]
    assert first.ok and first.again and not os.path.exists(os.path.join(b, "plan_made_BNN6055.txt"))
    assert not os.path.exists(os.path.join(b, "headstart_snap_BNN6055.json"))   # round 16: the next run makes a full plan
    assert first.again_why == "the plan named a part code this case's catalogue does not have"   # also the reason of a stop after the last try
    assert first.lines[-1].endswith("the next run makes a new plan")
    # owner 2026-12-22 ("never stop and ask user"): the plan made again still names it: apply_plan.py is told to leave that part out
    asked = []

    def runner(c, e, t):
        if "apply_plan" in " ".join(c):
            asked.append(e.get("CP_LEAVE_OUT"))
            return 0, B_OK + 'BNN6055 AUTO MANUAL ROW NOT ADDED (no name in the catalogue file, left out): ["CP 10@9"]\n'
        return 0, B_OK

    second = mac_run.phase_b(b, "BNN6055", planner=lambda *a, **k: (True, "ok"), runner=runner)
    assert asked == ["1"] and second.ok and not second.again and any("10@9" in n for n in second.notes)
    assert os.path.exists(os.path.join(b, "plan_done_BNN6055.txt"))


def test_auto_manual_rows_are_a_note_on_the_ready_event(tmp_path):
    run = mac_run.parse("B", "BNN6055", 0, 'BNN6055 AUTO MANUAL ROWS (not kept on / not on Select Parts): ["CP 1@2"] -> ["Bracket"]\n', _batch(tmp_path))
    assert any("AUTO MANUAL ROWS" in n for n in run.notes)


def test_the_requeue_event_names_the_cause(tmp_path):
    case = {**_case(), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}
    again = mac_run.MacRun(phase="B", code=0, plate="BNN6055", again=True, again_why="the plan named a part code this case's catalogue does not have")
    drv = FakeDriver()
    drv.attempts = 1
    o = mac_phase.phase_b(case, writes=True, driver=drv, base=str(tmp_path), runner=lambda *a, **k: again)
    assert o.job_state == "requeue" and "catalogue" in o.event and "Select Parts" not in o.event


def test_the_earlier_runs_auto_rows_are_a_note_too(tmp_path):
    run = mac_run.parse("B", "BNN6055", 0, 'BNN6055 AUTO MANUAL ROWS (of the earlier run, kept, not ticked again): ["CP 1@2"] -> ["Bracket"]\n', _batch(tmp_path))
    assert any("of the earlier run" in n for n in run.notes)


def test_thatcham_labour_still_ticked_is_a_note(tmp_path):
    # review round 21: the line sel_lines prints for applyall's untickLeft reaches the ready event as a note
    run = mac_run.parse("B", "BNN6055", 0, 'BNN6055 THATCHAM LABOUR STILL TICKED (Merimen kept it): ["Door Rear RH"]\n', _batch(tmp_path))
    assert any("THATCHAM LABOUR STILL TICKED" in n for n in run.notes) and not run.stops


def test_a_prices_not_written_line_is_a_note_not_a_stop(tmp_path):
    """review r9: finish.py's fillprices failure line (round 8) must reach the ready event as a note."""
    out = "PRICES NOT WRITTEN BNN6055: fillprices.py failed (boom): check the N/A rows and the settled prices in Merimen\n"
    run = mac_run.parse("B", "BNN6055", 0, out, _batch(tmp_path))
    assert run.stops == [] and any("PRICES NOT WRITTEN" in n for n in run.notes)


def test_a_planned_row_that_is_not_on_the_page_is_a_note(tmp_path):
    """applyall.mjs: a quantity or comment whose row is not on the details page ("no row for:") reaches the ready event as a note."""
    out = 'BNN6055 applyall det set PDC=1 MISC=6 qty [] | no row for: ["qty Bumper Clips"]\n'
    run = mac_run.parse("B", "BNN6055", 0, out, _batch(tmp_path))
    assert run.stops == [] and any("no row for:" in n for n in run.notes)
    assert mac_run._APPLY_NOTE.search(out)


def test_a_paint_not_set_line_is_a_note_not_a_stop(tmp_path):
    """review r15: estfill's PAINT NOT SET (round 14) reaches the ready event as a note, never a stop."""
    out = "BNN6055 PAINT NOT SET (man=?, page: ?/): Paint Manufacturer not saved as Other/anything\n"
    run = mac_run.parse("B", "BNN6055", 0, out, _batch(tmp_path))
    assert run.stops == [] and any("PAINT NOT SET" in n for n in run.notes)
    assert mac_run._APPLY_NOTE.search(out)


def test_qty_and_estimate_details_not_set_are_notes(tmp_path):
    """review r17: a plan quantity that matched no row, and a details page that never loaded, reach the ready event as notes."""
    for i, line in enumerate(("BNN6055 QTY NOT SET Grille Clips", "BNN6055 ESTIMATE DETAILS NOT SET: BNN6055 NOTLOADED estimate details page did not load",
                 "BNN6055 APPLY comment NOT SET Bumper Front", "BNN6055 APPLY comment not checked Bumper Front (the page did not load after Save)",
                 "BNN6055 comment not checked Door Front Hinge (the page did not load after Save)", "BNN6055 REPORT FIELD GUESSED: ddlbLABTYPE (no match)",
                 "BNN6055 CATALOGUE PRICES STILL OFF: [[3, 'Bonnet']]", "BNN6055 CATALOGUE PRICES NOT CHECKED: listprice.mjs gave no result")):
        (tmp_path / str(i)).mkdir()
        run = mac_run.parse("B", "BNN6055", 0, line + "\n", _batch(tmp_path / str(i)))
        assert run.stops == [] and any(line.split()[1] in n for n in run.notes), line
        assert "GUESSED" in line or "CATALOGUE" in line or "Door Front Hinge" in line or mac_run._APPLY_NOTE.search(line)  # Phase A / finish.py lines are not apply notes


def test_what_finish_could_not_do_is_a_note_of_its_own_run(tmp_path):
    """review 2026-12-22: finish.py said these without the plate, so nobody saw them. It runs again on every finish-only run and says
    them afresh, so they are not carried over (a person may have fixed it in between)."""
    for i, line in enumerate(("BNN6055 quantity NOT SET Bumper Clips (setqty did not run)",
                              "BNN6055 comment not checked (the page did not load twice): pair and hinge comments not written, check before submitting",
                              "BNN6055 comment NOT SET Tailgate Hinge LH (it says 'left one', not LH & RH: kept)")):
        (tmp_path / str(i)).mkdir()
        run = mac_run.parse("B", "BNN6055", 0, line + "\n", _batch(tmp_path / str(i)))
        assert run.stops == [] and run.notes == [line] and not mac_run._APPLY_NOTE.search(line), line


def test_prices_that_did_not_land_are_notes_of_the_apply_stage(tmp_path):
    """review 2026-12-22: a misc price or a hand-added row's price that is not on the page after the save reaches the ready event as a
    note, and is carried over to a finish-only run (that run does not type them again)."""
    for i, line in enumerate(('BNN6055 MISC PRICE NOT SET: ["Rust Proof 80.00"]', 'BNN6055 MANUAL PRICE NOT SET: ["Bumper Clips 10.00 (page 0.00)"]')):
        (tmp_path / str(i)).mkdir()
        run = mac_run.parse("B", "BNN6055", 0, line + "\n", _batch(tmp_path / str(i)))
        assert run.stops == [] and any("PRICE NOT SET" in n for n in run.notes), line
        assert mac_run._APPLY_NOTE.search(line)


def test_draft_and_naming_build_failures_are_on_the_timeline_only(tmp_path):
    """The planner makes the plan without the draft and the website has its own naming page: nothing of it is to be checked in Merimen."""
    for i, out in enumerate(("   BNN6055: draft plan failed (exit 1): x\n", "   BNN6055: naming page build failed (exit 1): x\n")):
        (tmp_path / str(i)).mkdir()
        run = mac_run.parse("B", "BNN6055", 0, out, _batch(tmp_path / str(i)))
        assert run.stops == [] and run.notes == [] and run.lines == [out.strip()], out


def test_only_a_note_line_of_the_scripts_starts_with_the_tag(tmp_path):
    """Every row `NOTE …` of a finished case is something to look at: a script prints the tag only for that (labour_table.py, a press in Select
    Parts that was not confirmed twice, prices nobody could put back, a ticked part without a row, and phase_a.py: an uncertain car model, its
    second check, Merimen's warning of an active claim on the car), and then it is counted and carried over like the other notes."""
    line = "NOTE BNN6055 labour added: Remove Door Trim (photo 3 shows it)"
    run = mac_run.parse("B", "BNN6055", 0, line + "\n", _batch(tmp_path))
    assert run.stops == [] and run.notes == [line] and mac_run._APPLY_NOTE.search(line)
    assert mac_phase._note_rows(run.notes, "BNN6055") == [line]
    tools = Path(__file__).resolve().parents[2] / "tools"
    tagged = [f.name for d in ("batch", "step2", "naming-desk", "mrm-bot") for f in sorted((tools / d).iterdir())
              if f.suffix in (".py", ".mjs") and not f.name.startswith("test_")
              for l in f.read_text(encoding="utf-8").splitlines() if re.search(r"""(print|console\.log|return|=>)\s*\(?\s*f?["'`]\s*NOTE """, l)]
    assert tagged == ["phase_a.py"] * 3 + ["apply_plan.py"] * 4


def test_a_photo_name_our_rules_never_use_is_kept_and_noted_never_a_stop(tmp_path):
    """naming.py keeps the name as the user typed it (Merimen has that name). Phase A runs on the photo model's own names, which the user
    is about to change: nothing to say there."""
    line = "BNN6055 3 photos  NEEDS A NAME (banned): #2 General View"
    for i, first in enumerate(("", "1 final names: ")):   # phase_b.py prints the end of naming.py's output on its own line
        (tmp_path / str(i)).mkdir()
        run, calls = _photo_runs(tmp_path / str(i), (0, first + line + "\n" + B_START + _photo_line(3, 3, 0)))
        assert run.ok and run.notes == [first + line] and calls[-1] == "apply_plan.py", run
    a = mac_run.MacRun(phase="A", code=0, plate="BNN6055", case_id="1", ext_id="2", lines=[line], notes=[line])
    o = mac_phase.phase_a(_case(), writes=True, driver=FakeDriver(), base=str(tmp_path / "a"), runner=lambda *x, **k: a)
    assert o.job_state == "done" and o.event == "Phase A done by the batch scripts. 照片命名台 ready."


def test_a_name_typed_in_capitals_with_the_word_stop_is_no_stop(tmp_path):
    for i, line in enumerate(("  BNN6055 #3  model: Lamp  ->  user: HIGH STOP LAMP", "4 BNN6055: new names ['STOP LAMP'] | removed -",
                              "BNN6055 parts with no photo (Space): STOP LAMP")):
        (tmp_path / str(i)).mkdir()
        run = mac_run.parse("B", "BNN6055", 0, line + "\n", _batch(tmp_path / str(i)))
        assert run.ok and not run.notes, line
    for line in (("BNN6055 STOP: Next did not reach the estimate page", "   STOP: BNN6055 not created: x", "BNN6055: STOP no betterment read from Merimen",
                              "BNN6055: no report built (build_report.py said STOP)")):   # what the scripts print
        assert mac_run.parse("B", "BNN6055", 0, line + "\n", str(tmp_path / "0" / "c1")).stops == [line.strip()], line


def test_more_notes_than_rows_keep_the_first_ones_and_say_how_many_more(tmp_path):
    run = mac_run.MacRun(phase="B", code=0, plate="BNN6055", notes=[f"BNN6055: note {i} " + "x" * 420 for i in range(40)], lines=[f"line {i}" for i in range(60)])
    o = mac_phase.phase_b({**_case(), "merimen_caseid": "123", "photos_done_at": "2026-11-30"}, writes=True, driver=FakeDriver(),
                          base=str(tmp_path), runner=lambda *a, **k: run)
    rows = [x for x in o.script_lines if x.startswith("NOTE ")]
    assert len(rows) == mac_phase.NOTE_LINES and rows[0].startswith("NOTE BNN6055: note 0 ") and max(map(len, rows)) == 400
    assert rows[-1] == f"NOTE BNN6055: {40 - mac_phase.NOTE_LINES + 1} more to check: look over the whole estimate in Merimen before submitting"
    assert "40 to check" in o.event and len(o.script_lines) <= store.SCRIPT_ROWS and "line 59" in o.script_lines


def test_the_body_family_table_is_committed_and_names_the_myvi_a_tailgate():
    """review r9: lamp_models.json never reaches the worker; the committed table carries the TCT5203 rule."""
    import json as _j
    root = os.path.join(os.path.dirname(__file__), "..", "..", "typesafe", "photo_train")
    table = _j.load(open(os.path.join(root, "body_families.json")))
    assert table["PERODUA MYVI"] == "tail"
    src = open(os.path.join(root, "predict_case.py")).read()
    assert src.index("\"body_families.json\")") < src.index("\"lamp_models.json\")")   # r10: the committed table is read first
    import sys as _s
    _s.path.insert(0, root)
    try:
        from build_priors import family   # r10: the RC text maps to the table's key (the wiring, not only the value)
        assert table.get(family("PERODUA MYVI - 1500 X (CVT)")) == "tail"
    finally:
        _s.path.remove(root)


def test_a_create_press_with_no_case_id_back_is_marked_at_the_case_r11(tmp_path):
    """review r11: phase_a.py keeps the press in the batch folder (create_next_<P>); the website and the firm's other case of the plate read it
    from the case. Whatever ends the run: a stop, a put-back, a logout, a deploy. Not once the number is known, not for a TEST run."""
    d = FakeDriver()
    d.attempts = 1

    def go(name, run, *, pressed=True, writes=True, case=None):
        def runner(batch, plate, **k):
            if pressed:
                open(os.path.join(batch, "create_next_BNN6055"), "w").close()
            return run
        return mac_phase.phase_a(case or _case(), writes=writes, driver=d, base=str(tmp_path / name), runner=runner)

    run = lambda **k: mac_run.MacRun(phase="A", **{"code": 1, "lines": [], "stops": ["STOP: BNN6055 no case in the worklist after the submit: x"], **k})  # noqa: E731
    assert go("stop", run()).create_pressed is True
    assert go("logout", run(logged_out=True)).create_pressed is True
    assert go("cut", run(code=-15, stops=[])).create_pressed is True
    assert go("none", run(), pressed=False).create_pressed is False
    assert go("made", run(case_id="22549300", ext_id="998877")).create_pressed is False
    assert go("had", run(), case=_case(merimen_caseid="22549300")).create_pressed is False
    assert go("test", run(), writes=False).create_pressed is False
