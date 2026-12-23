"""Owner 2026-11-30 (24/7, brief step 6): tell the owner when the worker needs a person.

- a running job that showed no sign of life for STUCK_MIN minutes (no script line, no agent start or end: progress.py): one mail
  per job;
- the Anthropic account out of credit or over its limit (agent.py saw it): at most one mail a day;
- the rules checkout failed to pull PULL_FAILS_ALERT times in a row (rules.py): one mail, again every 24 h until a pull works;
- a case has waited CAR_WAIT_H hours for the same car of another firm, a firm has no Chrome of its own, its Chrome has not answered
  for 10 minutes, or the worker's own login after a logout has not worked for 10 minutes: one mail each;
- Merimen has logged one case out LOST_MAIL times within 6 hours (the login works, it does not last): one mail per case;
- the check of a saved login has waited 10 minutes for something on our side (login_check_waits, called by loop.verify_once): one mail a wait;
- a case stopped and waits for us, not for its user (owner 2026-12-15: one mail per stop). Stops found in one pass share one mail, so a
  fault that hits a hundred cases does not use up the mail service's day.
A job's stuck mail goes to the first member of that job's org. The credit and pull mails go to WORKER_ALERT_EMAIL when it is set,
else to the first member of the first org with Merimen work; all the others go to WORKER_ALERT_EMAIL only. With no address, nothing is
marked sent and the next pass tries again. What was mailed is kept in a small file (alerts state, next to the worker's lock files), so a
crash-restart loop does not mail again, and in memory while that file cannot be written. Fixed texts: no case data but the case id, no keys."""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import time

from . import agent, progress, relogin, rules
from .jobs import stop_kind

STUCK_MIN = 15
PHOTO_STUCK_MIN = 90  # review r24/r25: above predict_timeout (300 + 8 s a photo) for ~600 photos plus the weights download
CAR_WAIT_H = 4
STOPS_KEPT = 1000  # mailed stops remembered: far more than the 3 days store.stop_lines reads
# review r17: orgs whose login check was put back because no Chrome of their own is set up (loop.verify_once): their cases wait
# with no end, so WORKER_ALERT_EMAIL is mailed once per org (org id only)
NO_CHROME: dict[str, str] = {}
CHROME_OK: set[str] = set()  # review r18: the "mailed" marks (chrome_mark) that are over: the org's login check passed since, or its Chrome answered
LOST_MAIL = 8  # logouts of one case within store.LOST_WINDOW (6 hours): with the growing waits between them about an hour
LOST_OFTEN: set[str] = set()  # the cases that had them (loop.check_session_after)


def chrome_mark(org: str, why: str) -> str:
    """What is remembered of a mail about an org's Chrome or login. "It does not answer" and "the login does not work" are kept apart: the
    first is over once the Chrome answers, the second once the saved login is rejected, all of them when the org is seen logged in."""
    return f"{org}:{why}" if why in ("no_answer", "login") else str(org)


def _state_path() -> str:
    return os.path.join(os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir(), f"mrm-alerts-{os.getuid()}.json")


_unsaved: list = [None]  # the state its file could not take (a full disk): without it the same stop was mailed again every minute


def _load() -> dict:
    kept = _unsaved[0]
    if kept is not None:
        _save(kept)  # the file may be writable again
        return copy.deepcopy(kept)
    try:
        with open(_state_path(), encoding="utf-8") as f:  # review r17: the file is closed at once
            d = json.load(f)
        return {"stuck": [int(x) for x in d.get("stuck", [])][-200:], "billing": float(d.get("billing") or 0), "pull": bool(d.get("pull")),
                "pull_at": float(d.get("pull_at") or 0), "car": [str(x) for x in d.get("car", [])][-200:],
                "car_seen": {str(k): float(v) for k, v in dict(d.get("car_seen") or {}).items()},
                "nochrome": [str(x) for x in d.get("nochrome", [])][-200:], "stops": [int(x) for x in d.get("stops", [])][-STOPS_KEPT:],
                "lost": [str(x) for x in d.get("lost", [])][-200:]}
    except (OSError, ValueError, TypeError):
        return {"stuck": [], "billing": 0.0, "pull": False, "pull_at": 0.0, "car": [], "car_seen": {}, "nochrome": [], "stops": [], "lost": []}


