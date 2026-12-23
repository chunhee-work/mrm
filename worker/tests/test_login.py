import json
import os
import subprocess

import pytest

from autopilot_worker.crypto import master_key, open_secret, seal
from autopilot_worker.jobs import CLAIM_SQL
from autopilot_worker.login_flow import run_verify
from autopilot_worker.login_page import (
    EVENT_BAD, classify_login, finish_verify,
    login_email, pause_ids, resume_ids, should_login,
)
from autopilot_worker.pipeline import Driver, handle_job

KEY = base64_key = "A" * 32  # replaced below

import base64
KEY = base64.b64encode(b"k" * 32).decode()


def test_lock_beats_password_word():
    text = "Invalid password. Your account has been locked. locktime=15"
    assert classify_login(text=text, has_password=True) == "locked"


def test_wrong_password_page():
    assert classify_login(text="Invalid User ID or password", has_password=True) == "bad_credentials"
    assert classify_login(text="用户名或密码错误", has_password=True) == "bad_credentials"


def test_otp_page_and_not_a_word_inside_contact():
    assert classify_login(text="Enter the verification code", has_password=False) == "otp"
    assert classify_login(text="Please contact support", has_password=True) == "unknown"
    assert classify_login(text="", has_otp=True, has_password=True) == "otp"
    # a logged-in page is logged in, whatever a field on it is named (review 2026-12-18: a false code box blocked the firm)
    assert classify_login(url="https://www.merimen.com.my/claims/index.cfm?CFID=1&CFTOKEN=2&RID=3", has_otp=True, has_password=False) == "success"


def test_success_is_a_claims_address_without_a_password_box():
    url = "https://www.merimen.com.my/claims/index.cfm?fuseaction=home&CFID=1&RID=2"
    assert classify_login(url=url, text="Welcome", has_password=False) == "success"
    assert classify_login(url=url, text="Welcome", has_password=True) == "unknown"


def test_one_failure_stops_further_logins():
    bad = finish_verify("bad_credentials")
    assert bad["blocked"] is True and bad["pause"] is True and bad["resume"] is False
    assert should_login(verify_state=bad["verify_state"], blocked=True, session="expired") is False
    locked = finish_verify("locked")
    assert locked["verify_state"] == "locked" and ("lock" in locked["event"].lower() or "锁定" in locked["event"])
    ok = finish_verify("success")
    assert ok["resume"] is True and ok["blocked"] is False
    assert should_login(verify_state="ok", blocked=False, session="expired") is True
    assert should_login(verify_state="ok", blocked=False, session="connected") is False


def test_pause_and_resume_only_merimen_steps():
    jobs = [
        {"id": 1, "step": "phase_a", "state": "queued"},
        {"id": 2, "step": "photo_model", "state": "queued"},
        {"id": 3, "step": "phase_b", "state": "running"},
        {"id": 4, "step": "phase_a", "state": "paused"},
    ]
    assert pause_ids(jobs) == [1, 3]
    assert resume_ids(jobs) == [4]


def test_verify_calls_the_page_once_and_does_not_keep_the_password():
    sealed = seal(master_key(KEY), "org-1", "abuser", "s3cret-pass")
    row = {"org_id": "org-1", **sealed}
    seen = []

    def fetch(user, password):
        seen.append((user, password))
        return {"submitted": True, "text": "Invalid User ID or password", "has_password": True, "url": "https://www.merimen.com.my/login"}

    decision = run_verify(row, master_key(KEY), fetch)
    assert seen == [("abuser", "s3cret-pass")]
    assert decision["verify_state"] == "bad_credentials"
    blob = json.dumps(sealed)
    assert "s3cret-pass" not in blob and "abuser" not in blob


def test_offline_does_not_count_as_a_wrong_password():
    sealed = seal(master_key(KEY), "org-1", "ab", "pw")
    decision = run_verify({"org_id": "org-1", **sealed}, master_key(KEY), lambda u, p: {"offline": True})
    assert decision["release"] is True
    assert decision["blocked"] is False


