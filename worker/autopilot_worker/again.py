"""Start stopped cases again: for the people who run the worker, once the fault that stopped them is repaired (egm-mac/design.md, "Pause and
rollback"; worker/README.md says how to run it on the Mac mini). A stopped case never starts again by itself, and "Try again" on the website
is one case at a time and only for the firm's own people.

  python -m autopilot_worker.again                 only lists the stopped cases, by kind; changes nothing
  python -m autopilot_worker.again ours            starts every case again that stopped on our side
  python -m autopilot_worker.again workshop        ... every case whose workshop Merimen's list did not have; `names`: whose Manager or Adjuster.
                                                   The firm's user is asked to correct these names: only for a fault of ours, when they are right
  python -m autopilot_worker.again <case> ...      ... only these cases, whatever they stopped on

`check` = Merimen may hold a second case of the car: such a case is started again by its own number only, after somebody has looked (README).
Every start is the one of "Try again" (jobs.AGAIN_SQL), and the bell is rung, so a worker that sleeps takes the cases at once."""

from __future__ import annotations

import sys

from . import doorbell
from .blobstore import R2
from .config import Config
from .jobs import stop_kind
from .store import PgRepo

KINDS = ("ours", "workshop", "names")
LINE_MAX = 160


def main(argv: list[str] | None = None) -> int:
    asked = sys.argv[1:] if argv is None else argv
    cfg = Config.from_env()
    if not cfg.database_url:
        print("DATABASE_URL is not set: run this with the worker's own environment", file=sys.stderr)
        return 2
    repo = PgRepo(cfg.database_url, cfg.db_transport)
    cases = [(case, org, plate, step, stop_kind(line), line) for case, org, plate, step, line in repo.stopped_cases()]
    wrong = [w for w in asked if w not in KINDS and w not in {c[0] for c in cases}]
    if wrong:  # one word that means nothing: nothing is started, so a mistyped number is never half of what was meant
        print(f"nothing was started: neither a kind ({', '.join(KINDS)}) nor the number of a stopped case: {', '.join(wrong)}", file=sys.stderr)
        return 2
    chosen = [c for c in cases if c[0] in asked or c[4] in asked]
    for case, org, plate, step, kind, line in chosen if asked else cases:
        print(f"{kind:8} {step:7} {case}  firm {org}  {plate}  {line[:LINE_MAX]}")
    if not asked:
        print(f"{len(cases)} stopped, nothing was changed" + (f". To start them again: {', '.join(KINDS)}, or their numbers" if cases else ""))
        return 0
    started = sum(repo.start_again(case, org) for case, org, *_ in chosen)
    print(f"{started} of {len(chosen)} started again" + ("" if started == len(chosen) else "; the others are not stopped any more"))
    if started and isinstance(cfg.r2, R2):
        try:
            doorbell.ring(cfg.r2)
        except Exception as e:  # noqa: BLE001  (the cases are in the queue: only a worker that sleeps does not know it yet)
            print(f"the worker could not be woken ({type(e).__name__}): restart it", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
