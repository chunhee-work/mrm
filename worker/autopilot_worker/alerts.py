"""Owner 2026-11-30 (24/7, brief step 6): tell the owner when the worker needs a person.

- a running job that showed no sign of life for STUCK_MIN minutes (no script line, no agent start or end: progress.py): one mail
  per job;
- the Anthropic account out of credit or over its limit (agent.py saw it): at most one mail a day;
- the rules checkout failed to pull PULL_FAILS_ALERT times in a row (rules.py): one mail until a pull works again.
Mails go to WORKER_ALERT_EMAIL when it is set, else to the first member of an org with Merimen work (as the re-login mails); with
neither, nothing is marked sent and the next pass tries again. What was mailed is kept in a small file (alerts state, next to the
worker's lock files), so a crash-restart loop does not mail again. Fixed texts: no case data, no keys."""

from __future__ import annotations

import json
import os
import tempfile
import time

from . import agent, progress, rules

STUCK_MIN = 15


def _state_path() -> str:
    return os.path.join(os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir(), f"mrm-alerts-{os.getuid()}.json")


def _load() -> dict:
    try:
        d = json.load(open(_state_path(), encoding="utf-8"))
        return {"stuck": [int(x) for x in d.get("stuck", [])][-200:], "billing": float(d.get("billing") or 0), "pull": bool(d.get("pull"))}
    except (OSError, ValueError, TypeError):
        return {"stuck": [], "billing": 0.0, "pull": False}


def _save(st: dict) -> None:
    try:
        p = _state_path()
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"stuck": st["stuck"][-200:], "billing": st["billing"], "pull": st["pull"]}, f)
        os.replace(p + ".tmp", p)
    except OSError:
        pass


def _owner_to(repo, org=None):
    """The alert address: WORKER_ALERT_EMAIL, else the given org's owner, else the first org with Merimen work. None = nobody."""
    fixed = (os.environ.get("WORKER_ALERT_EMAIL") or "").strip()
    if fixed:
        return fixed
    if org is None:
        try:
            orgs = repo.merimen_work_orgs() if hasattr(repo, "merimen_work_orgs") else set()
            org = sorted(orgs)[0] if orgs else None
        except Exception:  # noqa: BLE001
            org = None
    if not org:
        return None
    return lambda: repo.owner_email(org)


def _send(cfg, to, subject: str, body: str) -> None:
    from .relogin import _send as send

    send(getattr(cfg, "mailer", None), to, (subject, f"<p>{body}</p>"))


def check(cfg, repo, *, now=time.time) -> list[str]:
    """One pass (housekeeping). -> what was mailed, as fixed words (for tests and the log)."""
    done = []
    st = _load()
    rows = progress.quiet(STUCK_MIN * 60)
    for j in rows:
        if j["id"] in st["stuck"]:
            continue
        st["stuck"].append(j["id"])
        _send(cfg, _owner_to(repo, j["org_id"]),
              f"{j.get('plate') or ''} 卡住超过 {STUCK_MIN} 分钟 / stuck for over {STUCK_MIN} minutes".strip(),
              f"这个案子的「{j.get('step')}」已经 {STUCK_MIN} 分钟以上没有任何进度。worker 会按租约自动收回再试；如果一直这样，请看一下工作电脑。"
              f" / This case's {j.get('step')} step has shown no progress for over {STUCK_MIN} minutes. The worker takes "
              "it back and tries again when its lease ends; if it keeps happening, please check the worker computer.")
        done.append(f"stuck:{j['id']}")
    seen = agent.BILLING_SEEN[0]
    if seen and now() - st["billing"] > 24 * 3600:
        to = _owner_to(repo)
        if to:
            st["billing"] = now()
            _send(cfg, to, "Claude 额度不足 / Claude credit or limit reached",
                  "worker 里的 Claude 报告额度不足或达到上限，规划和读文件会停下来。请在 Anthropic 账户充值或打开自动充值。"
                  " / Claude on the worker reported no credit left or a usage limit; planning and document reading stop. Please top up the "
                  "Anthropic account or turn on auto-reload.")
            done.append("billing")
    fails = rules.PULL_STATE["fails"]
    if fails == 0 and st["pull"]:
        st["pull"] = False  # a pull worked again: a new streak may mail again
        done.append("pull_ok")
    elif fails >= rules.PULL_FAILS_ALERT and not st["pull"]:
        to = _owner_to(repo)
        if to:
            st["pull"] = True
            _send(cfg, to, "规则仓库更新失败 / The rules repo could not be updated",
                  f"worker 已连续 {fails} 次没能从规则仓库拉到最新版本，案子在用上一次的版本继续跑。请检查工作电脑的 GitHub 登录或网络。"
                  f" / The worker failed to pull the rules repo {fails} times in a row; cases run on the last commit it has. Please check "
                  "the worker computer's GitHub login or network.")
            done.append("pull")
    if done:
        _save(st)
    return done
