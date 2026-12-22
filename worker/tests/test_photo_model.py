import json
import os

import pytest

from autopilot_worker.photos import (ModelError, Prediction, apply_name_rules, parse_predict_stdout, predict_timeout,
                                     resolve_production)

IDENT = lambda n: None if n == "General View" else n  # noqa: E731  a stand-in for name_map.final (None = banned)


def P(*top, conf=0.8):
    return Prediction("f.jpg", top[0], conf, tuple(top[1:3]), tuple(top))


def test_parse_keeps_every_name():
    out = parse_predict_stdout('{"file": "a.jpg", "top": [["Bonnet", 0.7], ["Fender LH", 0.2], ["Front Bumper", 0.1]], "conf": 0.7}')
    assert out[0].top == ("Bonnet", "Fender LH", "Front Bumper") and out[0].model_name == "Bonnet"


def test_banned_name_falls_to_next_guess():
    r = apply_name_rules([P("General View", "Front View", "Bonnet")], "PERODUA MYVI 1.3", IDENT)[0]
    assert r.model_name == "Front View" and r.alts == ("Bonnet",)


def test_perodua_never_front_panel_assembly():
    r = apply_name_rules([P("Front Panel Assembly", "Front Panel Upper", "Bonnet")], "PERODUA MYVI 1.3", IDENT)[0]
    assert r.model_name == "Front Panel Upper" and r.confidence == 0.3


def test_other_make_fender_inner_is_front_panel_assembly():
    r = apply_name_rules([P("Fender Inner RH", "Headlamp RH")], "HONDA HR-V 1.8L E", IDENT)[0]
    assert r.model_name == "Front Panel Assembly"
    assert apply_name_rules([P("Fender Inner RH")], "PERODUA BEZZA", IDENT)[0].model_name == "Fender Inner RH"


def test_viva_has_no_quarter_liner():
    r = apply_name_rules([P("Quarter Liner LH", "Rear Bumper")], "PERODUA VIVA 1000 EZ", IDENT)[0]
    assert r.model_name == "Rear Bumper"


def test_logo_badge_gets_the_brand():
    assert apply_name_rules([P("Grille Badge (LOGO)")], "proton saga", IDENT)[0].model_name == "Grille Badge (PROTON)"


def test_resolve_production_points_at_model_dir(tmp_path):
    d = tmp_path / "production"
    d.mkdir()
    (d / "production.json").write_text(json.dumps({"groups": [{"stage1": "models/a.pt", "seq": ["models/b.pt"]}]}))
    with pytest.raises(ModelError):
        resolve_production(str(tmp_path))  # weights not there yet
    (d / "a.pt").write_bytes(b"x")
    (d / "b.pt").write_bytes(b"x")
    cfg = json.load(open(resolve_production(str(tmp_path))))
    assert cfg["groups"][0]["stage1"] == os.path.join(str(d), "a.pt") and cfg["groups"][0]["seq"] == [os.path.join(str(d), "b.pt")]


def test_timeout_grows_with_photos():
    assert predict_timeout(10) == 600 and predict_timeout(150) == 1500


def test_real_name_rules_load_without_official_names():
    # official_names.txt is gitignored, so the worker image does not have it; the real rules must still load
    from autopilot_worker.photos import load_rules
    final, nr = load_rules()
    assert final.__name__ == "final" and nr.apply_case
    r = apply_name_rules([P("Grille Badge (LOGO)")], "PERODUA MYVI 1.3")[0]
    assert r.model_name == "Grille Badge (PERODUA)"


def test_rules_missing_fails_the_job(monkeypatch):
    import autopilot_worker.photos as ph
    monkeypatch.setattr(ph, "_PT", "/nonexistent")
    monkeypatch.setattr(ph, "_RULES", None)
    monkeypatch.setitem(__import__("sys").modules, "name_rules", None)  # import name_rules -> ImportError
    with pytest.raises(ModelError, match="name rules missing"):
        ph.apply_name_rules([P("Bonnet")], "PROTON SAGA", IDENT)


