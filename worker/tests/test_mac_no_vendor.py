"""Planner notes reach the case page: no Claude / Anthropic there (owner 2026-12-01)."""
import pytest

from autopilot_worker.mac_run import no_vendor


def test_planner_notes_never_name_the_vendor():
    assert no_vendor("the planning agent (claude) is not installed on the worker host") == "the planning agent is not installed on the worker host"
    for t in ("the Claude Code CLI (claude) is not installed", "Claude usage limit reached", "Anthropic API error 529", "claude code says hi"):
        assert "claude" not in no_vendor(t).lower() and "anthropic" not in no_vendor(t).lower(), no_vendor(t)
    assert no_vendor("plan written (agent cost US$0.42)") == "plan written (agent cost US$0.42)"


def test_script_lines_on_the_timeline_never_name_the_vendor():
    """egm-mac r8: phase_a.py's car-model row says "(reason: Claude fills)"; the case timeline must not."""
    from autopilot_worker import mac_phase, mac_run

    run = mac_run.MacRun("A", 0, "ABC1")
    run.lines = ["| ABC1 | Myvi | (reason: Claude fills) |", "ABC1 ok"]
    assert all("Claude" not in l for l in mac_phase._lines(run))


def test_stop_events_never_name_the_vendor():
    """egm-mac r9: a script STOP or crash line becomes the case's own line (the stopped-case popup)."""
    from autopilot_worker import mac_phase
    from autopilot_worker.pipeline import Outcome

    o = mac_phase._with_odo({"id": "c1"}, Outcome("failed", event="Phase A stopped. ABC1: Claude crashed: Anthropic API error"))
    assert "claude" not in o.event.lower() and "anthropic" not in o.event.lower()


def test_the_timeline_keeps_step_headers_the_planner_line_and_the_newest_lines():
    """egm-mac r9: the run's newest lines (final checks) and its step headers both reach the timeline, inside store.SCRIPT_ROWS."""
    from autopilot_worker import mac_phase, mac_run, store

    run = mac_run.MacRun("B", 0, "ABC1")
    labour = ['ABC1 LABOUR NOT TICKED (Merimen took it off, check): ["N Bonnet"]', 'ABC1 planned but not on the page: ["R Bonnet"]']   # kept in the case's record
    run.lines = [f"== {n} step" for n in range(1, 13)] + ["ABC1: Step 2 plan: ok (agent cost US$0.40)"] + labour + [f"line {i}" for i in range(60)]
    out = mac_phase._lines(run)
    assert all(l in out for l in labour)
    assert len(out) == mac_phase.TIMELINE_LINES and mac_phase.TIMELINE_HEADERS + mac_phase.TIMELINE_LINES <= store.SCRIPT_ROWS
    assert all(f"== {n} step" in out for n in range(1, 13)) and any("Step 2 plan" in l for l in out)
    assert out[-1] == "line 59" and out.index("== 1 step") < out.index("line 59")


def test_an_alert_to_an_org_owner_never_names_the_vendor(monkeypatch):
    """egm-mac r12: with WORKER_ALERT_EMAIL unset the host-wide mails go to a firm's owner, who must not read "Claude"."""
    from autopilot_worker import alerts

    got = []

    class Cfg:
        mailer = staticmethod(lambda to, subj, body: got.append((to, subj, body)))
    assert alerts._send(Cfg, lambda: "o@x.invalid", "Claude credit", "top up the Anthropic account")
    assert "claude" not in (got[0][1] + got[0][2]).lower() and "anthropic" not in got[0][2].lower()
    assert alerts._send(Cfg, "ops@x.invalid", "Claude credit", "Anthropic")  # the operator's own address keeps the real words
    assert got[1][1] == "Claude credit"



@pytest.mark.real_catalogue
def test_phase_a_without_a_fresh_catalogue_runs_again_then_stops(tmp_path, monkeypatch):
    import os
    import time as _t

    from autopilot_worker import mac_phase, mac_plan, mac_run
    from autopilot_worker.jobs import MAX_TRIES
    from test_mac_run import FakeDriver, _case

    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path))
    batch = tmp_path / "b"
    (batch / "report").mkdir(parents=True)
    (tmp_path / "s2").mkdir()
    final = batch / "report" / "final_XX1.json"
    final.write_text("{}")
    monkeypatch.delenv("SPEC", raising=False)
    why = lambda *left: mac_phase._no_catalogue(str(batch), "XX1", left)  # noqa: E731
    assert why() == "XX1: Step 2 catalogue not written by phase_a.py (step 12)"
    # a report Merimen did not save leaves no catalogue: that is the reason the case shows
    assert why("XX1: the Adjuster Report was not saved (Merimen said: x): check this in Merimen before submitting") == "XX1: the Adjuster Report was not saved (Merimen said: x)"
    final.unlink()
    assert why() == "XX1: phase_a.py wrote no final photo names (step 9)"
    final.write_text("{}")
    cat = tmp_path / "s2" / "cat_XX1.json"
    cat.write_text("{}")
    old = _t.time() - 3600
    os.utime(cat, (old, old))  # an older catalogue (an earlier case of the plate) is not this run's
    assert why()
    os.utime(cat, None)
    assert why() is None
    cat.unlink()
    monkeypatch.setenv("SPEC", "0")
    assert why() is None
    monkeypatch.delenv("SPEC")

    d = FakeDriver()
    for d.attempts, state in ((1, "requeue"), (MAX_TRIES, "failed")):
        o = mac_phase.phase_a(_case(), writes=True, driver=d, base=str(tmp_path / "w"),
                              runner=lambda *a, **k: mac_run.MacRun(phase="A", code=0, plate="BNN6055", lines=[f"== {n} step" for n in range(1, 13)]))
        assert o.job_state == state and "wrote no final photo names" in o.event
        assert len([x for x in o.script_lines if x.startswith("== ")]) == (12 if d.attempts == 1 else mac_phase.AGAIN_LINES)
    assert o.event.startswith("Phase A stopped on our side")


