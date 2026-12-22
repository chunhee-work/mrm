"""APPLYALL=1 end to end against a stand-in Merimen (fake_merimen.py): apply_plan.py -> applyall.mjs (Select Parts + Next) ->
rows.mjs -> code prices (manual_prices.py) -> applyall.mjs (details, one Save) -> read-back. Run twice: the second run adds no row
(2026-12-06 WYP5152: saved manual rows were not seen and were added again). Skipped where node's playwright-core or Chromium is missing;
.github/workflows/merimen-forms.yml runs all of it, the slow ones too (review 2026-12-22: no workflow did)."""
import copy
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import fake_merimen  # noqa: E402

PLATE = "TST1234"


def _pw_core():
    for d in (ROOT / "tools/mrm-bot/node_modules/playwright-core", Path("/opt/node-tools/node_modules/playwright-core"),
              Path(os.environ.get("PW_CORE_DIR", "/nonexistent"))):
        if d.is_dir():
            return d
    return None


def _skip(why):
    """Not available here: skipped, but a failure where all of the file was asked for (the workflow would be green over nothing)."""
    (pytest.fail if os.environ.get("FAKE_MERIMEN_SLOW") == "1" else pytest.skip)(why)


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


@pytest.fixture
def env(tmp_path):
    core = _pw_core()
    if not core or not shutil.which("node") or not shutil.which("openssl"):
        _skip("node playwright-core / openssl not available")
    try:
        from playwright import sync_api
    except ImportError:
        _skip("no playwright for Python")
    srv, port = fake_merimen.serve(str(tmp_path))
    cdp = _free_port()
    pw = sync_api.sync_playwright().start()
    args = ["--no-sandbox", "--no-proxy-server", f"--remote-debugging-port={cdp}", "--ignore-certificate-errors",
            f"--host-resolver-rules=MAP www.merimen.com.my:443 127.0.0.1:{port}"]
    b = None
    for exe in (None, os.environ.get("CHROME_BIN"), "/opt/pw-browsers/chromium"):
        try:
            b = pw.chromium.launch(args=args, **({"executable_path": exe} if exe and os.path.exists(exe) else {}))
            break
        except Exception:  # noqa: BLE001
            continue
    if b is None:
        pw.stop(); srv.shutdown(); _skip("no chromium")
    b.new_context().new_page()  # a context for connectOverCDP's contexts()[0]
    home = tmp_path / "home"; bot = home / "mrm-bot"
    (bot / "s2").mkdir(parents=True); (bot / "state").mkdir()
    for f in (ROOT / "tools/mrm-bot").glob("*.mjs"):
        shutil.copy(f, bot / f.name)
    (bot / "chklogin_passive.mjs").write_text("console.log('login OK')\n")
    (bot / "node_modules").mkdir(); os.symlink(core, bot / "node_modules" / "playwright-core")
    for sf in ("session_base.txt", f"session_base_{cdp}.txt"):   # mrm.py: MRM_CDP on another port = its own session file
        (bot / sf).write_text("CFID=1&CFTOKEN=2")
    batch = tmp_path / "batch"; (batch / "report").mkdir(parents=True)
    (batch / "ids.txt").write_text(f"{PLATE} 22322366 999\n")
    (batch / "meta.json").write_text(json.dumps({PLATE: "PERODUA MYVI 1.5 2018"}))
    names = ["Door Front RH", "Front Pillar Outer RH", "Bumper Front Cover", "Door Striker", "Door Regulator Motor"]
    (batch / "report" / f"final_{PLATE}.json").write_text(json.dumps([{"name": n} for n in names]))
    (bot / "s2" / f"cat_{PLATE}.json").write_text(json.dumps({"cat": [[v, l, ""] for v, l in fake_merimen.CAT]}))
    plan = {"CP": [v for v, _ in fake_merimen.CAT], "N": ["Bodyside Section Front RH", "Front Pillar Outer RH", "Door Front RH"], "R": [],
            "CM": ["Electrical (check & diagnose)"],
            "manual": [["10", "Bumper Clips", "1.00", "15", ""], ["100", "Door Striker", "8.80", "1", "Front RH"]],
            "qty": {}, "cmt": {"Door Striker": "Rear RH", "Door Regulator Motor": "Front RH"}}
    (bot / "s2" / f"final_plan_{PLATE}.json").write_text(json.dumps(plan))
    e = {**os.environ, "HOME": str(home), "BATCH_DIR": str(batch), "APPLYALL": "1", "FINISH": "0", "MRM_CDP": f"http://127.0.0.1:{cdp}",
         "LABOUR_TABLE": "off", "PRICE_DATA_DIR": str(tmp_path / "noprices"), "START_GAP": "0.05", "MRM_START_LOCK": str(tmp_path / "start.lock")}
    yield {"env": e, "state": srv.state, "bot": bot}
    b.close(); pw.stop(); srv.shutdown()