def test_rear_lamp_inner_makes_plain_rear_lamp_outer():
    out = apply_name_rules([P("Rear Lamp Inner LH"), P("Rear Lamp RH")], "TOYOTA VIOS", IDENT)
    assert [o.model_name for o in out] == ["Rear Lamp Inner LH", "Rear Lamp Outer RH"] and out[1].confidence == 0.59


def test_swap_also_when_vehicle_unknown():
    # same as naming.py build: only a car known to be a Perodua keeps Fender Inner
    assert apply_name_rules([P("Fender Inner LH")], "", IDENT)[0].model_name == "Front Panel Assembly"


def _prod(tmp_path):
    d = tmp_path / "production"
    d.mkdir()
    (d / "production.json").write_text(json.dumps({"groups": [{"stage1": "models/a.pt", "seq": []}]}))
    (d / "a.pt").write_bytes(b"x")


def test_resolve_production_safe_with_threads(tmp_path):
    import threading
    _prod(tmp_path)
    errs = []

    def run():
        for _ in range(200):
            try:
                json.load(open(resolve_production(str(tmp_path))))
            except Exception as e:  # noqa: BLE001
                errs.append(e)
    ts = [threading.Thread(target=run) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs and not [f for f in os.listdir(tmp_path / "production") if f.endswith(".tmp")]


def test_broken_production_json_is_model_missing(tmp_path):
    d = tmp_path / "production"
    d.mkdir()
    (d / "production.json").write_text("{not json")
    with pytest.raises(ModelError, match="model missing"):
        resolve_production(str(tmp_path))


def test_revision_change_downloads_again(tmp_path, monkeypatch):
    import sys
    import types
    from autopilot_worker.photos import ensure_weights
    _prod(tmp_path)
    calls = []
    hub = types.SimpleNamespace(snapshot_download=lambda **kw: calls.append(kw["revision"]))
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    ensure_weights(str(tmp_path), "o/r", "tok")             # files there, no revision pinned: no download
    assert calls == []
    ensure_weights(str(tmp_path), "o/r", "tok", "abc123")   # pinned and the folder is not at it: download once
    ensure_weights(str(tmp_path), "o/r", "tok", "abc123")
    assert calls == ["abc123"]


def test_predict_env_has_no_secrets():
    from autopilot_worker.photos import predict_env
    env = predict_env({"PATH": "/bin", "HF_TOKEN": "x", "DATABASE_URL": "y", "MERIMEN_CRED_KEY": "z", "DINOV2_HUB": "/opt/h"},
                      {"PROD": "1", "VEHICLE": "PROTON SAGA"})
    assert env == {"PATH": "/bin", "DINOV2_HUB": "/opt/h", "PROD": "1", "VEHICLE": "PROTON SAGA"}


def test_predict_slot_one_at_a_time(tmp_path):
    import threading
    import time
    from autopilot_worker.photos import predict_slot
    inside, most = [0], [0]

    def run():
        with predict_slot(str(tmp_path)):
            inside[0] += 1
            most[0] = max(most[0], inside[0])
            time.sleep(0.02)
            inside[0] -= 1
    ts = [threading.Thread(target=run) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert most[0] == 1


def test_vehicle_with_spaces_is_still_a_perodua():
    assert apply_name_rules([P("Fender Inner LH")], "  PERODUA BEZZA", IDENT)[0].model_name == "Fender Inner LH"


# ---- the namer as the worker runs it (__main__._namer_factory), with subprocess and the download faked

def _namer(tmp_path, monkeypatch, run=None, token="tok"):
    import subprocess
    from autopilot_worker import __main__ as m
    from autopilot_worker.config import Config
    _prod(tmp_path)
    cfg = Config.from_env({"WORKER_STATE": str(tmp_path / "state"), "PHOTO_MODEL_DIR": str(tmp_path), "HF_TOKEN": token,
                           "DATABASE_URL": "postgres://secret"})
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(kw)
        if run:
            return run(cmd, **kw)
        return subprocess.CompletedProcess(cmd, 0, '{"file": "1-a.jpg", "top": [["Grille Badge (LOGO)", 0.9]], "conf": 0.9}\n', "")
    monkeypatch.setattr(m.subprocess, "run", fake_run)
    monkeypatch.setenv("HF_TOKEN", "tok")
    monkeypatch.setenv("DATABASE_URL", "postgres://secret")
    return m._namer_factory(cfg), seen


def test_namer_names_with_rules_and_no_secrets(tmp_path, monkeypatch):
    namer, seen = _namer(tmp_path, monkeypatch)
    rows = namer([{"id": 7, "local": "/x/1-a.jpg"}], "PROTON SAGA")
    assert rows[0]["model_name"] == "Grille Badge (PROTON)" and not rows[0]["failed"]
    assert "HF_TOKEN" not in seen["env"] and "DATABASE_URL" not in seen["env"] and seen["env"]["VEHICLE"] == "PROTON SAGA"
    assert seen["timeout"] == 600


def test_namer_timeout_is_model_error(tmp_path, monkeypatch):
    import subprocess

    def boom(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    namer, _ = _namer(tmp_path, monkeypatch, run=boom)
    with pytest.raises(ModelError, match="predict timed out"):
        namer([{"id": 1, "local": "/x/1-a.jpg"}], "PROTON SAGA")


def test_namer_crash_is_predict_failed(tmp_path, monkeypatch):
    import subprocess
    namer, _ = _namer(tmp_path, monkeypatch, run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "Traceback"))
    with pytest.raises(ModelError, match="predict failed"):
        namer([{"id": 1, "local": "/x/1-a.jpg"}], "PROTON SAGA")


def test_first_download_then_resolve(tmp_path, monkeypatch):
    import sys
    import types
    from autopilot_worker.photos import ensure_weights

    def dl(**kw):
        d = os.path.join(kw["local_dir"], "production")
        os.makedirs(d, exist_ok=True)
        json.dump({"groups": [{"stage1": "models/a.pt", "seq": []}]}, open(os.path.join(d, "production.json"), "w"))
        open(os.path.join(d, "a.pt"), "wb").write(b"x")
    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(snapshot_download=dl))
    out = ensure_weights(str(tmp_path), "o/r", "tok")
    assert json.load(open(out))["groups"][0]["stage1"] == os.path.join(str(tmp_path), "production", "a.pt")


def test_no_token_no_files_is_model_missing(tmp_path):
    from autopilot_worker.photos import ensure_weights
    with pytest.raises(ModelError, match="model missing"):
        ensure_weights(str(tmp_path), "o/r", "")


def test_download_error_hides_the_token(tmp_path, monkeypatch):
    import sys
    import types
    from autopilot_worker.photos import ensure_weights

    def dl(**kw):
        raise RuntimeError(f"401 for token {kw['token']}")
    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(snapshot_download=dl))
    with pytest.raises(ModelError) as e:
        ensure_weights(str(tmp_path), "o/r", "hf_SECRET")
    assert str(e.value) == "model download failed" and e.value.__cause__ is None and e.value.__suppress_context__


