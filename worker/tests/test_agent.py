"""Owner brief 2026-11-30 steps 2 + 6: every Claude Code run on the worker names the model, carries the deny list + guard hook,
never bypasses permissions, and reports its cost."""
import json
import subprocess
import time

import pytest

from autopilot_worker import agent, agent_guard


def test_cmd_names_the_model_settings_and_acceptedits(monkeypatch):
    monkeypatch.delenv("WORKER_AGENT_MODEL", raising=False)
    monkeypatch.setenv("WORKER_AGENT_EFFORT", "high")
    c = agent.cmd("do it", tools="Read", add_dirs=("/b",))
    assert c[c.index("--model") + 1] == "claude-opus-5-5" and c[c.index("--effort") + 1] == "high"
    assert c[c.index("--permission-mode") + 1] == "acceptEdits" and "bypassPermissions" not in c
    assert c[c.index("--add-dir") + 1] == "/b" and c[c.index("--output-format") + 1] == "json"
    assert c[c.index("--setting-sources") + 1] == "project" and "--strict-mcp-config" in c  # no ~/.claude, no MCP (egm r18)
    s = json.load(open(c[c.index("--settings") + 1]))
    assert "Read(**/session_base.txt)" in s["permissions"]["deny"] and "Bash(*dsp_docmanage*)" in s["permissions"]["deny"]
    assert "agent_guard.py" in s["hooks"]["PreToolUse"][0]["hooks"][0]["command"]


def test_tools_a_run_does_not_name_are_taken_away_not_just_left_unapproved(monkeypatch, tmp_path):
    """egm r17: --allowedTools only pre-approves; a tool left out of it is still there unless --disallowedTools removes it."""
    from autopilot_worker import mac_plan
    monkeypatch.setenv("RULES_DIR", str(tmp_path))
    odo = agent.cmd("read", tools="Read")
    gone = odo[odo.index("--disallowedTools") + 1].split(",")
    assert {"Bash", "Write", "Edit", "WebFetch", "WebSearch", "Task", "Glob"} <= set(gone) and "Read" not in gone
    plan = agent.cmd("plan", tools=mac_plan.tools(), writes=True)
    gone = plan[plan.index("--disallowedTools") + 1].split(",")
    assert {"Bash", "Write", "Edit", "Read", "WebSearch"}.isdisjoint(gone) and {"WebFetch", "NotebookEdit", "Task"} <= set(gone)


def test_json_result_gives_text_and_cost():
    r = agent.parse(0, json.dumps({"result": "12 parts, no flags", "total_cost_usd": 0.84, "is_error": False}))
    assert (r.code, r.text, r.cost_usd) == (0, "12 parts, no flags", 0.84) and agent.cost_note(r) == " (agent cost US$0.84)"
    assert agent.parse(0, json.dumps({"result": "usage limit", "is_error": True})).code == 1
    assert agent.parse(1, "Not logged in", "").text == "Not logged in"


def test_missing_cli_and_timeout_are_plain_reasons():
    def gone(*a, **k):
        raise FileNotFoundError

    def slow(cmd, **k):
        raise subprocess.TimeoutExpired(cmd, 1)
    assert agent.run("x", tools="Read", runner=gone).code == 127
    assert agent.run("x", tools="Read", runner=slow).code == 124


def test_guard_blocks_sessions_keys_logins_and_logout_urls():
    for c in ["cat ~/mrm-bot/session_base.txt", "node relogin.mjs", "cd ~/mrm-bot && node login.mjs", "printenv", "env | grep A",
              "echo $ANTHROPIC_API_KEY", "echo ${MERIMEN_CRED_KEY}", "cat .env", "cat /proc/1/environ",
              "curl 'https://x/dsp_docmanage.cfm?id=1'", "node -e \"console.log(cookies)\""]:
        assert agent_guard.why(c), c
    for c in ["python3 tools/price_lookup.py 'Bumper Rear Cover'", "ls ~/mrm-bot/s2", "node rows.mjs 123", "git -C /opt/mrm-rules log -1",
              "python3 tools/batch/phase_a.py B NCH5773"]:
        assert agent_guard.why(c) is None, c


