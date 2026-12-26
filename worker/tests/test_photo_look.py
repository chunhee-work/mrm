"""The second look at the photos beside the planner (playbook 07; Mac round b22c 2026-12-26)."""
import json
import os
import types

from autopilot_worker import mac_run, photo_look
from test_plan_beside_photos import _home, _batch, _planner, _runner  # noqa: F401


def _call(answers):
    seen = []

    def call(argv, **k):
        seen.append((argv[2], k.get("input")))
        return answers[argv[2]]
    return call, seen


def _r(code=0, out=""):
    return types.SimpleNamespace(returncode=code, stdout=out, stderr="")


def test_the_answer_of_the_agent_is_saved_and_it_may_only_read_the_picture_folder(tmp_path):
    call, seen = _call({"ask": _r(out=json.dumps({"task": "look", "dir": "/x/zoom/check_P"})), "save": _r()})
    argv = []

    def cli(cmd, **k):
        argv.append(cmd)
        return _r(out=json.dumps({"result": '{"rear_sensors": 2}', "is_error": False}))
    assert photo_look.look(str(tmp_path), "BNN6055", runner=cli, call=call).startswith("photo check: done")
    assert seen[-1] == ("save", '{"rear_sensors": 2}')
    assert "/x/zoom/check_P" in argv[0] and "Bash" not in argv[0][argv[0].index("--tools") + 1 if "--tools" in argv[0] else 0]


def test_no_sheets_no_agent_run(tmp_path):
    call, _ = _call({"ask": _r(1)})
    assert "could not be made" in photo_look.look(str(tmp_path), "BNN6055", runner=lambda *a, **k: 1 / 0, call=call)


def test_it_runs_beside_the_photo_work_and_is_there_before_the_plan_is_applied(tmp_path):
    b, log = _batch(tmp_path), []

    def looker(batch, plate):
        log.append(("look", 0))
        return "photo check: done"
    run = mac_run.phase_b(b, "BNN6055", planner=_planner(log), looker=looker, runner=_runner(b, log))
    order = [w for w, _ in log]
    assert order.index("look") < order.index("photos done") and "photo check: done" in run.lines


def test_its_trouble_never_stops_the_case(tmp_path):
    b, log = _batch(tmp_path), []

    def bad(batch, plate):
        raise RuntimeError("x")
    run = mac_run.phase_b(b, "BNN6055", planner=_planner(log), looker=bad, runner=_runner(b, log))
    assert "apply_plan.py" in [w for w, _ in log] and "photo check did not run: RuntimeError" in run.lines