def test_new_revision_without_token_is_model_missing(tmp_path, monkeypatch):
    import sys
    import types
    from autopilot_worker.photos import ensure_weights
    _prod(tmp_path)
    calls = []
    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(snapshot_download=lambda **kw: calls.append(1)))
    with pytest.raises(ModelError, match="model missing"):
        ensure_weights(str(tmp_path), "o/r", "", "newsha")
    assert calls == []


def test_empty_groups_is_model_missing(tmp_path):
    d = tmp_path / "production"
    d.mkdir()
    (d / "production.json").write_text(json.dumps({"groups": []}))
    with pytest.raises(ModelError, match="model missing"):
        resolve_production(str(tmp_path))


def test_namer_garbled_output_is_predict_failed(tmp_path, monkeypatch):
    import subprocess
    namer, _ = _namer(tmp_path, monkeypatch, run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "{not json\n", ""))
    with pytest.raises(ModelError, match="predict failed"):
        namer([{"id": 1, "local": "/x/1-a.jpg"}], "PROTON SAGA")


def test_load_rules_leaves_sys_path_alone():
    import sys
    from autopilot_worker.photos import load_rules
    before = list(sys.path)
    load_rules()
    assert sys.path == before


def test_case_vehicle_is_the_registration_card_as_the_mac_writes_it():
    from autopilot_worker.pipeline import case_vehicle
    assert case_vehicle({"car_model": " PROTON SAGA "}) == "PROTON SAGA"
    assert case_vehicle({"car_model": None, "case_data": {"client_vehicle": {"model": "PERODUA MYVI"}}}) == "PERODUA MYVI"
    assert case_vehicle({}) == ""
    # owner 2026-12-01 (DCD4004): the reader writes "PERODUA / MYVI ...", the Mac passes "PERODUA MYVI ..."
    dcd = {"car_model": "PERODUA / MYVI 1.5 SE (MANUAL)", "case_data": {"client_vehicle": {"model": "PERODUA / MYVI 1.5 SE (MANUAL)"}}}
    assert case_vehicle(dcd) == "PERODUA MYVI 1.5 SE (MANUAL)"
    # the case's car model first (a correction wins), the registration card's only when the case has none ("OTHER" counts as none)
    assert case_vehicle({"car_model": "PROTON SAGA", "case_data": {"client_vehicle": {"model": "PERODUA / MYVI"}}}) == "PROTON SAGA"
    assert case_vehicle({"car_model": "OTHER", "case_data": {"client_vehicle": {"model": "HONDA / CITY 1.5"}}}) == "HONDA CITY 1.5"
    assert case_vehicle({"car_model": "TOYOTA / VIOS", "case_data": {"client_vehicle": {"model": ""}}}) == "TOYOTA VIOS"