def _save(st: dict) -> None:
    try:
        p = _state_path()
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"stuck": st["stuck"][-200:], "billing": st["billing"], "pull": st["pull"], "pull_at": st.get("pull_at", 0.0),
                       "car": st.get("car", [])[-200:], "car_seen": st.get("car_seen", {}),
                       "nochrome": st.get("nochrome", [])[-200:], "stops": st.get("stops", [])[-STOPS_KEPT:], "lost": st.get("lost", [])[-200:]}, f)
        os.replace(p + ".tmp", p)
        _unsaved[0] = None
    except OSError as e:
        if _unsaved[0] is None:
            print(f"alerts: what was mailed could not be written down ({type(e).__name__}): kept in memory", file=sys.stderr, flush=True)
        _unsaved[0] = copy.deepcopy(st)


def _owner_to(repo, org=None):
    """A job's mail (org given) goes to that org's owner only: its subject names the plate. A host-wide mail (no org) goes to
    WORKER_ALERT_EMAIL, else to the owner of the first org with Merimen work. None = nobody."""
    if org is None:
        fixed = (os.environ.get("WORKER_ALERT_EMAIL") or "").strip()
        if fixed:
            return fixed
        try:
            orgs = repo.merimen_work_orgs() if hasattr(repo, "merimen_work_orgs") else set()
            org = sorted(orgs)[0] if orgs else None
        except Exception:  # noqa: BLE001
            org = None
    if not org:
        return None
    return lambda: repo.owner_email(org)


def _send(cfg, to, subject: str, body: str) -> bool:
    """True only when an address was found and the mailer took the mail: anything else is not marked sent, the next pass tries again.
    A mail to an org owner (not the operator's WORKER_ALERT_EMAIL) never names Claude or Anthropic (owner 2026-12-01, egm-mac r12)."""
    if callable(to):
        from .mac_run import no_vendor

        subject, body = no_vendor(subject), no_vendor(body)
    mailer = getattr(cfg, "mailer", None)
    if not mailer or not to:
        return False
    try:
        addr = to() if callable(to) else to
        if not addr:
            return False
        return mailer(addr, subject, f"<p>{body}</p>") is not False
    except Exception:  # noqa: BLE001
        return False


# reason a login check is put back for (loop.verify_once) -> what the operator reads. shared_chrome and no_account have the "no Chrome of its own" mail
CHECK_WAITS = {
    "offline": ("worker 连不到它的 Chrome，或者登录脚本没有跑起来", "the worker does not reach its Chrome, or the login script did not run"),
    "not_login_page": ("Merimen 没有显示登录页", "Merimen did not show its login form"),
    "key_mismatch": ("工作电脑上的 MERIMEN_CRED_KEY 打不开保存的登录", "the MERIMEN_CRED_KEY on the worker computer does not open the saved login"),
    "holder_unknown": ("数据库没有回答那个 Chrome 现在是谁的登录", "the database did not say whose login that Chrome holds"),
    "other_account_live": ("那个 Chrome 里还登录着这个账号以前的 Merimen 用户", "its earlier Merimen user is still logged in in that Chrome"),
}
# the same for the worker's own login after a logout (relogin.why_not)
LOGIN_WAITS = {**{k: CHECK_WAITS[k] for k in ("offline", "not_login_page", "key_mismatch")},
               "unclear": ("登录打进去了，Merimen 没有明确回答", "the login was typed and Merimen gave no clear answer")}


def login_check_waits(cfg, org: str, reason: str) -> bool:
    """True when the mail was sent. The firm reads "checking" on its page the whole time and has nothing to do."""
    zh, en = CHECK_WAITS[reason]
    return _send(cfg, (os.environ.get("WORKER_ALERT_EMAIL") or "").strip(), "一个保存的 Merimen 登录核对不了 / A saved Merimen login cannot be checked",
                 f"账号 {org} 保存的 Merimen 登录已经等了 10 分钟还没核对：{zh}。worker 会一直自动再试，用户不用做任何事；它的案子在等。请看一下工作电脑和 worker 日志。"
                 f" / The Merimen login saved by account {org} has waited 10 minutes for its check: {en}. The worker keeps trying by itself and the user "
                 "has nothing to do, but the account's cases wait. Please check the worker computer and its log.")


_thread = [None]


