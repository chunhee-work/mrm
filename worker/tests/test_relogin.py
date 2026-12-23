"""Log in again by itself (MERIMEN_RELOGIN, plan #133): who may try, how often, and what each answer writes."""
import io
import json
import subprocess
from types import SimpleNamespace

import pytest

from autopilot_worker import alerts, loop, relogin
from autopilot_worker.config import Config
from autopilot_worker.db import to_numbered
from autopilot_worker.login_flow import read_login_output, relogin_env, relogin_fetch, relogin_target
from autopilot_worker.loop import sync_sessions
from test_claim import needs_pg, run

LOGGED_IN = "https://www.merimen.com.my/claims/index.cfm?CFID=1&RID=2"
LOGIN_PAGE = {"urls": ["https://www.merimen.com.my/claims/index.cfm"], "has_password": False}


@pytest.fixture(autouse=True)
def _fresh():
    relogin.reset()
    loop._launched.clear()
    yield
    relogin.reset()
    loop._launched.clear()


def cfg(tmp_path, **extra):
    env = {"EXT_CONNECT": "on", "WORKER_STATE": str(tmp_path), "CHROME_BIN": "/usr/bin/true", "MERIMEN_LOGIN": "on", "MERIMEN_RELOGIN": "on", **extra}
    return Config.from_env(env)


# ---------- the switch ----------

def test_the_switch_needs_merimen_login_too(tmp_path):
    assert cfg(tmp_path).merimen_relogin is True
    assert cfg(tmp_path, MERIMEN_LOGIN="off").merimen_relogin is False
    assert Config.from_env({"WORKER_STATE": str(tmp_path), "MERIMEN_LOGIN": "on"}).merimen_relogin is False  # default off


# ---------- sync_sessions: when a re-login is asked for ----------

class SessRepo:
    def __init__(self, rows, gate="ready"):
        self.rows, self.sessions, self.seen, self._gate = rows, [], [], gate

    def ensure_sessions(self):
        pass

    def wanted(self):
        return self.rows

    def gate(self, org, env_on):
        return self._gate

    def set_session(self, org, **k):
        self.sessions.append((org, k))

    def seen_connected(self, org):
        self.seen.append(org)

    def relogin_order(self, orgs):
        return list(reversed(orgs))  # the repo decides the order


def row(org="o1", status="waiting_login"):
    return {"org_id": org, "account_key": "default", "status": status, "wanted": "start", "port": 9222}


def sync(tmp_path, repo, info, asked):
    sync_sessions(cfg(tmp_path), repo, launch=lambda a: None, inspect=lambda p: info, relogin=lambda org, port: asked.append((org, port)))


@pytest.mark.parametrize("urls,want", [
    ([], True),                                  # 0 session tabs: may log in again
    (["https://www.merimen.com.my/claims/index.cfm"], True),
    ([LOGGED_IN], False),                        # 1 session tab: logged in
    ([LOGGED_IN, LOGGED_IN + "&x=2"], False),    # 2 session tabs: logged in by the same rule, never typed into
])
def test_tab_gate_zero_one_two(tmp_path, urls, want):
    asked = []
    sync(tmp_path, SessRepo([row()]), {"urls": urls, "has_password": False}, asked)
    assert bool(asked) is want


def test_no_relogin_when_chrome_is_down_or_the_gate_is_not_ready(tmp_path):
    asked = []
    sync(tmp_path, SessRepo([row()]), None, asked)  # Chrome does not answer: the launch path starts it; nothing is typed
    sync(tmp_path, SessRepo([row()], gate="blocked"), LOGIN_PAGE, asked)  # the gate (settings + consent) is not ready; the login itself is checked in the booking
    assert asked == []


def test_no_relogin_without_the_hook(tmp_path):
    repo = SessRepo([row()])
    sync_sessions(cfg(tmp_path), repo, launch=lambda a: None, inspect=lambda p: LOGIN_PAGE)
    assert repo.sessions[-1][1]["detail"] == "not_logged_in"


def test_at_most_one_org_per_tick_in_the_repos_order(tmp_path):
    asked = []

    def hook(org, port):
        asked.append(org)
        return "ok"

    sync_sessions(cfg(tmp_path), SessRepo([row("o1"), row("o2")]), launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=hook)
    assert asked == ["o2"]  # the repo's order; one real try per tick


@pytest.mark.parametrize("refused", ["cooldown", "cap", "streak", "orphan", "unclear_block", "cred", "db_error", "key_mismatch", None])
def test_a_refused_org_hands_the_turn_to_the_next(tmp_path, refused):
    # loop review round 1: an org that is refused (nothing typed) must not take the tick's only try from the others
    asked = []

    def hook(org, port):
        asked.append(org)
        return refused if org == "o2" else "ok"

    sync_sessions(cfg(tmp_path), SessRepo([row("o1"), row("o2")]), launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=hook)
    assert asked == ["o2", "o1"]


def test_seen_connected_is_written_when_the_org_turns_connected(tmp_path):
    repo = SessRepo([row(status="waiting_login")])
    sync(tmp_path, repo, {"urls": [LOGGED_IN], "has_password": False}, [])
    assert repo.seen == ["o1"]
    repo2 = SessRepo([row(status="connected")])
    sync(tmp_path, repo2, {"urls": [LOGGED_IN], "has_password": False}, [])
    assert repo2.seen == []  # already connected: no extra row every tick


def test_tick_without_the_switch_never_builds_a_relogin(tmp_path, monkeypatch):
    seen = {}

    def fake_sync(*a, **k):
        seen["relogin"] = k.get("relogin")

    monkeypatch.setattr(loop, "sync_sessions", fake_sync)

    class R:
        def __getattr__(self, name):
            return lambda *a, **k: [] if name == "followup_cases" else None

    c = cfg(tmp_path, MERIMEN_RELOGIN="off")
    loop.tick(c, R(), launch=None, inspect=None, namer=None, driver=None, download=None, fetch_page=None, master=b"k", relogin_fetch=lambda *a: {})
    assert seen["relogin"] is None
    loop.tick(cfg(tmp_path), R(), launch=None, inspect=None, namer=None, driver=None, download=None, fetch_page=None, master=b"k", relogin_fetch=lambda *a: {})
    assert callable(seen["relogin"])


# ---------- try_once with a recording repo ----------