def test_names_for_photos_writes_only_photos_the_model_has_not_named_and_marks_the_opening():
    from autopilot_worker.photos import names_for_photos
    preds = [Prediction(f"{i}-{i}.jpg", n, 0.7, (), (n,)) for i, n in
             [(1, "Front View Left"), (2, "Front View Right"), (3, "Bonnet"), (9, "Front View Right")]]
    photos = [{"id": 1, "local": "/x/1-1.jpg", "orig_n": 1, "needs": True}, {"id": 2, "local": "/x/2-2.jpg", "orig_n": 2, "needs": False},
              {"id": 3, "local": "/x/3-3.jpg", "orig_n": 3, "needs": True}, {"id": 9, "local": "/x/9-9.jpg", "orig_n": 9, "needs": True}]
    rows = names_for_photos(photos, preds, "a" * 40)
    assert [r["id"] for r in rows] == [1, 3, 9]  # photo 2 already has this model's name
    by = {r["id"]: r for r in rows}
    # the corner view keeps the MODEL's own name (never a name by position), marked as an opening shot only inside the window
    assert by[1]["model_name"] == "Front View Left" and by[1]["how"] == "rule"
    assert by[3]["how"] == "model" and by[9]["how"] == "model"
    assert all(r["model_rev"] == "a" * 40 for r in rows)
    # an unsure corner guess is not marked: the desk asks the adjuster to confirm it
    low = names_for_photos([{"id": 1, "local": "/x/1-1.jpg", "orig_n": 1, "needs": True}], [Prediction("1-1.jpg", "Front View Right", 0.25, (), ())])
    assert low[0]["how"] == "model"


