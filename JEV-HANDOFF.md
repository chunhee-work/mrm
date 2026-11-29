# Jev in the MRM workflow (handoff)

Facts as of 2026-11-27. Sources: `memory/jev-in-workflow.md`, playbooks 01 / 02 / 03 / 07, the scripts named below.

## What Jev is
- **Jev = TypeSafe System One**, an external judgement API (`https://api.typesafe.ai/v1/systemone`). Client: `typesafe/client.py` (stdlib only), helpers in `typesafe/judgments.py`.
- Default model `jev-latest` (`TYPESAFE_MODEL`). Image questions use `jev-preview` with `images=True`.
- Key: macOS Keychain `TYPESAFE_API_KEY` (or the env var). Never print it or write it to a file. `tools/mrm-bot/doctor.sh` checks that it exists.
- Fast (~0.3 s per call) and cheap; the user said cost does not matter.
- **The user's rule (2026-11-10):** "jev is fast and cheap — add it where it speeds up and is 精准; 可有可无 ones don't add". Every use was measured first (`typesafe/jev_*_test.py` + `.json` results).
- **The safety rule:** Jev scores move between runs. So Jev only **warns or clears**. It never decides alone that a case is "pending", never adds an alarm, and never acts on a chat text.

## Where Jev is used (5 places)

| # | Step | Script | What Jev does | Gate / fallback |
|---|---|---|---|---|
| 1 | Intake (step 1) | `tools/batch/page_index.py` (started by `intake.py`) | Sorts every PDF page by type (RC, our insurance, Keputusan, police report, I-SEARCH…) and marks whether it is our side or the blamed side. Writes `<batch>/page_index.json`, about 10–30 s per batch. | Pages under conf 0.7 go to `needs_check`, and the reader opens them by hand. `maybe_missing` is a draft only: never send `<PLATE> pending` from it (playbook 00 / 01). |
| 2 | Before create (Phase A step 1) | `tools/batch/phase_a.py` → `jev_options()` | Second vote on the **at-fault insurer**, **our client's insurer**, and, for Liberty, the **branch** from the accident place. Tested: insurer 94.5% (43/43 at conf ≥ 0.9), branch 98%. | Only prints a `Jev …` warning line. Claude then re-reads the I-SEARCH / policy page before the create. Model variant and loss description get **no** Jev vote. |
| 3 | WhatsApp watch | `tools/whatsapp/wa_route.py` (run by `wa_watch.sh`) | Prints one `ROUTE` line per burst of chong's messages: category, plate and action (AUTO_INTAKE / FILE_TO_CASE / ASK_USER / LOG). Code rules handle files first (name and size are reliable); Jev handles the rest. | Gates: category ≥ 0.85, plate ≥ 0.80. Text is never filed automatically. Jev error → ASK_USER. Credentials in chat text are redacted before Jev sees them. It only prints; it sends nothing and clicks nothing. |
| 4 | End check (Phase B) | `tools/naming-desk/sync_check.py` (run by `finish.py`) | "Is this photo name the same part as this estimate row?" for the pairs the code rules cannot decide. One call per plate, chunks of 150 pairs. | Threshold `JEV_TH = 0.7` (0.6 hid real misses). Jev can only **clear** a false ADD?/REMOVE?, never add one. `JEV=0` or an error → old name match only ("jev off"). Batch 10: false alarms 13 → 4. |
| 5 | RC check (side tool, not in the playbook flow) | `tools/batch/rc_api.py` | After the Claude API reads an RC screenshot, Jev answers yes/no: does the card really show this model / cc / date? | `JEV_CHECK=0` turns it off. |

## Where Jev was tested and NOT used (don't add these back)
- **Photo naming second opinion:** used from 2026-10-15 for photos under 60%. The user removed it on 2026-11-15, so `predict_case.py` no longer asks Jev and photo names come from our own model only. The old trial script `typesafe/photo_train/jev_check.py` is kept but not used.
- **Photo LH/RH:** Jev 28% vs our model 73%.
- **Step 2 pre-fill** (`tools/step2/jev_prefill.py`): 48/48 right, but it covered only ~40% of the names and saved under a minute per batch. The user judged it 可有可无, so it is kept as a script only (playbook 07).
- **Part condition** (rules ~100% vs Jev 67%). **Model variant** and **loss description** votes: marginal. **City / state / police station:** code is better.
- **Jev cannot see images on the text model.** For photo naming in words, Claude describes the photo and Jev picks from the name list (`memory/photo-naming-two-step-jev.md`). Image questions need `jev-preview` + `images=True`.

## How to work with it
- Turn Jev off for one run: `JEV=0` (sync_check, older predict paths) or `JEV_CHECK=0` (rc_api). Everything still works with the code rules alone.
- A `Jev …` warning in Phase A means: re-read the source page yourself before the create. It is not an error.
- Adding a new Jev use: write a `typesafe/jev_<topic>_test.py`, measure it against the user's real past answers, report the numbers, and add it only if it is both faster and 精准. Keep the "warn or clear only" rule.
- Privacy: page images and chat text go to a third party, TypeSafe. Credentials are redacted (wa_route). Never send passwords or session tokens.
