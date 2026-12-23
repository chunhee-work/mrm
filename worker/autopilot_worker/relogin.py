"""Log in again by itself (MERIMEN_RELOGIN, plan #133, owner 2026-11-28: "fully automation").

When the worker's Chrome answers but no tab is logged in to Merimen, the worker types the login the user saved on the website
into its own fresh tab. Owner 2026-12-15: after a logout the worker logs in again AT ONCE and keeps trying until it works: no cooldown,
no daily cap, no put-back streak, no block after an unclear answer. The ONE stop left: a password Merimen rejected (or an account it
locked, or a code prompt) is never typed again until the user saves the login again, so the firm's Merimen account is not locked by us.
verify_state stays 'ok' while a re-login runs; this module never calls repo.finish_verify.

The own tab (own_tab_login) also serves the check of a login the user just saved (loop.verify_once), when the tab that is open shows no
login form or when the saved user name is another one than the worker last logged in with.

Every audit action is a fixed string. No address, page text, user name or password is logged or stored. Of the user name only a keyed hash is
kept (SESSION_USER_FILE), so that a changed one can be told from the same one.
"""

from __future__ import annotations

import sys
import time

from .login_page import (
    EVENT_BAD,
    EVENT_LOCKED,
    RESULT_BAD,
    RESULT_LOCKED,
    RESULT_NOT_LOGIN_PAGE,
    RESULT_OK,
    RESULT_OTP,
    RESULT_SESSION_LIVE,
    RESULT_UNKNOWN,
    login_email,
)

SUCCESS_ACTIONS = ("relogin_ok", "login_session_live", "login_ok", "session_seen_connected")
EPISODE_ACTIONS = ("relogin_put_back", "relogin_unclear")
MAIL_KINDS = ("otp",)
PROVEN_ACTIONS = ("relogin_ok", "login_ok")


def _sql_list(actions) -> str:
    """The action names as a SQL list. Every action list in the SQL below is built from the tuples, so they cannot drift."""
    return "(" + ",".join("'" + a + "'" for a in actions) + ")"



# the time of the last success for this org (the mail episode and the seen-connected row use it)
_LAST_OK = (
    "coalesce((SELECT max(at) FROM merimen_cred_audit WHERE org_id = %(org)s AND action IN "
    f"{_sql_list(SUCCESS_ACTIONS)}), '-infinity'::timestamp)"
)
_LAST_PROVEN = (
    "coalesce((SELECT max(at) FROM merimen_cred_audit WHERE org_id = %(org)s AND action IN "
    f"{_sql_list(PROVEN_ACTIONS)}), '-infinity'::timestamp)"
)
# a try typed in the last 3 minutes whose outcome row is not written yet (a crash or a lost write right after a rejected password):
# one more try waits until that window has passed, so a rejected password is retyped at most once after a crash (owner 2026-12-15:
# the one stop kept is a rejected password). Not a cool-down: a try that wrote its outcome never waits.
_UNRESOLVED = (
    "EXISTS (SELECT 1 FROM merimen_cred_audit t WHERE t.org_id = %(org)s AND t.action = 'relogin_try' "
    "AND t.at > now() - interval '3 minutes' "
    "AND NOT EXISTS (SELECT 1 FROM merimen_cred_audit o WHERE o.org_id = t.org_id "
    "AND o.action IN ('relogin_put_back','relogin_typed','login_session_live','relogin_key_mismatch','relogin_cred_gone','relogin_cred_unread') AND o.id > t.id))"
)
# the actions that close a try (so outcome_written can tell a try whose outcome write was lost)
OUTCOME_ACTIONS = ("relogin_put_back", "relogin_typed", "login_session_live", "relogin_key_mismatch", "relogin_cred_gone", "relogin_cred_unread")
_CRED_OK = "EXISTS (SELECT 1 FROM merimen_credentials WHERE org_id = %(org)s AND verify_state = 'ok' AND NOT blocked)"