def test_model_revision_reads_the_pinned_commit_or_the_download_metadata(tmp_path):
    from autopilot_worker.photos import model_revision
    assert model_revision(str(tmp_path)) == "unknown"
    meta = tmp_path / ".cache" / "huggingface" / "download" / "production"
    meta.mkdir(parents=True)
    (meta / "production.json.metadata").write_text("b" * 40 + "\netag\n1700000000\n")
    assert model_revision(str(tmp_path)) == "b" * 40
    (tmp_path / ".revision").write_text("main")  # a branch name is not a commit: the metadata still wins
    assert model_revision(str(tmp_path)) == "b" * 40
    (tmp_path / ".revision").write_text("c" * 40)
    assert model_revision(str(tmp_path)) == "c" * 40


def test_photo_model_step_says_which_model_revision_named_the_photos():
    from autopilot_worker.pipeline import handle_job
    rows = [{"id": 1, "failed": False, "model_name": "Bonnet", "model_rev": "d" * 40}]
    out = handle_job({"step": "photo_model"}, {"photo_count": 1}, [], gate="x", session="x", photo_worker=True, writes=False,
                     namer=lambda photos, vehicle: rows, driver=None)
    assert out.event == "Photos named by the on-site model (rev " + "d" * 12 + ")" and out.photo_rows == rows
    nothing = handle_job({"step": "photo_model"}, {"photo_count": 1}, [], gate="x", session="x", photo_worker=True, writes=False,
                         namer=lambda photos, vehicle: [], driver=None)
    assert nothing.job_state == "done" and not nothing.event  # every photo already had this model's name
    failed = handle_job({"step": "photo_model"}, {"photo_count": 1}, [], gate="x", session="x", photo_worker=True, writes=False,
                        namer=lambda photos, vehicle: [{"id": 1, "failed": True, "name_error": "worker: no prediction"}], driver=None)
    assert failed.event == "Photo model failed" and failed.job_state == "failed"
    # the only failures are photos the adjuster already named: nothing waits, nothing to report
    named = handle_job({"step": "photo_model"}, {"photo_count": 1}, [{"id": 1, "by_hand": True}], gate="x", session="x", photo_worker=True,
                       writes=False, namer=lambda photos, vehicle: [{"id": 1, "failed": True, "name_error": "worker: no prediction"}], driver=None)
    assert named.job_state == "done" and not named.event
    # names came back only for photos the adjuster named, none for the one that waits: a failure
    mixed = handle_job({"step": "photo_model"}, {"photo_count": 2}, [{"id": 1, "by_hand": True}, {"id": 2}], gate="x", session="x", photo_worker=True,
                       writes=False, namer=lambda photos, vehicle: [{"id": 1, "failed": False, "model_name": "Bonnet"}, {"id": 2, "failed": True}], driver=None)
    assert mixed.job_state == "failed" and mixed.event == "Photo model failed"
    # every photo already had Claude's name and none came back: a failure that keeps those names (no Retry to press)
    kept = handle_job({"step": "photo_model"}, {"photo_count": 1}, [{"id": 1, "waiting": False}], gate="x", session="x", photo_worker=True,
                      writes=False, namer=lambda photos, vehicle: [{"id": 1, "failed": True}], driver=None)
    assert kept.job_state == "failed" and kept.event == "Photo model failed, names kept"
    # the website queued it but this worker has no photo model: a failed job (Retry, owner email), never "done" with photos waiting
    off = handle_job({"step": "photo_model"}, {"photo_count": 1}, [], gate="x", session="x", photo_worker=False, writes=False,
                     namer=None, driver=None)
    assert off.job_state == "failed" and off.photo_fail.startswith("worker:")


