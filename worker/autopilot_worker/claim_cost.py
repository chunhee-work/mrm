"""Rollout step 3 of #150 (claim-cost check): prints the SQL Claude runs on a throwaway Neon branch of main.

`python -m autopilot_worker.claim_cost seed` prints the seed; `... empty` and `... one` print `EXPLAIN ANALYZE` of the real claim
(`jobs.CLAIM_SQL`, the statement with the workshop gate) with the parameters of a 2-slot pass, values written in as literals.
Run `seed`, then `empty` (no row can be claimed: the usual end of every pass), then `one` (adds one claimable row, which the
EXPLAIN ANALYZE really claims; the branch is deleted after). Never run on main: the seed writes rows.

Seed (ids start with `cc`, so they never meet real rows; real rows on the branch stay and are scanned too):
- orgs cc1, cc2, cc3, each with an ok saved login, website settings on with consent, and no `merimen_workshops` rows (the
  workshop gate passes by "fewer than two workshops");
- cc1 is `connected` on 9222, cc2 is `waiting_login` on 9222 (two users on one port: the ownership subqueries run), cc3 has no
  session row and is in `skip_orgs`;
- 100 cases per org, status `phase_a`, one queued `phase_a` job each, none claimable: a third wait for a retry time
  (`not_before` in the future), a third have a running `photo_model` job on the same case (one case never twice; in cc1 these
  are plain queued creates instead, as running jobs there would fill cc1's jobs-per-org limit), a third are creates (no Merimen
  case number) while `no_create` is on;
- cc1's first case also has a running `phase_a`, so cc1 has a running Merimen step.
`one` adds an `intake` job on a new cc1 case uploaded last, so the claim scans every other row before it finds it.
"""

from __future__ import annotations

import sys

from .db import to_numbered
from .jobs import CLAIM_SQL, claim_params

ORGS = ("cc1", "cc2", "cc3")


def _lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def claim_sql() -> str:
    params = claim_params(True, org_limit=2, worker_id="claim_cost", skip_orgs=("cc3",), one_chrome=True, no_create=True)
    sql, args = to_numbered(CLAIM_SQL, params)
    for i in range(len(args), 0, -1):  # $10 before $1
        sql = sql.replace(f"${i}", _lit(args[i - 1]))
    return sql.strip()


def seed_sql() -> list[str]:
    out = [
        "INSERT INTO organizations (id, name) VALUES " + ", ".join(f"('{o}', '{o}')" for o in ORGS),
        "INSERT INTO \"user\" (id, name, email) VALUES ('cc_u', 'cc', 'cc@x.invalid')",
        "INSERT INTO merimen_credentials (org_id, username_hint, wrapped_dek, dek_nonce, username_ct, username_nonce, password_ct, "
        "password_nonce, verify_state) VALUES " + ", ".join(f"('{o}','h','x','x','x','x','x','x','ok')" for o in ORGS),
        "INSERT INTO ext_org_settings (org_id, enabled, consent_reference) VALUES " + ", ".join(f"('{o}', true, 'ref')" for o in ORGS),
        "INSERT INTO ext_consents (org_id, user_id, wording_version) VALUES " + ", ".join(f"('{o}', 'cc_u', 'v1')" for o in ORGS),
        "INSERT INTO worker_sessions (org_id, account_key, port, status, wanted) VALUES ('cc1','default',9222,'connected','start'), "
        "('cc2','default',9222,'waiting_login','start')",
    ]
    for k, o in enumerate(ORGS):
        out.append(
            f"INSERT INTO cases (id, org_id, plate, status, created_at) SELECT '{o}_' || n, '{o}', 'CC{k}' || n, 'phase_a', "
            f"now() - interval '3 hours' + (n * 3 + {k}) * interval '1 second' FROM generate_series(1, 100) n"
        )
        out.append(
            f"INSERT INTO jobs (case_id, step, state, not_before) SELECT '{o}_' || n, 'phase_a', 'queued', "
            f"CASE WHEN n % 3 = 0 THEN now() + interval '1 day' END FROM generate_series(1, 100) n"
        )
        out.append(
            f"INSERT INTO jobs (case_id, step, state, locked_by, locked_at) SELECT '{o}_' || n, 'photo_model', 'running', 'cc', now() "
            f"FROM generate_series(1, 100) n WHERE n % 3 = 1 AND {k} > 0"
        )  # not in cc1: its running jobs count against its jobs-per-org limit, which would block the `one` row
    out.append("INSERT INTO jobs (case_id, step, state, locked_by, locked_at) VALUES ('cc1_1', 'phase_a', 'running', 'cc', now())")
    return out


def one_sql() -> list[str]:
    return [
        "INSERT INTO cases (id, org_id, plate, status, created_at) VALUES ('cc1_x', 'cc1', 'CCX', 'phase_a', now())",
        "INSERT INTO jobs (case_id, step, state) VALUES ('cc1_x', 'intake', 'queued')",
    ]


def main(argv: list[str]) -> int:
    what = argv[1] if len(argv) > 1 else ""
    if what == "seed":
        print(";\n".join(seed_sql()) + ";")
    elif what == "empty":
        print("EXPLAIN ANALYZE " + claim_sql() + ";")
    elif what == "one":
        print(";\n".join(one_sql()) + ";\nEXPLAIN ANALYZE " + claim_sql() + ";")
    else:
        print("usage: python -m autopilot_worker.claim_cost seed|empty|one", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