def booking_statements(org_id: str) -> list[tuple[str, object]]:
    """Lock, book, and (read only) the two reasons a booking can be refused: the saved login is not ok or is blocked (a rejected
    password waits for the user to save it again), or a try typed under 3 minutes ago has no outcome row yet. Nothing else holds a
    try back (owner 2026-12-15)."""
    p = {"org": org_id, "key": "relogin:" + org_id}
    return [
        ("SELECT pg_advisory_xact_lock(hashtext(%(key)s))", p),
        (f"INSERT INTO merimen_cred_audit (org_id, action) SELECT %(org)s, 'relogin_try' WHERE {_CRED_OK} AND NOT {_UNRESOLVED} RETURNING id", p),
        (f"SELECT NOT {_CRED_OK}, {_UNRESOLVED}", p),
    ]


def read_refusal(res: list) -> dict:
    """What the booking batch answered. A booked row wins (with its id); otherwise `cred` (the saved login is not usable) or
    `unresolved` (a try from the last 3 minutes has no outcome yet)."""
    booked = bool(res and len(res) > 1 and res[1])
    if booked:
        return {"booked": True, "reason": None, "streak_first": False, "try_id": res[1][0][0]}
    flags = list(res[2][0]) if res and len(res) > 2 and res[2] and res[2][0] else []
    if flags and flags[0]:
        return {"booked": False, "reason": "cred", "streak_first": False}
    if len(flags) > 1 and flags[1]:
        return {"booked": False, "reason": "unresolved", "streak_first": False}
    return {"booked": False, "reason": "db_error", "streak_first": False}


def seen_connected_statement(org_id: str) -> tuple[str, object]:
    p = {"org": org_id}
    return (
        "INSERT INTO merimen_cred_audit (org_id, action) SELECT %(org)s, 'session_seen_connected' "
        f"WHERE EXISTS (SELECT 1 FROM merimen_cred_audit WHERE org_id = %(org)s AND action IN {_sql_list(EPISODE_ACTIONS)} "
        f"AND at > {_LAST_OK})",
        p,
    )


def outcome_written_statement(org_id: str, try_id) -> tuple[str, object]:
    return (
        # not login_session_live: the save-time check writes it too, and must not make a kept outcome look written (loop review r7)
        "SELECT 1 FROM merimen_cred_audit WHERE org_id = %(org)s AND id > %(tid)s::int AND action IN "
        f"{_sql_list(a for a in OUTCOME_ACTIONS if a != 'login_session_live')} LIMIT 1",
        {"org": org_id, "tid": str(int(try_id))},
    )


def mail_booking_statement(org_id: str, kind: str) -> tuple[str, object]:
    """Book one mail of this kind for this episode (an episode ends on a success). RETURNING 1 = send it (D2)."""
    if kind not in MAIL_KINDS:
        raise ValueError("mail kind")
    p = {"org": org_id, "mailed": "relogin_mailed_" + kind}
    since = _LAST_OK
    return (
        "INSERT INTO merimen_cred_audit (org_id, action) SELECT %(org)s, %(mailed)s "
        f"WHERE NOT EXISTS (SELECT 1 FROM merimen_cred_audit WHERE org_id = %(org)s AND action = %(mailed)s AND at > {since}) RETURNING 1",
        p,
    )


def _audit(org_id: str, *actions: str) -> list[tuple[str, object]]:
    return [("INSERT INTO merimen_cred_audit (org_id, action) VALUES (%s, %s)", (org_id, a)) for a in actions]


def _pause(org_id: str, state: str, event: str) -> list[tuple[str, object]]:
    """The save-time pause (store.pause_statements), run only if THIS run's guarded update left the row in `state` + blocked."""
    from .store import pause_statements

    return pause_statements(org_id, event, only_if_state=state)


