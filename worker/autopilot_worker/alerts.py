"""Owner 2026-11-30 (24/7, brief step 6): tell the owner when the worker needs a person.

- a job running for more than STUCK_MIN minutes with no new line on its case timeline: one mail per job;
- the Anthropic account out of credit or over its limit (agent.py saw it): at most one mail a day.
Mails go to the case org's first member (as the re-login mails). Fixed texts: no case data, no keys."""

from __future__ import annotations

import time

from . import agent

STUCK_MIN = 15
_stuck_mailed: set[int] = set()
_billing_mailed = [0.0]


def _send(cfg, to, subject: str, body: str) -> None:
    from .relogin import _send as send

    send(getattr(cfg, "mailer", None), to, (subject, f"<p>{body}</p>"))


def check(cfg, repo, *, now=time.time) -> list[str]:
    """One pass (housekeeping). -> what was mailed, as fixed words (for tests and the log)."""
    done = []
    try:
        rows = repo.stuck_jobs(STUCK_MIN) if hasattr(repo, "stuck_jobs") else []
    except Exception:  # noqa: BLE001  (not known this pass)
        rows = []
    for j in rows:
        if j["id"] in _stuck_mailed:
            continue
        _stuck_mailed.add(j["id"])
        _send(cfg, lambda org=j["org_id"]: repo.owner_email(org),
              f"{j.get('plate') or ''} 卡住超过 {STUCK_MIN} 分钟 / stuck for over {STUCK_MIN} minutes".strip(),
              f"这个案子的「{j.get('step')}」已经跑了 {STUCK_MIN} 分钟以上，时间线上没有新进度。worker 会按租约自动收回再试；如果一直这样，请看一下工作电脑。"
              f" / This case's {j.get('step')} step has run for over {STUCK_MIN} minutes with no new line on its timeline. The worker takes "
              "it back and tries again when its lease ends; if it keeps happening, please check the worker computer.")
        done.append(f"stuck:{j['id']}")
    seen = agent.BILLING_SEEN[0]
    if seen and now() - _billing_mailed[0] > 24 * 3600 and rows is not None:
        org = None
        try:
            orgs = repo.merimen_work_orgs() if hasattr(repo, "merimen_work_orgs") else set()
            org = sorted(orgs)[0] if orgs else None
        except Exception:  # noqa: BLE001
            org = None
        if org:
            _billing_mailed[0] = now()
            _send(cfg, lambda: repo.owner_email(org), "Claude 额度不足 / Claude credit or limit reached",
                  "worker 里的 Claude 报告额度不足或达到上限，规划和读文件会停下来。请在 Anthropic 账户充值或打开自动充值。"
                  " / Claude on the worker reported no credit left or a usage limit; planning and document reading stop. Please top up the "
                  "Anthropic account or turn on auto-reload.")
            done.append("billing")
    return done
