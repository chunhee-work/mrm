<!-- claude-projects-attribution: {"github_login":"chunhee00"} -->
# Doorbell: stop the Mac mini keeping Neon awake (plan #273)

Requested by Chun Hee, 2026-12-08 17:30 MYT ("why does the mac mini keep checking in? can it be: when a user uploads, the mac mini wakes up?"). The owner chose the doorbell on a decision card at 17:32 MYT. Rev 2: reconciled with what was built and reviewed (egm review, 2026-12-08).

## Glossary
- **Worker**: the Python program on the Mac mini that takes jobs (read documents, Merimen steps) from the `jobs` table in Neon.
- **Lease / reclaim**: a running job's row carries `locked_at`; if the worker dies, `reclaim_stale` puts the job back after 15 min.
- **`not_before`**: a job column, the earliest time a worker may take a queued job (retries use it).
- **Full pass / quiet pass**: one poll of the worker loop that does (full) or does not (quiet) ask Neon.
- **Neon CU-hour**: Neon free compute (0.25 CU) is billed per hour awake; 100 CU-h a month are free; it suspends after 5 min without a query.
- **完成 / Try again**: buttons on the website that give the worker work.

## Problem
The worker asked Neon something every `POLL_SECONDS=2` (heartbeat, host stats, reclaim, sessions, follow-up cases, claim) and its alerts thread every 60 s. Neon therefore never suspended: 43 of 100 CU-h were used on 8 Dec 2026 (month-to-date), so the database would stop about 18 Dec.

## Goals
- Neon sleeps whenever nobody is using the product; a case still starts within about 2 s of an upload.
- Merimen steps, the playbook, the claim rules and the stop rules do not change.
- Off by default (`WORKER_DOORBELL`), fail open (any R2 error = today's behaviour).

## Non-goals
Moving or upgrading Neon, adding a new service (KV, a Cloudflare Worker), changing what a job does.

## Alternatives considered
| Option | Why not |
|---|---|
| Neon paid plan (Launch) | Costs money every month for something code can fix; owner chose the doorbell instead. |
| Poll Neon less often (e.g. 30 s) | Neon still never sleeps (suspend needs 5 quiet minutes); start speed gets worse. |
| Cloudflare KV / a Worker / Durable Object as the bell | A second service to run and secure; R2 is already set up with keys on both sides. |
| Website calls the worker directly (tunnel / webhook) | The Mac mini is behind a home network; needs inbound access. |
| Postgres LISTEN/NOTIFY | Needs an open connection, which keeps Neon awake. |
| Per-route ring calls (first draft) | New write paths forget to ring; replaced by ringing from the Neon client (one choke point). |

## Architecture
1. **Bell.** The R2 object `doorbell/ring`. The website's Neon client (`web/src/db/index.ts` `withDoorbell`) PUTs a new body right after any write that is not a plain read (a `WITH` only when it changes data), once per 3 s per server instance, 1.5 s timeout, one retry, then a 10 s pause after a failure. It never fails the write. A ring that failed or fell into that pause is made up for by the next query of the same server instance, a read too (2026-12-23).
2. **Worker gate** (`worker/autopilot_worker/doorbell.py`, `WORKER_DOORBELL=on` and R2 set). Each poll is one HEAD on the bell (changed ETag = rung; the first look only remembers it; a 404 = no bell yet). A **full pass** (today's housekeeping + claim) runs when: the bell rang, a job runs, 180 s after the last ring / job end / start / health wake, `next_work()` says a job is due (a queued job's `not_before`, or a stale lease; it sleeps until due), or every `WORKER_IDLE_FULL_SECONDS` (default 1800; 86400 on the Mac mini, the owner's choice of 2026-12-08) as a safety net. Otherwise a **quiet pass**: no Neon query at all. Work that nobody could take within 30 minutes after the last activity (the firm is logged out, its Chrome does not answer) is looked for again after 30 minutes, 1 hour and then every 2 hours, one Neon query each; while it still waits, 180 s of full passes follow (2026-12-23: before, it waited for the next ring or the safety net). The safety net looks for waiting work too.
3. **Quiet pass health look.** Every 60 s, CDP only: a Chrome the last full pass kept that lost its Merimen login or is gone wakes one full pass (at most every 10 min), so the first case after idle does not wait for a surprise re-login. The Chrome "Continue Session" keepalive runs from its own thread in both slot modes.
4. **Heartbeat.** `heartbeat/<worker id>.json` in R2 every 20 s (with the host numbers). The website (`web/src/lib/worker-beat.ts`) takes the fresher of R2 and the Neon row; age = website clock minus R2 `Last-Modified`. Readers: `workerOnline`, `/admin/flow`, `/admin/platforms`, the photo-worker checks (a boolean computed in code, passed into the SQL). The Neon fallback stays until the worker runs in doorbell mode everywhere; removing it is a later cleanup.
5. **Alerts** wait during quiet passes and run while full passes run: after a ring, during a job, in a look at waiting work and in the safety-net sweep, under a lock.

## Invariant
A quiet pass makes no Neon read or write (the unit test fails if any call reaches the database).

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| A write forgets / fails to ring | Ring comes from the Neon client for every non-read write; failed ring retried once and made up for by the next query of that server instance; the sweep looks for waiting work. Worst case, when nobody uses the website: one `WORKER_IDLE_FULL_SECONDS`. |
| R2 down | Worker: HEAD error = full pass (today's load, no outage). Website: ring pause of 10 s so writes are not slowed. |
| Quiet blind spots | Accepted (owner): alert mail, lease reclaim and time-based follow-ups can be up to one `WORKER_IDLE_FULL_SECONDS` late while quiet. Chrome logout is watched locally (60 s). |
| Neon cold start (~1-2 s) after a long sleep | Small, on the first case after idle only. |
| Anyone who can write `doorbell/ring` can wake the worker | Only holders of the R2 keys; the cost is extra Neon minutes, not data. |
| R2 free tier | HEAD ~1.3 M a month (free 10 M), heartbeat + ring PUTs ~170 k-900 k (free 1 M class A), website heartbeat reads cached 5 s per instance. Watch it on the Platforms page. |
| Heartbeat clock | Age comes from R2's `Last-Modified`, never the Mac's clock. |

## Success measure
Neon CU-h per day after rollout (`get_project_consumption`): expected about 1 a day instead of 6 at idle; fail if above 3. Rollback = unset `WORKER_DOORBELL` and restart.

## Tests
Quiet pass = zero Neon calls; state machine (ring, grace, `next_work` due later, nothing waiting asked once, work that waits for hours, Chrome look, sweep, R2 error, off by default); ring helper never throws and retries; a lost ring made up for; write test; lazy-promise wrapper; heartbeat merge; plus the suites CLAUDE.md names.

## Rollout
1. Merge. The site works alone (union read, ring). 2. Stop the Mac worker (it auto-pulls main; Python only changes on restart), pull, set `WORKER_DOORBELL=on`, restart. 3. Watch Neon consumption and one upload end to end on the spare case flow.