def _run(env):
    t0 = time.time()
    r = subprocess.run([sys.executable, str(ROOT / "tools/step2/apply_plan.py"), PLATE], env=env["env"], capture_output=True, text=True,
                       timeout=400, cwd=str(ROOT))
    return r.stdout + r.stderr, time.time() - t0


def test_applyall_two_stages_then_a_second_run_adds_nothing(env):
    out, t1 = _run(env)
    st = env["state"]
    assert "applyall sel" in out and "applyall det" in out, out
    assert f"{PLATE} applyall done in" in out, out
    assert "the old chain" not in out, out
    assert "LABOUR NOT TICKED" in out and "Front Pillar Outer RH" in out  # Merimen takes it off: reported, not a fallback
    rows = {(r["full"], r["kind"]): r for r in st.rows}
    assert ("Bumper Clips", "manual") in rows and rows[("Bumper Clips", "manual")]["price"] in ("10.00", "10")  # owner's fixed price
    assert rows[("Bumper Clips", "manual")]["qty"] == "15"
    assert rows[("Door Striker", "manual")]["price"] == "120.00"  # copy row = its catalogue row's price (code, playbook 08)
    assert rows[("Door Striker", "manual")]["cmt"] == "Front RH" and rows[("Door Striker [FRT & RR Same]", "catalogue")]["cmt"] == "Rear RH"
    assert rows[("Door Regulator Motor [LHF & RHR same]", "catalogue")]["cmt"] == "Rear RH"  # from its bracket
    assert all(r["cond"] for r in st.rows)  # no empty Damage Condition
    assert st.misc["Electrical (check & diagnose)"] == "35.00" and st.misc["Paintwork Materials"] == "500.00"
    fresh = json.load(open(env["bot"] / "state" / f"fresh_{PLATE}.json"))
    assert fresh["total"] == "6,543.21"
    now = json.load(open(env["bot"] / "state" / f"rows_{PLATE}_now.json"))
    assert len(now[0]) == 7 and {r[4] for r in now} == {r["full"] for r in st.rows}  # rows.mjs format (full name, kind, comment)
    n_rows = len(st.rows)
    out2, t2 = _run(env)
    assert len(st.rows) == n_rows, out2  # no manual row added twice
    assert "added 0 of 2" in out2, out2
    print(f"timing: first run {t1:.1f} s, second run {t2:.1f} s")


def test_applyall_delete_takes_only_the_exact_row_next_to_its_bracketed_twin(env):
    st = env["state"]
    st.rows.append({"name": "Door Regulator Motor", "full": "Door Regulator Motor", "kind": "manual", "price": "50.00", "qty": "1",
                    "cond": "A", "cmt": "", "group": "100", "cp": None})
    pf = env["bot"] / "s2" / f"final_plan_{PLATE}.json"
    plan = json.load(open(pf)); plan["delete"] = ["Door Regulator Motor"]; pf.write_text(json.dumps(plan))
    out, _ = _run(env)
    full = {(r["full"], r["kind"]) for r in st.rows}
    assert ("Door Regulator Motor", "manual") not in full, out
    assert ("Door Regulator Motor [LHF & RHR same]", "catalogue") in full, out


@pytest.mark.skipif(os.environ.get("FAKE_MERIMEN_SLOW") != "1", reason="two runs of the old chain, about 1 min: FAKE_MERIMEN_SLOW=1")
def test_old_chain_reads_back_ticks_and_does_not_add_saved_manual_rows_twice(env):
    env["env"]["APPLYALL"] = "0"
    out, _ = _run(env)
    st = env["state"]
    assert "applyall" not in out, out
    # labour Merimen takes off is a note, never a re-tick (only a CP / CM miss re-ticks)
    assert "not ticked after save 1" not in out and "LABOUR NOT TICKED" in out and "STOP" not in out, out
    assert {(r["full"], r["kind"]) for r in st.rows} >= {("Bumper Clips", "manual"), ("Door Striker", "manual")}, out
    n = len(st.rows)
    out2, _ = _run(env)
    assert len(st.rows) == n, out2