def look(cfg, repo) -> None:
    """One turn of the alerts thread. A quiet worker leaves Neon asleep (plan #273): the next full pass runs check(). Never raises: an
    alert must not stop the worker."""
    try:
        from . import doorbell

        if not doorbell.is_quiet():
            check(cfg, repo)
    except Exception:  # noqa: BLE001
        pass


def ensure_thread(cfg, repo, *, every: float = 60.0) -> None:
    """check() once a minute in its own thread: with one slot the main thread is inside the job, and housekeeping waits for it."""
    import threading

    if _thread[0] is not None and _thread[0].is_alive():
        return

    def loop():
        while True:
            look(cfg, repo)
            time.sleep(every)
    _thread[0] = threading.Thread(target=loop, name="alerts", daemon=True)
    _thread[0].start()


def _new_stops(repo, mailed: list[int]) -> list[tuple[int, str, str]]:
    """(event id, case, step) of each stop that waits for us and was not mailed yet. A name the firm's user corrects on the Details page is
    left out: the website asks them for it."""
    try:
        rows = repo.stop_lines() if hasattr(repo, "stop_lines") else []
    except Exception as e:  # noqa: BLE001  (the other mails go out all the same; the next pass reads again)
        print(f"alerts: the stopped cases could not be read ({type(e).__name__})", file=sys.stderr, flush=True)
        return []
    return [(i, case, step) for i, case, step, line in rows if i not in mailed and stop_kind(line) not in ("names", "workshop")]


_check_lock = __import__("threading").Lock()


def check(cfg, repo, *, now=time.time) -> list[str]:
    with _check_lock:  # the alerts thread and the doorbell's sweep pass may meet: one at a time (one state file)
        return _check(cfg, repo, now=now)


