"""Planner notes reach the case page: no Claude / Anthropic there (owner 2026-12-01)."""
from autopilot_worker.mac_run import no_vendor


def test_planner_notes_never_name_the_vendor():
    assert no_vendor("the planning agent (claude) is not installed on the worker host") == "the planning agent is not installed on the worker host"
    for t in ("the Claude Code CLI (claude) is not installed", "Claude usage limit reached", "Anthropic API error 529", "claude code says hi"):
        assert "claude" not in no_vendor(t).lower() and "anthropic" not in no_vendor(t).lower(), no_vendor(t)
    assert no_vendor("plan written (agent cost US$0.42)") == "plan written (agent cost US$0.42)"