@pytest.mark.skipif(os.environ.get("FAKE_MERIMEN_SLOW") != "1", reason="two runs of the old chain, about 1 min: FAKE_MERIMEN_SLOW=1")
def test_the_same_plan_again_on_the_worker_changes_nothing(env):
    """Review 2026-12-22: a case that was put back runs all of Step 2 again with the same plan. What Thatcham ticked by itself, a row a
    person added and a price they typed stay, nothing is added twice, and no line says that something was taken off."""
    env["env"].update(MRM_WORKER="1", MRM_ACCOUNT="TC0607")
    st = env["state"]; st.thatcham = {"CLR": ["Door Front RH"]}
    out, _ = _run(env)
    assert st.sel["CLR"] == {"Door Front RH"} and "STOP" not in out, out
    st.rows.append({"name": "Badge", "full": "Badge", "kind": "manual", "price": "20.00", "qty": "1", "cond": "Broken", "cmt": "by hand", "group": "10", "cp": None})
    next(r for r in st.rows if r["full"] == "Bumper Clips")["price"] = "12.00"
    before = copy.deepcopy((st.sel, st.rows, st.misc))
    out, t = _run(env)
    assert (st.sel, st.rows, st.misc) == before, out
    assert "STOP" not in out and "TAKEN OFF" not in out, out
    print(f"timing: {t:.1f} s")


@pytest.mark.skipif(os.environ.get("FAKE_MERIMEN_SLOW") != "1", reason="two runs of the old chain, about 1 min: FAKE_MERIMEN_SLOW=1")
def test_a_plan_made_again_for_new_photo_names_leaves_the_estimate_as_if_it_had_been_the_first_one(env):
    """Owner 2026-12-22 ("should never stop and ask user"): 完成 taken back, names changed, 完成 again. The worker takes off what only the
    earlier plan needed (tools/step2/replan.py); a tick and a row a person added in between stay."""
    env["env"].update(MRM_WORKER="1", MRM_ACCOUNT="TC0607")
    st, pf = env["state"], env["bot"] / "s2" / f"final_plan_{PLATE}.json"
    out, _ = _run(env)
    assert f"{PLATE} applyall done in" in out, out
    st.rows.append({"name": "Badge", "full": "Badge", "kind": "manual", "price": "20.00", "qty": "1", "cond": "Broken", "cmt": "by hand", "group": "10", "cp": None})
    st.sel["CLR"].add("Front Pillar Outer RH")
    plan = json.load(open(pf))
    plan.update(CP=["100@1", "100@2"], N=["Bodyside Section Front RH"], CM=[], manual=[["100", "Door Striker", "8.80", "1", "Front RH"], ["100", "Door Clip", "", "2", ""]], cmt={})
    pf.write_text(json.dumps(plan))
    out, t = _run(env)
    assert "STOP" not in out and "NOT TAKEN OFF" not in out and "TAKEN OFF (only the earlier photo names needed it): " in out, out
    assert st.sel == {"CP": {"100@1", "100@2"}, "CL": {"Bodyside Section Front RH"}, "CLR": {"Front Pillar Outer RH"}, "CM": set()}, out
    rows = {(r["full"], r["kind"]): r for r in st.rows}
    assert set(rows) == {("Door Front RH", "catalogue"), ("Door Striker [FRT & RR Same]", "catalogue"), ("Door Striker", "manual"), ("Door Clip", "manual"), ("Badge", "manual")}, out
    assert rows[("Door Striker [FRT & RR Same]", "catalogue")]["cmt"] == "" and rows[("Door Striker", "manual")]["cmt"] == "Front RH", out
    assert (rows[("Badge", "manual")]["price"], rows[("Badge", "manual")]["cmt"], rows[("Door Clip", "manual")]["qty"]) == ("20.00", "by hand", "2"), out
    print(f"timing: {t:.1f} s")