def test_guard_hook_exit_codes(tmp_path):
    import sys
    run = lambda c: subprocess.run([sys.executable, agent.GUARD], input=json.dumps({"tool_input": {"command": c}}), capture_output=True, text=True)  # noqa: E731
    r = run("cat session_base.txt")
    assert r.returncode == 2 and "Blocked on the worker" in r.stderr
    assert run("ls").returncode == 0


def test_agent_gets_no_worker_keys_and_cannot_edit_the_rules(monkeypatch, tmp_path):
    e = agent.agent_env({"PATH": "/bin", "HOME": "/h", "ANTHROPIC_API_KEY": "a", "MERIMEN_CRED_KEY": "m", "DATABASE_URL": "d",
                         "PGPASSWORD": "p", "BLOB_READ_WRITE_TOKEN": "b", "RESEND_API_KEY": "r", "GH_TOKEN": "g", "WORKER_AGENT_MODEL": "x"})
    assert set(e) == {"PATH", "HOME", "ANTHROPIC_API_KEY", "WORKER_AGENT_MODEL", "CLAUDE_CODE_SKIP_PROMPT_HISTORY"}
    seen = {}

    def runner(cmd, **k):
        seen.update(k)
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": "ok"}), "")
    monkeypatch.setenv("MERIMEN_CRED_KEY", "m")
    agent.run("x", tools="Read", runner=runner)
    assert "MERIMEN_CRED_KEY" not in seen["env"]
    # review 2026-12-22: no transcript of the run stays in ~/.claude (it holds the case data the run read)
    assert seen["env"]["CLAUDE_CODE_SKIP_PROMPT_HISTORY"] == "1"
    d = agent.deny(str(tmp_path))
    assert f"Write(/{tmp_path}/**)" in d and f"Edit(/{tmp_path}/**)" in d and any(x.endswith("/mrm-bot/*.mjs)") for x in d)


def test_batch_scripts_get_no_worker_only_keys():
    from autopilot_worker import mac_run

    e = mac_run.script_env({"PATH": "/bin", "TYPESAFE_API_KEY": "t", "MERIMEN_CRED_KEY": "m", "DATABASE_URL": "d", "PGHOST": "h",
                            "BLOB_READ_WRITE_TOKEN": "b", "RESEND_API_KEY": "r", "ANTHROPIC_API_KEY": "a"})
    assert set(e) == {"PATH", "TYPESAFE_API_KEY", "ANTHROPIC_API_KEY"}


def test_planner_writes_only_its_plan_folder_and_the_batch():
    from autopilot_worker import mac_plan

    assert "Write" not in mac_plan.tools().split(",") and "Edit" not in mac_plan.tools().split(",")


def test_secret_stores_outside_the_working_folder_are_denied_by_absolute_path(monkeypatch):
    """egm r4: a rule without // or ~/ only covers the agent's working folder (the rules checkout)."""
    monkeypatch.setenv("WORKER_STATE", "/var/lib/aw")
    d = agent.deny("/opt/mrm-rules")
    for rule in ("Read(~/mrm-bot/session_*.txt)", "Read(//**/session_base.txt)", "Read(//**/Cookies)", "Read(//**/Login Data)",
                 "Read(//workspace/apc/tools/start-worker.sh)", "Read(//etc/mrm-worker.env)", "Read(~/.ssh/**)",
                 "Read(~/.claude/.credentials.json)", "Read(~/.config/gh/**)", "Read(//var/lib/aw/**)", "Read(//proc/**)", "Read(//System/Volumes/**)"):
        assert rule in d, rule


def test_no_file_command_can_copy_over_the_allowed_script():
    """egm r6: acceptEdits runs some file-system commands without asking; deny rules win over it."""
    d = agent.deny("/opt/mrm-rules")
    for rule in ("Read(~/.*)", "Read(~/.*/**)", "Read(//**/.env.*)", "Bash(cp *)", "Bash(mv *)", "Bash(ln *)", "Bash(tee *)", "Bash(sed *)", "Bash(install *)", "Bash(rsync *)"):
        assert rule in d, rule


