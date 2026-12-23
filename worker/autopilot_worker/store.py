"""Postgres. Statements use parameters. Session tokens are not selected and not written."""

from __future__ import annotations

import json
import os
import re
import sys

from .case_lines import EVENT_MAX, event_rows

SCRIPT_ROWS = 40  # rows a Mac script run may add to the case timeline (mac_phase.TIMELINE_HEADERS + TIMELINE_LINES fit inside)
from .db import make_db
from .gate import worker_gate
from .jobs import (AGAIN_LINE, AGAIN_SQL, CLAIM_SQL, NEWEST_JOB, SAME_CAR, SAME_CAR_COND, SAME_CAR_NO_WS, SAME_CAR_COND_NO_WS, CLAIM_SQL_NO_WORKSHOPS, GIVE_BACK_SQL, RECLAIM_SQL, STOP_LINE,
                   STOP_MESSAGE, STOPPED, TOUCH_SQL,
                   backoff_seconds, claim_params, max_tries, tried)
from .login_page import VERIFY_TRIES, VERIFY_WAITS
from .pipeline import Outcome

# how long a queued login check waits, by the times the saved password has been typed already
VERIFY_WAIT_SQL = "CASE login_attempts " + " ".join(f"WHEN {i} THEN interval '{int(s)} seconds'" for i, s in enumerate(VERIFY_WAITS, 1)) + " END"
LOST_EVENT = "Merimen logged out during"  # the event every logout put-back writes (loop.session_lost_outcome); its own count of these is only for the log
LOST_WINDOW = "6 hours"

# Create was pressed in Merimen for the case (%s, twice) and no case id is known: a row of the step `create_submitted`, one at a time. A later
# `create_cleared` row ends it: Merimen refused the form, or the operator found nothing in Merimen. web/src/lib/case-delete.ts reads the same two
# steps (a test pins them): such a case is never refunded without the warning that Merimen may hold one
CREATE_PRESSED_SQL = """
INSERT INTO case_events (case_id, step, message)
SELECT %s, 'create_submitted', 'Create pressed in Merimen'
WHERE NOT EXISTS (
  SELECT 1 FROM case_events s WHERE s.case_id = %s AND s.step = 'create_submitted'
    AND NOT EXISTS (SELECT 1 FROM case_events c WHERE c.case_id = s.case_id AND c.step = 'create_cleared' AND c.id > s.id))
RETURNING id
"""


def _plate_turn(x: str) -> str:
    """Whose turn it is among the open cases of one plate: 0 = it has its Merimen case, 1 = Create was pressed for it and nobody knows yet
    whether a case was made, 2 = neither."""
    return (f"(CASE WHEN {x}.merimen_caseid IS NOT NULL THEN 0 WHEN EXISTS (SELECT 1 FROM case_events e WHERE e.case_id = {x}.id"
            " AND e.step = 'create_submitted'"
            " AND NOT EXISTS (SELECT 1 FROM case_events n WHERE n.case_id = e.case_id AND n.step = 'create_cleared' AND n.id > e.id)) THEN 1 ELSE 2 END)")


PLATE_AHEAD_SQL = f"""
SELECT me.plate, o.org_id = me.org_id FROM cases me
JOIN jobs mj ON mj.id = %s AND mj.case_id = me.id  -- this job (kept so a job of another case never answers)
JOIN cases o ON o.id <> me.id AND upper(replace(o.plate, ' ', '')) = upper(replace(me.plate, ' ', ''))
WHERE me.id = %s
  AND o.deleted_at IS NULL AND o.status NOT IN ('done', 'failed')
  AND btrim(coalesce(me.plate, '')) <> ''
  -- (two Phase jobs of the plate running at once are kept apart by the host's plate lock, loop._plate_lock, not here)
  -- between its steps (waiting for 完成, stopped): the one with a Merimen case goes first, then one whose Create was pressed (it may have
  -- made a case, so this one could be a second case of the same claim: review 2026-12-23), then the one uploaded first. The pressed one
  -- counts inside one firm only: another firm works in its own Merimen account, and jobs.SAME_CAR keeps the two apart from the first run on
  AND (o.merimen_caseid IS NOT NULL OR (o.org_id = me.org_id AND {_plate_turn("o")} = 1))
  AND ({_plate_turn("o")}, o.created_at, o.id) < ({_plate_turn("me")}, me.created_at, me.id)
LIMIT 1
"""
PLATE_BUSY = "plate_busy"
# a Phase job claimed while the org waits for the automatic re-login (another job's logout): never a try (egm-mac r13)
SESSION_WAIT = "session_wait"
# requeues that give the claim's try back: they never ran anything in Merimen. A Chrome restart under a run
# ("chrome_restarted") uses a try, so a run that keeps losing its Chrome ends after the job's last try like any other retry
RESTARTED = "worker_restart"  # the worker was stopped (a deploy) and killed the job's script: put back at once, the try given back
WAITS = ("create_busy", PLATE_BUSY, SESSION_WAIT, "chrome_wait", RESTARTED)
GIVE_BACK = WAITS  # plan #254's name

_DETAIL_BAD = ("cfid", "cftoken", "http", "password=")


# the claim's Phase A wait for the case's photo model (jobs.py), so a Phase A the claim would not take holds no Chrome
PHOTO_WAIT = """AND NOT (EXISTS (SELECT 1 FROM jobs pm WHERE pm.case_id = j.case_id AND pm.step = 'photo_model' AND pm.state IN ('queued', 'running')
  AND NOT (c.photos_claude_at IS NOT NULL AND c.photos_claude_at >= pm.created_at::timestamptz)
  AND EXISTS (SELECT 1 FROM worker_runtimes w WHERE coalesce(w.photo_model, '') <> '' AND w.seen_at > now() - interval '15 minutes'))
  AND EXISTS (SELECT 1 FROM case_photos cp WHERE cp.case_id = j.case_id AND cp.final_name IS NULL AND cp.named_by IS DISTINCT FROM 'dinov2'))"""


def lost_wait_seconds(count: int) -> int:
    """How long a job waits after Merimen logged the worker out `count` times for this case (no cap on the number of logouts, owner
    2026-12-11): 30 s, then 1, 2, 4, 8 min, at most 15 min, so a session that keeps being cut is not hit with a login every minute."""
    return min(30 * 2 ** max(int(count or 1) - 1, 0), 900)


def _one_line(sql: str) -> str:
    """A multi-line SQL fragment as one line: `--` comment lines dropped (joined, they would comment out the rest)."""
    return " ".join(ln.strip() for ln in sql.splitlines() if ln.strip() and not ln.strip().startswith("--"))


def clean_detail(detail: str | None) -> str | None:
    if not detail:
        return None
    if any(b in detail.lower() for b in _DETAIL_BAD):
        raise ValueError("detail")
    return detail[:80]


def _missing_0010(e: Exception) -> bool:
    """True only when migration 0010's table or column does not exist yet (Postgres 42P01 / 42703)."""
    code = str(getattr(e, "sqlstate", None) or getattr(getattr(e, "diag", None), "sqlstate", None) or getattr(e, "code", None) or "")  # DbError.code (both transports); sqlstate kept for a raw psycopg error
    text = str(e).lower()
    return code in ("42P01", "42703") or ("does not exist" in text and ("photo_upload_log" in text or "photos_snapshot" in text))


# What Merimen holds now: the list the last live Phase A uploaded (not a Phase A that found photos there already or stopped), or the list a later live Phase B uploaded or relabelled to and
# verified (only such a row keeps its snapshot). A Phase B run again (names changed during Step 2, or a failed checks job and 完成
# again) then compares Merimen with the names the first Phase B left there, not with the model's Phase A names.
LAST_PHOTO_LIST_SQL = (
    "SELECT photos FROM photo_upload_log WHERE case_id = %s AND mode = 'live' AND ((phase = 'A' AND action = 'upload') OR "
    "(phase = 'B' AND snapshot IS NOT NULL AND action IN ('upload', 'relabel_reorder'))) ORDER BY created_at DESC, id DESC LIMIT 1"
)


def _missing_workshops(e: Exception) -> bool:
    """The workshop tables come with migration 0014: a missing table is "not there yet", not an error."""
    t = str(e)
    # only a missing table or column. A permission error (42501) must NOT land here: it would quietly use the wrong workshop.
    return "42P01" in t or "42703" in t or "does not exist" in t


# The same login + consent conditions the claim statement checks (jobs.CLAIM_SQL), so a row is only asked for when a
# Phase A job could really be claimed once Chrome is connected.
ENSURE_SESSIONS_SQL = """
INSERT INTO worker_sessions (org_id, account_key, status, wanted, last_seen_at, detail)
SELECT mc.org_id, 'default', 'idle', 'start', now(), 'auto'
FROM merimen_credentials mc
JOIN ext_org_settings g ON g.org_id = mc.org_id
WHERE mc.verify_state = 'ok' AND NOT mc.blocked
  AND g.enabled AND btrim(coalesce(g.consent_reference, '')) <> ''
  AND EXISTS (SELECT 1 FROM ext_consents k WHERE k.org_id = mc.org_id)
ON CONFLICT (org_id) DO UPDATE SET wanted = 'start', detail = 'auto', last_seen_at = now()
WHERE worker_sessions.wanted = 'none' AND worker_sessions.status <> 'stopped'
RETURNING org_id
"""


def _paused_steps() -> str:
    """The steps a blocked login parks: on the Mac-script path the checks job needs no login, so it is never parked (egm-mac r20/r22)."""
    from . import mac_phase

    return "('phase_a', 'phase_b')" if mac_phase.enabled() else "('phase_a', 'phase_b', 'checks')"