def test_a_photo_model_that_gives_no_name_is_run_again_by_itself_before_the_desk_shows_retry():
    """Owner 2026-12-22 ("it all should be automatic"): the photos stay waiting while tries are left; only the last try marks them failed."""
    from autopilot_worker.jobs import PHOTO_TRIES
    from autopilot_worker.photos import ModelError
    from autopilot_worker.pipeline import handle_job

    def broken(photos, vehicle):
        raise ModelError("cannot load the weights")

    def nothing(photos, vehicle):
        return [{"id": 1, "failed": True, "name_error": "worker: no prediction"}]

    def some(photos, vehicle):
        return [{"id": 1, "failed": False, "model_name": "Bonnet"}, {"id": 2, "failed": True}]

    def go(namer, attempts, photos=({"id": 1}, {"id": 2})):
        return handle_job({"step": "photo_model", "attempts": attempts}, {"photo_count": 2}, list(photos), gate="x", session="x", photo_worker=True,
                          writes=False, namer=namer, driver=None)

    for namer in (broken, nothing):
        for attempts in range(1, PHOTO_TRIES):
            o = go(namer, attempts)
            assert (o.job_state, o.event, o.photo_fail, o.photo_rows) == ("requeue", None, None, None), attempts
        o = go(namer, PHOTO_TRIES)
        assert o.job_state == "failed" and o.event == "Photo model failed"
    assert go(some, 1).job_state == "done"  # the model ran: the one photo it could not name has its own Retry


def test_followup_queues_the_photo_model_for_photos_without_a_name():
    from autopilot_worker.pipeline import followup_steps
    case = {"id": "c1", "status": "waiting_user", "merimen_caseid": "M1", "photos_done_at": None, "waiting_photos": 3}
    assert followup_steps(case, [], writes=False, photo_worker=True) == ["photo_model"]
    assert followup_steps(case, [], writes=False, photo_worker=False) == []  # PHOTO_WORKER off on this worker
    assert followup_steps(dict(case, waiting_photos=0), [], writes=False, photo_worker=True) == []
    assert followup_steps(dict(case, photos_done_at="2026-12-01T00:00:00"), [], writes=False, photo_worker=True) == []  # 完成: names are final
    for state in ("queued", "running", "done", "failed"):  # one already ran or waits: a failed run is retried by the case's Retry button
        assert followup_steps(case, [{"step": "photo_model", "state": state, "created_epoch": 1}], writes=False, photo_worker=True) == [], state
    # a case the web read: the photo model comes before its first Phase A (Phase A uploads the photos with the model's names)
    read = {"id": "c2", "status": "phase_a", "merimen_caseid": None, "photos_done_at": None, "waiting_photos": 5}
    assert followup_steps(read, [{"step": "intake", "state": "done", "created_epoch": 1}], writes=False, photo_worker=True) == ["photo_model", "phase_a"]


def test_rules_need_name_decisions(monkeypatch, tmp_path):
    import autopilot_worker.photos as ph
    monkeypatch.setattr(ph, "_PT", str(tmp_path))
    monkeypatch.setattr(ph, "_RULES", None)
    with pytest.raises(ModelError, match="name rules missing"):
        ph.load_rules()


def test_rear_lamp_rule_reads_the_shared_playbook():
    import sys
    from autopilot_worker.photos import load_rules
    _, nr = load_rules()
    assert nr._LAMP_UNSURE == 0.59 and ["LAND", "ROVER"] in nr._TWO_WORD and nr._RULES_JSON


def test_model_bans_and_swaps_come_from_the_playbook():
    import json
    from autopilot_worker.photos import load_rules
    _, nr = load_rules()
    pr = json.load(open(nr._RULES_JSON, encoding="utf-8"))
    assert nr.MODEL_BANS == [(b["vehicle"], b["name"]) for b in pr["modelBans"]] and nr.MODEL_BANS
    assert nr.MODEL_SWAPS == [(w["notVehicle"], w["name"], w["to"]) for w in pr["modelSwaps"]] and nr.MODEL_SWAPS


def test_load_rules_is_loaded_once():
    from autopilot_worker.photos import load_rules
    assert load_rules() is load_rules()


def test_namer_other_errors_fall_back_to_claude(tmp_path, monkeypatch):
    def nolaunch(cmd, **kw):
        raise OSError("No space left on device")
    namer, _ = _namer(tmp_path, monkeypatch, run=nolaunch)
    with pytest.raises(ModelError, match="predict failed"):
        namer([{"id": 1, "local": "/x/1-a.jpg"}], "PROTON SAGA")


