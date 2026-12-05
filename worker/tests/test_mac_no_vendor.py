"""Planner notes reach the case page: no Claude / Anthropic there (owner 2026-12-01)."""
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
    run.lines = [f"== {n} step" for n in range(1, 13)] + ["ABC1: Step 2 plan: ok (agent cost US$0.40)"] + [f"line {i}" for i in range(60)]
    out = mac_phase._lines(run)
    assert len(out) == mac_phase.TIMELINE_LINES and mac_phase.TIMELINE_HEADERS + mac_phase.TIMELINE_LINES <= store.SCRIPT_ROWS
    assert all(f"== {n} step" in out for n in range(1, 13)) and any("Step 2 plan" in l for l in out)
    assert out[-1] == "line 59" and out.index("== 1 step") < out.index("line 59")
