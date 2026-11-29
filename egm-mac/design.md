# Website worker runs the Mac batch scripts (rev 1, 2026-11-29)

## Goal
Owner decision 2026-11-29 16:08 MYT: the website worker does a case by running the existing Mac scripts unchanged
(`tools/batch/phase_a.py`, `tools/batch/phase_b.py`, `tools/step2/apply_plan.py`, `tools/step2/finish.py` and the
`tools/mrm-bot/*.mjs` they call) on the worker's own 9222 Chrome. The rewritten worker steps (create, report, docs, photos, Step 2,
estimate in `worker/autopilot_worker`) stop being used for Merimen. Target: SPEED-PROMPT §3 checks pass, about 4 min of worker time per case.

Done when: one real case goes website upload → 「完成」 → "Ready to submit in Merimen by hand", every Merimen step done by the Mac
scripts, SPEED-PROMPT §3 checks shown on the case timeline, worker time per case measured.

## What the Mac flow has that the website must supply
| Mac input | Who makes it on the Mac | Website source (new adapter code) |
|---|---|---|
| `<batch>/<PLATE>/` PDFs + photos | `intake.py` unzip | case files + desk photos from blob storage |
| `<batch>/data/<PLATE>.json` = `{"case", "report", "missing", "notes"}` (`case` = createpar2 fields, `report` = reportpar / build_report extract) | Claude step-1 agents (playbook 01) | mapped from `cases.case_data` (the site already reads the documents with playbook 01) |
| `~/mrm-bot/model_opts_sinar.json`, `extmap_b4.json` | `dumpmodels_sinar.mjs`, apply_plan | same files on the worker host (phase_a dumps a missing make itself) |
| `session_base.txt` (logged-in session) | the user's `relogin.mjs` | the worker's own login (it already logs in by itself), written to that file on the host only, never logged or stored |
| `report/rows_<P>.json`, names, orders | `photos.py model` + the 照片命名台 artifact | the website naming desk (model names, then the user's final names, order, Space extras) |
| `s2/final_plan_<P>.json` | phase_a draft, then a Claude REVISE agent with `tools/step2/brief.md` | phase_a draft, then one Claude API call with `brief.md` + playbooks 07/08/10 (the worker's existing Claude client) |
| `DONE_PLATES` | Claude reading the db status | the case's 「完成」 (`photos_done_at`) |

## Change
1. **`worker/autopilot_worker/mac_batch.py` (new)**: per case, build `<WORKER_BATCH_ROOT>/<case id>/` (one case = one batch, so a
   batch-level stop never touches another case): files, photos, `data/<PLATE>.json`, `meta.json`, `ids.txt` once the case exists.
   The mapping `case_data → data/<PLATE>.json` is one function with one golden test per field against a real Mac `cases_*.json` /
   `report_*.json` pair (asked from the owner).
2. **`mac_run.py` (new)**: runs the scripts as subprocesses with `BATCH_DIR`, `DONE_PLATES`, `PAR=1`, a timeout per step, and reads
   back: `ids.txt` (Merimen case id), `phase_a_timing.json`, each script's per-plate lines (`=>`, `STOP`, `VERIFY`, `check by hand`),
   `car_model_report.md`. Each script's lines become timeline rows (split like `event_rows`), never a person stop by themselves.
3. **Job steps**: `phase_a` job → `phase_a.py <batch> <PLATE>` (create → report → rates + betterment → narratives → docs → photos with
   the desk names). `phase_b` job (on 「完成」) → desk dump to the `names` / `orders` / `extras` layout → `phase_b.py` → REVISE call →
   `apply_plan.py` (ends with `finish.py`). Nothing submits to the insurer (owner 2026-11-28).
4. **Stops** (owner 2026-11-29: only a missing document and 「完成」): a field the bundle lacks → `pending_doc` naming the document
   (the table from plan #178 §3, moved into the mapping); a script `STOP` line that is not about a document (workshop mismatch,
   Lonpac, duplicate case) → the case waits for a person with that line; an UNSURE model takes the closest option and says so.
   Narratives: a missing betterment stops that case (DCD4004: the "?" / 0% fallback text is never saved).
5. **Switch**: `WORKER_MAC_SCRIPTS=on` per worker host; off = today's worker steps, so rollback is one env change and a restart.

## Kept from the current worker
Job queue, slots, claim lock, auto login + keepalive, the naming desk and photo model, document read on the site, timeline, the
「完成」 follow-up. Plan #178 parts that are not Merimen steps (pending_doc resume after an upload, completion line, event rows)
carry over; PR #180's Merimen rule ports do not.

## Tests
- Golden mapping test (real Mac case JSON ↔ site `case_data` of the same case).
- Each script run with a fake `~/mrm-bot` (stub `.mjs` printing recorded output): lines → timeline rows, ids, stops, timing.
- `TEST=1` live run on one existing Merimen case (no create, report dry-run, skips uploads already there), then one new case live.

## Asked from the owner (Mac)
`~/mrm-bot/cases_<batch>.json` + `report_<batch>.json` of one recent batch (= the data JSON the scripts read).
Host (coordinator 2026-11-29): the worker runs on the APC bot Linux machine (`/workspace/apc/mrm-work`, its own 9222 Chrome), not the
Mac mini. So the scripts' `~/mrm-bot` is set up there from the repo's `tools/mrm-bot` plus the two Mac data files (model_opts_sinar,
extmap_b4); Node and Python deps checked there; any Mac-only path (`/Users/chunhee/...` in brief.md, `~/Downloads`) gets a repo path.

## Risks
- The mapping is the one new piece that can put wrong data in Merimen: golden test + the first live case watched end to end.
- The scripts assume one Chrome per account on 9222/9223 (`mrm.py ACCOUNTS`): same as the worker's `WORKER_ACCOUNTS`.
- A script change on the Mac and in the repo can drift: the worker runs the repo copy only; Mac fixes go into the repo first.