def test_namer_skips_a_photo_that_was_not_downloaded(tmp_path, monkeypatch):
    seen = {}

    def run(cmd, **kw):
        import subprocess
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, '{"file": "1-a.jpg", "top": [["Bonnet", 0.9]], "conf": 0.9}\n', "")
    namer, _ = _namer(tmp_path, monkeypatch, run=run)
    rows = namer([{"id": 1, "local": "/x/1-a.jpg"}, {"id": 2, "src_name": "b.jpg"}], "PROTON SAGA")
    assert "b.jpg" not in seen["cmd"] and "/x/1-a.jpg" in seen["cmd"]
    assert rows[0]["model_name"] == "Bonnet" and rows[1]["failed"] and rows[1]["name_error"] == "worker: no prediction"


def test_rules_need_readable_name_decisions(monkeypatch, tmp_path):
    import autopilot_worker.photos as ph
    (tmp_path / "name_decisions.json").write_text('{"map": ', encoding="utf-8")  # cut off mid-file
    monkeypatch.setattr(ph, "_PT", str(tmp_path))
    monkeypatch.setattr(ph, "_RULES", None)
    with pytest.raises(ModelError, match="name rules missing"):
        ph.load_rules()


def test_low_confidence_engine_number_is_engine_compartment():
    """Owner 2026-11-30 (rules repo 0a716a6): below 50% an "Engine Number" is the whole engine bay; Engine Number stays first alt."""
    r = apply_name_rules([P("Engine Number", "Engine Compartment", "Bonnet", conf=0.2)], "PROTON SAGA", IDENT)[0]
    assert r.model_name == "Engine Compartment" and r.alts[0] == "Engine Number" and r.confidence == 0.2
    assert apply_name_rules([P("Engine Number", conf=0.8)], "PROTON SAGA", IDENT)[0].model_name == "Engine Number"


# ---- Mac b18 2026-12-15 port: badge follows the car, pick-up = Tailgate, non-Perodua Headlamp Panel, Boot Lid spelling ----
def test_b18_badge_follows_the_car():
    out = apply_name_rules([P("Tailgate Badge (PERODUA)", conf=0.9), P("Boot Lid Badge (SAGA)", conf=0.9), P("Tailgate Badge (TOYOTA)", conf=0.9)],
                           "TOYOTA VELLFIRE 2.4", IDENT)
    assert out[0].model_name == "Tailgate Badge (TOYOTA)" and out[0].confidence == 0.59      # another make's logo -> the car's brand, unsure
    assert out[1].model_name == "Boot Lid Badge (VELLFIRE)" and out[1].confidence == 0.59    # another make's model badge -> the car's model word
    assert out[2].model_name == "Tailgate Badge (TOYOTA)" and out[2].confidence == 0.9       # its own badge stays as it is
    assert apply_name_rules([P("Boot Lid Badge (ELITE)")], "TOYOTA VIOS", IDENT)[0].model_name == "Boot Lid Badge (ELITE)"  # grade words are shared


def test_r18_rebadged_cars_keep_the_logo_on_the_car():
    """playbook 11: an Inokom wears the Hyundai H, a Naza a KIA / Peugeot badge, a BMW MINI the MINI logo."""
    assert apply_name_rules([P("Grille Badge (HYUNDAI)", conf=0.9)], "INOKOM ATOS 1.1", IDENT)[0].model_name == "Grille Badge (HYUNDAI)"
    assert apply_name_rules([P("Grille Badge (KIA)", conf=0.9)], "NAZA KIA FORTE", IDENT)[0].model_name == "Grille Badge (KIA)"
    out = apply_name_rules([P("Grille Badge (MINI)", conf=0.9)], "BMW MINI COOPER S", IDENT)[0]
    assert out.model_name == "Grille Badge (MINI)" and out.confidence == 0.9
    logo = apply_name_rules([P("Grille Badge (LOGO)", conf=0.95)], "INOKOM ATOS 1.1", IDENT)[0]
    assert logo.model_name == "Grille Badge (INOKOM)" and logo.confidence == 0.59  # r19: it may wear the Hyundai H: a person confirms


