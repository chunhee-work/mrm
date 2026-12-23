"""Job claim: ONE statement. The inner SELECT locks the row with SKIP LOCKED, the outer UPDATE marks it running and
returns it, so two workers (or two HTTP requests) cannot take the same job and no session has to stay open."""

from __future__ import annotations

import re

# How often a job is taken, and how long it waits before it is taken again: one rule for every way a try can end badly (a step that puts
# its job back, a batch script that failed, a crash of the worker's own code, a worker process that died). jobs.attempts counts every
# claim. Owner 2026-12-22 ("it all should be automatic, should never stop and ask user"): what fails on our side is tried again by itself
# for about 12 hours before the case says that our side stopped; nobody has to press anything meanwhile.
BACKOFF = (30, 120, 600, 1800, 3600, 7200, 14400, 14400)  # 30 s, 2 min, 10 min, 30 min, 1 h, 2 h, 4 h, 4 h
MAX_TRIES = len(BACKOFF) + 1
PHOTO_TRIES = 3  # the photo model: the user at the naming desk and Phase A both wait for it, so its failure is said there after 2.5 minutes


def max_tries(step: str | None) -> int:
    """The claim of a job of this step that is its last."""
    return PHOTO_TRIES if step == "photo_model" else MAX_TRIES


def backoff_seconds(attempts: int) -> int:
    """How long a job waits after its try number `attempts` failed."""
    return BACKOFF[min(max(int(attempts), 1), len(BACKOFF)) - 1]