class TryRepo:
    def __init__(self, booking=None, unclear=0, changed=1, mailed=1):
        self.booking = booking or {"booked": True, "reason": None, "streak_first": False, "try_id": 1}
        self.unclear, self.changed, self.mailed = unclear, changed, mailed
        self.batches, self.audits, self.mails, self.beats = [], [], [], 0

    def book_relogin(self, org):
        return self.booking

    def relogin_cred(self, org):
        return {"org_id": org, "password_nonce": "N0"}

    def heartbeat(self, *a, **k):
        self.beats += 1

    def owner_email(self, org):
        return "owner@example.test"

    def outcome_written(self, org, try_id):
        return False  # like production: the replay always asks first

    def book_mail(self, org, kind):
        self.mails.append(("booked", kind))
        return bool(self.mailed)

    def audit(self, org, action):
        self.audits.append(action)

    def finish_relogin(self, org, statements):
        self.batches.append(statements)
        out = []
        for sql, _ in statements:
            if "WITH upd AS" in sql:
                out.append([(self.changed, self.mailed)])
            elif "relogin_mailed_" in sql or "%(mailed)s" in sql:
                out.append([(1,)] if self.mailed else [])
            else:
                out.append([])
        return out


def actions(repo):
    """The fixed audit strings written, in order."""
    acts = []
    for b in repo.batches:
        for sql, params in b:
            if sql.startswith("INSERT INTO merimen_cred_audit (org_id, action) VALUES"):
                acts.append(params[1])
            elif "WITH upd AS" in sql:
                acts.append(("block", params["state"], params["action"]))
            elif "%(mailed)s" in sql:
                acts.append(("mail", params["mailed"]))
    return acts


def go(tmp_path, repo, page, *, mailer=None, now=lambda: 0.0, closed=None):
    sent = []
    c = cfg(tmp_path)
    object.__setattr__(c, "mailer", mailer or (lambda to, subject, html: sent.append((to, subject, html))))
    fetched = []

    def fetch(user, password, port):
        fetched.append((user, password, port))
        if isinstance(page, Exception):
            raise page
        return page

    import autopilot_worker.crypto as crypto
    orig = crypto.open_secret
    crypto.open_secret = lambda master, org, row, which: "abuser" if which == "user" else "s3cret-pass"
    try:
        out = relogin.try_once(c, repo, "o1", 9222, fetch_page=fetch, master=b"k", now=now,
                               close_target=lambda port, t: (closed if closed is not None else []).append(t),
                               close_kept=lambda port, t: (closed if closed is not None else []).append(t))
    finally:
        crypto.open_secret = orig
    return out, fetched, sent


OK_PAGE = {"submitted": True, "url": LOGGED_IN, "text": "", "has_password": False, "has_otp": False}
BAD_PAGE = {"submitted": True, "url": "https://www.merimen.com.my/claims/index.cfm", "text": "Invalid User ID or password", "has_password": True, "has_otp": False}
LOCK_PAGE = {**BAD_PAGE, "text": "Your account has been locked"}
OTP_PAGE = {**BAD_PAGE, "text": "", "has_otp": True}
UNREAD = {"result": "unknown", "submitted": True}


def test_refused_booking_never_types(tmp_path, capsys):
    for reason in ("cooldown", "cap", "unclear_block", "streak", "cred", "db_error", "orphan"):
        relogin.reset()
        repo = TryRepo(booking={"booked": False, "reason": reason, "streak_first": False})
        out, fetched, sent = go(tmp_path, repo, OK_PAGE)
        assert out == reason and fetched == [] and repo.batches == []
    assert "relogin: cooldown" in capsys.readouterr().err


def test_ok_writes_typed_and_ok_and_a_heartbeat_after(tmp_path):
    repo = TryRepo()
    out, fetched, sent = go(tmp_path, repo, OK_PAGE)
    assert out == "ok" and len(fetched) == 1 and fetched[0][2] == 9222
    assert actions(repo) == ["relogin_typed", "relogin_ok"]
    assert repo.beats == 1 and sent == []


def test_put_back_and_session_live_type_nothing_and_do_not_count_as_typed(tmp_path):
    repo = TryRepo()
    assert go(tmp_path, repo, {"result": "not_login_page", "submitted": False})[0] == "put_back"
    relogin.reset()
    assert go(tmp_path, repo, {"offline": True, "submitted": False})[0] == "put_back"
    relogin.reset()
    assert go(tmp_path, repo, {"result": "session_live", "submitted": False})[0] == "session_live"
    assert actions(repo) == ["relogin_put_back", "relogin_put_back", "login_session_live"]


def test_unknown_is_never_credited_from_another_tab(tmp_path):
    # cdp.mjs looks at its OWN tab before saying unknown; the worker never probes other tabs (a person may be logged in there)
    repo = TryRepo()
    out, _, _ = go(tmp_path, repo, UNREAD)
    assert out == "unclear" and "relogin_ok" not in actions(repo)


def test_a_try_that_is_not_ok_closes_its_own_tab_by_id(tmp_path):
    closed = []
    go(tmp_path, TryRepo(), {**BAD_PAGE, "relogin_target": "T9"}, closed=closed)
    assert closed == ["T9"]
    relogin.reset()
    closed2 = []
    go(tmp_path, TryRepo(), {**OK_PAGE, "relogin_target": "T9"}, closed=closed2)
    assert closed2 == []  # logged in: the tab stays, it holds the session


def test_a_lost_outcome_write_blocks_new_tries_until_it_is_written(tmp_path):
    class Flaky(TryRepo):
        fail = True

        def finish_relogin(self, org, statements):
            if self.fail:
                raise RuntimeError("db away")
            return super().finish_relogin(org, statements)

    repo = Flaky()
    out, fetched, _ = go(tmp_path, repo, BAD_PAGE, now=lambda: 0.0)
    assert out == "pending" and len(fetched) == 1
    out, fetched, _ = go(tmp_path, repo, BAD_PAGE, now=lambda: 100.0)
    assert out == "pending" and fetched == []  # still not written: nothing is booked or typed
    repo.fail = False
    out, fetched, sent = go(tmp_path, repo, OK_PAGE, now=lambda: 200.0)
    assert ("block", "bad_credentials", "login_bad_credentials") in actions(repo)  # the old outcome was written first
    assert len(fetched) == 1  # and only then a new booking (the fake repo books again)