def pause_statements(org_id: str, event: str, *, only_if_state: str | None = None) -> list[tuple[str, object]]:
    """Pause the org's Merimen jobs and move its open cases to waiting_user with one case event. Shared by the save-time check
    (store.finish_verify) and the re-login (relogin.py). only_if_state: run only while the login row is in that state AND blocked,
    so a re-login whose guarded block did not change the row (the user saved again meanwhile) pauses nothing."""
    p = {"org": org_id, "event": str(event)[:400], "state": only_if_state}
    # updated_at = now(): the row was blocked by THIS transaction (now() is the transaction's start), not by an earlier check
    guard = (" AND EXISTS (SELECT 1 FROM merimen_credentials WHERE org_id = %(org)s AND verify_state = %(state)s AND blocked AND updated_at = now())"
             if only_if_state else "")
    # on the Mac-script path the checks job needs no login (it only deletes files and marks the case done): never parked by a
    # blocked login, so a finished case is not shown as waiting for one and its files leave the host (egm-mac r20)
    from . import mac_phase

    mac = mac_phase.enabled()
    steps = _paused_steps()
    moved = "('phase_a', 'phase_b')" if mac else "('phase_a', 'phase_b', 'checking')"
    return [
        (
            """
            -- queued jobs only: a running one (another slot of this worker) ends with its own outcome; a row paused under it would
            -- be resumed later and run its step a second time (plan #150 I2). Until the login is ok again the claim takes none.
            UPDATE jobs SET state = 'paused', locked_by = NULL, locked_at = NULL
            WHERE state = 'queued' AND step IN """ + steps + """
              AND case_id IN (SELECT id FROM cases WHERE org_id = %(org)s)""" + guard,
            p,
        ),
        (
            """
            WITH moved AS (
              UPDATE cases SET status = 'waiting_user'
              WHERE org_id = %(org)s AND deleted_at IS NULL AND status IN """ + moved + """
                -- only a case with a Merimen job to resume: one without (just read, its Phase A not queued yet) would sit at
                -- waiting_user for ever, since the resume only wakes paused jobs (review 2026-12-18). Its Phase A is queued by the
                -- follow-up and waits for the login in the claim.
                AND EXISTS (SELECT 1 FROM jobs pj WHERE pj.case_id = cases.id AND pj.state IN ('paused', 'queued', 'running') AND pj.step IN """ + steps + """)""" + guard + """
              RETURNING id
            )
            INSERT INTO case_events (case_id, step, message) SELECT id, 'login', %(event)s FROM moved
            """,
            p,
        ),
    ]


