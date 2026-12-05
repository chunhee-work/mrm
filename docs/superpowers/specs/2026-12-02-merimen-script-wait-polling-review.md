# Review report: Merimen script ready-polling (2026-12-05)

## Round 1
Reviewers: egm-design and egm-codebase-details, both ran. **Not clean.**

| Finding | Severity | Decision | What changed |
|---|---|---|---|
| disclabourpar polled for field presence on dsp_details (RC race: values still empty) before typing rates and Save | Major | FIX (code) | Fixed 3800 / 2800 ms waits back, as estfill / addparts |
| A late Thatcham "Apply & Submit" could be missed after the shorter wait in gonext | Major | FIX (code) | Waits up to the old 4 / 6 s from the click for it |
| Post-Save OK poll ran out silently | Major / Nit | FIX (code) | `WAIT TIMEOUT` line; reload VERIFY shows the result |
| Rates read-back never checked (playbook 05) | Major | FIX (code) | phase_a step 6 re-sets once, then stops on the worker |
| gonext crashed with no Next button | Nit | FIX (code) | STOP line, exit 1 |
| Design out of date (helpers, kept waits, networkidle, unmigrated scripts) | Nit | FIX (doc) | "As built" section |
