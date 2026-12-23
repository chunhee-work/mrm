# MRM website + worker (chunhee-work/mrm): read this first, every session

Reply in **Simplified Chinese**, always, even when the user writes in English. Merimen part and field names stay in English.

This repo is the **website + worker**, not the Mac terminal flow. Most of the old Mac steps are done by the site or the worker now. Do NOT read `TUTORIAL.md`, `HANDOVER.md` or `JEV-HANDOFF.md` unless you are setting up a new machine.

## How a case runs here (do not rebuild what already exists)
| Step | Who does it | Where |
|---|---|---|
| Case arrives | the user uploads on the website | `web/src/app/cases/new`, `api/upload` |
| Read the PDF bundle (step 1) | the website, through the API, with the playbook 01 copy | `web/src/lib/read-docs.ts` → `cases.case_data` |
| Photo model + naming | the `photo_model` job + the web page `/cases/[id]/photos` | `pipeline.py`, `typesafe/photo_train/name_rules.py` |
| 「完成」 | the user presses it on the web page → `phase_b` job | `web/src/lib/photos/server.ts` `setDone`, `pipeline.py` `followup_steps` |
| Login / relogin | the worker itself (`MERIMEN_RELOGIN`) | `relogin.py`, `login_flow.py`, `keepalive.py` |
| Phase A | `mac_run` → `tools/batch/phase_a.py` (`WORKER_MAC_SCRIPTS=on`) | cwd `~/apc-worker/mrm`, `.mjs` from `~/apc-worker/home/mrm-bot` |
| Head-start plan / plan | `mac_headstart.py` / `mac_plan.py` (`claude -p` + the short prompt of `tools/step2/slim_brief.py`; `WORKER_SLIM=off` = `tools/step2/brief.md`) | `~/mrm-bot/s2/final_plan_<P>.json` |
| Phase B + Step 2 | `phase_b.py` → `apply_plan.py` → `finish.py` | `mac_run.py` |
| Stops | `mac_run.parse` / `phase_b`, `mac_phase.py`. Owner 2026-12-22: "It all should be automatic, should never stop and ask user". **The case waits for the user only for:** a missing document; 「完成」; a workshop / Manager / Adjuster name Merimen's list does not have (or an empty profile); a login Merimen rejected. **Somebody on our side looks** (the user sees a calm line, no button): a possible second case of the same car, or a create whose result is not known. **Everything else:** the worker does the step once more by itself, then goes on with a note (one `NOTE` line per finding beside "Ready to submit", kept in `case_events` for us; the website shows a finished case as Done and nothing else, owner 2026-12-23). What cannot be passed is our failure: tried again by itself up to 9 times over about 12 hours, then a stop "on our side" that asks the user for nothing. Full table: `egm-mac/design.md`, "What stops a case" | |
| End | "Ready to submit in Merimen by hand": the worker never submits | `mac_phase.py` |

Not used here, so skip those parts of the playbooks: WhatsApp intake (`wa_watch`, `intake.py`), step-1 reading agents, the claude.ai 照片命名台 artifact / ArtifactData / cron, `autorun.py`, Google Sheet paste, push notifications, the user running `relogin.mjs`, `login_watch`, Mac banners, progress messages.

## Which playbook to read (only these)
The playbooks hold the claim rules. Read the file in full before you change code or prompts for that step.

| Before you change… | Read |
|---|---|
| security / script rules | `playbook/00-start-and-rules.md` sections: autonomy, only two waits, security, script hygiene (skip trigger modes, WhatsApp, Sheet, relogin, progress messages) |
| document reading (site prompt) | `playbook/01-read-documents.md` (extraction rules only) |
| case creation | `playbook/02-create-case.md` + rules part of `playbook/12-model-choices.md`; 12 tables and `12b` are lookup only (`grep -n -i "<MAKE>.*<MODEL>"`) |
| photo names | `playbook/03-photo-naming.md` naming rules only + `10-car-models.md` + `11-car-logos.md` |
| Adjuster Report / rates / narratives / uploads | `playbook/04`, `05`, `06` |
| Step 2 (parts, labour, estimate details) | `playbook/07`, `playbook/08`, `playbook/10`, `memory/mistakes-log-sinar-batch2.md` |
| car-model report / final checks | `playbook/09` checks + car-model report only |

After editing `playbook/` (or names.json, photo-rules, labour rules, model_choice_stats): run `node scripts/sync-playbook.mjs` (CI runs `--check`).

## When the user corrects a claim rule
1. Add the rule to the matching `playbook/0X-*.md` under the right heading.
2. Put it in the code that applies it (`tools/step2/*`, `tools/mrm-bot/*.mjs`, `typesafe/step2_plan.py`, `name_rules.py`).
3. `node scripts/sync-playbook.mjs`, tests, PR.

## Work rules of this repo
- Branch + small commits + PR to `main`. The PR body needs `Plan: #N`, or `Plan: none (<reason, 3+ words>)` with a `fix` / `hotfix` / `copy` label (plan-gate check).
- Tests before the PR: `python -m pytest worker/tests -q`, `node --test worker/cdp.test.mjs`, in `web/`: lint, typecheck, `npm test`. Tests load `tools/` directly: never replace `tools/` wholesale with another copy; merge.
- Technical decisions go in `web/DECISIONS.md`. Production migrations only with the owner's OK.
- After a merge, on the Mac mini: stop the worker, `git pull` in `~/apc-worker/mrm`, then `HOME=~/apc-worker/home bash worker/mac_host/setup.sh` (it copies the `.mjs` to `$HOME/mrm-bot`; with the normal HOME it would overwrite the owner's own `~/mrm-bot`, Mac b16), start the worker. When one merge changes `tools/` and `worker/` together, stop the worker before the merge: it pulls `main` by itself and would read the new scripts' lines with its old code.
- Test in Merimen only on the spare case 22322366. Never create test cases.

## Never
- Type, print or commit a password, key, token or `session_base.txt`. The worker logs in from the encrypted login the user saved on `/connection`; you never handle the login.
- Build Merimen URLs for `dsp_docmanage`, `act_docinfo` or `dsp_getfile`. Never click Logout.
- Close the automation Chrome (port 9322). Never start Merimen scripts of the same Merimen account in the same instant (0.5 s apart, through `tools/batch/mrm.py`).
- Pipe a script that saves into `| head`.
- Touch "Pending for Approval" cases. Send WhatsApp messages. Put personal data in git or test fixtures.