def tried(attempts: int) -> str:
    """"9 tries over about 12 hours": the waits between so many tries, rounded up."""
    minutes = -(-sum(BACKOFF[: max(int(attempts) - 1, 0)]) // 60)
    return f"{attempts} tries over about " + (f"{minutes} minutes" if minutes < 60 else f"{-(-minutes // 60)} hours")


# the same two rules on the jobs row, for the statements below
_LAST = f"jobs.attempts >= CASE WHEN jobs.step = 'photo_model' THEN {PHOTO_TRIES} ELSE {MAX_TRIES} END"
_AGAIN_AT = f"now() + (ARRAY{list(BACKOFF)})[LEAST(GREATEST(jobs.attempts, 1), {len(BACKOFF)})] * interval '1 second'"

# the same car in another org (plan #254 section F; owner 2026-12-05 "same plate running twice: the second waits for the first").
# The batch scripts keep some files by plate only, so two orgs' cases of one plate never run batch-script steps side by side.
# A case that has started holds the car until it is done or deleted (a failed one too: it may be read again and carry on);
# one that failed before it started holds nothing. Another org's such case cq of the same car goes before case c when:
#   1. cq has a Phase A or B running now (always, whatever else);
#   2. cq has started and c has not (started = a Phase A or B of it has run, see _start);
#   3. both have started and cq started first;
#   4. neither has started, cq was uploaded first, and a Phase A or B of cq waits that could be claimed (saved login ok, settings,
#      consent, session not stopped): a case that can never run holds nobody back.
# No two cases go before each other, so nobody waits for ever on a cycle. Plates compare on letters and digits only (A-Z, 0-9),
# any letter case; an empty plate (not read yet) never matches. Used by the claim, the auto-Chrome work query
# (store.chrome_work), the long-wait mail (store.same_car_waits) and the website line (a test keeps its copy the same)
_STEPS = "('phase_a', 'phase_b')"


def _start(x: str) -> str:
    """When case x first ran a Phase A or B (NULL: not started). A job counts once it ran (running, done or failed, or a try
    used): a job paused before it ran (a refused login) does not. A case at pending_doc with no Merimen case has not started (its
    Phase A stopped before any script wrote a file). A case with no Merimen case counts only jobs after its newest read (an intake job row, or the website's "Reading documents"
    event, which every read writes when it starts), and has not started while it waits for or is in a read (uploaded, reading):
    a case read again after a missing document or a fix starts its Phase A from the beginning, so its old jobs are no start (plan
    #254 F). A Merimen case made without such a row counts from the case's upload. Job rows are kept while the case lives."""
    return (f"(CASE WHEN {x}.status IN ('pending_doc', 'uploaded', 'reading') AND {x}.merimen_caseid IS NULL THEN NULL ELSE coalesce("
            f"(SELECT min(js_{x}.created_at) FROM jobs js_{x} WHERE js_{x}.case_id = {x}.id AND js_{x}.step IN {_STEPS} "
            f"AND (js_{x}.state IN ('running', 'done', 'failed') OR js_{x}.attempts > 0) "
            f"AND ({x}.merimen_caseid IS NOT NULL OR js_{x}.created_at > greatest("
            f"(SELECT max(ji_{x}.created_at) FROM jobs ji_{x} WHERE ji_{x}.case_id = {x}.id AND ji_{x}.step = 'intake'), "
            f"(SELECT max(er_{x}.at) FROM case_events er_{x} WHERE er_{x}.case_id = {x}.id AND er_{x}.step = 'read_docs' "
            f"AND er_{x}.message = 'Reading documents'), '-infinity'::timestamptz))), "
            f"CASE WHEN {x}.merimen_caseid IS NOT NULL THEN {x}.created_at END) END)")


WS_GATE = """-- owner 2026-11-29: with two or more workshops the user confirms the case's workshop once (migration 0019) before Phase A.
-- The same rule as the page (web/src/lib/ext/workshop-rules.ts workshopState: a Confirm is asked when the block is shown and the
-- workshop is neither fixed nor confirmed on a workshop that still exists). Here: the job may go when no Confirm is asked.
AND (
  c.merimen_caseid IS NOT NULL
  OR EXISTS (
    SELECT 1 FROM merimen_case_workshop cw
    WHERE cw.case_id = c.id AND (
      (cw.locked_at IS NOT NULL AND (cw.locked_name IS NOT NULL OR EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = c.org_id AND w.slot = cw.slot)))
      OR (cw.confirmed_at IS NOT NULL AND EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = c.org_id AND w.slot = cw.slot))
    )
  )
  -- no block shown: fewer than two workshops and the case's own one still exists (or only the old single name is saved)
  OR (
    (SELECT count(*) FROM merimen_workshops w WHERE w.org_id = c.org_id) < 2
    AND (
      NOT EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = c.org_id)
      OR EXISTS (
        SELECT 1 FROM merimen_workshops w WHERE w.org_id = c.org_id
          AND w.slot = COALESCE((SELECT cw.slot FROM merimen_case_workshop cw WHERE cw.case_id = c.id), 1)
      )
    )
  )
)
"""


def _ws_gate_of(x: str) -> str:
    """WS_GATE for the case alias `x` (review r19: the same-car rule asks it of the other firm's case), one line, no comments."""
    import re as _re

    body = " ".join(ln.strip() for ln in WS_GATE.splitlines() if ln.strip() and not ln.strip().startswith("--"))
    return _re.sub(r"(?<![\w.])c\.", x + ".", body)


PLATE_KEY = "regexp_replace(upper({x}.plate), '[^A-Z0-9]', '', 'g')"
SAME_CAR_COND = f"""cq.org_id <> c.org_id AND cq.deleted_at IS NULL AND cq.status <> 'done'
          AND (cq.status <> 'failed' OR {_start("cq")} IS NOT NULL)
          AND {PLATE_KEY.format(x="cq")} <> '' AND {PLATE_KEY.format(x="cq")} = {PLATE_KEY.format(x="c")}
          AND (EXISTS (SELECT 1 FROM jobs jr WHERE jr.case_id = cq.id AND jr.state = 'running' AND jr.step IN {_STEPS})
               OR ({_start("cq")} IS NOT NULL AND {_start("c")} IS NULL)
               OR (({_start("cq")}, cq.id) < ({_start("c")}, c.id))
               OR ({_start("cq")} IS NULL AND {_start("c")} IS NULL AND (cq.created_at, cq.id) < (c.created_at, c.id)
                   AND EXISTS (SELECT 1 FROM jobs jq WHERE jq.case_id = cq.id AND jq.state = 'queued' AND jq.step IN {_STEPS})
                   AND EXISTS (SELECT 1 FROM merimen_credentials mq WHERE mq.org_id = cq.org_id AND mq.verify_state = 'ok' AND NOT mq.blocked)
                   AND EXISTS (SELECT 1 FROM ext_org_settings gq WHERE gq.org_id = cq.org_id AND gq.enabled
                               AND btrim(coalesce(gq.consent_reference, '')) <> '')
                   AND EXISTS (SELECT 1 FROM ext_consents kq WHERE kq.org_id = cq.org_id)
                   AND NOT EXISTS (SELECT 1 FROM worker_sessions sq WHERE sq.org_id = cq.org_id AND sq.status = 'stopped')
                   AND NOT EXISTS (SELECT 1 FROM worker_sessions sx WHERE sx.org_id = cq.org_id AND sx.detail IN ('shared_chrome', 'no_account', 'chrome_start_failed', 'login_fails'))
                   {{ws_gate_cq}}))"""
# review r19: rule 4's earlier case holds the other firm's case only when it can run: one still waiting for its own user's workshop
# Confirm never holds anybody (the claim's WS_GATE, asked of cq), nor one whose firm waits for a Chrome of its own (review r20:
# another firm owns that Chrome, none is mapped, or it cannot be started or does not answer), or one the worker has not been able to log in for ten
# minutes. Before migration 0019 there is no gate (CLAIM_SQL_NO_WORKSHOPS).
SAME_CAR_COND_NO_WS = SAME_CAR_COND.replace("\n                   {ws_gate_cq}", "")
SAME_CAR_COND = SAME_CAR_COND.replace("{ws_gate_cq}", _ws_gate_of("cq"))
SAME_CAR = f"""EXISTS (
        SELECT 1 FROM cases cq
        WHERE {SAME_CAR_COND})"""
SAME_CAR_NO_WS = f"""EXISTS (
        SELECT 1 FROM cases cq
        WHERE {SAME_CAR_COND_NO_WS})"""

_CLAIM_TEMPLATE = """
UPDATE jobs SET state = 'running', locked_by = %(worker)s, locked_at = now(), attempts = attempts + 1
WHERE state = 'queued' AND id = (
SELECT j.id
FROM jobs j
JOIN cases c ON c.id = j.case_id
WHERE j.state = 'queued'
  AND c.deleted_at IS NULL -- a case the user deleted (migration 0015) is never picked up
  AND (j.not_before IS NULL OR j.not_before <= now())
  -- never two jobs of one case at the same time (WORKER_SLOTS > 1, plan #150). Race-free inside one worker process (it claims
  -- one job at a time), several processes with slots are not a supported setup (README)
  AND NOT EXISTS (SELECT 1 FROM jobs j5 WHERE j5.case_id = j.case_id AND j5.state = 'running')
  -- a create (Phase A of a case with no Merimen case yet) runs one at a time in this process: while one runs, no other is taken, so
  -- no slot sits waiting for it (WORKER_SLOTS > 1, GPR-150-3 G2)
  AND NOT (%(no_create)s AND j.step = 'phase_a' AND c.merimen_caseid IS NULL)
  AND (
    j.step NOT IN ('phase_a', 'checks', 'phase_b')
    -- on the Mac-script path the checks job touches no Merimen and no Chrome: never held back by an org hold or the Chrome owner
    -- (a finished case's files leave the host at once, owner 2026-12-05, egm-mac r21)
    OR (%(mac)s AND j.step = 'checks')
    OR (
      -- an org whose Merimen work this process holds back (a logout found in a job, a re-login on its way): no new Merimen step
      NOT (c.org_id = ANY(string_to_array(%(skip_orgs)s, ',')))
      -- the same car in another org (plan #254 section F, SAME_CAR above): a Phase A or B waits while another org's case of the
      -- same plate goes first
      AND NOT (j.step IN ('phase_a', 'phase_b') AND {same_car})
      -- one Chrome holds ONE Merimen login (one_chrome = WORKER_SLOTS > 1, this worker's own Chrome). When several orgs with a saved login share a Chrome port, only the org whose first case
      -- came first uses it, the others' Merimen steps wait until they have their own Chrome profile (WORKER_ACCOUNTS +
      -- WORKER_ORG_ACCOUNTS), so a case is never written into another user's Merimen account
      AND (NOT %(one_chrome)s OR NOT EXISTS (
        SELECT 1 FROM worker_sessions s0
        JOIN worker_sessions s6 ON s6.org_id <> s0.org_id
        WHERE s0.org_id = c.org_id AND s0.port IS NOT NULL
          -- another org on this Chrome: its row has this port, or it lost the port (gate) while a Merimen step of it still runs
          -- (only when the config gives that org this Chrome: one_port = the only Chrome, org_ports = 'org:port' pairs, egm r12)
          AND (s6.port = s0.port OR (s6.port IS NULL AND (%(one_port)s OR (s6.org_id || ':' || s0.port::text) = ANY(string_to_array(%(org_ports)s, ',')))
               AND EXISTS (SELECT 1 FROM jobs jn6 JOIN cases jn6c ON jn6c.id = jn6.case_id WHERE jn6c.org_id = s6.org_id AND jn6.state = 'running' AND jn6.step IN ('phase_a', 'phase_b'))))
          -- a stopped user takes part only while a Merimen step of it still runs (its row keeps the old port for good, egm r13)
          AND (s6.status IS DISTINCT FROM 'stopped' OR EXISTS (SELECT 1 FROM jobs jt6 JOIN cases jt6c ON jt6c.id = jt6.case_id WHERE jt6c.org_id = s6.org_id AND jt6.state = 'running' AND jt6.step IN ('phase_a', 'phase_b')))
          -- that org takes part when its saved login is ok or still being checked (an owner that saves its login again keeps its
          -- place, so the other org never takes over a Chrome that holds the owner's session, egm r10), or while a Merimen step of it
          -- runs (a login blocked under a running step never hands the Chrome to another org before that step ends)
          AND (EXISTS (SELECT 1 FROM merimen_credentials m6 WHERE m6.org_id = s6.org_id AND m6.verify_state IN ('ok', 'queued', 'checking', 'otp', 'otp_submitted') AND NOT m6.blocked)
               OR EXISTS (SELECT 1 FROM jobs jb6 JOIN cases jb6c ON jb6c.id = jb6.case_id WHERE jb6c.org_id = s6.org_id AND jb6.state = 'running' AND jb6.step IN ('phase_a', 'phase_b')))
          -- the owner: an org with a Merimen step running now first (ownership never moves under running work), then the first
          -- non-deleted case first (an org without one comes last), ties by org id
          AND (NOT EXISTS (SELECT 1 FROM jobs jr6 JOIN cases jr6c ON jr6c.id = jr6.case_id WHERE jr6c.org_id = s6.org_id AND jr6.state = 'running' AND jr6.step IN ('phase_a', 'phase_b')), coalesce((SELECT min(c7.created_at) FROM cases c7 WHERE c7.org_id = s6.org_id AND c7.deleted_at IS NULL), 'infinity'), s6.org_id)
            < (NOT EXISTS (SELECT 1 FROM jobs jr8 JOIN cases jr8c ON jr8c.id = jr8.case_id WHERE jr8c.org_id = c.org_id AND jr8.state = 'running' AND jr8.step IN ('phase_a', 'phase_b')), coalesce((SELECT min(c8.created_at) FROM cases c8 WHERE c8.org_id = c.org_id AND c8.deleted_at IS NULL), 'infinity'), c.org_id)
      ))
    )
  )
  -- the org's limit is for its Merimen and read work: the photo model runs on its own worker and neither counts nor waits
  AND (j.step = 'photo_model' OR (%(mac)s AND j.step = 'checks') OR (
    SELECT count(*)::int FROM jobs j2
    JOIN cases c2 ON c2.id = j2.case_id
    WHERE c2.org_id = c.org_id AND j2.state = 'running' AND j2.step <> 'photo_model'
  ) < %(org_limit)s)
  AND (
    (j.step = 'intake' AND c.status IN ('phase_a', 'pending_doc'))
    OR (j.step = 'photo_model' AND %(photo)s)  -- only a worker with the photo model (PHOTO_WORKER=on) takes it
    OR (
      %(merimen)s
      AND j.step = 'phase_a'
      AND c.status IN ('phase_a', 'waiting_user')
      -- Phase A uploads the photos with the model's names: it waits while the case's photo model is queued or running and a photo
      -- still has neither the model's name nor the adjuster's (owner 2026-12-01)
      -- (not while no photo worker has beaten for 15 minutes: the website says "not available" then)
      AND NOT (EXISTS (SELECT 1 FROM jobs pm WHERE pm.case_id = j.case_id AND pm.step = 'photo_model' AND pm.state IN ('queued', 'running')
                         -- not an old job after the user's "Name with Claude instead": its writes are blocked (store.apply)
                         AND NOT (c.photos_claude_at IS NOT NULL AND c.photos_claude_at >= pm.created_at::timestamptz)
                         AND EXISTS (SELECT 1 FROM worker_runtimes w WHERE coalesce(w.photo_model, '') <> ''
                                       AND w.seen_at > now() - interval '15 minutes'))
               AND EXISTS (SELECT 1 FROM case_photos cp WHERE cp.case_id = j.case_id AND cp.final_name IS NULL
                           AND cp.named_by IS DISTINCT FROM 'dinov2'))
      {ws_gate}      AND EXISTS (
        SELECT 1 FROM merimen_credentials mc
        WHERE mc.org_id = c.org_id AND mc.verify_state = 'ok' AND NOT mc.blocked
      )
      AND EXISTS (
        SELECT 1 FROM worker_sessions s
        WHERE s.org_id = c.org_id AND s.status = 'connected'
      )
      AND EXISTS (
        SELECT 1 FROM ext_org_settings g
        WHERE g.org_id = c.org_id AND g.enabled AND btrim(coalesce(g.consent_reference, '')) <> ''
      )
      AND EXISTS (SELECT 1 FROM ext_consents k WHERE k.org_id = c.org_id)
    )
    OR (
      -- on the Mac-script path the checks job only deletes the case's files and marks it done: no Merimen, no login, no gate, so
      -- a finished case's customer files leave the host at once whatever the org's settings (owner 2026-12-05, egm-mac r20)
      j.step = 'checks'
      -- Mac path: only a case at 'checking' (a checks job parked by the old path under waiting_user is not marked done unchecked)
      AND ((%(mac)s AND c.status = 'checking') OR (NOT %(mac)s AND c.status IN ('checking', 'waiting_user') AND %(merimen)s AND EXISTS (
        SELECT 1 FROM merimen_credentials mc
        WHERE mc.org_id = c.org_id AND mc.verify_state = 'ok' AND NOT mc.blocked
      )
      AND EXISTS (
        SELECT 1 FROM worker_sessions s
        WHERE s.org_id = c.org_id AND s.status = 'connected'
      )
      AND EXISTS (
        SELECT 1 FROM ext_org_settings g
        WHERE g.org_id = c.org_id AND g.enabled AND btrim(coalesce(g.consent_reference, '')) <> ''
      )
      AND EXISTS (SELECT 1 FROM ext_consents k WHERE k.org_id = c.org_id)))
    )
    OR (
      %(merimen)s
      AND j.step = 'phase_b'
      AND c.status IN ('waiting_user', 'phase_b')
      AND c.photos_done_at IS NOT NULL
      AND EXISTS (
        SELECT 1 FROM merimen_credentials mc
        WHERE mc.org_id = c.org_id AND mc.verify_state = 'ok' AND NOT mc.blocked
      )
      AND EXISTS (
        SELECT 1 FROM worker_sessions s
        WHERE s.org_id = c.org_id AND s.status = 'connected'
      )
      AND EXISTS (
        SELECT 1 FROM ext_org_settings g
        WHERE g.org_id = c.org_id AND g.enabled AND btrim(coalesce(g.consent_reference, '')) <> ''
      )
      AND EXISTS (SELECT 1 FROM ext_consents k WHERE k.org_id = c.org_id)
    )
  )
-- the case uploaded first goes first, with all its later steps: each claim takes the earliest claimable case, so user 1's cases go
-- first, and with free slots another user's case can start while user 1's case waits on a Chrome or the create lock (owner 2026-11-28)
ORDER BY c.created_at, c.id, j.created_at, j.id
FOR NO KEY UPDATE OF j, c SKIP LOCKED
LIMIT 1
)
RETURNING id, case_id, step, attempts, (SELECT c3.org_id FROM cases c3 WHERE c3.id = jobs.case_id),
  (SELECT c9.merimen_caseid IS NULL FROM cases c9 WHERE c9.id = jobs.case_id)
"""


CLAIM_SQL = _CLAIM_TEMPLATE.replace("{same_car}", SAME_CAR).replace("{ws_gate}", "\n      ".join(WS_GATE.strip().splitlines()) + "\n")
# Before migration 0019 (or 0014) the gate's table or column is not there: the whole statement would fail and stop every job,
# not only Phase A. Without those there is nothing to confirm either, so the store falls back to the claim without the gate.
CLAIM_SQL_NO_WORKSHOPS = _CLAIM_TEMPLATE.replace("{same_car}", SAME_CAR_NO_WS).replace("{ws_gate}", "")


# Another org with a verified Merimen login (or a Merimen step running) shares this org's Chrome port and has a Merimen step running (or, when neither or both
# have one, its first non-deleted case came earlier): that org "owns" the
# Chrome (one Chrome holds one Merimen login). Used by the claim (above, inline) and by the session sync (no re-login for this org,
# so the Chrome is never switched to this org's Merimen account under the owner's running cases). %(org)s = this org, %(port)s =
# the Chrome port this pass gives it (from the config, not the stored row, which can still be NULL).
CHROME_TAKEN_SQL = """
SELECT EXISTS (
  SELECT 1 FROM worker_sessions s6
  WHERE s6.org_id <> %(org)s
    AND (s6.port = %(port)s OR (s6.port IS NULL AND (%(one_port)s OR (s6.org_id || ':' || %(port)s::text) = ANY(string_to_array(%(org_ports)s, ',')))
         AND EXISTS (SELECT 1 FROM jobs jn6 JOIN cases jn6c ON jn6c.id = jn6.case_id WHERE jn6c.org_id = s6.org_id AND jn6.state = 'running' AND jn6.step IN ('phase_a', 'phase_b'))))
    AND (s6.status IS DISTINCT FROM 'stopped' OR EXISTS (SELECT 1 FROM jobs jt6 JOIN cases jt6c ON jt6c.id = jt6.case_id WHERE jt6c.org_id = s6.org_id AND jt6.state = 'running' AND jt6.step IN ('phase_a', 'phase_b')))
    AND (EXISTS (SELECT 1 FROM merimen_credentials m6 WHERE m6.org_id = s6.org_id AND m6.verify_state IN ('ok', 'queued', 'checking', 'otp', 'otp_submitted') AND NOT m6.blocked)
         OR EXISTS (SELECT 1 FROM jobs jb6 JOIN cases jb6c ON jb6c.id = jb6.case_id WHERE jb6c.org_id = s6.org_id AND jb6.state = 'running' AND jb6.step IN ('phase_a', 'phase_b')))
    AND (NOT EXISTS (SELECT 1 FROM jobs jr6 JOIN cases jr6c ON jr6c.id = jr6.case_id WHERE jr6c.org_id = s6.org_id AND jr6.state = 'running' AND jr6.step IN ('phase_a', 'phase_b')), coalesce((SELECT min(c7.created_at) FROM cases c7 WHERE c7.org_id = s6.org_id AND c7.deleted_at IS NULL), 'infinity'), s6.org_id)
      < (NOT EXISTS (SELECT 1 FROM jobs jr8 JOIN cases jr8c ON jr8c.id = jr8.case_id WHERE jr8c.org_id = %(org)s AND jr8.state = 'running' AND jr8.step IN ('phase_a', 'phase_b')), coalesce((SELECT min(c8.created_at) FROM cases c8 WHERE c8.org_id = %(org)s AND c8.deleted_at IS NULL), 'infinity'), %(org)s::text)
)
"""


# Another org already takes part on this Chrome port (its session row has the port and its saved login is ok, or a Merimen step of
# it runs). A NEW saved login is never checked on such a Chrome (WORKER_SLOTS > 1): the check would find the other org's live session
# and pass without testing this password, and this org could then become the owner of a Chrome that holds the other's account.
CHROME_USED_SQL = """
SELECT EXISTS (
  SELECT 1 FROM worker_sessions s6
  WHERE s6.org_id <> %(org)s
    -- a row with no port yet (a fresh start: the session sync writes ports after the login check; a gate not ready) counts when the
    -- config would give that org THIS Chrome (one_port = the only Chrome, where every org goes; org_ports = 'org:port' pairs), so
    -- the check waits until that row has its port (egm r8), and a portless user of another Chrome never blocks this one (egm r11)
    AND (s6.port = %(port)s OR (s6.port IS NULL AND (%(one_port)s OR (s6.org_id || ':' || %(port)s::text) = ANY(string_to_array(%(org_ports)s, ',')))))
    AND (s6.status IS DISTINCT FROM 'stopped' OR EXISTS (SELECT 1 FROM jobs jt6 JOIN cases jt6c ON jt6c.id = jt6.case_id WHERE jt6c.org_id = s6.org_id AND jt6.state = 'running' AND jt6.step IN ('phase_a', 'phase_b')))
    AND (EXISTS (SELECT 1 FROM merimen_credentials m6 WHERE m6.org_id = s6.org_id AND m6.verify_state IN ('ok', 'queued', 'checking', 'otp', 'otp_submitted') AND NOT m6.blocked)
         OR EXISTS (SELECT 1 FROM jobs jb6 JOIN cases jb6c ON jb6c.id = jb6.case_id WHERE jb6c.org_id = s6.org_id AND jb6.state = 'running' AND jb6.step IN ('phase_a', 'phase_b')))
)
"""


def port_map(accounts: dict, org_accounts: dict, auto: bool = False) -> dict:
    """The config's Chrome per org, for the ownership SQL's rows that have no port yet (egm r11, r12): one_port = there is one
    Chrome profile (every org goes to it), org_ports = 'org:port' for each org WORKER_ORG_ACCOUNTS maps to a known profile."""
    pairs = [f"{o}:{int(accounts[a])}" for o, a in (org_accounts or {}).items() if a in (accounts or {}) and "," not in str(o)]
    # auto (WORKER_CHROME_AUTO, plan #254): an unmapped org never shares the single static Chrome, it gets its own
    return {"one_port": len(accounts or {}) <= 1 and not auto, "org_ports": ",".join(pairs)}


def claim_params(ext_connect: bool, org_limit: int = 1, worker_id: str = "worker", skip_orgs=(), one_chrome: bool = False,
                 no_create: bool = False, ports: dict | None = None, mac: bool = False, photo: bool = True) -> dict:
    """skip_orgs: orgs whose Merimen steps are not taken now (loop.paused_orgs). Org ids never hold a comma (they are generated ids).
    one_chrome (WORKER_SLOTS > 1): the one-login-per-Chrome-port rule; off, the claim is as before #150 for Merimen steps.
    no_create: a create is running in this process, so no other Phase A of a case without a Merimen case is taken now.
    mac (owner-scripts mode): a checks job only marks the case finished, so it is taken without a live session or saved login;
    no re-login is booked for it either (store.merimen_work_orgs), so without this it waited for another job's login (egm r12)."""
    skip = ",".join(str(o) for o in skip_orgs if o and "," not in str(o))
    return {"merimen": ext_connect, "org_limit": int(org_limit), "worker": worker_id, "skip_orgs": skip, "one_chrome": bool(one_chrome),
            "no_create": bool(no_create), "mac": bool(mac), "photo": bool(photo), **(ports or {"one_port": True, "org_ports": ""})}


# The case line the worker writes when it crashed on a job (our fault). The web app's delete rule matches it exactly
# (web/src/lib/case-delete.ts FAULT_LINE; both sides have a test that pins it), so change both together or not at all.
WORKER_ERROR = "Worker error"

# The case lines that end a step for good, word for word STOP_LINE of web/src/lib/case-stop.ts (a test pins it): store.stop_lines
STOP_LINE = ("^(Phase [AB] (stopped|blocked|not saved)|Stopped after [0-9]+ tries|Stopped: |Merimen logged out [0-9]+ times|Worker error$"
             "|Phase [AB]: .*Not submitted, [0-9]+ to fix)")

# Whom a stop waits for: (kind, the words in its line), read in this order; no match = "ours". The same as classifyStop of
# web/src/lib/case-stop.ts (test_again.py): the firm's user mends "names" and "workshop" on the Details page; a "check" may be a second case
# of a car, so it is started again only after somebody on our side has looked; "ours" is everything else
OUR_STOP = "^(Phase [AB] stopped on our side|Stopped after [0-9]+ tries over )"
STOP_KINDS = (
    ("ours", OUR_STOP),  # first: the reason behind these words may quote anything
    ("names", r"Merimen's list has no (Manager or Adjuster|Manager|Adjuster)\b"),
    ("names", "profile_incomplete"),
    ("workshop", "workshop not matched|workshop_missing"),
    ("check", "not created again|a case may exist|not created: another website case|new open cases of this plate|another Merimen case|case_mismatch"),
)


def stop_kind(line: str | None) -> str:
    return next((kind for kind, words in STOP_KINDS if re.search(words, line or "", re.I if kind == "check" else 0)), "ours")


# A stopped case and starting it again: word for word web/src/lib/case-stop-server.ts (newestJob, stoppedSql, the message of stopsOf and the
# statement of retryStopped, where the reasons stand; test_again.py compares the two files), for the people who run the worker (again.py)
AGAIN_LINE = "Trying again"
NEWEST_JOB = ("JOIN LATERAL (SELECT k.id, k.step, k.state, k.created_at FROM jobs k WHERE k.case_id = c.id AND k.step IN ('phase_a', 'phase_b', 'checks')"
              " ORDER BY k.id DESC LIMIT 1) j ON true")
STOPPED = """c.deleted_at IS NULL AND c.status IN ('phase_a', 'phase_b', 'waiting_user', 'checking') AND j.state = 'failed'
  AND NOT EXISTS (SELECT 1 FROM jobs o WHERE o.case_id = c.id AND o.state IN ('queued', 'running', 'paused') AND o.step IN ('intake', 'phase_a', 'phase_b', 'checks'))
  AND (j.step <> 'phase_b' OR (c.photos_done_at IS NOT NULL AND c.photos_done_at <= j.created_at))
  AND NOT (j.step = 'phase_a' AND COALESCE(c.error, '') LIKE 'photos%%')
  AND NOT (j.step = 'phase_a' AND c.status = 'phase_a' AND EXISTS (SELECT 1 FROM jobs i WHERE i.case_id = c.id AND i.step = 'intake' AND i.created_at > j.created_at))"""
STOP_MESSAGE = """SELECT e.message FROM case_events e WHERE e.case_id = c.id AND e.at >= j.created_at AND e.message ~ %(stop)s AND e.step IS DISTINCT FROM 'photo_model'
        AND e.id > COALESCE((SELECT max(a.id) FROM case_events a WHERE a.case_id = c.id AND a.message LIKE %(again)s), 0) ORDER BY e.id DESC LIMIT 1"""
AGAIN_SQL = f"""WITH q AS (
      UPDATE jobs j SET state = 'queued', attempts = 1, locked_by = NULL, locked_at = NULL, not_before = now()
      FROM cases c WHERE c.id = j.case_id AND c.id = %(case)s AND c.org_id = %(org)s
        AND j.id = (SELECT k.id FROM jobs k WHERE k.case_id = c.id AND k.step IN ('phase_a', 'phase_b', 'checks') ORDER BY k.id DESC LIMIT 1) AND {STOPPED} RETURNING j.id, j.step),
    w AS (
      UPDATE merimen_case_workshop cw SET locked_at = NULL, locked_name = NULL, confirmed_at = COALESCE(cw.confirmed_at, now()), updated_at = now() FROM cases c2, q
      WHERE cw.case_id = c2.id AND c2.id = %(case)s AND c2.org_id = %(org)s AND c2.merimen_caseid IS NULL AND q.step = 'phase_a' RETURNING 1),
    s AS (
      UPDATE cases c3 SET status = CASE WHEN q.step = 'phase_a' THEN 'phase_a' ELSE 'phase_b' END FROM q
      WHERE c3.id = %(case)s AND c3.org_id = %(org)s AND c3.deleted_at IS NULL
        AND ((q.step = 'phase_a' AND c3.status IN ('phase_b', 'waiting_user')) OR (q.step = 'phase_b' AND c3.status = 'waiting_user')) RETURNING 1),
    ev AS (INSERT INTO case_events (case_id, step, message) SELECT %(case)s, q.step, %(line)s FROM q RETURNING 1)
    SELECT id FROM q"""

# A running job whose lease ran out goes back to the queue and waits like any failed try (or to failed after its last one). One statement.
# A job given up this way (the worker hung or died on it) gets the crash line too, so the case can be deleted (plan #159).
RECLAIM_SQL = """
WITH moved AS (
UPDATE jobs SET state = CASE WHEN """ + _LAST + """ THEN 'failed' ELSE 'queued' END, locked_by = NULL, locked_at = NULL,
  not_before = CASE WHEN """ + _LAST + """ THEN jobs.not_before ELSE """ + _AGAIN_AT + """ END
WHERE state = 'running' AND (locked_at IS NULL OR locked_at < now() - (%s || ' seconds')::interval)
  -- a job this worker process still runs keeps its row, however long the DB was away (WORKER_SLOTS > 1, plan #150 I2)
  AND NOT (id::text = ANY(string_to_array(%s, ',')))
RETURNING id, case_id, step, state
), lost AS (
INSERT INTO case_events (case_id, step, message) SELECT case_id, step, '""" + WORKER_ERROR + """' FROM moved WHERE state = 'failed'
)
SELECT id FROM moved
"""

# A running row of this worker id that no slot of the process runs (PgRepo.reclaim_orphans). The age guard keeps a claim made a
# moment ago, whose slot is still starting, out of it. The second age (fresh_within, -1 = no limit) keeps the take-back of a claim
# whose answer was lost to the row locked during that very claim: a restart orphan or a job whose outcome could not be written is
# older and waits for housekeeping with its try counted.
# Review r8: a row whose last try was counted (a job that kills the worker process each time) is given up here, as RECLAIM_SQL does,
# with the crash line; before, it went back to the queue for ever and took the whole host down on every claim. A try that is counted
# waits like any failed one, so such a job does not take the host down again at once, together with the healthy jobs beside it.
ORPHAN_SQL = """
WITH p AS (SELECT %s::int AS give), moved AS (
UPDATE jobs SET state = CASE WHEN p.give = 0 AND """ + _LAST + """ THEN 'failed' ELSE 'queued' END,
  locked_by = NULL, locked_at = NULL, attempts = GREATEST(jobs.attempts - p.give, 0),
  not_before = CASE WHEN p.give = 1 OR """ + _LAST + """ THEN jobs.not_before ELSE """ + _AGAIN_AT + """ END
FROM p
WHERE jobs.state = 'running' AND jobs.locked_by = %s AND jobs.locked_at < now() - (%s || ' seconds')::interval
  AND (%s::int < 0 OR jobs.locked_at >= now() - (%s || ' seconds')::interval)
  AND NOT (jobs.id::text = ANY(string_to_array(%s, ',')))
RETURNING jobs.id, jobs.case_id, jobs.step, jobs.state
), lost AS (
INSERT INTO case_events (case_id, step, message) SELECT case_id, step, '""" + WORKER_ERROR + """' FROM moved WHERE state = 'failed'
)
SELECT id FROM moved
"""

# The worker that holds a job renews the lease. A renewal for a job another worker has since taken matches nothing.
# A claim of a job this process still has in a slot (it wrote its outcome and is still closing its tabs) is undone: queued again in
# 30 s, its try not counted (plan #150 I2)
GIVE_BACK_SQL = ("UPDATE jobs SET state = 'queued', locked_by = NULL, locked_at = NULL, attempts = GREATEST(attempts - 1, 0), "
                 "not_before = now() + interval '30 seconds' WHERE id = %s AND state = 'running' AND locked_by = %s RETURNING id")

TOUCH_SQL = "UPDATE jobs SET locked_at = now() WHERE id = %s AND state = 'running' AND locked_by = %s RETURNING id"