def test_only_overload_and_server_errors_are_retried_and_only_credit_answers_raise_the_mail():
    assert agent._RETRY.search("API Error: 529 overloaded") and agent._RETRY.search("rate limit exceeded")
    assert not agent._RETRY.search("API Error: 400 bad request")
    assert agent._BILLING.search("Credit balance is too low") and agent._BILLING.search("Claude usage limit reached")
    assert not agent._BILLING.search("the quota field in the billing form")


def test_an_agent_run_is_in_its_own_group_and_ends_with_a_worker_stop(monkeypatch):
    """egm r5: the planner is tracked like the batch scripts, so a stop (KillMode=process) never leaves it writing the plan."""
    import sys
    import threading

    from autopilot_worker import mac_run

    monkeypatch.setattr(mac_run, "STOPPING", False)
    got = {}
    t = threading.Thread(target=lambda: got.update(r=agent._spawn([sys.executable, "-c", "import time; time.sleep(30)"], timeout=60)))
    t.start()
    for _ in range(100):
        if mac_run.RUNNING:
            break
        time.sleep(0.05)
    assert len(mac_run.RUNNING) == 1
    mac_run.stop_scripts()
    t.join(10)
    assert not t.is_alive() and got["r"].returncode != 0 and not mac_run.RUNNING
    assert agent._spawn([sys.executable, "-c", "print(1)"]).returncode == 1  # stopping: nothing new starts
    monkeypatch.setattr(mac_run, "STOPPING", False)
    with pytest.raises(subprocess.TimeoutExpired):
        agent._spawn([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.5)
    assert agent._spawn([sys.executable, "-c", "print('ok')"]).stdout.strip() == "ok"


def test_the_planner_and_the_odometer_read_go_through_the_tracked_spawn(monkeypatch, tmp_path):
    """egm r6: callers default to agent._spawn (own group, ended by a worker stop), never a bare subprocess.run."""
    from autopilot_worker import mac_phase, mac_plan

    seen = []

    def spawn(argv, **k):
        seen.append(argv[0])
        return subprocess.CompletedProcess(argv, 0, json.dumps({"result": "0"}), "")
    monkeypatch.setattr(agent, "_spawn", spawn)
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path))
    mac_plan.plan(str(tmp_path), "ABC1", test=True)
    assert len(seen) == 1
    from autopilot_worker import jev_colour

    monkeypatch.setattr(jev_colour, "pick_photos", lambda desk: (None, {"blob_path": "odo-test-key"}))
    mac_phase._odo_by_claude({"id": "c9", "desk": []}, lambda key: b"x")
    assert len(seen) == 2


def test_every_try_and_a_failed_plan_keep_their_cost(tmp_path, monkeypatch):
    """egm r12: a try retried after an overload was billed, and so was a run that wrote no plan; both go on the timeline."""
    import json as _json
    from types import SimpleNamespace

    from autopilot_worker import mac_plan

    answers = [SimpleNamespace(returncode=1, stdout=_json.dumps({"result": "API Error: 529 overloaded", "is_error": True,
                                                                 "total_cost_usd": 0.25}), stderr=""),
               SimpleNamespace(returncode=0, stdout=_json.dumps({"result": "done", "total_cost_usd": 1.5}), stderr="")]
    res = agent.run("t", tools="Read", runner=lambda *a, **k: answers.pop(0), sleep=lambda s: None)
    assert res.code == 0 and res.cost_usd == 1.75
    monkeypatch.setattr(mac_plan, "MRM_BOT", str(tmp_path))
    ok, note = mac_plan.plan(str(tmp_path / "B"), "P1", out=str(tmp_path / "s2" / "p.json"), text="t",
                             runner=lambda *a, **k: SimpleNamespace(returncode=0, stdout=_json.dumps({"result": "x", "total_cost_usd": 2.0}), stderr=""))
    assert not ok and "wrote no final plan" in note and "US$2.00" in note