def test_a_replayed_outcome_that_already_committed_is_not_written_twice(tmp_path):
    # loop review round 1: the first write committed and only its answer was lost; the replay must see that and write nothing
    class LostAnswer(TryRepo):
        lose = True
        written = False

        def finish_relogin(self, org, statements):
            out = super().finish_relogin(org, statements)
            if self.lose:
                self.lose, self.written = False, True
                raise RuntimeError("answer lost")
            return out

        def outcome_written(self, org, try_id):
            assert try_id == 41
            return self.written

    repo = LostAnswer(booking={"booked": True, "reason": None, "streak_first": False, "try_id": 41})
    out, fetched, _ = go(tmp_path, repo, BAD_PAGE, now=lambda: 0.0)
    assert out == "pending" and len(repo.batches) == 1
    out, fetched, _ = go(tmp_path, repo, OK_PAGE, now=lambda: 100.0)
    assert out == "ok" and len(fetched) == 1
    assert len(repo.batches) == 2 and actions(repo)[-2:] == ["relogin_typed", "relogin_ok"]  # no second block for the old try


def test_the_block_is_tied_to_the_password_that_was_typed(tmp_path):
    class Nonce(TryRepo):
        def relogin_cred(self, org):
            return {"org_id": org, "password_nonce": "N1"}

    repo = Nonce()
    go(tmp_path, repo, BAD_PAGE)
    blocks = [p for b in repo.batches for s, p in b if "WITH upd AS" in s]
    assert blocks and all(p["seen"] == "N1" for p in blocks)
    assert all("password_nonce = %(seen)s" in s for b in repo.batches for s, _ in b if "WITH upd AS" in s)


def test_a_key_mismatch_types_nothing_and_writes_its_own_row(tmp_path):
    repo = TryRepo()
    c = cfg(tmp_path)
    object.__setattr__(c, "mailer", lambda *a: None)
    fetched = []
    import autopilot_worker.crypto as crypto
    orig = crypto.open_secret

    def boom(*a):
        raise ValueError("wrong key")

    crypto.open_secret = boom
    try:
        out = relogin.try_once(c, repo, "o1", 9222, fetch_page=lambda *a: fetched.append(a), master=b"k", now=lambda: 0.0, close_target=lambda *a: None)
    finally:
        crypto.open_secret = orig
    assert out == "key_mismatch" and fetched == [] and actions(repo) == ["relogin_key_mismatch"]
    assert relogin.why_not("o1") == "key_mismatch"


def test_a_saved_login_without_its_nonce_is_never_typed(tmp_path):
    class NoNonce(TryRepo):
        def relogin_cred(self, org):
            return {"org_id": org}

    repo = NoNonce()
    out, fetched, _ = go(tmp_path, repo, BAD_PAGE)
    assert out == "key_mismatch" and fetched == [] and actions(repo) == ["relogin_key_mismatch"]


def test_a_login_that_stopped_being_ok_after_the_booking_is_not_a_put_back(tmp_path):
    class Gone(TryRepo):
        def relogin_cred(self, org):
            return None

    repo = Gone()
    out, fetched, _ = go(tmp_path, repo, OK_PAGE)
    assert out == "cred" and fetched == [] and actions(repo) == ["relogin_cred_gone"]  # not counted in the put-back streak


def test_the_tab_a_success_kept_is_closed_before_the_next_try(tmp_path):
    closed = []
    go(tmp_path, TryRepo(), {**OK_PAGE, "relogin_target": "T1"}, closed=closed, now=lambda: 0.0)
    assert closed == []
    go(tmp_path, TryRepo(), {**BAD_PAGE, "relogin_target": "T2"}, closed=closed, now=lambda: 1000.0)
    assert closed == ["T1", "T2"]


def test_a_db_error_after_booking_still_writes_the_outcome_row_before_any_new_try(tmp_path):
    class Down(TryRepo):
        down = True

        def relogin_cred(self, org):
            if self.down:
                raise RuntimeError("db away")
            return super().relogin_cred(org)

        def finish_relogin(self, org, statements):
            if self.down:
                raise RuntimeError("db away")
            return super().finish_relogin(org, statements)

        def outcome_written(self, org, try_id):
            return False

    repo = Down(booking={"booked": True, "reason": None, "streak_first": False, "try_id": 7})
    out, fetched, _ = go(tmp_path, repo, OK_PAGE, now=lambda: 0.0)
    assert out == "cred_unread" and fetched == []
    out, fetched, _ = go(tmp_path, repo, OK_PAGE, now=lambda: 100.0)
    assert out == "pending" and fetched == []  # kept: no new booking
    repo.down = False
    out, fetched, _ = go(tmp_path, repo, OK_PAGE, now=lambda: 200.0)
    assert actions(repo)[0] == "relogin_cred_unread" and out == "ok" and len(fetched) == 1


def test_a_mail_booking_error_on_a_refusal_does_not_break_the_tick(tmp_path):
    class NoMail(TryRepo):
        def book_mail(self, org, kind):
            raise RuntimeError("db away")

    out, fetched, sent = go(tmp_path, NoMail(booking={"booked": False, "reason": "orphan", "streak_first": False}), OK_PAGE)
    assert out == "orphan" and sent == []


def test_a_logged_in_tab_is_kept_while_its_write_is_pending(tmp_path):
    class Flaky(TryRepo):
        def finish_relogin(self, org, statements):
            raise RuntimeError("db away")

    closed = []
    out, _, _ = go(tmp_path, Flaky(), {**OK_PAGE, "relogin_target": "T5"}, closed=closed)
    assert out == "pending" and closed == []
    assert relogin._own_tab["o1"] == "T5"  # remembered, so the next try's close_kept_tab looks at it


def test_the_booking_takes_the_advisory_lock_first():
    first, _ = relogin.booking_statements("o1")[0]
    assert "pg_advisory_xact_lock" in first


class _Resp:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body


@pytest.mark.parametrize("url,closes", [
    ("https://www.merimen.com.my/claims/index.cfm", True),          # the session ended: a logged-out Merimen page
    ("https://www.merimen.com.my/claims/index.cfm?x=1", True),
    (LOGGED_IN, False),                                             # logged in again (a person or Merimen): left open
    ("https://mail.example.test/inbox", False),                     # a person took the tab elsewhere: left open
    ("https://www.merimen.com.my/", False),                          # another Merimen page, not /claims/: left open
])
def test_a_kept_tab_is_closed_only_while_it_is_a_logged_out_merimen_page(monkeypatch, url, closes):
    import autopilot_worker.login_flow as lf

    closed = []
    monkeypatch.setattr(lf, "close_target", lambda port, t: closed.append(t))
    body = json.dumps([{"id": "OTHER", "url": "https://www.merimen.com.my/claims/index.cfm"}, {"id": "K1", "url": url}]).encode()
    assert lf.close_kept_tab(9222, "K1", opener=lambda *a, **k: _Resp(body)) is closes
    assert closed == (["K1"] if closes else [])
    assert lf.close_kept_tab(9222, "GONE", opener=lambda *a, **k: _Resp(body)) is False