def _check(cfg, repo, *, now=time.time) -> list[str]:
    """One pass (housekeeping). -> what was mailed, as fixed words (for tests and the log)."""
    done = []
    st = _load()
    # review r23/r24: the photo job never ticks while the model runs (its subprocess has its own limit), but its download and
    # file locks have none: it gets a longer limit, not none
    photo_ids = {j["id"] for j in progress.quiet(PHOTO_STUCK_MIN * 60)}
    rows = [j for j in progress.quiet(STUCK_MIN * 60) if j.get("step") != "photo_model" or j["id"] in photo_ids]
    for j in rows:
        if j["id"] in st["stuck"]:
            continue
        mins = PHOTO_STUCK_MIN if j.get("step") == "photo_model" else STUCK_MIN  # review r25: the limit actually used
        if j.get("step") == "photo_model":  # review r26: the photo step's own limits, not the reading/script ones
            limit = ("照片模型本身约 5 分钟加每张照片 8 秒（至少 10 分钟）会被结束，但下载模型没有时间上限，所以可能一直卡着，请重启 worker。",
                     "The photo model itself is ended after about 5 minutes plus 8 s a photo (at least 10 minutes), but the model download has no "
                     "limit, so it may stay stuck: please restart the worker.")
        else:
            limit = ("这一步到了时间上限会被结束（读文件和规划 15 分钟，脚本 2 小时），期间其他案子要排队；如果一直这样，请看一下工作电脑或重启 worker。",
                     "It is ended at its time limit (15 minutes for reading and planning, 2 hours for a script), and other cases "
                     "wait meanwhile; if it keeps happening, please check the worker computer or restart the worker.")
        if not _send(cfg, _owner_to(repo, j["org_id"] or None),
              f"{j.get('plate') or ''} 卡住超过 {mins} 分钟 / stuck for over {mins} minutes".strip(),
              f"这个案子的「{j.get('step')}」已经 {mins} 分钟以上没有任何进度。{limit[0]}"
              f" / This case's {j.get('step')} step has shown no progress for over {mins} minutes. {limit[1]}"):
            continue
        st["stuck"].append(j["id"])
        done.append(f"stuck:{j['id']}")
    seen = agent.BILLING_SEEN[0]
    if seen and seen > st["billing"] and now() - st["billing"] > 24 * 3600:  # a new failure since the last mail, at most one a day
        if _send(cfg, _owner_to(repo), "Claude 额度不足 / Claude credit or limit reached",
                  "worker 里的 Claude 报告额度不足或达到上限，规划和读文件会停下来。请在 Anthropic 账户充值或打开自动充值。"
                  " / Claude on the worker reported no credit left or a usage limit; planning and document reading stop. Please top up the "
                  "Anthropic account or turn on auto-reload."):
            st["billing"] = now()
            done.append("billing")
    fails = rules.PULL_STATE["fails"]
    if fails == 0 and st["pull"] and rules.PULL_STATE["ok_at"]:
        st["pull"] = False  # a pull worked again: a new streak may mail again
        done.append("pull_ok")
    elif fails >= rules.PULL_FAILS_ALERT and (not st["pull"] or now() - st.get("pull_at", 0.0) > 24 * 3600):  # again each day (egm r16)
        if _send(cfg, _owner_to(repo), "规则仓库更新失败 / The rules repo could not be updated",
                  f"worker 已连续 {fails} 次没能从规则仓库拉到最新版本，案子在用上一次的版本继续跑。请检查工作电脑的 GitHub 登录或网络。"
                  f" / The worker failed to pull the rules repo {fails} times in a row; cases run on the last commit it has. Please check "
                  "the worker computer's GitHub login or network."):
            st["pull"], st["pull_at"] = True, now()
            done.append("pull")
    # plan #254 section F: a case that has waited CAR_WAIT_H hours for the same car in another org (the other firm's case may
    # wait for its user for days): one mail per case, to the host address only (case ids only: no plate, no org). The wait is
    # timed from the first pass that saw it; a case that no longer waits is forgotten
    try:
        waits = dict(repo.same_car_waits()) if hasattr(repo, "same_car_waits") else {}
    except Exception:  # noqa: BLE001
        waits = None
    if waits is not None:
        seen = {k: v for k, v in st["car_seen"].items() if k in waits}
        for case_id in waits:
            seen.setdefault(case_id, now())
        kept = [k for k in st["car"] if k in waits]  # a wait that ended may be mailed again if it comes back
        if seen != st["car_seen"] or kept != st["car"]:
            st["car_seen"], st["car"] = seen, kept
            _save(st)  # the first sighting is kept across a restart
        fixed = (os.environ.get("WORKER_ALERT_EMAIL") or "").strip()
        for case_id, first in seen.items():
            other = waits[case_id]
            if case_id in st["car"] or not fixed or now() - first < CAR_WAIT_H * 3600:
                continue
            if _send(cfg, fixed, f"案子等同一辆车超过 {CAR_WAIT_H} 小时 / A case waits over {CAR_WAIT_H} h for the same car",
                      f"案子 {case_id} 已经等了 {CAR_WAIT_H} 小时以上，因为另一个账号的案子 {other} 是同一辆车，还没做完（同一车牌的两件案子不会同时在 Merimen 里做）。"
                      "请联系那件案子的用户把它做完（只有失败的案子，它的用户才能删除；不要在数据库里手动删除）。"
                      f" / Case {case_id} has waited over {CAR_WAIT_H} hours because case {other} of another account is the same car "
                      "and is not finished (two cases of one plate never run in Merimen side by side). Please ask that case's user to "
                      "finish it (its user can delete it only once it has failed; never delete it by hand in the database)."):
                st["car"].append(case_id)
                done.append(f"car:{case_id}")
    fixed = (os.environ.get("WORKER_ALERT_EMAIL") or "").strip()
    kept = [m for m in st["nochrome"] if m not in CHROME_OK]  # review r18: an org whose Chrome works again may be mailed again later
    if kept != st["nochrome"]:
        st["nochrome"] = kept
        _save(st)
    for org, why in list(NO_CHROME.items()):
        mark = chrome_mark(org, why)
        if mark in st["nochrome"] or not fixed:
            continue
        if why == "no_answer":
            if _send(cfg, fixed, "一个账号的工作浏览器没有回应 / An account's worker Chrome does not answer",
                     f"账号 {org} 的工作浏览器已经 10 分钟没有回应。worker 会一直自动再试，用户不用做任何事；它的案子要等浏览器回应才会继续。"
                     "请看一下工作电脑：这个 Chrome 是不是卡住了（worker 不会自己关掉它），或者 CHROME_BIN 的路径对不对。"
                     f" / The worker Chrome of account {org} has not answered for 10 minutes. The worker keeps trying by itself and the user has "
                     "nothing to do, but the account's cases wait until it answers. Please look at the worker computer: does that Chrome hang (the "
                     "worker never closes it), or is the path in CHROME_BIN wrong?"):
                st["nochrome"].append(mark)
                done.append(f"nochrome:{org}")
            continue
        if why == "login":
            zh, en = LOGIN_WAITS.get(relogin.why_not(org) or "", LOGIN_WAITS["unclear"])
            if _send(cfg, fixed, "一个账号的 Merimen 登录一直不成功 / The Merimen login of an account does not work",
                     f"账号 {org} 在 Merimen 被登出，worker 自动重新登录已经 10 分钟还不成功：{zh}。worker 会一直自动再试，用户不用做任何事；它的案子在等。"
                     "请看一下工作电脑和 worker 日志（relogin: 开头的行），也看看 Merimen 的登录页是不是改了。"
                     f" / Merimen logged account {org} out, and the worker has not been able to log in again for 10 minutes: {en}. The worker keeps trying "
                     "by itself and the user has nothing to do, but the account's cases wait. Please check the worker computer and its log (the lines "
                     "that start with relogin:), and whether Merimen changed its login page."):
                st["nochrome"].append(mark)
                done.append(f"login:{org}")
            continue
        if _send(cfg, fixed, "一个账号没有自己的工作浏览器 / An account has no worker Chrome of its own",
                  f"账号 {org} 的 Merimen 登录检查或案子一直在等（{why}）：工作电脑上没有给它开的 Chrome，它的案子会一直排队。"
                  "请按「每个账号一个 Chrome」的上线步骤给它开好（WORKER_CHROME_AUTO 或 WORKER_ORG_ACCOUNTS）。"
                  f" / The Merimen login check or the cases of account {org} keep being held ({why}): no Chrome of its own is set up on the worker "
                  "computer, so its cases wait with no end. Please set one up (WORKER_CHROME_AUTO or WORKER_ORG_ACCOUNTS)."):
            st["nochrome"].append(mark)
            done.append(f"nochrome:{org}")
    for case_id in sorted(LOST_OFTEN) if fixed else ():
        if case_id not in st["lost"]:
            if not _send(cfg, fixed, f"一个案子被 Merimen 登出 {LOST_MAIL} 次 / Merimen logged one case out {LOST_MAIL} times",
                         f"案子 {case_id} 在 6 小时内被 Merimen 登出 {LOST_MAIL} 次：每次都能重新登录，但撑不久，所以做不完。worker 会一直自动再试，用户不用做任何事。"
                         "请看一下是不是有人或别的程序用同一个 Merimen 用户登录、登出，或者 Merimen 改了什么。"
                         f" / Merimen logged case {case_id} out {LOST_MAIL} times within 6 hours: each new login works but does not last, so the case is not "
                         "finished. The worker keeps trying by itself and the user has nothing to do. Please check whether a person or another program logs in "
                         "and out as the same Merimen user, or whether Merimen changed something."):
                continue
            st["lost"].append(case_id)
            done.append(f"lost:{case_id}")
        LOST_OFTEN.discard(case_id)
    stops = _new_stops(repo, st["stops"]) if fixed else []
    if stops and _send(cfg, fixed, f"{len(stops)} 个案子停了，要我们处理 / {len(stops)} case(s) stopped and need us",
                       f"停下的案子：{', '.join(f'{c} ({s})' for _, c, s in stops)}。它们不会再自己重试，用户不用做任何事，要我们来看。"
                       "网站后台的 Workflow 页（/admin/flow?internal=1）用红色标出停下的案子，有车牌和停下的原因。要对案子编号，看 Cases 页"
                       "（/admin/cases?internal=1），那里有编号的前 8 位。脚本的完整输出在工作电脑上："
                       "worker 的 HOME 里的 mrm-bot/worker_batches/案子编号/logs。"
                       f" / Stopped: {', '.join(f'{c} ({s})' for _, c, s in stops)}. Not tried again by themselves, and the user has nothing to do: "
                       "we have to look. The admin Workflow page (/admin/flow?internal=1) shows the stopped cases in red, with the plate and the "
                       "reason; the Cases page (/admin/cases?internal=1) has the first 8 characters of each id. The scripts' whole output is on the "
                       "worker computer, in the worker's HOME: "
                       "mrm-bot/worker_batches/CASE ID/logs."):
        st["stops"] += [i for i, _, _ in stops]
        done += [f"stop:{i}" for i, _, _ in stops]
    if done:
        _save(st)
    return done