def test_b18_pick_up_is_always_tailgate():
    for v in ("TOYOTA HILUX D C 2.4", "NISSAN NAVARA 2.5 DBL CAB", "ISUZU D-MAX 1.9 S/C", "MITSUBISHI TRITON 2.4 SINGLE CAB"):
        out = apply_name_rules([P("Boot Lid", "Tailgate Hinge LH"), P("Boot Lid Hinge LH", "Boot Lid")], v, IDENT)
        assert [o.model_name for o in out] == ["Tailgate", "Tailgate Hinge LH"], v
        assert out[1].alts == ("Tailgate",)
    assert apply_name_rules([P("Boot Lid")], "PROTON SAGA 1.3 4D", IDENT)[0].model_name == "Boot Lid"


def test_b18_headlamp_panel_is_front_panel_assembly_except_on_a_perodua():
    assert apply_name_rules([P("Headlamp Panel LH", "Headlamp LH")], "TOYOTA AVANZA 1.5", IDENT)[0].model_name == "Front Panel Assembly"
    assert apply_name_rules([P("Headlamp Panel RH")], "PERODUA MYVI 1.5", IDENT)[0].model_name == "Headlamp Panel RH"
    assert apply_name_rules([P("Headlamp Panel RH")], "  PERODUA ALZA", IDENT)[0].model_name == "Headlamp Panel RH"


def test_b18_shared_badge_and_pickup_data_match_name_rules():
    # the website (web/src/lib/photos) reads badge.logoBrands / badge.modelBadges / pickup from photo-rules.json; name_rules.py keeps the
    # Mac's own copy (same file on both machines): the two must agree
    import re
    from autopilot_worker.photos import load_rules
    _, nr = load_rules()
    pr = json.load(open(nr._RULES_JSON, encoding="utf-8"))
    want = {b: b for b in pr["badge"]["logoBrands"]}
    for make, models in pr["badge"]["modelBadges"].items():
        want.update({m: make for m in models})
    assert nr._BADGE_MAKE == want
    for v, is_pickup in (("TOYOTA HILUX D C", True), ("NISSAN NAVARA", True), ("FORD RANGER 2.2", True), ("ISUZU D-MAX", True),
                         ("TOYOTA HILUX S/C", True), ("pick-up 2.5", True), ("PROTON SAGA 1.3 CVT", False), ("HONDA CITY 1.5 S", False),
                         ("MITSUBISHI PAJERO 3.0 4X4", True), ("HONDA CR-V 2.0 4WD", True), ("PERODUA BEZZA - 1300 X (AUTO)", False)):   # user 2026-12-15: all 4x4 = Tailgate
        assert bool(re.search(pr["pickup"]["vehicle"], v, re.I)) is is_pickup, v
        got = apply_name_rules([P("Boot Lid")], v, IDENT)[0].model_name
        assert (got == "Tailgate") is is_pickup, v


def test_b18_boot_lid_spelling_and_new_names():
    from autopilot_worker.photos import load_rules
    final, _ = load_rules()
    assert final("Bootlid Rear") == "Boot Lid" and final("Boot Lid Rear") == "Boot Lid"
    assert final("Rear Lamp Outer LH") == "Rear Lamp Outer LH"   # no longer merged into Rear Lamp LH
    names = set(json.load(open(os.path.join(os.path.dirname(__file__), "..", "..", "tools", "naming-desk", "names.json"), encoding="utf-8")))
    assert {"Sliding Door LH Centre Roller", "Sliding Door RH Centre Roller", "Rear Lamp Outer LH"} <= names
    assert not any(n.startswith("Bootlid") for n in names)