class PgRepo:
    def __init__(self, url: str, transport: str = "http", db=None):
        self.db = db or make_db(url, transport)
        self.ports = {"one_port": True, "org_ports": ""}  # jobs.port_map of the config; set by the worker at start (set_ports)

    def set_ports(self, accounts: dict, org_accounts: dict, auto: bool = False) -> None:
        from .jobs import port_map

        self.ports = port_map(accounts, org_accounts, auto)

    def record_llm_call(self, row: dict) -> None:
        """One llm_calls row for a Jev (TypeSafe) call: the same ledger the web app writes, so /admin/cost can show it. cost_usd stays NULL
        (no price known). Needs migration 0016 (INSERT for the worker role); until it is applied the insert is refused and the caller skips it."""
        self.db.execute(
            "INSERT INTO llm_calls (request_id, user_id, org_id, case_id, purpose, model, input_tokens, output_tokens, latency_ms, ok, error_class) "
            "SELECT %s, c.created_by, c.org_id, %s, %s, %s, %s::bigint, %s::bigint, %s::int, %s::boolean, %s FROM (SELECT 1) one LEFT JOIN cases c ON c.id = %s::text "
            # no conflict target: "ON CONFLICT (request_id)" needs SELECT on that column, and the worker role has INSERT only (0016)
            "ON CONFLICT DO NOTHING",
            (row["request_id"], row.get("case_id"), row["purpose"], row["model"], row["input_tokens"], row["output_tokens"],
             row.get("latency_ms"), bool(row["ok"]), row.get("error_class"), row.get("case_id")),
        )

    def session_lost_count(self, case_id: str) -> int:
        """Put-backs because Merimen logged out (LOST_EVENT) for this case in the last LOST_WINDOW (only the wait after a logout grows with it, there is no cap)."""
        rows = self.db.execute(
            "SELECT count(*) FROM case_events WHERE case_id = %s AND message LIKE %s AND at > now() - %s::interval",
            (case_id, LOST_EVENT + "%", LOST_WINDOW),
        )
        return int(rows[0][0]) if rows else 0

    def was_put_back(self, job: dict) -> bool:
        """THIS job was put back before because Merimen logged out (a put-back requeues the same job, so its event is newer than the
        job itself; a later job of the same step is newer than the event). However long the re-login took, and a retry in between
        does not end it. Used by Phase A photos only (photo_sync.phase_a: resume a clean start, else a hand fix); documents stop on any partial set anyway."""
        rows = self.db.execute(
            "SELECT EXISTS (SELECT 1 FROM case_events e JOIN jobs j ON j.id = %s WHERE e.case_id = %s AND e.step = %s AND e.message LIKE %s"
            " AND e.at >= j.created_at)",
            (job["id"], job["case_id"], job["step"], LOST_EVENT + "%"),
        )
        return bool(rows and rows[0][0])

    def plate_ahead(self, job_id: int, case_id: str) -> tuple[str, bool] | None:
        """Owner 2026-12-05: two cases of one plate never run together (the Mac scripts keep plate-keyed files in ~/mrm-bot, so one
        case's estimate could land in the other Merimen case). Between its steps, another open case of the plate that already has
        a Merimen case holds this one back (the one uploaded first between two that both have one), and so does one of the same firm
        whose Create was pressed with no known result. Running jobs are kept apart by the host plate lock (loop._plate_lock). Returns
        (plate, the other case is in this case's org) when this job must wait; open = not done, failed or deleted. The files are shared
        by every account on the host, so another org's case counts."""
        rows = self.db.execute(PLATE_AHEAD_SQL, (job_id, case_id))
        return (str(rows[0][0]), bool(rows[0][1])) if rows else None

    def next_work(self, lease_seconds: int = 900) -> tuple[float | None, float | None]:
        """Seconds until the earliest work of a worker: a queued job (its not_before, 0 when due), a running one whose lease has run out
        (0: reclaim_stale puts it back), or the check of a saved login (its next try, or the end of one that was cut off). And the same for the
        earliest work that comes due later than doorbell.EXTEND. None = no such work. The doorbell gate keeps full mode while the first is
        small, and wakes at the second (plan #273)."""
        from .doorbell import EXTEND

        rows = self.db.execute(
            """SELECT MIN(w), MIN(w) FILTER (WHERE w > %s) FROM (
                 SELECT GREATEST(0, EXTRACT(EPOCH FROM (COALESCE(not_before, now()) - now()))) AS w FROM jobs WHERE state = 'queued'
                 UNION ALL
                 -- a running row counts with the time left on its lease (0 when stale): a job orphaned by a crash or a lost
                 -- answer is picked up when the lease ends, not at the safety-net pass (review 2026-12-18)
                 SELECT GREATEST(0, EXTRACT(EPOCH FROM (COALESCE(locked_at, now() - (%s || ' seconds')::interval) + (%s || ' seconds')::interval - now())))
                 FROM jobs WHERE state = 'running'
                 UNION ALL
                 -- without these two the second or third try of a login check waited for the next ring or the daily sweep
                 SELECT CASE WHEN login_attempts = 0 THEN 0 ELSE GREATEST(0, EXTRACT(EPOCH FROM (updated_at + """ + VERIFY_WAIT_SQL + """ - now()))) END
                 FROM merimen_credentials WHERE verify_state = 'queued' AND login_attempts < """ + str(VERIFY_TRIES) + """
                 UNION ALL
                 SELECT GREATEST(0, EXTRACT(EPOCH FROM (updated_at + interval '15 minutes' - now()))) FROM merimen_credentials WHERE verify_state = 'checking'
               ) t""", (int(EXTEND), int(lease_seconds), int(lease_seconds)))
        soonest, later = rows[0] if rows else (None, None)
        return None if soonest is None else float(soonest), None if later is None else float(later)

    def heartbeat(self, worker_id: str, model: str, chrome_ok: bool) -> None:
        from . import doorbell

        doorbell.beat(worker_id, model, chrome_ok)  # R2 copy (plan #273): the website takes the fresher of it and the row below
        if doorbell.is_quiet():
            return  # a quiet pass touches no Neon
        self.db.execute(
            """
            INSERT INTO worker_runtimes (id, seen_at, photo_model, chrome_ok)
            VALUES (%s, now(), %s, %s)
            ON CONFLICT (id) DO UPDATE
              SET seen_at = now(), photo_model = EXCLUDED.photo_model, chrome_ok = EXCLUDED.chrome_ok
            """,
            # photo_model = the model repo only on a worker that runs it (PHOTO_WORKER=on): the website's "not available" rule
            # listens to these heartbeats only, so a photo job no worker can take shows Retry after 15 minutes
            (worker_id, model[:120] if os.environ.get("PHOTO_WORKER", "") == "on" else "", chrome_ok),
        )

    def host_stats(self, worker_id: str, stats_json: str) -> None:
        """The host's CPU / GPU / memory / slots for the admin Workflow page (host_stats.report). Only this worker's own row."""
        from . import doorbell

        doorbell.host(stats_json)  # rides in the R2 heartbeat file (the website stamps its time from R2's own clock)
        if doorbell.is_quiet():
            return
        # "at" is stamped with the database's clock: the website compares it with the same clock, so a drifting Mac clock cannot make
        # fresh numbers look stale (or stale ones fresh)
        self.db.execute("UPDATE worker_runtimes SET host_stats = %s::jsonb || jsonb_build_object('at', floor(extract(epoch FROM now()))::bigint) WHERE id = %s",
                        (stats_json, worker_id))

    def gate(self, org_id: str, *, env_on: bool) -> str:
        if not env_on:
            return "off"
        rows = self.db.execute(
            """
            SELECT g.enabled, g.consent_reference,
                   EXISTS (SELECT 1 FROM ext_consents k WHERE k.org_id = g.org_id) AS consented
            FROM ext_org_settings g WHERE g.org_id = %s
            """,
            (org_id,),
        )
        row = rows[0] if rows else None
        if not row:
            return worker_gate(env_on=True, enabled=False, consent_reference=None, consented=False)
        return worker_gate(env_on=True, enabled=bool(row[0]), consent_reference=row[1], consented=bool(row[2]))

    def claim(self, *, ext_connect: bool, worker_id: str, org_limit: int = 1, skip_orgs=(), one_chrome: bool = False, no_create: bool = False, no_photo: bool = False):
        """no_photo: a photo model job already runs in this process (one at a time: each run loads the model on the CPU), so no second
        one is claimed. Else 20 uploads at once filled every slot with photo jobs waiting on that lock and no Phase A / B of any firm
        got a slot (review 2026-12-18)."""
        from .mac_phase import enabled as _mac

        params = claim_params(ext_connect, org_limit, worker_id, skip_orgs, one_chrome, no_create, getattr(self, "ports", None),
                              mac=_mac(), photo=os.environ.get("PHOTO_WORKER", "") == "on" and not no_photo)
        try:
            rows = self.db.execute(CLAIM_SQL, params)
        except Exception as e:  # migration 0019/0014 not applied: claim as before (nothing can be confirmed without it)
            # only a missing table or column of the workshop gate itself; anything else (a permission, another object) stays an error
            if not (_missing_workshops(e)
                    and any(n in str(e) for n in ("merimen_case_workshop", "merimen_workshops", "confirmed_at"))):
                raise
            rows = self.db.execute(CLAIM_SQL_NO_WORKSHOPS, params)
        if not rows:
            return None
        r = rows[0]
        job = {"id": r[0], "case_id": r[1], "step": r[2], "attempts": r[3], "org_id": r[4]}
        if len(r) > 5:  # a Phase A of a case with no Merimen case yet makes the case: one at a time (WORKER_SLOTS > 1)
            job["create"] = bool(r[5]) and r[2] == "phase_a"
        return job

    def reclaim_stale(self, lease_seconds: int = 900, running=()) -> int:
        """running: ids this process still runs (slot threads); their rows are never put back or failed under them."""
        keep = ",".join(str(int(i)) for i in running)
        return len(self.db.execute(RECLAIM_SQL, (int(lease_seconds), keep)))

    def reclaim_orphans(self, worker_id: str, running=(), older_than: int = 60, give_back: bool = False, fresh_within: int = -1) -> int:
        """Rows this worker id holds as running that no slot of this process runs: back to the queue at once, not after the whole
        lease. Only one worker process runs per id (the start lock), so such a row has no owner. After a restart the try stays
        counted (a job that kills the worker must still end after its last try, and the second run stays the strict one);
        give_back is for a claim whose answer was lost, where nothing ran: fresh_within (seconds) limits it to a row locked during that
        claim. Review 2026-12-18."""
        from .jobs import ORPHAN_SQL

        keep = ",".join(str(int(i)) for i in running)
        return len(self.db.execute(ORPHAN_SQL, (1 if give_back else 0, worker_id, int(older_than), int(fresh_within), int(max(fresh_within, 0)), keep)))

    def case_ends(self, ids) -> dict:
        """{case id: (plate, ended)} for the ids that exist. ended: deleted or done, and no job of it is running now."""
        rows = self.db.execute(
            "SELECT c.id::text, COALESCE(c.plate, ''), (c.deleted_at IS NOT NULL OR c.status = 'done') "
            "AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.case_id = c.id AND j.state = 'running') "
            "FROM cases c WHERE c.id::text = ANY(string_to_array(%s, ','))",
            (",".join(str(i) for i in ids),),
        )
        return {str(r[0]): (str(r[1] or ""), bool(r[2])) for r in rows}

    def still_mine(self, job_id, worker_id: str) -> bool:
        """The job row is still running under this worker: the outcome batch did not land."""
        rows = self.db.execute("SELECT 1 FROM jobs WHERE id = %s AND state = 'running' AND locked_by = %s", (job_id, worker_id))
        return bool(rows)

    def chrome_taken_by_other(self, org_id: str, port: int) -> bool:
        """jobs.CHROME_TAKEN_SQL: another org owns the Chrome port this org is given (WORKER_SLOTS > 1)."""
        from .jobs import CHROME_TAKEN_SQL

        rows = self.db.execute(CHROME_TAKEN_SQL, {"org": org_id, "port": int(port), **getattr(self, "ports", {"one_port": True, "org_ports": ""})})
        return bool(rows and rows[0][0])

    def login_orgs(self) -> list[tuple[str, int | None]]:
        """Every org whose Merimen login may have been typed into a worker Chrome, with the port its session row names (if any): any
        session row or any saved login, also stopped or blocked ones (WORKER_SLOTS > 1, the session holder: egm r20, r21)."""
        rows = self.db.execute("SELECT org_id, port FROM worker_sessions UNION SELECT org_id, NULL FROM merimen_credentials")
        return [(str(r[0]), None if r[1] is None else int(r[1])) for r in rows if r and r[0]]

    def chrome_used_by_other(self, org_id: str, port: int) -> bool:
        """jobs.CHROME_USED_SQL: another org already takes part on this Chrome port, owner or not (WORKER_SLOTS > 1)."""
        from .jobs import CHROME_USED_SQL

        rows = self.db.execute(CHROME_USED_SQL, {"org": org_id, "port": int(port), **getattr(self, "ports", {"one_port": True, "org_ports": ""})})
        return bool(rows and rows[0][0])

    def give_back(self, job_id: int, worker_id: str) -> None:
        """Undo a claim of a job this process still has in a slot (plan #150 I2): queued again in 30 s, its try not counted."""
        self.db.execute(GIVE_BACK_SQL, (int(job_id), worker_id))

    def touch_job(self, job_id: int, worker_id: str) -> bool:
        """Renew the lease. False means the job is no longer ours."""
        return bool(self.db.execute(TOUCH_SQL, (job_id, worker_id)))

    def load(self, case_id: str) -> dict:
        c = self.db.execute(
            """
            SELECT id, org_id, status, plate, case_data, photos_done_at, merimen_caseid, car_model,
                   (SELECT count(*) FROM case_files f WHERE f.case_id = cases.id),
                   (SELECT count(*) FROM case_photos p WHERE p.case_id = cases.id),
                   created_by, merimen_extid
            FROM cases WHERE id = %s
            """,
            (case_id,),
        )[0]
        # the photo model (owner 2026-12-01): EVERY photo of the case in upload order (orig_n = the file-name order the Mac uses),
        # because the model looks at each photo's neighbours; "needs" = its model name did not come from this model yet (migration 0022)
        # and the write would land (after 完成 only a photo the adjuster renamed), so the timeline line is true.
        # (No SQL comment before SELECT: HttpDb retries only a statement that starts with SELECT.)
        photos = self.db.execute(
            """
            SELECT p.id, p.src_name, p.blob_path, p.orig_n,
                   p.named_by IS DISTINCT FROM 'dinov2' AND (p.final_name IS NOT NULL OR c.photos_done_at IS NULL),
                   p.final_name IS NOT NULL, p.final_name IS NULL AND p.name_state <> 'named'
            FROM case_photos p JOIN cases c ON c.id = p.case_id
            WHERE p.case_id = %s
            ORDER BY p.orig_n, p.id
            """,
            (case_id,),
        )
        files = self.db.execute(
            "SELECT id, kind, blob_url, original_name FROM case_files WHERE case_id = %s ORDER BY id",
            (case_id,),
        )
        desk = self.db.execute(
            "SELECT id, src_name, final_name, model_name, content_hash, blob_path, version FROM case_photos WHERE case_id = %s ORDER BY position, id",
            (case_id,),
        )
        extras = self.db.execute("SELECT name FROM case_extras WHERE case_id = %s ORDER BY id", (case_id,))
        snapshot, a_photos = self._photo_sync_state(case_id)
        return {
            "id": c[0], "org_id": c[1], "status": c[2], "plate": c[3], "case_data": c[4],
            "photos_done_at": c[5].isoformat() if c[5] else None,
            "merimen_caseid": c[6], "car_model": c[7], "file_count": c[8], "photo_count": c[9],
            "created_by": c[10], "merimen_extid": c[11],
            "photos": [{"id": p[0], "src_name": p[1], "file": p[1], "blob_path": p[2], "orig_n": p[3], "needs": bool(p[4]),
                        "by_hand": bool(p[5]) if len(p) > 5 else False,  # the adjuster named it
                        "waiting": bool(p[6]) if len(p) > 6 else True} for p in photos],  # no name of any kind yet
            "files": [{"id": f[0], "kind": f[1], "url": f[2], "name": f[3]} for f in files],
            # the whole desk in order (photo step of Phase A/B), the parts with no photo, the fingerprint taken at 完成, and the list Phase A uploaded
            # touched: the user saved this photo's name at least once (the website counts it up at every save and nothing else does): also a
            # name they confirmed as it stood, which is stored as no name of their own
            "desk": [{"id": d[0], "src_name": d[1], "final_name": d[2], "model_name": d[3], "content_hash": d[4], "blob_path": d[5],
                      "touched": int(d[6] or 0) > 0} for d in desk],
            "extras": [e[0] for e in extras],
            "photos_snapshot": snapshot,
            "phase_a_photos": a_photos,
        }

    def _photo_sync_state(self, case_id: str):
        """(fingerprint taken at 完成, the list Phase A uploaded). Before migration 0010 there is neither: (None, [])."""
        try:
            snap = self.db.execute("SELECT photos_snapshot FROM cases WHERE id = %s", (case_id,))
            logged = self.db.execute(
                LAST_PHOTO_LIST_SQL,
                (case_id,),
            )
        except Exception as e:  # only "the 0010 table/column is not there yet" is tolerated; a transient DB error fails the job instead of skipping the check
            if not _missing_0010(e):
                raise
            return None, []
        photos = logged[0][0] if logged else []
        if isinstance(photos, str):
            photos = json.loads(photos)
        return (snap[0][0] if snap else None), [{"id": p["id"], "src": p["src"], "name": p["name"], "ftype": p.get("fileType") or p.get("ftype"), "position": p.get("position")} for p in photos]

    def still_final(self, case_id: str, snapshot: str | None) -> bool:
        """Asked before every Merimen photo write: Done still pressed and nothing edited since the fingerprint was taken."""
        rows = self.db.execute("SELECT photos_done_at IS NOT NULL, photos_snapshot FROM cases WHERE id = %s", (case_id,))
        # a missing snapshot is "not final": a case with no fingerprint (done before 0010, or never snapshotted) is never written to
        return bool(rows) and bool(rows[0][0]) and snapshot is not None and rows[0][1] == snapshot

    def session_status(self, org_id: str) -> str:
        rows = self.db.execute("SELECT status FROM worker_sessions WHERE org_id = %s", (org_id,))
        return rows[0][0] if rows else "idle"

    def ensure_sessions(self) -> list[str]:
        """Item 7 (2026-11-27): nothing ever created a worker_sessions row, so Phase A was never claimed. An org whose saved
        Merimen login checked ok (not blocked) and whose consent is complete (ext_org_settings.enabled + consent_reference +
        an ext_consents row) gets a row asking for its Chrome session. A row someone stopped (status 'stopped') is left alone,
        and a row already asking (start/stop) is not touched. No login happens here: sync_sessions only opens the profile."""
        rows = self.db.execute(ENSURE_SESSIONS_SQL)
        return [r[0] for r in rows]

    def chrome_work(self) -> dict[str, object]:
        """Plan #254 "work" for an auto Chrome: org -> earliest created_at of a job the claim would take once the org's Chrome is
        logged in (the claim's own rules, without the session one: a queued Phase A past the workshop Confirm, a queued Phase B whose
        photos are done; a checks job too when MAC mode is off), a running Merimen step, or a saved login waiting for its first
        check. A job that waits for the user (workshop Confirm, consent off, a blocked login) never holds a Chrome."""
        from .jobs import WS_GATE
        from .mac_phase import enabled

        try:
            return self._chrome_work(_one_line(WS_GATE), enabled())
        except Exception as e:  # noqa: BLE001
            if not _missing_workshops(e):
                raise
            return self._chrome_work("", enabled(), same_car=SAME_CAR_NO_WS)  # no workshop tables yet: no Confirm can be asked (as the claim's fallback)

    def same_car_waits(self) -> list[tuple[str, str]]:
        """Plan #254 section F: (case, the other org's case that goes first) for each case whose queued Phase A or B waits for
        the same car now. The long-wait mail times the wait itself, from the first pass it sees it."""
        def q(cond):
            return self.db.execute(
                "SELECT c.id, min(cq.id) FROM cases c JOIN jobs j ON j.case_id = c.id JOIN cases cq ON " + _one_line(cond)
                + " WHERE c.deleted_at IS NULL AND j.state = 'queued'"
                " AND (j.step = 'phase_a' OR (j.step = 'phase_b' AND c.photos_done_at IS NOT NULL))"  # not one that waits for its user
                " GROUP BY c.id")  # one case that goes first per waiting case, always the same one

        try:
            rows = q(SAME_CAR_COND)
        except Exception as e:  # noqa: BLE001
            if not _missing_workshops(e):
                raise
            rows = q(SAME_CAR_COND_NO_WS)  # review r20: before migration 0019, as the claim's fallback
        return [(str(r[0]), str(r[1])) for r in rows if r and r[0]]

    def stop_lines(self) -> list[tuple[int, str, str, str]]:
        """(event id, case, step, line) of the newest stop of the last 3 days of each case whose newest Merimen step is given up, for the
        stop mail (alerts.py). Its failed job stays when a new 完成 or new files make a newer one (Try again uses the same row): that case runs
        again or is done, so its old stop is not mailed as one that waits (web/src/lib/case-stop-server.ts reads the newest job too)."""
        rows = self.db.execute(
            "SELECT DISTINCT ON (e.case_id) e.id, e.case_id, e.step, e.message"
            " FROM jobs j JOIN cases c ON c.id = j.case_id JOIN case_events e ON e.case_id = j.case_id AND e.step = j.step"
            " WHERE j.state = 'failed' AND j.step IN ('phase_a', 'phase_b', 'checks') AND c.deleted_at IS NULL AND c.status <> 'done'"
            " AND NOT EXISTS (SELECT 1 FROM jobs n WHERE n.case_id = j.case_id AND n.id > j.id AND n.step IN ('phase_a', 'phase_b', 'checks'))"
            " AND e.at > now() - interval '3 days' AND e.message ~ %s ORDER BY e.case_id, e.id DESC", (STOP_LINE,))
        return sorted((int(r[0]), str(r[1]), str(r[2]), str(r[3])) for r in rows)

    def stopped_cases(self) -> list[tuple[str, str, str, str, str]]:
        """(case, org, plate, step, line) of every case that stopped and that nothing will move by itself, oldest first: what the website's
        page calls a stopped case. The line is "" for a job that ended without one."""
        rows = self.db.execute(f"SELECT c.id, c.org_id, c.plate, j.step, ({STOP_MESSAGE}) FROM cases c {NEWEST_JOB} WHERE {STOPPED} ORDER BY c.created_at, c.id",
                               {"stop": STOP_LINE, "again": AGAIN_LINE + "%"})
        return [tuple(str(x or "") for x in r) for r in rows]

    def start_again(self, case_id: str, org_id: str) -> bool:
        """What "Try again" on the website does, for a stopped case of any kind; False = it is not stopped any more."""
        return bool(self.db.execute(AGAIN_SQL, {"case": case_id, "org": org_id, "line": f"{AGAIN_LINE}: put back by us"}))

    def _chrome_work(self, ws_gate: str, mac: bool, same_car: str = SAME_CAR) -> dict[str, object]:
        checks = "" if mac else " OR (j.step = 'checks' AND c.status IN ('checking', 'waiting_user'))"
        running = "('phase_a', 'phase_b')" if mac else "('phase_a', 'phase_b', 'checks')"
        rows = self.db.execute(
            "SELECT org_id, min(at) FROM ("
            " SELECT c.org_id, j.created_at AS at FROM jobs j JOIN cases c ON c.id = j.case_id WHERE c.deleted_at IS NULL AND ("
            f" (j.state = 'running' AND j.step IN {running})"
            " OR (j.state = 'queued' AND ("
            "  (j.step = 'phase_a' AND c.status IN ('phase_a', 'waiting_user') " + ws_gate + " " + _one_line(PHOTO_WAIT) + ")"
            "  OR (j.step = 'phase_b' AND c.status IN ('waiting_user', 'phase_b') AND c.photos_done_at IS NOT NULL)" + checks +
            " ) AND NOT (j.step IN ('phase_a', 'phase_b') AND " + _one_line(same_car) + ")" +  # waits for the same car: no Chrome
            " AND EXISTS (SELECT 1 FROM merimen_credentials mc WHERE mc.org_id = c.org_id AND mc.verify_state = 'ok' AND NOT mc.blocked)"
            " AND EXISTS (SELECT 1 FROM ext_org_settings g WHERE g.org_id = c.org_id AND g.enabled"
            " AND btrim(coalesce(g.consent_reference, '')) <> '')"
            " AND EXISTS (SELECT 1 FROM ext_consents k WHERE k.org_id = c.org_id)"
            # a stopped session is never claimed (the claim wants it connected): its queued jobs hold no Chrome
            " AND NOT EXISTS (SELECT 1 FROM worker_sessions s WHERE s.org_id = c.org_id AND s.status = 'stopped')))"
            # a saved login waiting for its check needs the org's Chrome too (verify_once types it there), also while `blocked` still stands
            # from the login it replaces: only this check lifts it (review 2026-12-22: such a firm got no Chrome, so it was never checked)
            # (a check left at 'checking' by a worker that died mid-check is no work after 15 min: verify_once ends it or queues it again)
            " UNION ALL SELECT org_id, updated_at FROM merimen_credentials WHERE verify_state = 'queued'"
            " OR (verify_state = 'checking' AND updated_at > now() - interval '15 minutes')"
            ") w GROUP BY org_id"
        )
        return {str(r[0]): r[1] for r in rows if r and r[0]}

    def credential_orgs(self) -> set[str]:
        """Every org with a merimen_credentials row, blocked or not (plan #254 clean-up)."""
        return {str(r[0]) for r in self.db.execute("SELECT org_id FROM merimen_credentials") if r and r[0]}

    def last_job_at(self) -> dict[str, float]:
        """org -> newest jobs.created_at of any step, as epoch seconds (plan #254 retention)."""
        rows = self.db.execute(
            "SELECT c.org_id, extract(epoch FROM max(j.created_at)) FROM jobs j JOIN cases c ON c.id = j.case_id GROUP BY c.org_id")
        return {str(r[0]): float(r[1]) for r in rows if r and r[0] and r[1] is not None}

    def orgs_on_ports(self, ports) -> list[str]:
        """Orgs whose session row sits on one of these (static) ports, not stopped, with a saved login that is not blocked (plan #254
        start check)."""
        ps = ",".join(str(int(p)) for p in ports)
        rows = self.db.execute(
            "SELECT s.org_id FROM worker_sessions s JOIN merimen_credentials m ON m.org_id = s.org_id "
            "WHERE s.port = ANY(string_to_array(%s, ',')::int[]) AND s.status <> 'stopped' AND NOT m.blocked", (ps,))
        return [str(r[0]) for r in rows if r and r[0]]

    def merimen_work_orgs(self) -> set[str]:
        """Orgs with a Merimen job waiting or running (owner 2026-11-30: log in only when a job needs Merimen). A checks job counts
        only off MAC mode: in MAC mode it reads nothing in Merimen (pipeline.handle_job)."""
        from .mac_phase import enabled

        steps = "('phase_a', 'phase_b')" if enabled() else "('phase_a', 'phase_b', 'checks')"
        rows = self.db.execute(
            "SELECT DISTINCT c.org_id FROM jobs j JOIN cases c ON c.id = j.case_id "
            f"WHERE j.step IN {steps} AND j.state IN ('queued', 'running', 'paused')"
        )
        return {str(r[0]) for r in rows}

    def wanted(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT org_id, account_key, status, wanted, port FROM worker_sessions WHERE wanted IN ('start', 'stop')"
        )
        return [{"org_id": r[0], "account_key": r[1], "status": r[2], "wanted": r[3], "port": r[4]} for r in rows]

    def set_session(self, org_id: str, *, status: str, wanted: str, account: str | None, port: int | None, detail: str | None) -> None:
        detail = clean_detail(detail)
        self.db.execute(
            """
            INSERT INTO worker_sessions (org_id, account_key, port, status, wanted, last_seen_at, detail)
            VALUES (%s, %s, %s, %s, %s, now(), %s)
            ON CONFLICT (org_id) DO UPDATE SET
              account_key = EXCLUDED.account_key, port = EXCLUDED.port, status = EXCLUDED.status,
              wanted = EXCLUDED.wanted, last_seen_at = now(), detail = EXCLUDED.detail
            """,
            (org_id, account or "default", port, status, wanted, detail),
        )

    def apply(self, job: dict, outcome: Outcome, guard: str | None = None) -> None:
        """All writes of one outcome go out as one transaction (one HTTPS request on the http transport).
        guard (a worker id, on every send of a job outcome): the batch fails as a whole unless the job row is still running under that
        worker. The row lock makes it wait for a first send that is still in flight, so the two can never both land."""
        state = outcome.job_state
        st: list[tuple[str, object]] = []
        if guard:
            st.append((
                "SELECT 1 / count(*) FROM (SELECT 1 FROM jobs WHERE id = %s AND state = 'running' AND locked_by = %s FOR UPDATE) q",
                (job["id"], guard),
            ))
        gave_up = False
        attempts = int(job.get("attempts") or 1)  # review r10: the "queued" branch below uses it too
        if outcome.job_state == "requeue":
            # put back with a wait (jobs.not_before, migration 0007), and only so many times: `attempts` is the number of claims so far
            # only waited for another case's create or plate, the org's re-login, or the account's own Chrome (plan #254): never a try
            busy = outcome.error in WAITS
            gave_up = attempts >= max_tries(job.get("step")) and not outcome.session_lost and not busy
            state = "failed" if gave_up else "queued"
        if outcome.session_lost and state == "queued":
            # Merimen logged out half way: the claim's try is given back, and the session waits for the re-login before the next claim
            st.append((
                "UPDATE jobs SET state = 'queued', locked_by = NULL, locked_at = NULL, attempts = GREATEST(attempts - 1, 0), "
                "not_before = now() + (%s || ' seconds')::interval WHERE id = %s AND state = 'running'",
                (str(lost_wait_seconds(outcome.lost_count)), job["id"]),
            ))
            st.append((
                "UPDATE worker_sessions SET status = 'expired', detail = 'not_logged_in' WHERE org_id = %s AND status = 'connected'",
                (job["org_id"],),
            ))
        elif outcome.error in WAITS and state == "queued":
            st.append((
                "UPDATE jobs SET state = 'queued', locked_by = NULL, locked_at = NULL, attempts = GREATEST(attempts - 1, 0), "
                "not_before = now() + (%s || ' seconds')::interval WHERE id = %s AND state = 'running'",
                ("120" if outcome.error == PLATE_BUSY else "60", job["id"]),  # session wait: 60 s, the re-login is quick
            ))
        elif outcome.job_state == "hold":
            st.append(("UPDATE jobs SET locked_at = now() WHERE id = %s AND state = 'running'", (job["id"],)))
        elif state == "queued":
            st.append((
                "UPDATE jobs SET state = 'queued', locked_by = NULL, locked_at = NULL, not_before = now() + (%s || ' seconds')::interval WHERE id = %s AND state = 'running'",
                (str(backoff_seconds(attempts)), job["id"]),
            ))
        elif state == "paused" and outcome.invalidate:
            # the saved login was refused before any script ran: the try is given back, so the case has not started (plan #254 F:
            # a refused login never holds a car)
            st.append((
                "UPDATE jobs SET state = 'paused', locked_by = NULL, locked_at = NULL, attempts = GREATEST(attempts - 1, 0) "
                "WHERE id = %s AND state = 'running'",
                (job["id"],),
            ))
        else:
            st.append((
                "UPDATE jobs SET state = %s, locked_by = NULL, locked_at = NULL WHERE id = %s AND state = 'running'",
                (state, job["id"]),
            ))
        if outcome.invalidate:
            st.append((
                "UPDATE merimen_credentials SET blocked = true, verify_state = %s, updated_at = now() WHERE org_id = %s",
                (outcome.verify_state or "bad_credentials", job["org_id"]),
            ))
            st.append((
                """
                UPDATE jobs SET state = 'paused', locked_by = NULL, locked_at = NULL
                WHERE state = 'queued' AND id <> %s AND step IN """ + _paused_steps() + """
                  AND case_id IN (SELECT id FROM cases WHERE org_id = %s)
                """,
                (job["id"], job["org_id"]),
            ))
        # still final: 完成 pressed with the fingerprint Phase B wrote (else the web app cleared it meanwhile and the case waits)
        final_sql, final_args = ("", ())
        if outcome.require_snapshot is not None:
            final_sql, final_args = (" AND photos_done_at IS NOT NULL AND photos_snapshot = %s", (outcome.require_snapshot,))
        if final_sql:
            # one row lock before the checks below, so a web write cannot land between them (each statement re-reads the row)
            st.append(("SELECT 1 FROM cases WHERE id = %s FOR UPDATE", (job["case_id"],)))
            if outcome.total_rm:  # the estimate is saved in Merimen either way
                st.append(("UPDATE cases SET total_rm = %s WHERE id = %s", (outcome.total_rm, job["case_id"])))
        error = outcome.error or (((outcome.stop_error + ": " if outcome.stop_error else "") + "gave up after %d tries" % attempts) if gave_up else None)
        if outcome.error in WAITS + ("chrome_restarted",) and state == "queued":
            error = None  # waiting for another create is not a problem of this case: its error stays as it was (only the event)
        if job.get("step") == "photo_model" and error == "worker error" and state == "queued":
            # a photo run that broke once and is tried again is not the case's stop reason: the case's own error (a Phase A stop)
            # stays, and a later good photo run leaves nothing to clear (review 2026-12-18)
            error = None
        # a retry that ran out with a stop of its own (a photo list never readable) waits for a person like that stop does, so the
        # Done press can start Phase B (followup_steps wants waiting_user / phase_b; a first Phase A would else stay phase_a)
        status = outcome.case_status or ("waiting_user" if gave_up and outcome.stop_error else None)
        # a logout put-back that keeps the case number it wrote leaves the case's error as it was
        if status or outcome.merimen_caseid or outcome.pending_doc or outcome.done or error:
            st.append((
                """
                UPDATE cases SET
                  status = COALESCE((SELECT CASE WHEN x.v = 'phase_b' AND cases.photos_done_at IS NULL THEN 'waiting_user' ELSE x.v END FROM (SELECT %s::text AS v) x), status),
                  merimen_caseid = COALESCE(%s, merimen_caseid),
                  merimen_extid = COALESCE(%s, merimen_extid),
                  total_rm = COALESCE(%s, total_rm),
                  pending_doc = COALESCE(%s, pending_doc),
                  error = """ + ("COALESCE(%s, error)" if outcome.session_lost or (outcome.error in GIVE_BACK + ("chrome_restarted",) and state == "queued") else "%s") + """,
                  done_at = CASE WHEN %s THEN now() ELSE done_at END
                WHERE id = %s AND deleted_at IS NULL""" + (
                    # the website keeps its read lease and the read's failure reason in cases.error while it reads: a photo job's
                    # error never overwrites those (review 2026-12-18)
                    " AND status NOT IN ('uploaded', 'reading', 'failed', 'pending_doc')" if job.get("step") == "photo_model" else "") + final_sql,
                (
                    status, outcome.merimen_caseid, outcome.merimen_extid, outcome.total_rm,
                    outcome.pending_doc, error, bool(outcome.done), job["case_id"],
                ) + final_args,
            ))
        for row in event_rows(outcome.created or ""):  # the create line of the run that made the case, before what came after it
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT %s, %s, %s WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s" + final_sql + ")",
                (job["case_id"], job["step"], row, job["case_id"]) + final_args,
            ))
        for row in (outcome.script_lines or [])[:SCRIPT_ROWS]:  # WORKER_MAC_SCRIPTS: the batch scripts' own lines for this case, in order
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT %s, %s, %s WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s" + final_sql + ")",
                (job["case_id"], job["step"], row[:400], job["case_id"]) + final_args,
            ))
        # a photo job queued before the user's Claude choice writes no name, so it does not say it named any (web chooseClaude)
        claude_after = (" AND NOT (photos_claude_at IS NOT NULL AND photos_claude_at >= (SELECT created_at::timestamptz FROM jobs WHERE id = %s))", (job["id"],)) \
            if job.get("step") == "photo_model" else ("", ())
        # a same-plate wait is asked every 2 min for as long as the other case is open: its line is written once, not each time
        once = (" AND NOT EXISTS (SELECT 1 FROM case_events e1 WHERE e1.case_id = %s AND e1.message = %s"
                " AND e1.id = (SELECT max(e2.id) FROM case_events e2 WHERE e2.case_id = %s))") if outcome.error in (PLATE_BUSY, SESSION_WAIT) else ""
        if outcome.create_pressed:  # before `event`: a stop stays the newest row of its case
            st.append((CREATE_PRESSED_SQL, (job["case_id"], job["case_id"])))
        event = (outcome.event or "").strip()
        # a long event is cut into rows between its step lines (plan #178 §4), in order. A line that ends the step (STOP_LINE) stays ONE row,
        # however long: the website and the stop mail read from that row why the case stands
        for row in [event[:EVENT_MAX]] if re.match(STOP_LINE, event) else event_rows(event):
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT %s, %s, %s WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s" + final_sql + claude_after[0] + ")" + once,
                (job["case_id"], job["step"], row, job["case_id"]) + final_args + claude_after[1] + ((job["case_id"], row, job["case_id"]) if once else ()),
            ))
        if outcome.summary:  # the playbook 09 completion line: its own row, under the same final-state check as `event`
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT %s, %s, %s WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s" + final_sql + ")",
                (job["case_id"], job["step"], outcome.summary[:400], job["case_id"]) + final_args,
            ))
        if gave_up:
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT %s, %s, %s WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s)",
                (job["case_id"], job["step"], f"Stopped after {tried(attempts)}. It will not be tried again by itself.", job["case_id"]),
            ))
        for line in (outcome.extra_events or [])[:4]:
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT %s, 'jev_check', %s WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s AND deleted_at IS NULL) "
                "AND NOT EXISTS (SELECT 1 FROM case_events WHERE case_id = %s AND step = 'jev_check' AND message = %s)",
                (job["case_id"], line[:400], job["case_id"], job["case_id"], line[:400]),
            ))
        if outcome.stale_event and final_sql:
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT %s, %s, %s WHERE NOT EXISTS (SELECT 1 FROM cases WHERE id = %s" + final_sql + ")",
                (job["case_id"], job["step"], outcome.stale_event[:400], job["case_id"]) + final_args,
            ))
        for step in outcome.enqueue:
            # the photo model: one queued per case, and never while the user's "Name with Claude instead" stands (web chooseClaude)
            pm = " AND (coalesce(car_model, '') NOT IN ('', 'OTHER') OR coalesce(case_data->'client_vehicle'->>'model', '') <> '')" \
                " AND (photos_claude_at IS NULL OR NOT EXISTS (SELECT 1 FROM organizations o WHERE o.id = cases.org_id AND o.photo_fallback = 'ask')) AND NOT EXISTS (SELECT 1 FROM jobs WHERE case_id = cases.id AND step = 'photo_model' AND state = 'queued')" if step == "photo_model" else \
                " AND photos_done_at IS NOT NULL" if step == "phase_b" else ""  # 完成 taken back while Phase A ran: the next press queues it
            # review r14: never a second open Phase B of the case (a Try again re-queued the stopped one while Phase A ran)
            one = " AND NOT EXISTS (SELECT 1 FROM jobs WHERE case_id = cases.id AND step = 'phase_b' AND id <> %s AND state IN ('queued', 'running', 'paused'))" \
                if step == "phase_b" else ""
            st.append((
                "INSERT INTO jobs (case_id, step, state) SELECT %s, %s, 'queued' WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s" + final_sql + pm + one + ")",
                (job["case_id"], step, job["case_id"]) + final_args + ((job["id"],) if one else ()),
            ))
        ok_ids = [int(r["id"]) for r in outcome.photo_rows or [] if not r.get("failed") and r.get("id") is not None]
        if ok_ids:
            # the model's names replace Claude's on a case already arranged: the website arranges the opening shots again (finalizeNaming),
            # unless 完成 was pressed or the user moved photos (photos_rev past the website's own arrangement). Only when a shown Claude
            # name is replaced or a photo without a name gets one (checked before the writes below; a Retry after a failed run, whose
            # empty arrangement was stored): an upload after an arrangement clears photos_arranged_rev, so it never re-arranges
            marks = ", ".join(["%s"] * len(ok_ids))
            st.append((
                "UPDATE cases SET photos_arranged_at = NULL WHERE id = %s AND photos_done_at IS NULL"
                " AND photos_rev = coalesce(photos_arranged_rev, 0)"
                " AND NOT (photos_claude_at IS NOT NULL AND photos_claude_at >= (SELECT created_at::timestamptz FROM jobs WHERE id = %s))"
                f" AND EXISTS (SELECT 1 FROM case_photos WHERE case_id = %s AND final_name IS NULL AND (named_by = 'claude' OR model_name IS NULL) AND id IN ({marks}))",
                (job["case_id"], job["id"], job["case_id"], *ok_ids),
            ))
        for row in outcome.photo_rows or []:
            if row.get("failed"):
                st.append((
                    """
                    UPDATE case_photos SET name_state = 'failed', name_error = %s
                    WHERE id = %s AND case_id = %s AND final_name IS NULL AND name_state <> 'named'
                      AND NOT EXISTS (SELECT 1 FROM cases WHERE id = %s AND photos_claude_at IS NOT NULL
                                      AND photos_claude_at >= (SELECT created_at::timestamptz FROM jobs WHERE id = %s))
                    """,
                    (str(row.get("name_error") or "worker: failed")[:200], row["id"], job["case_id"], job["case_id"], job["id"]),
                ))
            else:
                # owner 2026-12-01: the model's name replaces any name that did not come from it (Claude's on cases named before),
                # never final_name (what the adjuster typed). After 完成 the shown names are frozen: a photo the adjuster did not
                # rename then keeps its name (its model name IS the shown name), so only renamed photos get the model's name as "Was".
                st.append((
                    """
                    UPDATE case_photos
                    SET name_state = 'named', model_name = %s, confidence = %s, alts = %s::jsonb,
                        how = %s, name_error = NULL, named_at = now(), named_by = 'dinov2', model_rev = %s
                    WHERE id = %s AND case_id = %s AND named_by IS DISTINCT FROM 'dinov2'
                      AND (final_name IS NOT NULL OR NOT EXISTS (SELECT 1 FROM cases WHERE id = %s AND photos_done_at IS NOT NULL))
                      -- the user chose Claude after this job was queued (web chooseClaude): the names Claude gives stay
                      AND NOT EXISTS (SELECT 1 FROM cases WHERE id = %s AND photos_claude_at IS NOT NULL
                                      AND photos_claude_at >= (SELECT created_at::timestamptz FROM jobs WHERE id = %s))
                    """,
                    (row.get("model_name"), row.get("confidence"), json.dumps(row.get("alts") or []), row.get("how") or "model",
                     row.get("model_rev"), row["id"], job["case_id"], job["case_id"], job["case_id"], job["id"]),
                ))
        if outcome.photo_fail:
            st.append((
                """
                UPDATE case_photos SET name_state = 'failed', name_error = %s
                WHERE case_id = %s AND final_name IS NULL AND name_state IN ('pending', 'running')
                  AND NOT EXISTS (SELECT 1 FROM cases WHERE id = %s AND photos_claude_at IS NOT NULL
                                  AND photos_claude_at >= (SELECT created_at::timestamptz FROM jobs WHERE id = %s))
                """,
                (outcome.photo_fail[:200], job["case_id"], job["case_id"], job["id"]),
            ))
        if outcome.photo_log:
            r = outcome.photo_log
            st.append((
                """
                INSERT INTO photo_upload_log (case_id, phase, mode, action, merimen_count, photos, would, corrections, snapshot, note)
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s)
                """,
                (
                    job["case_id"], r["phase"], r["mode"], r["action"], r.get("merimen_count"), json.dumps(r.get("photos") or []),
                    json.dumps(r.get("would") or {}), json.dumps(r.get("corrections") or []), r.get("snapshot"), r.get("note"),
                ),
            ))
        if outcome.step2_log:
            r = outcome.step2_log
            st.append((
                """
                INSERT INTO step2_log (case_id, mode, action, plan, "check", ai, playbook, note)
                VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s)
                """,
                (job["case_id"], r["mode"], r["action"], json.dumps(r.get("plan") or {}), json.dumps(r.get("check") or {}),
                 json.dumps(r.get("ai") or {}), r.get("playbook"), r.get("note")),
            ))
        for L in outcome.learning or []:
            # the adjuster's final names for the photo model; a name changed after an undo + Done again is updated and taken again
            st.append((
                """
                INSERT INTO photo_learning (case_id, org_id, photo_id, content_hash, blob_path, model_name, label, changed)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (case_id, photo_id) DO UPDATE
                SET label = EXCLUDED.label, changed = EXCLUDED.changed, model_name = EXCLUDED.model_name, updated_at = now(),
                    exported_at = CASE WHEN photo_learning.label = EXCLUDED.label THEN photo_learning.exported_at ELSE NULL END
                """,
                (job["case_id"], job["org_id"], L["photo_id"], L.get("content_hash"), L.get("blob_path") or "", L.get("model_name"), L["label"], L["changed"]),
            ))
        if outcome.browser_minutes and outcome.browser_minutes != "0":
            st.append(("INSERT INTO usage (case_id, browser_minutes) VALUES (%s, %s)", (job["case_id"], outcome.browser_minutes)))
        self.db.batch(st)

    def take_learning(self, limit: int = 5000) -> list[dict]:
        """The learning rows not yet taken into a training build (oldest first); marks them taken in the same statement."""
        rows = self.db.execute(
            """
            UPDATE photo_learning SET exported_at = now()
            WHERE id IN (SELECT id FROM photo_learning WHERE exported_at IS NULL ORDER BY id LIMIT %s)
            RETURNING case_id, org_id, photo_id, content_hash, blob_path, model_name, label, changed
            """,
            (limit,),
        )
        return [{"case_id": r[0], "org_id": r[1], "photo_id": r[2], "content_hash": r[3], "blob_path": r[4], "model_name": r[5], "label": r[6], "changed": r[7]} for r in rows]

    def followup_cases(self) -> list[tuple[dict, list[dict]]]:
        try:
            cases = self.db.execute(
                """
                SELECT id, org_id, status, photos_done_at, merimen_caseid, photos_snapshot, extract(epoch from photos_done_at), error
                FROM cases
                WHERE status IN ('phase_a', 'waiting_user', 'phase_b') AND deleted_at IS NULL
                """
            )
        except Exception as e:  # before migration 0010: no snapshot, no photo log; any other error fails the job
            if not _missing_0010(e):
                raise
            cases = [tuple(c[:5]) + (None, c[5], c[6] if len(c) > 6 else None) for c in self.db.execute(
                "SELECT id, org_id, status, photos_done_at, merimen_caseid, extract(epoch from photos_done_at), error FROM cases WHERE status IN ('phase_a', 'waiting_user', 'phase_b') AND deleted_at IS NULL"
            )]
        if not cases:
            return []
        by_case: dict[str, list[dict]] = {c[0]: [] for c in cases}
        for case_id, step, state, created in self.db.execute(
            # by the ids just read, never by the case status again: a case that changed status between the two statements would be
            # judged with an empty job list, and "never had this job" queues a stray Phase A / B (review r4)
            "SELECT case_id, step, state, extract(epoch from created_at) FROM jobs WHERE case_id::text = ANY(string_to_array(%s, ','))",
            (",".join(str(c[0]) for c in cases),),
        ):
            by_case.setdefault(case_id, []).append({"step": step, "state": state, "created_epoch": float(created) if created is not None else None})
        # photos still without a name (never named, or the website reset them for the model): the photo model's follow-up
        waiting = dict(self.db.execute(
            "SELECT case_id, count(*)::int FROM case_photos p WHERE final_name IS NULL AND name_state IN ('pending', 'failed') "
            "AND case_id IN (SELECT id FROM cases WHERE status IN ('phase_a', 'waiting_user', 'phase_b') AND deleted_at IS NULL) "
            # not a case Claude names on the website (a website with PHOTO_WORKER off, or the user's Claude choice): this worker cannot
            # see that setting, so a case with a Claude name is left to the website, which queues the model itself when it is on
            "AND NOT EXISTS (SELECT 1 FROM case_photos q WHERE q.case_id = p.case_id AND ((q.name_state = 'running' AND q.final_name IS NULL "
            "  AND q.claimed_at > now() - interval '10 minutes') "
            "  OR (q.named_by = 'claude' AND q.final_name IS NULL))) "
            "GROUP BY case_id"
        ) or [])
        return [
            ({"id": c[0], "org_id": c[1], "status": c[2], "photos_done_at": c[3].isoformat() if c[3] else None, "merimen_caseid": c[4],
              "photos_snapshot": c[5], "done_epoch": float(c[6]) if c[6] is not None else None,
              "error": c[7] if len(c) > 7 else None, "waiting_photos": int(waiting.get(c[0]) or 0)}, by_case[c[0]])
            for c in cases
        ]

    def enqueue(self, case_id: str, step: str) -> None:
        if step == "photo_model":  # at most one queued per case: the website may have queued it a moment ago
            self.db.execute(
                "INSERT INTO jobs (case_id, step, state) SELECT %s, 'photo_model', 'queued' "
                "WHERE NOT EXISTS (SELECT 1 FROM jobs WHERE case_id = %s AND step = 'photo_model' AND state = 'queued')"
                # no car model yet (a failed read): the model waits for it, as on the website (queuePhotoModel)
                " AND EXISTS (SELECT 1 FROM cases WHERE id = %s AND (coalesce(car_model, '') NOT IN ('', 'OTHER')"
                "  OR coalesce(case_data->'client_vehicle'->>'model', '') <> ''))"
                # the user chose Claude, while the organisation still allows it (website queuePhotoModel)
                " AND NOT EXISTS (SELECT 1 FROM cases WHERE id = %s AND photos_claude_at IS NOT NULL"
                "  AND EXISTS (SELECT 1 FROM organizations o WHERE o.id = cases.org_id AND o.photo_fallback = 'ask'))",
                (case_id, case_id, case_id, case_id),
            )
            return
        # only while the case is still where that step belongs: the follow-up was decided on a read a moment old (review r4)
        need = {"phase_a": "status = 'phase_a'", "phase_b": "status IN ('waiting_user', 'phase_b') AND photos_done_at IS NOT NULL"
                " AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.case_id = cases.id AND j.step = 'phase_b' AND j.state IN ('queued', 'running', 'paused'))"}.get(step)  # r15: one open Phase B
        if need:
            self.db.execute(
                "INSERT INTO jobs (case_id, step, state) SELECT %s, %s, 'queued' "
                f"WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s AND deleted_at IS NULL AND {need})", (case_id, step, case_id))
        else:
            self.db.execute("INSERT INTO jobs (case_id, step, state) VALUES (%s, %s, 'queued')", (case_id, step))
        if step == "phase_b":
            # 完成 pressed while Phase A still ran: Phase A ended on what it read at its start and wrote waiting_user, so the page
            # said "your turn: check the photo names" for the whole Phase B (and a name changed then cancels it). The case is with
            # the worker now; only while 完成 still stands.
            self.db.execute("UPDATE cases SET status = 'phase_b' WHERE id = %s AND status = 'waiting_user' AND photos_done_at IS NOT NULL"
                            " AND EXISTS (SELECT 1 FROM jobs WHERE case_id = %s AND step = 'phase_b' AND state IN ('queued', 'running'))",  # r16: not over a paused one
                            (case_id, case_id))

    def owner_email(self, org_id: str) -> str | None:
        rows = self.db.execute(
            """
            SELECT u.email FROM memberships m
            JOIN "user" u ON u.id = m.user_id
            WHERE m.org_id = %s
            ORDER BY m.id
            LIMIT 1
            """,
            (org_id,),
        )
        return rows[0][0] if rows else None

    def profile_for(self, org_id: str) -> dict | None:
        """What the user typed on the front page besides the login: workshop, manager, adjuster (migration 0013).
        `version` goes up by one on every save, so the worker can tell it must replace what it remembered for this user.
        None when nothing is saved or the columns are not there yet."""
        try:
            rows = self.db.execute(
                "SELECT workshop_name, manager_name, adjuster_name, profile_version FROM merimen_credentials WHERE org_id = %s",
                (org_id,),
            )
        except Exception as e:  # the columns come with migration 0013
            if "workshop_name" in str(e) or "42703" in str(e):
                return None
            raise
        if not rows:
            return None
        w, m, a, v = rows[0]
        return {"workshop": w, "manager": m, "adjuster": a, "version": int(v or 0)}

    def workshops_for(self, org_id: str) -> list[dict]:
        """The user's workshops (migration 0014): [{"slot": 1, "name": ...}, ...] by slot, up to three. Empty before the migration."""
        try:
            rows = self.db.execute("SELECT slot, name FROM merimen_workshops WHERE org_id = %s ORDER BY slot", (org_id,))
        except Exception as e:
            if _missing_workshops(e):
                return []
            raise
        return [{"slot": int(r[0]), "name": r[1]} for r in rows]

    def claim_workshop_for_case(self, case_id: str) -> dict | None:
        """Call this at the moment the case is made in Merimen, before typing the workshop. In one statement it fixes (locks) the
        workshop for this case, so the user can no longer switch it, and returns what to use: {"slot": n, "name": ...}.
        A case nobody moved is workshop 1. Asking again returns the same workshop and the same name, even if the workshop was renamed since.
        The lock is only written when the workshop has a name, so an unnamed workshop never freezes a case.
        Returns None when the case is unknown or its workshop has no name (for example the user removed that workshop).
        NEVER fall back to workshop 1 on None: stop the case and report it, or it is made in the wrong workshop.
        Before migration 0014 there is one workshop per account (the 0013 column) and nothing to lock."""
        try:
            rows = self.db.execute(
                """
                WITH cur AS (
                  SELECT c.id, COALESCE(cw.slot, 1) AS slot, cw.locked_at, cw.locked_name,
                         CASE WHEN COALESCE(cw.slot, 1) = 1 THEN COALESCE(w.name, mc.workshop_name) ELSE w.name END AS name
                  FROM cases c
                  LEFT JOIN merimen_case_workshop cw ON cw.case_id = c.id
                  LEFT JOIN merimen_workshops w ON w.org_id = c.org_id AND w.slot = COALESCE(cw.slot, 1)
                  LEFT JOIN merimen_credentials mc ON mc.org_id = c.org_id
                  WHERE c.id = %s
                ), claim AS (
                  INSERT INTO merimen_case_workshop (case_id, slot, locked_at, locked_name)
                  SELECT id, slot, now(), name FROM cur WHERE name IS NOT NULL
                  ON CONFLICT (case_id) DO UPDATE SET locked_at = COALESCE(merimen_case_workshop.locked_at, now()),
                                                      locked_name = COALESCE(merimen_case_workshop.locked_name, EXCLUDED.locked_name)
                  -- the user moved the case between our read and now: write nothing (no lock); the case then comes back as None
                  WHERE merimen_case_workshop.slot = EXCLUDED.slot
                  RETURNING slot, locked_name
                )
                SELECT COALESCE(claim.slot, cur.slot)::int,
                       CASE WHEN claim.slot IS NOT NULL THEN claim.locked_name WHEN cur.locked_at IS NOT NULL THEN cur.locked_name END
                FROM cur LEFT JOIN claim ON true
                """,
                (case_id,),
            )
        except Exception as e:
            if not _missing_workshops(e):
                raise
            rows = self.db.execute(
                "SELECT 1, mc.workshop_name FROM cases c LEFT JOIN merimen_credentials mc ON mc.org_id = c.org_id WHERE c.id = %s",
                (case_id,),
            )
        if not rows or not rows[0][1]:
            return None
        return {"slot": int(rows[0][0]), "name": rows[0][1]}

    def peek_workshop_for_case(self, case_id: str) -> dict | None:
        """The same answer as claim_workshop_for_case, but READ ONLY: nothing is locked, so the user can still switch the workshop.
        For a dry run, which fills Merimen's form without saving it. Returns {"slot", "name"} or None (stop, never fall back to workshop 1)."""
        try:
            rows = self.db.execute(
                """
                SELECT COALESCE(cw.slot, 1)::int,
                       CASE WHEN cw.locked_at IS NOT NULL THEN cw.locked_name
                            WHEN COALESCE(cw.slot, 1) = 1 THEN COALESCE(w.name, mc.workshop_name)
                            ELSE w.name END
                FROM cases c
                LEFT JOIN merimen_case_workshop cw ON cw.case_id = c.id
                LEFT JOIN merimen_workshops w ON w.org_id = c.org_id AND w.slot = COALESCE(cw.slot, 1)
                LEFT JOIN merimen_credentials mc ON mc.org_id = c.org_id
                WHERE c.id = %s
                """,
                (case_id,),
            )
        except Exception as e:
            if not _missing_workshops(e):
                raise
            rows = self.db.execute(
                "SELECT 1, mc.workshop_name FROM cases c LEFT JOIN merimen_credentials mc ON mc.org_id = c.org_id WHERE c.id = %s",
                (case_id,),
            )
        if not rows or not rows[0][1]:
            return None
        return {"slot": int(rows[0][0]), "name": rows[0][1]}

    def record_merimen_id(self, case_id: str, merimen_caseid: str, merimen_extid: str | None = None) -> None:
        """Write the Merimen case number the moment the case exists, before the manager and adjuster are set and before the job ends.
        A crash after this can never make a second case: the next run sees the number and skips the create. Never overwrites a number."""
        self.db.execute(
            "UPDATE cases SET merimen_caseid = %s, merimen_extid = COALESCE(%s, merimen_extid) WHERE id = %s AND merimen_caseid IS NULL",
            (merimen_caseid, merimen_extid, case_id),
        )

    def remember_workshop_place(self, case_id: str, text: str) -> None:
        """The workshop's "<name>, <town>" as Merimen's Lookup row listed it when the case was made (Inspected At, owner 2026-11-29).
        A case_events row (step workshop_place), so no migration and a re-read of the documents does not lose it."""
        msg = "Workshop in Merimen: " + (text or "")
        if not text or len(msg) > 600:  # never a cut text (a cut town reads as a town): the report then says "check by hand"
            return
        self.db.execute(
            "INSERT INTO case_events (case_id, step, message) SELECT %s, 'workshop_place', %s "
            "WHERE EXISTS (SELECT 1 FROM cases WHERE id = %s AND deleted_at IS NULL)", (case_id, msg, case_id))

    def workshop_place(self, case_id: str) -> str | None:
        rows = self.db.execute(
            "SELECT message FROM case_events WHERE case_id = %s AND step = 'workshop_place' ORDER BY id DESC LIMIT 1", (case_id,))
        text = (rows[0][0] or "") if rows else ""
        return text.removeprefix("Workshop in Merimen: ") or None

    def create_marks(self, case_id: str):
        """The three calls the create step needs to be safe after a crash. They only use case_events, so no migration:
        pressed() -> True if an earlier attempt pressed Next and nothing says it did not make a case (a retry could make a second case);
        press()   -> write the mark right before Next, returns False if one is already standing; clear() -> Merimen refused, no case was made."""
        db = self.db

        class Marks:
            @staticmethod
            def pressed() -> bool:
                rows = db.execute(
                    """
                    SELECT 1 FROM case_events s WHERE s.case_id = %s AND s.step = 'create_submitted'
                      AND NOT EXISTS (SELECT 1 FROM case_events c WHERE c.case_id = s.case_id AND c.step = 'create_cleared' AND c.id > s.id)
                    LIMIT 1
                    """,
                    (case_id,),
                )
                return bool(rows)

            @staticmethod
            def press() -> bool:
                # one transaction: the advisory lock is taken FIRST, so the insert's "no mark yet" look happens after any other runner finished
                # its own insert for this case (a second runner then gets an empty answer and never reaches Next)
                res = db.batch([
                    ("SELECT pg_advisory_xact_lock(113, hashtext(%s))", (case_id,)),
                    (CREATE_PRESSED_SQL, (case_id, case_id)),
                ])
                return bool(len(res) > 1 and res[1])

            @staticmethod
            def clear() -> None:
                db.execute(
                    "INSERT INTO case_events (case_id, step, message) VALUES (%s, 'create_cleared', 'Merimen did not accept the create, no case was made')",
                    (case_id,),
                )

        return Marks

    def claim_verify(self, skip=()):
        """Take one queued check. A second worker sees it at `checking` and gets nothing. One statement. login_attempts = how many times this
        saved password has been typed (a save sets it to 0): the first check is due at once, one whose answer could not be read after
        login_page.VERIFY_WAITS. That wait is counted from updated_at, so a check put back without a try waits again.
        skip: orgs whose check was just put back without a try (loop.py waits a little before it asks for them again)."""
        sql = """
        UPDATE merimen_credentials AS m
        SET verify_state = 'checking', login_attempts = login_attempts + 1, updated_at = now()
        WHERE m.org_id = (
          SELECT org_id FROM merimen_credentials
          WHERE verify_state = 'queued' AND (login_attempts = 0 OR updated_at < now() - """ + VERIFY_WAIT_SQL + """)
            AND NOT (org_id = ANY(string_to_array(%s::text, %s::text)))
          ORDER BY updated_at
          FOR UPDATE SKIP LOCKED
          LIMIT 1
        )
        RETURNING org_id, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, password_nonce, login_attempts
        """
        rows = self.db.execute(sql, ("\n".join(str(o) for o in skip), "\n"))
        if not rows:
            return None
        keys = ("org_id", "wrapped_dek", "dek_nonce", "username_ct", "username_nonce", "password_ct", "password_nonce", "tries")
        return dict(zip(keys, rows[0]))

    def verify_tries(self, org_id: str) -> int:
        """How many times the saved password has been typed since it was saved."""
        rows = self.db.execute("SELECT login_attempts FROM merimen_credentials WHERE org_id = %s", (org_id,))
        return int(rows[0][0] or 0) if rows else 0

    def _audit(self, org_id: str, action: str) -> None:
        """One merimen_cred_audit row that nothing depends on: if the insert is refused (the worker role's grants are not all in the
        repo) or the database is away, the state change before it stands. Only the error's class name is logged."""
        try:
            self.db.execute("INSERT INTO merimen_cred_audit (org_id, action) VALUES (%s, %s)", (org_id, action[:60]))
        except Exception as e:  # noqa: BLE001
            print("login audit row skipped:", type(e).__name__, file=sys.stderr, flush=True)

    def mark_typing(self, org_id: str) -> None:
        """Written BEFORE the saved login may be typed into Merimen, and it must land (a DbError is raised to the caller, which then
        types nothing): stale_checks tells a check that may have typed from one that never got that far."""
        self.db.execute("INSERT INTO merimen_cred_audit (org_id, action) VALUES (%s, 'login_typing')", (org_id,))

    def stale_checks(self, minutes: int = 15, typed: bool = True) -> list[str]:
        """Firms whose login check was left at `checking` (the worker restarted or the database dropped). typed=True: the login may
        have been typed (mark_typing landed after the claim): loop.verify_once treats it as an answer that could not be read, so it
        counts as a try.
        typed=False: the check never reached Merimen (the claim's answer was lost, or a release could not be written): it goes
        back to queued, no stop. Review 2026-12-18."""
        rows = self.db.execute(
            "SELECT m.org_id FROM merimen_credentials m WHERE m.verify_state = 'checking' AND m.updated_at < now() - (%s || ' minutes')::interval AND "
            + ("" if typed else "NOT ")
            + "EXISTS (SELECT 1 FROM merimen_cred_audit a WHERE a.org_id = m.org_id AND a.action = 'login_typing' AND a.at >= m.updated_at)",
            (str(int(minutes)),),
        )
        return [str(r[0]) for r in rows]

    def verify_state(self, org_id: str) -> str | None:
        rows = self.db.execute("SELECT verify_state FROM merimen_credentials WHERE org_id = %s", (org_id,))
        return str(rows[0][0]) if rows else None

    def finish_verify(self, org_id: str, decision: dict, email_to: str | None = None, poster=None) -> None:
        from .login_page import login_email

        if decision.get("release"):
            # only reached when nothing was typed into Merimen (login_flow.run_verify): this try is given back, earlier ones stay counted.
            # The release is its own statement; the audit row comes after it and may fail without undoing it.
            self.db.execute(
                """
                UPDATE merimen_credentials
                SET verify_state = 'queued', login_attempts = GREATEST(login_attempts - 1, 0), updated_at = now()
                WHERE org_id = %s AND verify_state = 'checking'
                """,
                (org_id,),
            )
            if decision.get("audit"):  # why it was put back (key_mismatch, not_login_page, offline, no_account); loop.py asks once per reason
                self._audit(org_id, "login_released_" + str(decision["audit"]))
            return
        if decision.get("again"):  # typed, and Merimen's answer could not be read: the same check runs again after its wait, the try stays counted
            self.db.execute("UPDATE merimen_credentials SET verify_state = 'queued', updated_at = now() WHERE org_id = %s AND verify_state = 'checking'", (org_id,))
            self._audit(org_id, "login_unclear")
            return
        # session_live: a person is logged in on the worker Chrome, nothing was typed. Same state change as a login that went
        # through, but the try is given back (login_attempts = 0) and the audit row says the saved password was not tested.
        live = bool(decision.get("session_live"))
        event = str(decision.get("event") or "")[:400]
        st: list[tuple[str, object]] = [
            (
                """
                UPDATE merimen_credentials
                SET verify_state = %s, blocked = %s, """ + ("login_attempts = 0, " if live else "") + """updated_at = now()
                WHERE org_id = %s AND verify_state IN ('checking', 'otp', 'otp_submitted')
                """,
                (decision["verify_state"], bool(decision["blocked"]), org_id),
            ),
        ]
        if not live:
            st.append(("INSERT INTO merimen_cred_audit (org_id, action) SELECT %s, %s WHERE EXISTS (SELECT 1 FROM merimen_credentials WHERE org_id = %s AND verify_state = %s AND updated_at = now())",
                       (org_id, "login_" + str(decision["verify_state"])[:40], org_id, decision["verify_state"])))
        # everything below runs only when the UPDATE above changed the row in this transaction (updated_at = now()): a check whose
        # login was saved again meanwhile (the row is queued) pauses or resumes nothing and writes no line (review 2026-12-18)
        mine = "EXISTS (SELECT 1 FROM merimen_credentials WHERE org_id = %s AND verify_state = %s AND updated_at = now())"
        if decision.get("pause") and decision.get("blocked"):
            st.extend(pause_statements(org_id, event, only_if_state=str(decision["verify_state"])))
        elif decision.get("pause"):
            st.extend(pause_statements(org_id, event))
        if decision.get("resume"):
            st.append((
                """
                UPDATE jobs SET state = 'queued', locked_by = NULL, locked_at = NULL, not_before = NULL
                WHERE state = 'paused' AND step IN ('phase_a', 'phase_b', 'checks')
                  AND case_id IN (SELECT id FROM cases WHERE org_id = %s) AND """ + mine,
                (org_id, org_id, decision["verify_state"]),
            ))
            st.append((
                "INSERT INTO case_events (case_id, step, message) SELECT id, 'login', %s FROM cases WHERE org_id = %s AND deleted_at IS NULL AND status = 'waiting_user' AND " + mine,
                (event, org_id, org_id, decision["verify_state"]),
            ))
            # after the line above, which looks for waiting_user: a case whose Merimen step waits in the queue again goes back to that
            # step, else its page said "waiting for the Merimen login" until the step had ended (review 2026-12-23). A case that
            # waits for the user, or whose newest step stopped, has no such job and stays. Phase B only while 完成 still stands.
            st.append((
                """
                UPDATE cases SET status = CASE WHEN EXISTS (SELECT 1 FROM jobs a WHERE a.case_id = cases.id AND a.step = 'phase_a' AND a.state = 'queued')
                                               THEN 'phase_a' ELSE 'phase_b' END
                WHERE org_id = %s AND deleted_at IS NULL AND status = 'waiting_user'
                  AND EXISTS (SELECT 1 FROM jobs q WHERE q.case_id = cases.id AND q.state = 'queued'
                              AND (q.step = 'phase_a' OR (q.step = 'phase_b' AND cases.photos_done_at IS NOT NULL))) AND """ + mine,
                (org_id, org_id, decision["verify_state"]),
            ))
        self.db.batch(st)
        if live:
            self._audit(org_id, "login_session_live")  # after the state change, never part of it
        if decision.get("email") and email_to and poster:
            try:
                subject, html = login_email(decision["email"])
                poster(email_to, subject, html)
            except Exception:
                return

    def add_screenshot(self, *, org_id: str, user_id: str, case_id: str, job_id: int | None, step: str,
                       caption_zh: str, caption_en: str, blob_pathname: str) -> None:
        self.db.execute(
            """
            INSERT INTO case_screenshots (org_id, user_id, case_id, job_id, step, caption_zh, caption_en, blob_pathname)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (org_id, user_id, case_id, job_id, step, caption_zh[:80], caption_en[:80], blob_pathname),
        )

    def expired_screenshots(self, days: int, limit: int = 50) -> list[tuple[str, str]]:
        rows = self.db.execute(
            """
            SELECT id, blob_pathname FROM case_screenshots
            WHERE deleted_at IS NULL AND created_at < now() - (%s || ' days')::interval
            ORDER BY created_at LIMIT %s
            """,
            (int(days), int(limit)),
        )
        return [(r[0], r[1]) for r in rows]

    def mark_screenshot_deleted(self, row_id: str) -> None:
        self.db.execute("UPDATE case_screenshots SET deleted_at = now() WHERE id = %s AND deleted_at IS NULL", (row_id,))

    # ---- re-login (MERIMEN_RELOGIN, plan #133). Every action string here is fixed; nothing from a page is stored. ----

    def relogin_order(self, orgs: list[str]) -> list[str]:
        """Orgs whose re-login was tried longest ago (or never) first, so no org waits behind another (D9)."""
        if len(orgs) < 2:
            return list(orgs)
        rows = self.db.execute(
            "SELECT org_id, max(at) FROM merimen_cred_audit WHERE action = 'relogin_try' AND org_id = ANY(string_to_array(%s::text, %s::text)) GROUP BY org_id",
            ("\n".join(orgs), "\n"),
        )
        last = {r[0]: str(r[1]) for r in rows}
        return sorted(orgs, key=lambda o: (o in last, last.get(o, "")))

    def book_relogin(self, org_id: str) -> dict:
        """One transaction (db.batch): the advisory lock, the conditional booking row, then a read-only look at why it was refused.
        {"booked": bool, "reason": None|cred|unresolved|db_error, "streak_first": bool,
        "try_id": the booked row's id (only when booked)}."""
        from .relogin import booking_statements, read_refusal

        res = self.db.batch(booking_statements(org_id))
        return read_refusal(res)

    def seen_connected(self, org_id: str) -> None:
        """One `session_seen_connected` row, only while a re-login episode is open (a put-back streak, an unclear answer, a cap):
        however Chrome was fixed, re-login is back on (G2)."""
        from .relogin import seen_connected_statement

        self._audit_sql(*seen_connected_statement(org_id))

    def audit(self, org_id: str, action: str) -> None:
        """Public form of _audit for other modules (relogin.py): one fixed-string row that nothing depends on. A failure logs
        `relogin audit row skipped: <error class>`, like seen_connected."""
        self._audit_sql("INSERT INTO merimen_cred_audit (org_id, action) VALUES (%s, %s)", (org_id, action[:60]))

    def _audit_sql(self, sql: str, params) -> None:
        try:
            self.db.execute(sql, params)
        except Exception as e:  # noqa: BLE001
            print("relogin audit row skipped:", type(e).__name__, file=sys.stderr, flush=True)

    def outcome_written(self, org_id: str, try_id) -> bool:
        from .relogin import outcome_written_statement

        return bool(self.db.execute(*outcome_written_statement(org_id, try_id)))

    def finish_relogin(self, org_id: str, statements: list[tuple[str, object]]) -> list[list[tuple]]:
        return self.db.batch(statements)

    def book_mail(self, org_id: str, kind: str) -> bool:
        from .relogin import mail_booking_statement

        return bool(self.db.execute(*mail_booking_statement(org_id, kind)))

    def relogin_cred(self, org_id: str) -> dict | None:
        """The saved login, read the same way as at save time, only while it is ok and not blocked. Never logged."""
        rows = self.db.execute(
            """
            SELECT org_id, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, password_nonce
            FROM merimen_credentials WHERE org_id = %s AND verify_state = 'ok' AND NOT blocked
            """,
            (org_id,),
        )
        if not rows:
            return None
        keys = ("org_id", "wrapped_dek", "dek_nonce", "username_ct", "username_nonce", "password_ct", "password_nonce")
        return dict(zip(keys, rows[0]))
