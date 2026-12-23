"""Environment. Values stay in the process environment; this module only reads names."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass


def _on(env: dict[str, str], name: str) -> bool:
    return env.get(name, "") == "on"


# The switches that bring an older way of one step back (egm-mac/design.md, "Pause and rollback"). All stand on the new way; the scripts read
# theirs with the same three words (tools/batch/mrm.py switched_off, tools/step2)
OLDER_WAY = ("LANES", "HEADSTART_EARLY", "SETTLE_POLL", "WORKER_SLIM", "WORKER_PLAN_BESIDE_PHOTOS", "MANUAL_PRICES", "HINGE_CMT_RULE", "UNTICK_THATCHAM")


def switched_off(name: str, env=None) -> bool:
    return str((os.environ if env is None else env).get(name) or "").strip().lower() in ("0", "off", "no")


def older_way_lines(env) -> list[str]:
    """What the worker says at its start about these switches: which older ways are on, and a value that means neither on nor off."""
    out = ["older way of a step asked for: " + (", ".join(n for n in OLDER_WAY if switched_off(n, env)) or "none")]
    for n in OLDER_WAY:
        v = str(env.get(n) or "").strip().lower()
        seconds = n == "SETTLE_POLL" and v.replace(".", "", 1).isdigit()
        if v and not switched_off(n, env) and not seconds and v not in ("1", "on", "yes", "true"):
            out.append(f"WARNING: {n} is set to a value that means neither on nor off: the usual way of this step stays on. Write {n}=off to go back to the older one.")
    return out


def default_chrome() -> str:
    """The program that is started as Chrome when CHROME_BIN is not set."""
    return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" if sys.platform == "darwin" else "google-chrome"


def _transport(raw: str | None) -> str:
    v = (raw or "http").strip().lower()
    if v not in ("http", "tcp"):
        raise ValueError("DB_TRANSPORT must be http or tcp")
    return v


SLOTS_MAX = 200  # owner 2026-12-05: "100 cases at the same time", no fixed cap; each case is a tab in the one Chrome, as on the Mac
STOP_MAX = 85  # WORKER_STOP_SECONDS stays below the supervisor's 130 s stop timeout (Linux unit TimeoutStopSec; on the Mac, launchd ExitTimeOut)


def _slots(raw: str | None) -> int:
    """WORKER_SLOTS: 1 (default, one job at a time as before) to SLOTS_MAX. Each slot holds one Playwright connection (~60 MB)."""
    v = (raw or "1").strip()
    if not v.isdigit() or not 1 <= int(v) <= SLOTS_MAX:
        raise ValueError(f"WORKER_SLOTS must be 1 to {SLOTS_MAX}")
    return int(v)


def parse_accounts(spec: str) -> dict[str, int]:
    """`default:9222,sinar:9223` -> {account: port}. Empty is one profile on 9222."""
    out: dict[str, int] = {}
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        key, _, port = part.partition(":")
        if not _account_key(key) or not port.isdigit():
            raise ValueError("bad WORKER_ACCOUNTS")
        n = int(port)
        if not 1024 <= n <= 65535:
            raise ValueError("bad port")
        out[key] = n
    return out or {"default": 9222}


def parse_org_accounts(spec: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        org, _, key = part.partition(":")
        if not org or not _account_key(key):
            raise ValueError("bad WORKER_ORG_ACCOUNTS")
        out[org] = key
    return out


def _account_key(key: str) -> bool:
    return bool(key) and len(key) <= 40 and all(c.isalnum() or c in "-_" for c in key)


def account_for(org_id: str, accounts: dict[str, int], org_map: dict[str, str], *, single_fallback: bool | None = None) -> str | None:
    """One Chrome profile per Merimen login. Several profiles and no mapping: do not guess. single_fallback (default: on unless
    WORKER_CHROME_AUTO=on, plan #254): with one profile and no mapping every org uses it. In auto mode an unmapped org gets its
    own Chrome instead, never the single static one."""
    if org_id in org_map:
        return org_map[org_id] if org_map[org_id] in accounts else None
    if single_fallback is None:
        import os

        single_fallback = (os.environ.get("WORKER_CHROME_AUTO") or "").strip().lower() != "on"
    if single_fallback and len(accounts) == 1:
        return next(iter(accounts))
    return None


def _r2(e):
    from .blobstore import r2_from_env

    r = r2_from_env(e)
    if r is None and any((e.get(k) or "").strip() for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")):
        import sys

        # names only, never values: the website may already store files on R2 that this worker then cannot read
        print("R2 is only partly set up (needs R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET): using Vercel Blob",
              file=sys.stderr, flush=True)
    return r


@dataclass(frozen=True)
class Config:
    database_url: str
    blob_token: str
    hf_token: str
    hf_repo: str
    ext_connect: bool
    photo_worker: bool
    merimen_writes: bool
    merimen_login: bool
    org_limit: int
    worker_id: str
    state_dir: str
    accounts: dict[str, int]
    org_accounts: dict[str, str]
    chrome_bin: str
    pred_bs: int
    poll_seconds: float
    model_dir: str
    db_transport: str = "http"
    lease_seconds: int = 900
    worker_ui: bool = False
    retention_days: int = 90
    mailer: object | None = None
    worker_submit: bool = False
    merimen_relogin: bool = False  # MERIMEN_RELOGIN=on (needs MERIMEN_LOGIN=on): log in again by itself with the saved login (plan #133)
    job_max_seconds: int = 1800  # WORKER_JOB_MAX_SECONDS (30 min: a Phase A takes ~4 min, so a hung create shows within the hour): a job still running after this gets one warning line (pool.py)
    stop_seconds: int = 80  # WORKER_STOP_SECONDS: on stop, how long running jobs may still finish (below the supervisor's 130 s stop timeout: Linux TimeoutStopSec, Mac launchd ExitTimeOut)
    slots: int = 1  # WORKER_SLOTS: jobs this process runs at the same time, each in its own thread and Merimen tab (plan #150)
    hf_revision: str = ""  # HF_MODEL_REVISION: the photo-model repo commit to use; empty = whatever is there at the first download
    merimen_dryrun: bool = False  # MERIMEN_DRYRUN=on: fill Merimen's create form, never save. While it is on nothing is written anywhere in Merimen
    r2: object | None = None  # R2_ACCOUNT_ID/R2_ACCESS_KEY_ID/R2_SECRET_ACCESS_KEY/R2_BUCKET: case files on Cloudflare R2 (blobstore.R2)
    login_only: bool = False  # WORKER_LOGIN_ONLY=on (2026-12-02, Mac migration login test): only heartbeat + Merimen login/re-login run;
    # no job is ever claimed and no follow-up job is enqueued, so a process testing login never touches a real case

    @property
    def store(self):
        """Where case files are: the R2 bucket when it is set up, else the Vercel Blob token ("" = none)."""
        return self.r2 or self.blob_token

    @property
    def live_writes(self) -> bool:
        """Merimen may be changed only when BOTH switches are on and MERIMEN_DRYRUN is off (README): a photo, Step 2 or save step never
        writes with one switch alone, and never while the dry run is on."""
        return self.merimen_writes and self.worker_submit and not self.merimen_dryrun

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Config":
        e = dict(os.environ if env is None else env)
        state = e.get("WORKER_STATE") or "/var/lib/autopilot-worker"
        # a /Users/ WORKER_STATE used to mean a dev's own Mac path leaked in; on a real Mac host (2026-12-02) it is correct
        if sys.platform != "darwin" and state.startswith("/Users/"):
            raise ValueError("WORKER_STATE must be a Linux path")
        return cls(
            database_url=e.get("DATABASE_URL", ""),
            blob_token=(e.get("BLOB_READ_WRITE_TOKEN") or "").strip(),
            r2=_r2(e),
            hf_token=e.get("HF_TOKEN", ""),
            hf_repo=e.get("HF_MODEL_REPO") or "chunhee00/mrm-photo-model",
            ext_connect=_on(e, "EXT_CONNECT"),
            photo_worker=_on(e, "PHOTO_WORKER"),
            merimen_writes=_on(e, "MERIMEN_WRITES"),
            merimen_login=_on(e, "MERIMEN_LOGIN"),
            # unset: as many running jobs per org as there are slots, so one user's cases fill every slot (owner 2026-11-28)
            org_limit=max(1, int(e.get("ORG_CONCURRENCY") or _slots(e.get("WORKER_SLOTS")))),
            slots=_slots(e.get("WORKER_SLOTS")),
            job_max_seconds=max(600, int(e.get("WORKER_JOB_MAX_SECONDS") or "1800")),
            stop_seconds=min(STOP_MAX, max(0, int(e.get("WORKER_STOP_SECONDS") or "80"))),
            worker_id=(e.get("WORKER_ID") or "worker")[:40],
            state_dir=state,
            accounts=parse_accounts(e.get("WORKER_ACCOUNTS", "")),
            org_accounts=parse_org_accounts(e.get("WORKER_ORG_ACCOUNTS", "")),
            chrome_bin=e.get("CHROME_BIN") or default_chrome(),
            pred_bs=max(1, int(e.get("PRED_BS") or "4")),
            poll_seconds=float(e.get("POLL_SECONDS") or "2"),
            model_dir=e.get("PHOTO_MODEL_DIR") or os.path.join(state, "photo-model"),
            hf_revision=(e.get("HF_MODEL_REVISION") or "").strip(),
            db_transport=_transport(e.get("DB_TRANSPORT")),
            lease_seconds=max(60, int(e.get("JOB_LEASE_SECONDS") or "900")),
            worker_ui=_on(e, "WORKER_UI"),
            retention_days=max(1, int(e.get("SCREENSHOT_RETENTION_DAYS") or "90")),
            worker_submit=_on(e, "WORKER_SUBMIT"),
            merimen_dryrun=_on(e, "MERIMEN_DRYRUN"),
            merimen_relogin=_on(e, "MERIMEN_RELOGIN") and _on(e, "MERIMEN_LOGIN"),
            login_only=_on(e, "WORKER_LOGIN_ONLY"),
        )