def block_statement(org_id: str, state: str, action: str, mail_kind: str | None, seen_nonce: str | None = None) -> tuple[str, object]:
    """Guarded stop (G5): only a row that is still 'ok' and not blocked changes. One statement answers (changed, mailed).
    A user who saved the login again during the run is left alone: no pause, no mail."""
    # seen_nonce: the password this try typed. A row whose password was saved again since then is never blocked for it (loop review).
    p = {"org": org_id, "state": state, "action": action, "mailed": "relogin_mailed_" + (mail_kind or "none"), "seen": seen_nonce}
    same_password = " AND password_nonce = %(seen)s" if seen_nonce else ""
    mail = (
        "m AS (INSERT INTO merimen_cred_audit (org_id, action) SELECT org_id, %(mailed)s FROM upd "
        f"WHERE NOT EXISTS (SELECT 1 FROM merimen_cred_audit WHERE org_id = %(org)s AND action = %(mailed)s AND at > {_LAST_OK}) RETURNING 1)"
        if mail_kind
        else "m AS (SELECT 1 WHERE false)"
    )
    return (
        f"""WITH upd AS (
              UPDATE merimen_credentials SET verify_state = %(state)s, blocked = true, updated_at = now()
              WHERE org_id = %(org)s AND verify_state = 'ok' AND NOT blocked{same_password} RETURNING org_id
            ),
            a AS (INSERT INTO merimen_cred_audit (org_id, action) SELECT org_id, %(action)s FROM upd RETURNING 1),
            {mail}
            SELECT (SELECT count(*) FROM upd), (SELECT count(*) FROM m)""",
        p,
    )


EVENT_RELOGIN_OTP = "Merimen 显示了验证码。请先确认登录在 Merimen 能用，再到网站「案件」页，按「修复登录」重新保存。 / Merimen showed a code prompt. Check that the login works on Merimen, then save it again under Fix login on the Cases page."


def relogin_email(kind: str) -> tuple[str, str]:
    """Subject and HTML of the one re-login mail left (a code prompt). No user name, no password, no address."""
    subject = "Merimen 自动登录 / Merimen automatic login"
    if kind == "otp":
        body = "Merimen 显示了验证码，自动登录已停止，没有再输入任何东西。这不代表密码一定正确：请先确认用户名和密码在 Merimen 能用，再打开网站「案件」页，按「修复登录」重新保存登录。 / Merimen showed a code prompt. The automatic login stopped and nothing more was typed. This does not prove the password is right: check that the user name and password work on Merimen, then open the Cases page, press Fix login and save the login again."
    else:
        raise ValueError("mail kind")
    return subject, f"<p>{body}</p>"


def _send(poster, to, subject_html: tuple[str, str]) -> None:
    """to: an address, or a function that reads it (called only when a mail really goes out; a failure there sends nothing)."""
    if not poster or not to:
        return
    try:
        addr = to() if callable(to) else to
        if addr:
            poster(addr, *subject_html)
    except Exception:  # noqa: BLE001
        return


def outcome_of(page: dict) -> str:
    """put_back | session_live | ok | unknown | bad_credentials | locked | otp: the same reading as the save-time check
    (login_flow.page_result), with not_login_page and offline (nothing typed) both called a put-back."""
    from .login_flow import page_result

    result = page_result(page)
    if result == RESULT_SESSION_LIVE:
        return "session_live"
    if result in (RESULT_NOT_LOGIN_PAGE, "offline"):
        return "put_back"
    return "ok" if result == RESULT_OK else result