def test_email_has_both_languages_and_no_secret():
    subject, html = login_email("bad_credentials")
    assert "登录" in subject and "密码" in html and "password" in html.lower()
    assert "s3cret" not in html
    assert "锁定" in login_email("locked")[1] or "locked" in login_email("locked")[1]


def test_job_failure_pauses_without_another_try():
    out = handle_job(
        {"step": "phase_a"}, {"status": "phase_a", "file_count": 1, "photo_count": 0}, [],
        gate="ready", session="connected", photo_worker=False, writes=False, namer=None, driver=Driver(),
        login_result="bad_credentials",
    )
    assert out.job_state == "paused" and out.invalidate and out.case_status == "waiting_user"
    assert EVENT_BAD[:20] in out.event


def test_claim_sql_skips_locked_rows_and_bad_logins():
    assert "FOR NO KEY UPDATE OF j, c SKIP LOCKED" in CLAIM_SQL
    assert "not_before" in CLAIM_SQL
    assert "merimen_credentials" in CLAIM_SQL
    assert "org_limit" in CLAIM_SQL


def test_python_ciphertext_opens_in_node():
    sealed = seal(master_key(KEY), "org-9", "zzname", "zz-secret")
    script = os.path.join(os.path.dirname(__file__), "..", "crypto.mjs")
    proc = subprocess.run(
        ["node", script],
        input=json.dumps({"master": KEY, "org": "org-9", "row": sealed, "field": "pass"}),
        text=True, capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "zz-secret"
    assert open_secret(master_key(KEY), "org-9", sealed, "user") == "zzname"


def test_a_code_prompt_at_the_save_check_is_a_stop_not_a_wait_for_a_code():
    # review 2026-12-18: 'otp' left the website at "checking" for ever (nothing reads a typed code): it stops like the re-login does
    from autopilot_worker.login_page import RESULT_OTP, RESULT_UNKNOWN, finish_verify

    d = finish_verify(RESULT_OTP)
    assert d["verify_state"] == RESULT_UNKNOWN and d["blocked"] and d["pause"] and not d["resume"]
    assert "Fix login on the Cases page" in d["event"]


def test_login_mails_name_the_page_that_has_the_form():
    # the old Connection page only says "Not available yet": the login is saved under Fix login on the Cases page (login-alert.tsx)
    from autopilot_worker.login_page import EVENT_UNKNOWN, login_email
    from autopilot_worker.relogin import relogin_email

    for _, body in (("the line at the case", EVENT_UNKNOWN), login_email("locked"), login_email("unknown"), login_email("bad_credentials"), relogin_email("otp")):
        assert "Fix login" in body and "Cases page" in body and "「修复登录」" in body and "「案件」页" in body
        assert "onnection page" not in body and "连接" not in body


def test_a_check_left_at_checking_counts_as_an_answer_that_could_not_be_read():
    # review 2026-12-18 round 2: taking it again typed the same (maybe rejected) password every 10 minutes for ever. 2026-12-22 (owner:
    # never stop and ask the user): it runs again like any other unclear answer, and only the third one is the stop
    from autopilot_worker import loop, login_page

    done = []

    class Repo:
        tries = 1

        def stale_checks(self):
            return ["org1"]

        def verify_tries(self, org):
            return self.tries

        def owner_email(self, org):
            return "o@x.test"

        def finish_verify(self, org, decision, email_to=None, poster=None):
            done.append((org, decision["verify_state"], bool(decision.get("again")), decision["blocked"], decision["pause"], email_to))

        def claim_verify(self, skip=()):
            return None

    class Cfg:
        mailer = None

    repo = Repo()
    for repo.tries in (1, 2, 3):
        loop.verify_once(Cfg(), repo, fetch_page=lambda *a, **k: (_ for _ in ()).throw(AssertionError("typed")), master=b"k")
    assert done == [("org1", "queued", True, False, False, None), ("org1", "queued", True, False, False, None),
                    ("org1", login_page.RESULT_UNKNOWN, False, True, True, "o@x.test")]


def test_the_claim_takes_only_a_queued_check():
    import inspect

    from autopilot_worker.store import PgRepo

    sql = inspect.getsource(PgRepo.claim_verify)
    assert "verify_state = 'queued' AND (login_attempts = 0 OR" in sql and "'checking'" not in sql.split("WHERE m.org_id")[1].split("RETURNING")[0]


def test_the_start_lines_name_a_switch_that_is_set_but_not_on():
    from autopilot_worker import __main__ as m

    class Cfg:
        live_writes, accounts = True, {}

    env = {"WORKER_MAC_SCRIPTS": "on", "PHOTO_WORKER": "On", "EXT_CONNECT": "on", "MERIMEN_LOGIN": "on", "WORKER_DOORBELL": "on", "R2_BUCKET": "b"}
    lines = m._say_merimen_path(Cfg(), env=env, out=lambda l: None)
    text = "\n".join(lines)
    assert "PHOTO_WORKER=off" in text and "EXT_CONNECT=on" in text
    assert "WARNING: PHOTO_WORKER is set to a value" in text and "WARNING: EXT_CONNECT" not in text
    assert "MERIMEN_CRED_KEY is not set" in text and "WORKER_DOORBELL is on but" in text
    assert "RESEND_API_KEY and EMAIL_FROM not set" in text  # review r19: no mail at all is said at start
    env.update(RESEND_API_KEY="k", EMAIL_FROM="a@example.invalid")
    assert "sends no email" not in "\n".join(m._say_merimen_path(Cfg(), env=env, out=lambda l: None))
    env.update(MERIMEN_CREATE_ONLY_CASE="123", MERIMEN_RELOGIN="on", MERIMEN_LOGIN="")  # review r30
    t2 = "\n".join(m._say_merimen_path(Cfg(), env=env, out=lambda l: None))
    assert "MERIMEN_CREATE_ONLY_CASE is set" in t2 and "MERIMEN_RELOGIN is on but MERIMEN_LOGIN is not on" in t2


def test_the_start_lines_name_every_older_way_that_is_asked_for():
    """Review round 4 (2026-12-23): the README says every switch is printed at start; these eight were not, and LANES=off or HEADSTART_EARLY=0 changed
    nothing without a word. The scripts and the worker know the same words for off."""
    from autopilot_worker import __main__ as m
    from autopilot_worker.config import OLDER_WAY, switched_off

    class Cfg:
        live_writes, accounts = True, {}

    said = lambda **env: [ln for ln in m._say_merimen_path(Cfg(), env={"WORKER_MAC_SCRIPTS": "on", **env}, out=lambda ln: None)  # noqa: E731
                          if "older" in ln]
    assert said() == ["older way of a step asked for: none"] == said(LANES="on", SETTLE_POLL="2.5", WORKER_SLIM="1")
    assert said(LANES="off", HEADSTART_EARLY="0", SETTLE_POLL="No ") == ["older way of a step asked for: LANES, HEADSTART_EARLY, SETTLE_POLL"]
    first, second = said(MANUAL_PRICES="disabled")
    assert first.endswith("none") and second.startswith("WARNING: MANUAL_PRICES is set to a value that means neither on nor off")
    for n in OLDER_WAY:
        assert said(**{n: "off"}) == [f"older way of a step asked for: {n}"]
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    code = ""
    for d in ("tools/batch", "tools/step2", "worker/autopilot_worker"):
        for f in sorted(os.listdir(os.path.join(root, d))):
            if f.endswith(".py") and not f.startswith("test_") and f != "config.py":
                with open(os.path.join(root, d, f), encoding="utf-8") as fh:
                    code += fh.read()
    assert [n for n in OLDER_WAY if f'("{n}"' not in code and f"('{n}'" not in code] == []   # each one is really read somewhere
    assert switched_off("X", {"X": " OFF"}) and not switched_off("X", {"X": "on"}) and not switched_off("X", {})


def test_a_key_the_website_can_read_is_read_here_too_and_any_other_is_said_at_start():
    from autopilot_worker import __main__ as m

    class Cfg:
        live_writes, accounts = True, {}

    raw = bytes(range(224, 256))  # its base64 holds + and /
    plain = base64.b64encode(raw).decode()
    assert "+" in plain and "/" in plain and plain.endswith("=")
    said = lambda key: "\n".join(m._say_merimen_path(Cfg(), env={"MERIMEN_LOGIN": "on", "MERIMEN_CRED_KEY": key}, out=lambda ln: None))  # noqa: E731
    for same in (plain, f" {plain}\n", plain.rstrip("="), plain.replace("+", "-").replace("/", "_"), plain[:20] + "\n" + plain[20:]):
        assert master_key(same) == raw
        assert "MERIMEN_CRED_KEY" not in said(same)
    for bad in ("", " ", "not a key", plain[:20], base64.b64encode(b"k" * 31).decode(), plain + "A" * 8):
        with pytest.raises(ValueError):
            master_key(bad)
        text = said(bad)
        assert ("is not a 32 byte key" in text) == bool(bad.strip()) and "MERIMEN_CRED_KEY" in text
        assert not bad.strip() or bad not in text  # the value is never shown


def test_a_check_that_never_reached_merimen_is_put_back_not_stopped():
    # review 2026-12-18 round 3: a claim whose database answer was lost typed nothing, yet 15 minutes later the firm got the
    # "no clear answer" stop with every job paused
    from autopilot_worker import loop

    done = []

    class Repo:
        def stale_checks(self, minutes=15, typed=True):
            return ["typed1"] if typed else ["never1"]

        def owner_email(self, org):
            return "o@x.test"

        def finish_verify(self, org, decision, email_to=None, poster=None):
            done.append((org, bool(decision.get("release")), decision["blocked"], decision["pause"], email_to))

        def claim_verify(self, skip=()):
            return None

    class Cfg:
        mailer = None

    loop.verify_once(Cfg(), Repo(), fetch_page=lambda *a, **k: (_ for _ in ()).throw(AssertionError("typed")), master=b"k")
    assert done == [("never1", True, False, False, None), ("typed1", False, True, True, "o@x.test")]


def test_the_typing_mark_and_the_guards_of_a_check_result():
    import inspect

    from autopilot_worker.store import PgRepo

    sent = []

    class Db:
        def execute(self, sql, params=()):
            sent.append(("execute", sql, params))
            return []

        def batch(self, st):
            sent.append(("batch", st))

    repo = PgRepo.__new__(PgRepo)
    repo.db = Db()
    repo.mark_typing("o1")
    assert "login_typing" in sent[-1][1] and "self._audit(" not in inspect.getsource(PgRepo.mark_typing)  # strict: a DbError reaches the caller
    repo.stale_checks(typed=False)
    assert "NOT EXISTS" in sent[-1][1] and "login_typing" in sent[-1][1]
    repo.stale_checks()
    assert "NOT EXISTS" not in sent[-1][1] and "EXISTS" in sent[-1][1]
    from autopilot_worker.login_page import finish_verify

    repo.finish_verify("o1", finish_verify("unknown"))
    st = sent[-1][1]
    # every statement after the guarded UPDATE runs only when that UPDATE changed the row in this transaction
    assert all("updated_at = now()" in sql for sql, _ in st[1:]), [sql for sql, _ in st[1:] if "updated_at = now()" not in sql]
    repo.finish_verify("o1", finish_verify("success"))
    st = sent[-1][1]
    assert all("updated_at = now()" in sql for sql, _ in st[1:])


def test_a_typing_mark_that_cannot_be_written_types_nothing(monkeypatch):
    from autopilot_worker import chrome_ports, loop
    from autopilot_worker.db import DbError

    done = []

    class Repo:
        def stale_checks(self, minutes=15, typed=True):
            return []

        def claim_verify(self, skip=()):
            return {"org_id": "o1"}

        def mark_typing(self, org):
            raise DbError("away")

        def owner_email(self, org):
            return None

        def finish_verify(self, org, decision, email_to=None, poster=None):
            done.append(decision)

    class PM:
        accounts = {"acc": 9322}

        def account(self, org): return "acc"
        def is_auto(self, org): return False

    class Cfg:
        mailer = None
        slots = 1

    monkeypatch.setattr(chrome_ports, "current", lambda cfg: PM())
    monkeypatch.setattr(chrome_ports, "same_browser", lambda port: True)
    from autopilot_worker import login_flow

    monkeypatch.setattr(login_flow, "open_secret", lambda *a, **k: "x")
    loop._verify_wait.clear()
    loop.verify_once(Cfg(), Repo(), fetch_page=lambda *a, **k: (_ for _ in ()).throw(AssertionError("typed")), master=b"k")
    loop._verify_wait.clear()
    assert done and done[0].get("release") and done[0]["reason"] == "offline"


def test_a_put_back_whose_write_failed_is_written_first_on_the_next_pass_and_a_wrong_key_is_never_marked(monkeypatch):
    """review r4: nothing was typed (wrong key), the put-back could not be written; the check must not become the stop."""
    import pytest

    from autopilot_worker import chrome_ports, loop
    from autopilot_worker.db import DbError

    calls, marks = [], []

    class Repo:
        down = True

        def stale_checks(self, minutes=15, typed=True):
            return []

        def claim_verify(self, skip=()):
            return {"org_id": "o1"} if self.down else None

        def mark_typing(self, org):
            marks.append(org)

        def owner_email(self, org):
            return None

        def verify_state(self, org):
            return "checking"

        def finish_verify(self, org, decision, email_to=None, poster=None):
            if self.down:
                raise DbError("away")
            calls.append(decision)

    class PM:
        accounts = {"acc": 9322}

        def account(self, org): return "acc"
        def is_auto(self, org): return False

    class Cfg:
        mailer = None
        slots = 1

    monkeypatch.setattr(chrome_ports, "current", lambda cfg: PM())
    monkeypatch.setattr(chrome_ports, "same_browser", lambda port: True)
    monkeypatch.setattr(loop.time, "sleep", lambda s: None)
    loop._verify_wait.clear(); loop._unwritten_release.clear()
    repo = Repo()
    with pytest.raises(DbError):
        loop.verify_once(Cfg(), repo, fetch_page=lambda *a, **k: (_ for _ in ()).throw(AssertionError("typed")), master=b"k")
    assert marks == [] and "o1" in loop._unwritten_release
    repo.down = False
    loop.verify_once(Cfg(), repo, fetch_page=None, master=b"k")
    loop._verify_wait.clear()
    assert calls and calls[0].get("release") and calls[0]["reason"] == "key_mismatch" and not loop._unwritten_release


def test_a_rejection_shown_as_plain_page_text_is_read_and_a_help_link_is_not(monkeypatch):
    from autopilot_worker.login_page import classify_login

    u = "https://www.merimen.com.my/claims/index.cfm"
    assert classify_login(url=u, has_password=True, body="Login. Invalid password. Try again") == "bad_credentials"
    assert classify_login(url=u, has_password=True, body="Your account has been locked for 15 minutes") == "locked"
    assert classify_login(url=u, has_password=True, body="Forgot your User ID or Password? Enter the security code OTP") == "unknown"
    assert classify_login(url=u, has_password=False, body="invalid password") == "unknown"


def test_parse_rows_skips_a_node_warning_before_the_json():  # review r30
    import sys
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "tools/step2"))
    import side_guard
    out = '(node:1) [DEP0040] DeprecationWarning: x\n[["Bumper Clips","0"]]'
    assert side_guard.parse_rows(lambda: out, tries=1, sleep=lambda s: None) == [["Bumper Clips", "0"]]