def test_close_target_never_closes_the_last_page_tab():
    import autopilot_worker.login_flow as lf

    calls = []

    def opener(body):
        def o(url, timeout=5):
            calls.append("close" if "/close/" in url else "list")
            return _Resp(body)
        return o

    lf.close_target(9222, "T", opener=opener(json.dumps([{"id": "T", "type": "page"}]).encode()))
    assert calls == ["list"]  # the only page tab: left open, the window stays
    calls.clear()
    lf.close_target(9222, "T", opener=opener(json.dumps([{"id": "T", "type": "page"}, {"id": "P", "type": "page"}]).encode()))
    assert calls == ["list", "close"]


def test_after_another_accounts_login_only_its_own_tab_stays_logged_in(monkeypatch, capsys):
    import autopilot_worker.login_flow as lf

    pages = [{"id": "NEW", "type": "page", "url": LOGGED_IN}, {"id": "OLD", "type": "page", "url": LOGGED_IN + "&x=2"},
             {"id": "START", "type": "page", "url": "https://www.merimen.com.my/claims/index.cfm"}, {"id": "MAIL", "type": "page", "url": "https://mail.example.test/"},
             {"id": "W", "type": "service_worker", "url": LOGGED_IN}]
    closed = []
    monkeypatch.setattr(lf, "close_target", lambda port, tab, **k: closed.append(tab))
    assert lf.close_other_sessions(9222, "NEW", opener=lambda *a, **k: _Resp(json.dumps(pages).encode())) == 1
    assert closed == ["OLD"]
    assert lf.close_other_sessions(9222, "GONE", opener=lambda *a, **k: _Resp(json.dumps(pages).encode())) == 0  # the new tab is not there: nothing is closed

    waits, fails = [], [2]

    def slow(*a, **k):  # busy for a moment: it is asked again, because the new user is remembered and this is not done later
        if fails[0]:
            fails[0] -= 1
            raise OSError("no Chrome")
        return _Resp(json.dumps(pages).encode())

    assert lf.close_other_sessions(9222, "NEW", opener=slow, wait=waits.append) == 1 and closed == ["OLD", "OLD"] and waits == [1.0, 1.0]
    assert capsys.readouterr().err == ""
    fails[0] = 99
    assert lf.close_other_sessions(9222, "NEW", opener=slow, wait=waits.append) == 0 and closed == ["OLD", "OLD"] and len(waits) == 4
    assert "earlier account's tab may still be open" in capsys.readouterr().err


def test_a_relogin_that_typed_remembers_its_user_and_a_live_session_does_not(tmp_path):
    out, _, _ = go(tmp_path, TryRepo(), {"result": "session_live", "submitted": False, "relogin_target": "T1"})
    assert out == "session_live" and relogin._session_user == {}
    out, fetched, _ = go(tmp_path, TryRepo(), OK_PAGE, now=lambda: 1000.0)
    assert out == "ok"
    user = fetched[0][0]
    assert not relogin.other_user("o1", relogin.user_mark(b"k", "o1", user)) and relogin.other_user("o1", relogin.user_mark(b"k", "o1", user + "x"))


def test_a_db_error_in_the_org_order_does_not_abort_the_tick(tmp_path):
    class Broken(SessRepo):
        def relogin_order(self, orgs):
            raise RuntimeError("db away")

    asked = []

    def hook(org, port):
        asked.append(org)
        return "ok"

    sync_sessions(cfg(tmp_path), Broken([row("o1"), row("o2")]), launch=lambda a: None, inspect=lambda p: LOGIN_PAGE, relogin=hook)
    assert asked == ["o1"]


def test_a_fetch_that_raises_is_unclear_never_a_put_back(tmp_path):
    # loop review round 30: a thrown fetch may have typed, so it counts as unclear (never put back, never a free retry)
    repo = TryRepo(unclear=0)
    out, fetched, _ = go(tmp_path, repo, RuntimeError("child died"))
    assert out == "unclear" and len(fetched) == 1
    assert actions(repo)[:2] == ["relogin_typed", "relogin_unclear"]
    assert "relogin_put_back" not in actions(repo)


@pytest.mark.parametrize("page,state", [(BAD_PAGE, "bad_credentials"), (LOCK_PAGE, "locked")])
def test_rejected_or_locked_blocks_pauses_and_mails_once(tmp_path, page, state):
    repo = TryRepo()
    out, _, sent = go(tmp_path, repo, page)
    assert out == state
    assert actions(repo)[:2] == ["relogin_typed", ("block", state, "login_" + state)]
    assert any("UPDATE jobs SET state = 'paused'" in s for b in repo.batches for s, _ in b)
    assert len(sent) == 1


def test_a_concurrent_re_save_means_no_mail(tmp_path):
    repo = TryRepo(changed=0)
    out, _, sent = go(tmp_path, repo, BAD_PAGE)
    assert out == "bad_credentials" and sent == []


def test_otp_never_writes_otp_and_mails_once(tmp_path):
    repo = TryRepo()
    out, _, sent = go(tmp_path, repo, OTP_PAGE)
    assert out == "otp"
    assert ("block", "unknown", "relogin_otp") in actions(repo)
    assert not any(isinstance(p, dict) and p.get("state") == "otp" for b in repo.batches for _, p in b)
    assert len(sent) == 1 and "code" in sent[0][2]


OFFLINE = {"offline": True, "submitted": False}
OTHER_PAGE = {"result": "not_login_page", "submitted": False}


@pytest.mark.parametrize("page,why", [(OFFLINE, "offline"), (OTHER_PAGE, "not_login_page"), (UNREAD, "unclear"), (OK_PAGE, None),
                                      ({"result": "session_live", "submitted": False}, None), (BAD_PAGE, None), (LOCK_PAGE, None), (OTP_PAGE, None)])
def test_why_a_try_did_not_log_in_is_kept_until_one_does_or_its_user_is_asked(tmp_path, page, why):
    go(tmp_path, TryRepo(), OTHER_PAGE if page is OFFLINE else OFFLINE, now=lambda: 0.0)
    assert relogin.why_not("o1") in ("offline", "not_login_page")
    go(tmp_path, TryRepo(), page, now=lambda: 1000.0)
    assert relogin.why_not("o1") == why