def finish(repo, org_id: str, page: dict, *, email_to=None, poster=None, seen_nonce: str | None = None) -> str:
    """Write what this one re-login did. Returns the outcome word (for the one log line)."""
    out = outcome_of(page)
    if out == "put_back":
        repo.finish_relogin(org_id, _audit(org_id, "relogin_put_back"))
        return out
    if out == "session_live":
        repo.finish_relogin(org_id, _audit(org_id, "login_session_live"))
        return out
    if out == "ok":
        repo.finish_relogin(org_id, _audit(org_id, "relogin_typed", "relogin_ok"))
        return out
    if out == RESULT_UNKNOWN:
        # cdp.mjs already looked once, read only, at ITS OWN tab before giving "unknown". An unclear answer is not a rejection: it is
        # written as typed + unclear and the next tick tries again (owner 2026-12-15: no block, no stop, nothing for the user)
        repo.finish_relogin(org_id, _audit(org_id, "relogin_typed", "relogin_unclear"))
        return "unclear"
    if out in (RESULT_BAD, RESULT_LOCKED):
        event = EVENT_BAD if out == RESULT_BAD else EVENT_LOCKED
        res = repo.finish_relogin(org_id, _audit(org_id, "relogin_typed") + [block_statement(org_id, out, "login_" + out, None, seen_nonce)] + _pause(org_id, out, event))
        if _changed(res, 1):
            _send(poster, email_to, login_email(out))
        return out
    if out == RESULT_OTP:
        # never 'otp': the web would show a code box for a tab that is already closed (G3). unknown + blocked, audit relogin_otp.
        res = repo.finish_relogin(org_id, _audit(org_id, "relogin_typed") + [block_statement(org_id, RESULT_UNKNOWN, "relogin_otp", "otp", seen_nonce)]
                                  + _pause(org_id, RESULT_UNKNOWN, EVENT_RELOGIN_OTP))
        if res and len(res) > 1 and res[1] and int(res[1][0][1] or 0) > 0:
            _send(poster, email_to, relogin_email("otp"))
        return out
    return out


def _changed(res, i: int) -> bool:
    try:
        return int(res[i][0][0] or 0) > 0
    except (IndexError, TypeError, ValueError):
        return False


# ---- the loop side: who may try now, and the fixed log lines ----
ATTEMPT_EVERY = 5.0  # seconds between booking asks for one org: only keeps the loop from spinning, it is not a wait (a typed try itself takes seconds)
LOG_EVERY = 3600.0
NOTHING_TYPED_WAIT = 60.0  # after a try that typed nothing because the saved login or key cannot be used: asked again after this (no audit row per 5 s)

_asked: dict[str, float] = {}
_logged: dict[tuple[str, str], float] = {}
# org -> why its last try did not log it in, when that is nothing its user can mend (a word of alerts.LOGIN_WAITS). The next tick tries
# again, with no end; after ten minutes the operator and the org's cases are told (loop.sync_sessions)
_fails: dict[str, str] = {}


def why_not(org_id: str) -> str | None:
    """offline, not_login_page, key_mismatch or unclear; None = the last try logged in, or it waits for the user (the saved login was rejected)."""
    return _fails.get(org_id)


def log_line(org_id: str, reason: str, *, now=time.monotonic) -> None:
    t = now()
    key = (org_id, reason)
    if key in _logged and t - _logged[key] < LOG_EVERY:
        return
    _logged[key] = t
    print(f"relogin: {reason}", file=sys.stderr, flush=True)


# A stop (SIGTERM) that lands between a re-login's booking and its outcome write would leave a relogin_try with no outcome, which
# is simply retried by the next tick (only the 3 minute unresolved-try wait above); one inside a save-time check would leave it 'checking'. So while
# either is in flight the stop waits for it: the handler leaves its own call in STOP_PENDING, and the step runs it once its
# outcome is written (egm r14). Worst case: the 90 s login script, 15 s to read its output after a kill, a 5 s tab close and the
# database writes, so the unit's TimeoutStopSec is 130 s (egm r15, test_worker_env.py). A save-time check that looks at the open tab first and
# then types in its own tab can take about 20 s more: killed there, it is a check without a result, which runs again (loop._close_stale_checks).
IN_FLIGHT = [False]
STOP_PENDING: list = [None]


