"""Rollout step 3 of #150 (claim-cost check): prints the SQL Claude runs on a throwaway Neon branch of main.

`python -m autopilot_worker.claim_cost seed` prints the seed; `... empty` and `... one` print `EXPLAIN ANALYZE` of the real claim
(`jobs.CLAIM_SQL`, the statement with the workshop gate) with the parameters of a usual 2-slot pass (no create running, so
`no_create` is off; no org held back), values written in as literals, then a check query. Run `seed`, then `empty` (no row can
be claimed: the usual end of every pass; its check must print no row), then `one` (adds one claimable row, or queues it again
when it is there already, which the EXPLAIN ANALYZE really claims; its check must print only `cc4_x`). `empty` and `one` can each
be run again (the second run counts: the first runs on a cold cache). Run each one's statements in one session. Never run on main: the seed writes
rows, and the branch is deleted after.

Seed (ids start with `cc`, so they never meet real rows):
- the real queued jobs on the branch get a retry time a day ahead, so neither `empty` nor `one` can claim one (they are still
  scanned, after the seed: the seeded cases are dated 2000-01-01, so they sort first);
- orgs cc1, cc2, cc3, each with an ok saved login and website settings on with consent;
- 100 cases per org, status `phase_a`, one queued `phase_a` job each (creates: no Merimen case number), all 300 reach the per-job
  subqueries and are stopped there:
  - cc1 is `connected` on 9222 and owns it (a running `phase_a` on cc1_1), but already runs 2 jobs (also a `photo_model` on
    cc1_2): the jobs-per-org count stops it;
  - cc2 is `connected` on 9222 too: the Chrome-ownership subqueries stop it (cc1 owns that Chrome);
  - cc3 is `connected` alone on 9223 with two workshops and no case confirmed: the workshop gate stops it.
`one` adds an `intake` job on a case of a new org cc4, dated after every seeded case, so the claim scans every seeded row first.
"""

from __future__ import annotations

import sys

from .db import to_numbered
from .jobs import CLAIM_SQL, claim_params

ORGS = ("cc1", "cc2", "cc3")
CHECK_SQL = "SELECT case_id FROM jobs WHERE locked_by = 'claim_cost'"


def _lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def claim_sql() -> str:
    params = claim_params(True, org_limit=2, worker_id="claim_cost", skip_orgs=(), one_chrome=True, no_create=False)
    sql, args = to_numbered(CLAIM_SQL, params)
    for i in range(len(args), 0, -1):  # $10 before $1
        sql = sql.replace(f"${i}", _lit(args[i - 1]))
    return sql.strip()


def seed_sql() -> list[str]:
    out = [
        "UPDATE jobs SET not_before = now() + interval '1 day' WHERE state = 'queued'",  # the branch's real rows: never claimed
        "INSERT INTO organizations (id, name) VALUES " + ", ".join(f"('{o}', '{o}')" for o in ORGS),
        "INSERT INTO \"user\" (id, name, email) VALUES ('cc_u', 'cc', 'cc@x.invalid')",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
        "password_nonce, verify_state) VALUES " + ", ".join(f"('{o}','h','x','x','x','x','x','x','ok')" for o in ORGS),
        "INSERT INTO ext_org_settings (org_id, enabled, consent_reference) VALUES " + ", ".join(f"('{o}', true, 'ref')" for o in ORGS),
        "INSERT INTO ext_consents (org_id, user_id, wording_version) VALUES " + ", ".join(f"('{o}', 'cc_u', 'v1')" for o in ORGS),
        "INSERT INTO worker_sessions (org_id, account_key, port, status, wanted) VALUES ('cc1','default',9222,'connected','start'), "
        "('cc2','default',9222,'connected','start'), ('cc3','default',9223,'connected','start')",
        "INSERT INTO merimen_workshops (org_id, slot, name) VALUES ('cc3', 1, 'W1'), ('cc3', 2, 'W2')",
    ]
    for k, o in enumerate(ORGS):
        out.append(
            f"INSERT INTO cases (id, org_id, plate, status, created_at) SELECT '{o}_' || n, '{o}', 'CC{k}' || n, 'phase_a', "
            f"timestamp '2000-01-01' + (n * 3 + {k}) * interval '1 second' FROM generate_series(1, 100) n"
        )
        out.append(
            f"INSERT INTO jobs (case_id, step, state) SELECT '{o}_' || n, 'phase_a', 'queued' FROM generate_series(1, 100) n"
        )
    out.append("INSERT INTO jobs (case_id, step, state, locked_by, locked_at) VALUES ('cc1_1', 'phase_a', 'running', 'cc', now()), "
               "('cc1_2', 'photo_model', 'running', 'cc', now())")
    return out


def one_sql() -> list[str]:
    return [
        "INSERT INTO organizations (id, name) VALUES ('cc4', 'cc4') ON CONFLICT DO NOTHING",
        "INSERT INTO cases (id, org_id, plate, status, created_at) VALUES ('cc4_x', 'cc4', 'CCX', 'phase_a', timestamp '2000-01-02') "
        "ON CONFLICT DO NOTHING",
        # a second run: the job the first run claimed is queued again, so this run claims it again
        "DELETE FROM jobs WHERE case_id = 'cc4_x'",
        "INSERT INTO jobs (case_id, step, state) VALUES ('cc4_x', 'intake', 'queued')",
    ]


def main(argv: list[str]) -> int:
    what = argv[1] if len(argv) > 1 else ""
    if what == "seed":
        print(";\n".join(seed_sql()) + ";")
    elif what == "empty":
        print("EXPLAIN ANALYZE " + claim_sql() + ";\n" + CHECK_SQL + ";")
    elif what == "one":
        print(";\n".join(one_sql()) + ";\nEXPLAIN ANALYZE " + claim_sql() + ";\n" + CHECK_SQL + ";")
    else:
        print("usage: python -m autopilot_worker.claim_cost seed|empty|one", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