@pytest.mark.parametrize("reason,why", [("unresolved", "offline"), ("db_error", "offline"), ("cred", None)])
def test_a_try_that_was_not_made_leaves_the_last_reason_but_a_rejected_login_ends_it(tmp_path, reason, why):
    go(tmp_path, TryRepo(), OFFLINE, now=lambda: 0.0)
    out, fetched, _ = go(tmp_path, TryRepo(booking={"booked": False, "reason": reason, "streak_first": False}), OK_PAGE, now=lambda: 1000.0)
    assert (out, fetched) == (reason, []) and relogin.why_not("o1") == why


class Clock:
    """The session sync of a logged-out firm once a minute, with the worker's real re-login in it."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp, self.t, self.repo, self.mails = tmp_path, 0.0, SessRepo([row()]), []
        monkeypatch.setenv("WORKER_ALERT_EMAIL", "ops@x")

    def run(self, minutes, page, info=LOGIN_PAGE):
        for _ in range(minutes):
            sync_sessions(cfg(self.tmp), self.repo, launch=lambda a: None, inspect=lambda p: info, now=lambda: self.t,
                          relogin=lambda org, port: page if isinstance(page, str) else go(self.tmp, TryRepo(), page, now=lambda: self.t)[0])
            self.t += 60
        last = self.repo.sessions[-1][1]
        return last["status"], last["detail"]

    def mailed(self):
        ops = SimpleNamespace(mailer=lambda to, subject, html: self.mails.append((to, subject, html)) or True)
        return alerts.check(ops, SimpleNamespace(merimen_work_orgs=lambda: {"o1"}, owner_email=lambda org: "customer@x"), now=lambda: 1e6 + self.t)


@pytest.mark.parametrize("page,said", [(OFFLINE, "does not reach its Chrome"), (OTHER_PAGE, "did not show its login form"), (UNREAD, "no clear answer")])
def test_a_login_that_does_not_work_for_ten_minutes_is_told_to_us_and_on_the_cases(tmp_path, monkeypatch, page, said):
    """The worker tried with no end, no try was counted and nobody was told: a changed login page left every case of the firm waiting in silence."""
    c = Clock(tmp_path, monkeypatch)
    assert c.run(10, page) == ("waiting_login", "not_logged_in") and c.mailed() == [] and alerts.NO_CHROME == {}
    assert c.run(2, page) == ("waiting_chrome", "login_fails")  # chrome-wait.ts reads these two words
    assert c.mailed() == ["login:o1"] and c.mailed() == []
    (to, subject, html), = c.mails
    assert to == "ops@x" and "does not work" in subject and "o1" in html and said in html
    # a login that works ends it, and the next time is told again
    assert c.run(1, OK_PAGE)[0] == "waiting_chrome" and c.run(1, "never asked", info={"urls": [LOGGED_IN], "has_password": False}) == ("connected", None)
    assert alerts.NO_CHROME == {} and c.mailed() == []
    assert c.run(10, page) == ("waiting_login", "not_logged_in") and c.run(2, page) == ("waiting_chrome", "login_fails")
    assert c.mailed() == ["login:o1"] and len(c.mails) == 2


@pytest.mark.parametrize("page", [BAD_PAGE, LOCK_PAGE, OTP_PAGE, "cred"])
def test_a_login_that_merimen_rejects_is_for_its_user_and_ends_our_wait(tmp_path, monkeypatch, page):
    c = Clock(tmp_path, monkeypatch)
    assert c.run(12, OFFLINE) == ("waiting_chrome", "login_fails") and c.mailed() == ["login:o1"]
    monkeypatch.setattr(relogin, "why_not", lambda org: None)  # what try_once leaves for these answers (tested above)
    c.run(1, page)
    assert c.run(15, page) == ("waiting_login", "not_logged_in") and alerts.NO_CHROME == {} and c.mailed() == []


def test_a_try_that_never_reaches_merimen_for_a_reason_that_passes_files_nothing(tmp_path, monkeypatch):
    c = Clock(tmp_path, monkeypatch)
    for word in ("db_error", "unresolved", None):
        assert c.run(15, word or "") == ("waiting_login", "not_logged_in") and c.mailed() == [], word


def test_the_password_never_reaches_a_log_line(tmp_path, capsys):
    for page in (OK_PAGE, BAD_PAGE, UNREAD, OTP_PAGE, {"result": "not_login_page", "submitted": False}):
        relogin.reset()
        go(tmp_path, TryRepo(), page)
    err = capsys.readouterr()
    assert "s3cret-pass" not in err.err + err.out and "abuser" not in err.err + err.out and "CFID" not in err.err + err.out


def test_new_mail_texts_have_no_secrets_and_both_languages():
    for kind in relogin.MAIL_KINDS:
        subject, html = relogin.relogin_email(kind)
        assert "/" in html and "@" not in html and "password=" not in html


# ---------- the child: env, output, time-out ----------

def test_relogin_child_env_has_no_secrets():
    env = relogin_env({"PATH": "/bin", "HOME": "/h", "MERIMEN_CRED_KEY": "k", "DATABASE_URL": "postgres://x", "NODE_OPTIONS": "--require=/evil.js", "NODE_EXTRA_CA_CERTS": "/ca"}, 9333)
    assert env == {"PATH": "/bin", "HOME": "/h", "NODE_EXTRA_CA_CERTS": "/ca", "CDP_PORT": "9333", "MERIMEN_LOGIN": "on"}


def test_the_target_line_is_not_a_result():
    out = json.dumps({"relogin_target": "T1"}) + "\n"
    assert relogin_target(out) == "T1"
    assert read_login_output(out) == {"offline": True, "submitted": False}
    assert read_login_output(out + json.dumps({"submitted": True}) + "\n") == {"result": "unknown", "submitted": True}


class FakeProc:
    def __init__(self, out, hang):
        self.out, self.hang, self.killed, self.calls, self.args = out, hang, False, 0, None

    def communicate(self, payload=None, timeout=None):
        self.calls += 1
        if self.hang and self.calls == 1:
            raise subprocess.TimeoutExpired("node", timeout)
        return self.out, ""

    def kill(self):
        self.killed = True


def test_a_timed_out_relogin_closes_only_its_own_tab():
    closed, procs = [], []

    def popen(argv, **k):
        procs.append(FakeProc(json.dumps({"relogin_target": "T7"}) + "\n" + json.dumps({"submitted": True}) + "\n", hang=True))
        procs[-1].args = (argv, k)
        return procs[-1]

    fetch = relogin_fetch("cdp.mjs", popen=popen, environ={"PATH": "/bin", "MERIMEN_CRED_KEY": "k"}, closer=lambda port, t: closed.append((port, t)))
    page = fetch("abuser", "s3cret", 9222)
    assert page == {"result": "unknown", "submitted": True, "relogin_target": "T7"} and closed == [(9222, "T7")]
    argv, k = procs[0].args
    assert argv[-2:] == ["login", "--relogin"] and "MERIMEN_CRED_KEY" not in k["env"]
    assert "s3cret" not in " ".join(argv)


def test_a_relogin_that_ends_in_time_closes_nothing_from_python():
    closed = []
    fetch = relogin_fetch("cdp.mjs", popen=lambda argv, **k: FakeProc(json.dumps({"relogin_target": "T7"}) + "\n" + json.dumps({"result": "not_login_page", "submitted": False}) + "\n", hang=False),
                          environ={}, closer=lambda port, t: closed.append(t))
    assert fetch("a", "b", 9222) == {"result": "not_login_page", "submitted": False, "relogin_target": "T7"} and closed == []


# ---------- the SQL on a real Postgres ----------

CRED = ("INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, password_nonce, verify_state) "
        "VALUES ('o1','u','a','b','c','d','e','f','ok')")
SEED = ["INSERT INTO organizations (id, name) VALUES ('o1', 'One'), ('o2', 'Two')", CRED]


def audit(action, ago="1 minute", org="o1"):
    return f"INSERT INTO merimen_cred_audit (org_id, action, at) VALUES ('{org}', '{action}', now() - interval '{ago}')"


def steps(statements):
    return [{"sql": to_numbered(s, p)[0], "params": to_numbered(s, p)[1]} for s, p in statements]


def book(seed_extra=(), n=1):
    r = run(steps(relogin.booking_statements("o1")) * n + [{"sql": "SELECT count(*) FROM merimen_cred_audit WHERE action = 'relogin_try' AND at > now() - interval '5 seconds'"}],
            seed=SEED + list(seed_extra))
    return [relogin.read_refusal(r[i * 3:(i + 1) * 3]) for i in range(n)], r[-1][0][0]


@needs_pg
def test_pg_first_booking_goes_and_a_second_waits_only_for_the_first_outcome():
    (first, second), rows = book(n=2)
    assert first["booked"] and second == {"booked": False, "reason": "unresolved", "streak_first": False} and rows == 1


@needs_pg
def test_pg_no_cooldown_cap_streak_or_unclear_block_any_more():
    (b,), _ = book([audit("relogin_try", "30 seconds"), audit("relogin_typed", "30 seconds"), audit("relogin_ok", "25 seconds")])
    assert b["booked"]  # a try that logged in: the next one goes at once (owner 2026-12-15, no cooldown)
    (b,), _ = book([audit("relogin_try", "20 seconds"), audit("relogin_typed", "19 seconds")])
    assert b["booked"]  # a try that did not log in: no 10 minutes either
    (b,), _ = book([audit("relogin_typed", f"{i + 1} minutes") for i in range(200)])
    assert b["booked"]  # no daily cap, however many typed tries
    (b,), _ = book([audit("relogin_put_back", f"{20 + i} minutes") for i in range(10)])
    assert b["booked"]  # no put-back streak
    (b,), _ = book([audit("relogin_unclear", "2 hours"), audit("relogin_unclear", "1 hour")])
    assert b["booked"]  # no unclear block and no stop after two unclear answers


@needs_pg
def test_pg_blocked_or_otp_login_is_never_booked():
    r = run(steps(relogin.booking_statements("o1")), seed=SEED + ["UPDATE merimen_credentials SET verify_state = 'otp'"])
    assert relogin.read_refusal(r)["reason"] == "cred"
    r = run(steps(relogin.booking_statements("o1")), seed=SEED + ["UPDATE merimen_credentials SET blocked = true"])
    assert relogin.read_refusal(r)["reason"] == "cred"


@needs_pg
def test_pg_block_statement_is_guarded_and_mails_once_per_episode():
    st = relogin.block_statement("o1", "unknown", "relogin_otp", "otp")
    r = run(steps([st, st]) + [{"sql": "SELECT verify_state, blocked FROM merimen_credentials"},
                               {"sql": "SELECT action FROM merimen_cred_audit ORDER BY id"}], seed=SEED)
    assert r[0] == [[1, 1]] and r[1] == [[0, 0]]  # second run: the row is no longer ok, nothing changes, no second mail
    assert r[2] == [["unknown", True]]
    assert sorted(r[3]) == [["relogin_mailed_otp"], ["relogin_otp"]]
    r = run(steps([st]) + [{"sql": "SELECT verify_state, blocked FROM merimen_credentials"}], seed=SEED + ["UPDATE merimen_credentials SET verify_state = 'queued'"])
    assert r[0] == [[0, 0]] and r[1] == [["queued", False]]  # the user saved again during the run: left alone


@needs_pg
def test_pg_pause_runs_only_after_this_runs_block():
    org_seed = SEED + [
        "INSERT INTO cases (id, org_id, plate, status) VALUES ('c1','o1','A1','phase_a')",
        "INSERT INTO jobs (id, case_id, step, state) VALUES (1,'c1','phase_a','queued')",
    ]
    pause = relogin._pause("o1", "bad_credentials", "bad")
    block = relogin.block_statement("o1", "bad_credentials", "login_bad_credentials", None)
    tx = lambda sts: [{"sql": "BEGIN"}] + steps(sts) + [{"sql": "COMMIT"}]  # noqa: E731  (db.batch: one transaction)
    look = [{"sql": "SELECT state FROM jobs"}, {"sql": "SELECT status FROM cases"}]
    r = run(tx(pause) + look, seed=org_seed)
    assert r[-2] == [["queued"]]  # the row is still ok: no pause
    r = run(tx([block] + pause) + look, seed=org_seed)
    assert r[-2] == [["paused"]] and r[-1] == [["waiting_user"]]
    # blocked by an EARLIER transaction (an old check): this run did not block it, so it pauses nothing (loop review round 1)
    r = run(tx([block]) + tx(pause) + look, seed=org_seed)
    assert r[-2] == [["queued"]] and r[-1] == [["phase_a"]]


@needs_pg
def test_pg_block_skips_a_password_saved_again_since_the_try():
    look = {"sql": "SELECT verify_state, blocked FROM merimen_credentials"}
    r = run(steps([relogin.block_statement("o1", "bad_credentials", "login_bad_credentials", None, "OLD")]) + [look], seed=SEED)
    assert r[-1] == [["ok", False]]  # the row now holds another password (nonce 'f'): left alone
    r = run(steps([relogin.block_statement("o1", "bad_credentials", "login_bad_credentials", None, "f")]) + [look], seed=SEED)
    assert r[-1] == [["bad_credentials", True]]


@needs_pg
def test_pg_outcome_written_looks_only_after_the_try():
    seed = SEED + [audit("relogin_typed", "30 minutes"), audit("relogin_try", "20 minutes")]
    r = run([{"sql": "SELECT max(id) FROM merimen_cred_audit"}], seed=seed)
    tid = r[0][0][0]
    assert run(steps([relogin.outcome_written_statement("o1", tid)]), seed=seed)[0] == []  # the older typed row does not count
    assert run(steps([relogin.outcome_written_statement("o1", tid)]), seed=seed + [audit("relogin_typed", "19 minutes")])[0] == [[1]]
    # a save-time login_session_live after the try is not this try's outcome
    assert run(steps([relogin.outcome_written_statement("o1", tid)]), seed=seed + [audit("login_session_live", "19 minutes")])[0] == []


@needs_pg
def test_pg_mail_booking_once_per_episode_and_again_after_a_success():
    st = relogin.mail_booking_statement("o1", "otp")
    r = run(steps([st, st]), seed=SEED)
    assert r == [[[1]], []]
    r = run(steps([st]), seed=SEED + [audit("relogin_mailed_otp", "2 hours"), audit("relogin_ok", "1 hour")])
    assert r == [[[1]]]


@needs_pg
def test_pg_seen_connected_only_while_an_episode_is_open():
    st = relogin.seen_connected_statement("o1")
    count = {"sql": "SELECT count(*) FROM merimen_cred_audit WHERE action = 'session_seen_connected'"}
    assert run(steps([st]) + [count], seed=SEED)[-1] == [[0]]
    assert run(steps([st, st]) + [count], seed=SEED + [audit("relogin_put_back")])[-1] == [[1]]


@needs_pg
def test_pg_relogin_order():
    from autopilot_worker.store import PgRepo

    class Db:
        def execute(self, sql, params=()):
            text, args = to_numbered(sql, params)
            return [tuple(x) for x in run([{"sql": text, "params": args}], seed=SEED + [audit("relogin_try", "2 hours", "o1"), audit("relogin_try", "1 hour", "o2")])[0]]

    assert PgRepo("", db=Db()).relogin_order(["o1", "o2", "o3"]) == ["o3", "o1", "o2"]


# ---------- end to end over ticks: Chrome restarted on the login page -> one re-login -> connected next tick ----------

def test_end_to_end_restart_relogin_connected(tmp_path):
    tabs = {"urls": ["https://www.merimen.com.my/claims/index.cfm"], "has_password": False}
    repo = SessRepo([row(status="waiting_login")])
    trepo = TryRepo()
    c = cfg(tmp_path)
    object.__setattr__(c, "mailer", lambda *a: None)
    fetched = []

    def fetch(user, password, port):
        fetched.append(port)
        tabs["urls"] = tabs["urls"] + [LOGGED_IN]  # the own tab ended logged in
        return OK_PAGE

    import autopilot_worker.crypto as crypto
    orig = crypto.open_secret
    crypto.open_secret = lambda *a: "x"
    try:
        def hook(org, port):
            relogin.try_once(c, trepo, org, port, fetch_page=fetch, master=b"k", now=lambda: 0.0, close_target=lambda *a: None)

        sync_sessions(c, repo, launch=lambda a: None, inspect=lambda p: tabs, relogin=hook)
        assert fetched == [9222] and repo.sessions[-1][1]["status"] == "waiting_login"
        repo.rows = [row(status="waiting_login")]
        sync_sessions(c, repo, launch=lambda a: None, inspect=lambda p: tabs, relogin=hook)
    finally:
        crypto.open_secret = orig
    assert fetched == [9222]  # typed once, no manual step
    assert repo.sessions[-1][1]["status"] == "connected" and repo.sessions[-1][1]["detail"] is None


@needs_pg
def test_pg_a_try_under_three_minutes_old_with_no_outcome_holds_one_booking():
    (b,), _ = book([audit("relogin_try", "1 minute")])
    assert b["reason"] == "unresolved"  # a crash right after typing: the lost answer may have been a rejection
    (b,), _ = book([audit("relogin_try", "20 minutes")])
    assert b["booked"]  # after 3 minutes it is tried again: at most one retype after a crash
    (b,), _ = book([audit("relogin_try", "30 hours")])
    assert b["booked"]
    for outcome in ("relogin_put_back", "relogin_key_mismatch", "relogin_cred_gone", "relogin_cred_unread", "relogin_typed", "login_session_live"):
        (b,), _ = book([audit("relogin_try", "1 minute"), audit(outcome, "50 seconds")])
        assert b["booked"], outcome  # an outcome row after the try: it is resolved


@needs_pg
def test_pg_an_unusable_saved_login_beats_the_unresolved_wait():
    r = run(steps(relogin.booking_statements("o1")), seed=SEED + [audit("relogin_try", "1 minute"), "UPDATE merimen_credentials SET blocked = true"])
    assert relogin.read_refusal(r)["reason"] == "cred"


# --- round 10: shared stop texts and the screenshot tab ---------------------------------------------------------------------

def test_the_shared_stop_texts_say_check_on_merimen_first():
    from autopilot_worker import login_page as lp

    assert "Check that the user name and password work on Merimen" in lp.EVENT_BAD
    assert "Check that the user name and password work on Merimen" in lp.login_email("bad_credentials")[1]
    assert "Wait until Merimen unlocks it" in lp.EVENT_LOCKED
    assert "Wait until Merimen unlocks it" in lp.login_email("locked")[1]
    assert "Saving before it is unlocked tries the password again" in lp.login_email("locked")[1]


class _Pg:
    def __init__(self, url):
        self.url = url


def test_the_screenshot_page_prefers_a_logged_in_merimen_tab():
    from autopilot_worker.__main__ import pick_merimen_page

    login = _Pg("https://www.merimen.com.my/claims/index.cfm?fusebox=login")
    live = _Pg("https://www.merimen.com.my/claims/index.cfm?CFID=1&CFTOKEN=2&RID=3")
    other = _Pg("https://example.com/")
    assert pick_merimen_page([other, login, live]) is live
    assert pick_merimen_page([other, login]) is login
    assert pick_merimen_page([other]) is None
    assert pick_merimen_page([]) is None


@pytest.mark.parametrize("info", [LOGIN_PAGE, None])
def test_no_hand_login_notice_while_relogin_is_active(tmp_path, info):
    # loop review round 22: re-login active means nobody is asked to log in by hand
    import os

    c = cfg(tmp_path)
    notice = os.path.join(c.state_dir, "NEED_LOGIN")
    sync_sessions(c, SessRepo([row("o1")]), launch=lambda a: None, inspect=lambda p: info, relogin=None)
    assert os.path.exists(notice)  # switch off: the hand-login notice is written
    sync_sessions(c, SessRepo([row("o1")]), launch=lambda a: None, inspect=lambda p: info, relogin=lambda org, port: "ok")
    assert not os.path.exists(notice)  # round 24: switch on removes the old notice, so it never misleads
    sync_sessions(c, SessRepo([row("o1")]), launch=lambda a: None, inspect=lambda p: info, relogin=lambda org, port: "ok")
    assert not os.path.exists(notice)


@pytest.mark.parametrize("page,word", [
    ({"result": "not_login_page", "submitted": False}, "relogin: done_put_back (not_login_page)"),
    ({"offline": True, "submitted": False}, "relogin: done_put_back (offline)"),
])
def test_a_put_back_logs_which_kind(tmp_path, capsys, page, word):
    # 2026-11-28 first live try: a bare done_put_back could not tell "no login page" from "Chrome would not open the tab"
    out, _, _ = go(tmp_path, TryRepo(), page)
    assert out == "put_back"
    assert word in capsys.readouterr().err


def test_the_one_slot_loop_prints_slow_claim_too(tmp_path, monkeypatch, capsys):
    """The new claim runs from the 1-slot deploy on, before step 3 measures it: a slow one shows at 1 slot too (egm r29)."""
    monkeypatch.setattr(loop, "sync_sessions", lambda *a, **k: None)
    monkeypatch.setattr(loop, "SLOW_CLAIM_S", -1.0)

    class R:
        def __getattr__(self, name):
            return lambda *a, **k: [] if name == "followup_cases" else None

    loop.tick(cfg(tmp_path), R(), launch=None, inspect=None, namer=None, driver=None, download=None, fetch_page=None, master=b"k", relogin_fetch=lambda *a: {})
    assert "slow claim " in capsys.readouterr().err
    monkeypatch.setattr(loop, "SLOW_CLAIM_S", 60.0)
    loop.tick(cfg(tmp_path), R(), launch=None, inspect=None, namer=None, driver=None, download=None, fetch_page=None, master=b"k", relogin_fetch=lambda *a: {})
    assert "slow claim" not in capsys.readouterr().err




# ---- owner 2026-12-15: log in again at once, no limit, until it works. Only a rejected password stops. ----

def test_the_booking_has_no_cooldown_cap_streak_unclear_or_orphan_block():
    sql = " ".join(s for s, _ in relogin.booking_statements("o1"))
    for word in ("10 minutes", "1 minute", "24 hours", "6 hours", "relogin_unclear", "relogin_capped"):
        assert word not in sql, word
    assert not hasattr(relogin, "CAP") and not hasattr(relogin, "TOTAL_CAP") and not hasattr(relogin, "COOLDOWN")


def test_read_refusal_knows_only_the_saved_login():
    assert relogin.read_refusal([[], [(7,)], []])["booked"] is True
    assert relogin.read_refusal([[], [], [(True, False)]])["reason"] == "cred"
    assert relogin.read_refusal([[], [], [(False, True)]])["reason"] == "unresolved"
    assert relogin.read_refusal([[], [], [(False, False)]])["reason"] == "db_error"


def test_an_unclear_answer_is_written_and_tried_again_never_stopped_or_mailed(tmp_path):
    for _ in range(3):  # however many unclear answers in a row
        relogin.reset()
        repo = TryRepo()
        out, fetched, sent = go(tmp_path, repo, UNREAD)
        assert out == "unclear" and len(fetched) == 1
        assert actions(repo) == ["relogin_typed", "relogin_unclear"]
        assert sent == []


def test_a_rejected_password_is_still_the_one_stop(tmp_path):
    relogin.reset()
    repo = TryRepo()
    out, fetched, sent = go(tmp_path, repo, BAD_PAGE)
    assert out == "bad_credentials" and any(isinstance(a, tuple) and a[0] == "block" for a in actions(repo))


def test_the_only_wait_in_the_booking_is_a_try_with_no_outcome_row_yet():
    """A crash right after a rejected password must not retype it at once: a try under 3 minutes old with no outcome blocks one booking."""
    sql = " ".join(s for s, _ in relogin.booking_statements("o1"))
    assert sql.count("interval '3 minutes'") == 2 and "NOT EXISTS (SELECT 1 FROM merimen_cred_audit o" in sql


def test_a_try_that_typed_nothing_for_a_bad_key_is_not_asked_every_five_seconds(tmp_path):
    relogin.reset()
    repo = TryRepo()
    repo.relogin_cred = lambda org: {"org_id": org, "password_nonce": "N0", "bad": True}
    import autopilot_worker.crypto as crypto
    orig = crypto.open_secret
    crypto.open_secret = lambda *a: (_ for _ in ()).throw(ValueError("wrong key"))
    try:
        c = cfg(tmp_path)
        out = relogin.try_once(c, repo, "o1", 9222, fetch_page=lambda *a: OK_PAGE, master=b"k", now=lambda: 0.0)
        again = relogin.try_once(c, repo, "o1", 9222, fetch_page=lambda *a: OK_PAGE, master=b"k", now=lambda: 30.0)
        later = relogin.try_once(c, repo, "o1", 9222, fetch_page=lambda *a: OK_PAGE, master=b"k", now=lambda: 61.0)
    finally:
        crypto.open_secret = orig
    assert (out, again, later) == ("key_mismatch", None, "key_mismatch")


def test_review_r27_busy_org_still_gets_the_keepalive(tmp_path):
    """review r26/r27: an org with a step running is kept alive too (left out, its session was logged out mid-run)."""
    kept = []
    sync_sessions(cfg(tmp_path, WORKER_SLOTS="2"), SessRepo([row("o1", "connected")]), launch=lambda a: None,
                  inspect=lambda p: {"urls": [LOGGED_IN], "has_password": False}, keep=kept.append, busy_orgs=lambda: {"o1"})
    assert kept == [9222]