def in_flight(step, *a, **kw):
    """Run step(*a, **kw) with a stop held back until it returns."""
    IN_FLIGHT[0] = True
    try:
        return step(*a, **kw)
    finally:
        IN_FLIGHT[0] = False
        stop, STOP_PENDING[0] = STOP_PENDING[0], None
        if stop:
            stop()


def try_once(cfg, repo, org_id: str, port: int, **kw) -> str | None:
    """Book, then (only if booked) type once. None = not asked this time (asked too recently)."""
    return in_flight(_try_once, cfg, repo, org_id, port, **kw)


def _try_once(cfg, repo, org_id: str, port: int, *, fetch_page, master: bytes, now=time.monotonic, close_target=None, close_kept=None) -> str | None:
    from .crypto import open_secret

    if close_target is None:
        from .login_flow import close_target
    if close_kept is None:
        from .login_flow import close_kept_tab as close_kept

    t = now()
    if org_id in _asked and t - _asked[org_id] < ATTEMPT_EVERY:
        return None
    _asked[org_id] = t
    if org_id in _pending:  # the last try's outcome is not written yet: never book another one before it is
        retry_pending(cfg, repo)
        if org_id in _pending:
            log_line(org_id, "pending", now=now)
            return "pending"
    try:
        booking = repo.book_relogin(org_id)
    except Exception:  # noqa: BLE001
        log_line(org_id, "db_error", now=now)
        return "db_error"
    if not booking["booked"]:
        reason = booking["reason"]
        if reason == "cred":
            _fails.pop(org_id, None)
        log_line(org_id, reason, now=now)
        return reason
    try_id = booking.get("try_id")
    unread = False
    try:
        row = repo.relogin_cred(org_id)
    except Exception:  # noqa: BLE001  (booked, nothing typed: the try still gets its outcome row)
        row, unread = None, True
    if not row:  # the login stopped being ok since the booking (or could not be read): nothing typed, not a put-back
        if not unread:
            _fails.pop(org_id, None)
        _write_or_keep(repo, org_id, "relogin_cred_unread" if unread else "relogin_cred_gone", try_id)
        log_line(org_id, "cred_unread" if unread else "cred_gone", now=now)
        _asked[org_id] = t + NOTHING_TYPED_WAIT - ATTEMPT_EVERY  # nothing was typed and it cannot fix itself in seconds: not an audit row every 5 s
        return "cred_unread" if unread else "cred"  # only "cred" means the saved login is unusable (the loop then stops putting jobs back)
    nonce = row.get("password_nonce")
    try:
        if not nonce:  # the block must be tied to the typed password; without its nonce nothing is typed
            raise ValueError("no nonce")
        user = open_secret(master, org_id, row, "user")
        password = open_secret(master, org_id, row, "pass")
        mark = user_mark(master, org_id, user)
    except Exception:  # noqa: BLE001  (wrong key: Merimen was never asked; not a put-back, so no "no login page" mail)
        _write_or_keep(repo, org_id, "relogin_key_mismatch", try_id)
        _fails[org_id] = "key_mismatch"
        log_line(org_id, "key_mismatch", now=now)
        _asked[org_id] = t + NOTHING_TYPED_WAIT - ATTEMPT_EVERY
        return "key_mismatch"
    page = _type_in_own_tab(cfg, org_id, port, user, password, fetch_page, close_kept)
    del user, password
    try:
        repo.heartbeat(cfg.worker_id, cfg.hf_repo, chrome_ok=True)  # the try can take 90 s; the web must not call the worker gone (G6)
    except Exception:  # noqa: BLE001
        pass
    try:
        out = finish(repo, org_id, page, email_to=lambda: repo.owner_email(org_id), poster=cfg.mailer, seen_nonce=nonce)
    except Exception:  # noqa: BLE001  (the outcome must still be written: kept here and written again before any new try)
        _pending[org_id] = {"page": page, "try_id": try_id, "nonce": nonce}
        log_line(org_id, "outcome_pending", now=now)
        out = "pending"
    kind = _kind(page)
    if kind:
        _fails[org_id] = kind
    else:
        _fails.pop(org_id, None)
    if outcome_of(page) == "ok":
        remember_user(cfg, org_id, mark)
    _keep_or_close(cfg, org_id, port, page, close_target)  # after the outcome is written, and also while its write is pending
    why = f" ({kind})" if out == "put_back" else ""  # which kind of put-back: helps find why nothing was typed
    print(f"relogin: done_{out}{why}", file=sys.stderr, flush=True)  # one line per real try, fixed words only
    return out


