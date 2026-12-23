"""What a Merimen login page means, and what follows from it for a login the user has just saved.

Merimen locks an account after extra failures (locktime=15). A wrong password and a lock
are different results, and a locked page often also contains the word "password", so the
lock is decided first. The page text is never stored.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

RESULT_OK = "success"
RESULT_BAD = "bad_credentials"
RESULT_LOCKED = "locked"
RESULT_OTP = "otp"
RESULT_UNKNOWN = "unknown"
# Not a result of a try: no Merimen login page was open (for example the tab is already logged in), so nothing was typed.
RESULT_NOT_LOGIN_PAGE = "not_login_page"
# Not a try either: a person is logged in on the worker Chrome (logged-in address, no password box). Nothing was typed; the check
# ends "ok" like a login that went through, and the saved password stays untested (audit: login_session_live).
RESULT_SESSION_LIVE = "session_live"

_LOCKED = (
    "account has been locked",
    "account is locked",
    "account locked",
    "too many failed",
    "too many attempts",
    "locktime",
    "akaun telah dikunci",
    "akaun dikunci",
    "账号已锁定",
    "账户已锁定",
    "帐号已锁定",
)
_OTP = (
    "one-time password",
    "one time password",
    "verification code",
    "enter the code",
    "security code",
    "kod pengesahan",
    "验证码",
    "otp",
    "tac",
)
_BAD = (
    "invalid user",
    "invalid password",
    "wrong password",
    "incorrect password",
    "user id or password",
    "userid or password",
    "username or password",
    "login failed",
    "authentication failed",
    "tidak sah",
    "用户名或密码",
    "密码错误",
)


def _logged_in(url: str) -> bool:
    try:
        u = urlparse(url or "")
    except ValueError:
        return False
    if u.scheme != "https" or u.netloc != "www.merimen.com.my" or not u.path.startswith("/claims/"):
        return False
    q = parse_qs(u.query)
    return bool(q.get("CFID")) and bool(q.get("RID"))


def _has(blob: str, phrases: tuple[str, ...]) -> bool:
    for p in phrases:
        if p in ("otp", "tac"):
            if re.search(rf"\b{p}\b", blob):
                return True
        elif p in blob:
            return True
    return False


# Read in the whole page text too (not only the message boxes), and only while the password box is still there: a rejection or a
# lock shown as plain text must stop the next try (review r4). The loose phrases stay out: "user id or password" is also what a
# "forgot your user id or password?" link says.
_BODY_BAD = tuple(p for p in _BAD if p not in ("user id or password", "userid or password", "username or password", "tidak sah"))
_BODY_LOCKED = tuple(p for p in _LOCKED if p != "locktime")


def classify_login(*, url: str = "", text: str = "", has_password: bool = False, has_otp: bool = False, body: str = "") -> str:
    """One of success, bad_credentials, locked, otp, unknown. Input text is not copied into the result."""
    blob = (text or "").lower()
    if _logged_in(url) and not has_password:
        # a logged-in page is logged in, whatever input names or notice text it carries (a field named like a code box, a home
        # page notice that says "locked" or "security code")
        return RESULT_OK
    if _has(blob, _LOCKED):
        return RESULT_LOCKED
    if _has(blob, _OTP):
        return RESULT_OTP
    if _has(blob, _BAD):
        return RESULT_BAD
    if has_otp:
        return RESULT_OTP
    if has_password and body:
        whole = body.lower()
        if _has(whole, _BODY_LOCKED):
            return RESULT_LOCKED
        if _has(whole, _BODY_BAD):
            return RESULT_BAD
    return RESULT_UNKNOWN


# Shown in the case log in both languages. The banner uses the same codes via i18n.
EVENT_BAD = "Merimen 拒绝了登录（用户名或密码不对）。请先确认用户名和密码在 Merimen 能用，再到网站「案件」页，按「修复登录」重新填写。 / Merimen rejected the login (wrong user name or password). Check that the user name and password work on Merimen, then enter them again under Fix login on the Cases page."
EVENT_LOCKED = "Merimen 已锁定此账号。请先等 Merimen 解锁（或请 Merimen 解锁），确认能登录后再到网站「案件」页，按「修复登录」更新登录信息；我们不会再自动尝试。 / Merimen locked this account. Wait until Merimen unlocks it (or ask Merimen to), check that the login works, then update it under Fix login on the Cases page. We will not try again automatically."
EVENT_OTP = "Merimen 需要验证码。请到网站「案件」页，按「修复登录」处理。 / Merimen needs a verification code. Open Fix login on the Cases page."
EVENT_OTP_STOP = "Merimen 显示了验证码。请先确认登录在 Merimen 能用，再到网站「案件」页，按「修复登录」重新保存。 / Merimen showed a code prompt. Check that the login works on Merimen, then save it again under Fix login on the Cases page."
EVENT_OK = "Merimen 登录已通过，暂停的工作会继续。 / Merimen login succeeded. Paused work will continue."
# The form was sent VERIFY_TRIES times and the answer could not be read. Not "wrong password": we do not know. Same meaning as the site's own line (w.unknown).
EVENT_UNKNOWN = "我们试了 3 次，Merimen 都没有明确回复这个登录。请先确认用户名和密码在 Merimen 能用，再到网站「案件」页，按「修复登录」重新保存。 / We tried this login 3 times and Merimen gave no clear answer. Check that the user name and password work on Merimen, then save the login again under Fix login on the Cases page."

# A saved login whose answer could not be read is tried again by itself (owner 2026-12-11: "always auto-login until success", 2026-12-15: only a
# rejected password, a locked account and a code prompt stop it, 2026-12-22: "should never stop and ask user"). This password has never been
# accepted, and Merimen locks an account for 15 minutes after several wrong ones, so it is typed at most VERIFY_TRIES times. A try that finds
# the account logged in already types nothing and passes. Only the last unclear answer goes to the user.
VERIFY_TRIES = 3
VERIFY_WAITS = (60, 1200)  # seconds before the second and before the third try; the last wait is longer than a lock


def finish_verify(result: str, tries: int = VERIFY_TRIES) -> dict:
    """What follows from one check. tries = how many times this saved password has been typed by now, this check included. Only an answer
    that could not be read leads to another try (again), and only while tries is below VERIFY_TRIES."""
    if result == RESULT_OK:
        return {"verify_state": "ok", "blocked": False, "pause": False, "resume": True, "event": EVENT_OK, "email": None}
    if result == RESULT_OTP:
        # review 2026-12-18: never 'otp'. No worker code reads a code the user types, so the website showed "checking" for ever and
        # every job of the firm stayed queued with no stop. Same as the re-login path (relogin.py): unknown + blocked + paused, and
        # saving the login again under Fix login on the Cases page starts a new check (owner 2026-12-15: a code prompt is a stop)
        return {"verify_state": RESULT_UNKNOWN, "blocked": True, "pause": True, "resume": False, "event": EVENT_OTP_STOP, "email": "unknown"}
    if result == RESULT_LOCKED:
        return {"verify_state": "locked", "blocked": True, "pause": True, "resume": False, "event": EVENT_LOCKED, "email": "locked"}
    if result == RESULT_BAD:
        return {"verify_state": RESULT_BAD, "blocked": True, "pause": True, "resume": False, "event": EVENT_BAD, "email": "bad_credentials"}
    if tries < VERIFY_TRIES:  # not read: the check goes back to queued, the try stays counted (store.finish_verify), claim_verify waits VERIFY_WAITS
        return {"verify_state": "queued", "blocked": False, "pause": False, "resume": False, "event": "", "email": None, "again": True}
    # the last try was not read either: stop as for a rejected login, but do not tell the user the password is wrong.
    return {"verify_state": RESULT_UNKNOWN, "blocked": True, "pause": True, "resume": False, "event": EVENT_UNKNOWN, "email": "unknown"}


def release_verify(reason: str) -> dict:
    """Nothing was typed into Merimen, so no try is spent: the check goes back to queued. No block, no pause, no mail.
    reason: key_mismatch (the saved login cannot be opened with this worker's MERIMEN_CRED_KEY), not_login_page, offline,
    no_account (no Chrome is set up for this org: WORKER_ACCOUNTS / WORKER_ORG_ACCOUNTS), shared_chrome, holder_unknown, steps_running,
    other_account_live, chrome_starting and the words chrome_ports writes for an automatic Chrome (all in worker/README.md). The website reads the
    word from the audit line (web/src/lib/ext/chrome-wait.ts checkWaitOf)."""
    return {"verify_state": "queued", "blocked": False, "pause": False, "resume": False, "event": "", "email": None, "release": True, "reason": reason}


def should_login(*, verify_state: str, blocked: bool, session: str) -> bool:
    """Job-time login. False when the last password was rejected or a check is still in progress."""
    if blocked or verify_state != "ok":
        return False
    return session != "connected"


MERIMEN_STEPS = ("phase_a", "phase_b", "checks")


def pause_ids(jobs: list[dict]) -> list[int]:
    return [j["id"] for j in jobs if j.get("step") in MERIMEN_STEPS and j.get("state") in ("queued", "running")]


def resume_ids(jobs: list[dict]) -> list[int]:
    return [j["id"] for j in jobs if j.get("state") == "paused" and j.get("step") in MERIMEN_STEPS]


def login_email(kind: str) -> tuple[str, str]:
    """Subject and HTML. No user name and no password."""
    subject = "Merimen 登录需要更新 / Merimen login needs an update"
    if kind == "locked":
        body = "Merimen 已锁定此账号。请先等 Merimen 解锁（或请 Merimen 解锁），确认能登录后再打开网站「案件」页，按「修复登录」更新登录信息。在解锁前保存会再试一次密码。我们不会再自动尝试。 / Merimen locked this account. Wait until Merimen unlocks it (or ask Merimen to) and check that the login works, then open the Cases page, press Fix login and update the login. Saving before it is unlocked tries the password again. We will not try again automatically."
    elif kind == "unknown":
        body = "Merimen 没有明确回复这次登录。请先确认用户名和密码在 Merimen 能用，再打开网站「案件」页，按「修复登录」重新保存。我们不会再自动尝试。 / Merimen did not give a clear answer about this login. Check that the user name and password work on Merimen, then open the Cases page, press Fix login and save the login again. We will not try again automatically."
    else:
        body = "Merimen 拒绝了保存的用户名或密码。请先确认用户名和密码在 Merimen 能用，再打开网站「案件」页，按「修复登录」重新填写。 / Merimen rejected the saved user name or password. Check that the user name and password work on Merimen, then open the Cases page, press Fix login and enter them again."
    html = f"<p>{body}</p>"
    return subject, html