def test_create_data_gaps_wait_for_their_document_and_a_jev_outage_is_put_back(monkeypatch):
    from autopilot_worker import mac_phase, mac_run
    from autopilot_worker.create_spec import SpecError
    from autopilot_worker.jobs import MAX_TRIES

    case = {"plate": "XX1", "case_data": {}}
    for code, doc in (("client_insurance", "claimant insurance policy"), ("liberty_branch", "police report (accident place)")):
        o = mac_phase._spec_stop(SpecError(code, ""), case, "A")
        assert o.case_status == "pending_doc" and o.pending_doc == doc
    assert mac_phase._spec_stop(SpecError("insurer_unknown", ""), case, "A").case_status == "pending_doc"

    class D:
        attempts = 1

    assert mac_phase._spec_stop(SpecError("colour_unknown", ""), case, "A", D()).job_state == "requeue"
    D.attempts = MAX_TRIES
    o = mac_phase._spec_stop(SpecError("colour_unknown", ""), case, "A", D())
    assert o.job_state == "failed" and "photo reader gave no answer" in o.event and "press" not in o.event  # nothing to do for the user
    monkeypatch.setattr(mac_run, "STOPPING", True)   # the worker is restarted and ended the reader: put back without a try, also on the last one
    o = mac_phase._spec_stop(SpecError("colour_unknown", ""), case, "A", D())
    assert o == mac_phase._restart_outcome("A") and o.job_state == "requeue" and "colour" not in o.event


def test_the_guesses_reach_the_timeline_within_its_rows(tmp_path):
    import json

    from autopilot_worker import mac_phase

    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "XX1.json").write_text(json.dumps({"notes": [f"insured city {i} (from the postcode)" for i in range(9)] + ["Claude read the colour: SILVER (0.6)"]}))
    g = mac_phase._guesses(str(tmp_path), "XX1")
    # the colour guess comes first even when it was the last note, with no vendor word; the rest is counted, not dropped silently
    assert len(g) == mac_phase.GUESS_LINES and g[0].startswith("Guessed: ") and "colour" in g[0] and "claude" not in g[0].lower()
    assert g[-1] == "Guessed: 5 more, in the case data"
    assert mac_phase._guesses(str(tmp_path), "NOPE") == []


def test_missing_data_waits_for_its_document_on_the_mac_path():
    from autopilot_worker import mac_phase
    from autopilot_worker.create_spec import SpecError

    o = mac_phase._spec_stop(SpecError("missing_data", "chassis"), {"plate": "XX1", "case_data": {}}, "A")
    assert o.case_status == "pending_doc" and o.pending_doc == "RC"


def test_a_data_stop_names_the_user_only_for_what_the_user_can_give():
    """Owner 2026-12-22: the Manager / Adjuster names and the workshop are the firm's; anything else in the data is ours to fix, and the
    case says so at the first try, because another try reads the same data."""
    from autopilot_worker import mac_phase
    from autopilot_worker.create_spec import SpecError

    class D:
        attempts = 1

    for code, detail in (("profile_incomplete", "manager"), ("workshop_missing", "")):
        o = mac_phase._spec_stop(SpecError(code, detail), {"plate": "XX1", "case_data": {}}, "A", D())
        assert (o.job_state, o.case_status, o.error) == ("failed", "waiting_user", code) and o.event.startswith(f"Phase A stopped. {code}")
    for code, detail, said in (("plate_unusable", "XX 1/2", "The plate 'XX 1/2' has characters other than letters and digits"), ("no_case", "", "no_case"),
                               ("missing_data", "a field no document has", "missing_data (a field no document has)")):
        o = mac_phase._spec_stop(SpecError(code, detail), {"plate": "XX1", "case_data": {}}, "A", D())
        assert (o.job_state, o.case_status, o.error) == ("failed", "waiting_user", code) and o.event.startswith(f"Phase A stopped on our side. {said}")