def _kind(page: dict) -> str | None:
    """Why a try did not log in, in a fixed word (nothing from the page); None = it did, or the saved login was rejected."""
    from .login_flow import page_result

    out = outcome_of(page)
    if out == "put_back":
        return "offline" if page_result(page) == "offline" else "not_login_page"
    return "unclear" if out == RESULT_UNKNOWN else None


def _type_in_own_tab(cfg, org_id: str, port: int, user: str, password: str, fetch_page, close_kept) -> dict:
    """The login typed once, in a fresh tab of the worker's own (cdp.mjs login --relogin). The tab the last login kept is closed first, so that
    they do not pile up, but only while it is a logged-out Merimen page; anything else is left open."""
    old_tab = _own_tab.pop(org_id, None)
    if old_tab:
        save_own_tabs(getattr(cfg, "state_dir", None))
        try:
            close_kept(port, old_tab)
        except Exception:  # noqa: BLE001
            pass
    try:
        return fetch_page(user, password, port)
    except Exception:  # noqa: BLE001  (a thrown fetch may have typed: unknown, never put back)
        return {"result": RESULT_UNKNOWN, "submitted": True}


def _keep_or_close(cfg, org_id: str, port: int, page: dict, close_target, keep=("ok", "session_live")) -> bool:
    """The own tab follows what the PAGE showed: a logged-in tab holds the session and is kept (True), any other is closed by its id (the
    worker and cdp.mjs may disagree on "logged in")."""
    tab = page.get("relogin_target")
    if not tab:
        return False
    if outcome_of(page) not in keep:
        close_target(port, str(tab))
        return False
    _own_tab[org_id] = str(tab)
    save_own_tabs(getattr(cfg, "state_dir", None))
    return True


def own_tab_login(cfg, org_id: str, port: int, user: str, password: str, fetch_page, *, other: bool = False, close_target=None, close_kept=None,
                  close_others=None) -> dict:
    """One try of a login the user just saved, in the worker's own tab (loop.verify_once). Books and writes nothing: the page is the answer.
    other: this Chrome was last logged in with another user name. A live session it shows is then not this login's, so that tab is not kept;
    and once the new login worked, the old account's tabs are closed, so that no script takes its session from one of them."""
    from . import login_flow

    page = _type_in_own_tab(cfg, org_id, port, user, password, fetch_page, close_kept or login_flow.close_kept_tab)
    kept = _keep_or_close(cfg, org_id, port, page, close_target or login_flow.close_target, keep=("ok",) if other else ("ok", "session_live"))
    if kept and other:
        (close_others or login_flow.close_other_sessions)(port, str(page["relogin_target"]))
    return page


# org -> a keyed hash of the Merimen user name the worker last typed and Merimen accepted. A saved login with another user name is the firm's
# other Merimen account: a session that is still alive in its Chrome then says nothing about it (review 2026-12-22: new cases were made in the
# old account). Kept in the state folder. No record (not typed since this was added) = a live session is accepted, as before.
_session_user: dict[str, str] = {}
SESSION_USER_FILE = "session_user.json"


def user_mark(master: bytes, org_id: str, user: str) -> str:
    import hashlib
    import hmac

    return hmac.new(master, f"session-user\0{org_id}\0{user.strip().casefold()}".encode(), hashlib.sha256).hexdigest()


def other_user(org_id: str, mark: str) -> bool:
    return _session_user.get(org_id) not in (None, mark)


def remember_user(cfg, org_id: str, mark: str) -> None:
    if _session_user.get(org_id) != mark:
        _session_user[org_id] = mark
        _save_file(getattr(cfg, "state_dir", None), SESSION_USER_FILE, _session_user)


def load_session_users(state_dir) -> None:
    _session_user.update(_load_file(state_dir, SESSION_USER_FILE))


# org -> the page of a try whose outcome write failed. Written again every tick (retry_pending) until it commits. If the worker
# dies meanwhile, the DB still has the relogin_try row without an outcome, and the next tick books a new try.
_pending: dict[str, dict] = {}
# org -> the own tab a successful try kept (it holds the session). Closed before the next try. Kept in a small file in the state
# folder too (Chrome target ids only, no session data), so a worker restart still knows which of two logged-in tabs is the new one.
_own_tab: dict[str, str] = {}
OWN_TABS_FILE = "relogin_own_tabs.json"


def _save_file(state_dir, name: str, data: dict) -> None:
    if not state_dir:
        return
    import json
    import os

    try:
        os.makedirs(state_dir, exist_ok=True)
        path = os.path.join(state_dir, name)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({str(k): str(v) for k, v in data.items()}, f)
        os.replace(tmp, path)
    except Exception:  # noqa: BLE001  (only a restart loses it)
        pass


def _load_file(state_dir, name: str) -> dict[str, str]:
    """A missing or broken file = nothing known."""
    if not state_dir:
        return {}
    import json
    import os

    try:
        with open(os.path.join(state_dir, name)) as f:
            got = json.load(f)
        return {str(k): str(v) for k, v in got.items() if isinstance(v, (str, int))}
    except Exception:  # noqa: BLE001
        return {}


def save_own_tabs(state_dir) -> None:
    _save_file(state_dir, OWN_TABS_FILE, _own_tab)


def load_own_tabs(state_dir) -> None:
    """At start: the own tabs the last process kept."""
    _own_tab.update(_load_file(state_dir, OWN_TABS_FILE))


def _write_or_keep(repo, org_id: str, action: str, try_id) -> None:
    """The outcome row of a try that typed nothing. If the write fails it is kept and written before any new try (no false unresolved try)."""
    try:
        repo.finish_relogin(org_id, _audit(org_id, action))
    except Exception:  # noqa: BLE001
        _pending[org_id] = {"audit": action, "try_id": try_id}


def retry_pending(cfg, repo) -> None:
    """Write a kept outcome once. If the first write did commit (only its answer was lost), an outcome row after the try's id is
    already there and nothing is written twice. The block is guarded on the password this try typed, so a login saved again
    meanwhile is never blocked for the old one."""
    for org_id, kept in list(_pending.items()):
        try:
            if kept.get("try_id") is not None and repo.outcome_written(org_id, kept["try_id"]):
                _pending.pop(org_id, None)
                continue
            if "audit" in kept:
                repo.finish_relogin(org_id, _audit(org_id, kept["audit"]))
            else:
                finish(repo, org_id, kept["page"], email_to=lambda o=org_id: repo.owner_email(o), poster=cfg.mailer, seen_nonce=kept.get("nonce"))
        except Exception:  # noqa: BLE001
            continue
        _pending.pop(org_id, None)


def reset() -> None:
    """For tests: forget the in-process timers."""
    _pending.clear()
    _own_tab.clear()
    _session_user.clear()
    _asked.clear()
    _logged.clear()
    _fails.clear()


__all__ = ["try_once", "finish", "booking_statements", "read_refusal", "relogin_email", "why_not", "reset", "RESULT_NOT_LOGIN_PAGE"]
