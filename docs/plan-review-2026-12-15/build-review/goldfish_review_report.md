Status: resolved
Status: round 1 resolved

# Goldfish Annotated Review Report — PR 329 build (round 1)

**Target:** `plan.md` section A and `egm-mac/design.md` rev 23 (the lines PR 329 changed)
Reviewers: egm-codebase-details (completed), egm-comprehension (completed). Round 1 is not clean (Blocker/Major found).

| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| codebase-1-1 / comprehension-1-2 | Blocker | Q7 still says 5 logouts hold the org for 6 h, but PR #301 removed that hold (loop.py "only for the log; no cap") | PROPOSE FIX | Q7 rewritten: only the 6 h re-login hold is left |
| comprehension-1-1 | Major | "Put back" text kept the old org-hold sentences after "no longer holds the org" | PROPOSE FIX | Old org-hold sentences removed; re-login hold named as the one exception |
| codebase-1-2 / comprehension-1-11 | Major | Holds live in loop.py, not relogin.py; list of holds incomplete (held_force_timeout, held_relogin_*) | PROPOSE FIX | Text names loop.py `RELOGIN_HELD`/`_hold` and lists all three triggers |
| comprehension-1-3 / comprehension-1-4 | Major | "Logouts never stop a case" unconditional, but re-login off and a held org still give a counted try / stop | PROPOSE FIX | Header and Several-cases text qualified; popup line reworded |
| codebase-1-3 / comprehension-1-5 | Major | Q5 decision placed on flow item 5; own `~/mrm-bot` already exists (`~/apc-worker/home/mrm-bot`) | PROPOSE FIX | Moved to Open question 5, marked partly built; plan N1.1 reworded |
| comprehension-1-6 | Major | Alternatives row still says "2 per host"; "None of that is built" ignores 2 → 6 | PROPOSE FIX | Row and sentence updated |
| comprehension-1-7 | Major | Duplicate-case stop called a new exception though phase_a.py already stops; which list it belongs to unclear | PROPOSE FIX | plan A3 and Q10 say it is a kept safety stop, widened to cases anyone made |
| comprehension-1-8 | Major | Decided items listed under "Waiting for the owner" | PROPOSE FIX | A5 split into "decided, to confirm" and "still open" |
| codebase-1-4 | Nit | R2 30-day delete skips open cases | PROPOSE FIX | Added "(open cases' files are kept by a daily job)" |
| codebase-1-5 | Nit | Logout wait growth has a 15 min ceiling | PROPOSE FIX | Added "30 s, doubling, at most 15 min" |
| comprehension-1-9 | Nit | Goal 100 / slots 200 without pointer to 20 | DECLINE | Several-cases section states 20 two lines below; plan A4 reconciles |
| comprehension-1-10 | Nit | Rev header PR #310 wording; "rev 2-22" | PROPOSE FIX | Header reworded |
| comprehension-1-12 | Nit | egm-178/273/282 undefined | PROPOSE FIX | One-line description in plan A6 |
| (outside scope) | — | loop.py comments still mention ORG_CAP and 48 tries | DECLINE | Code comment, not this doc PR |

# Round 2 (fresh reviewers): not clean (comprehension Majors)

| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-2-1 | Major | Body still says pulls install into the owner's `~/mrm-bot` | PROPOSE FIX | Pull paragraph and Risks line say the worker runs with `HOME=~/apc-worker/home` |
| comprehension-2-2 | Major | 5.8 h worst case adds steps that now overlap | PROPOSE FIX | Noted "added up; a little less since PR #310" |
| comprehension-2-3 | Major | Person-stop list still has Select Parts not loaded / not fully landed / final checks (notes under §9) | PROPOSE FIX | Removed from the list |
| comprehension-2-4 | Major | "Re-login hold" names two things | PROPOSE FIX | Header names the 6 h loop hold |
| comprehension-2-5 | Major | plan A1 "until it works" omits try limits | PROPOSE FIX | Limits and rejected-password rule added |
| comprehension-2-6 | Major | Q8 "decided" vs A5 "to confirm" | PROPOSE FIX | Both: decided, owner asked only to confirm web search |
| comprehension-2-7 | Major | `WORKER_HEADSTART_MAX` undefined | PROPOSE FIX | Added to Switches |
| comprehension-2-8..15 | Nit | header wording, Q12 attribution, duplicate rev sentence, try count, stray blank line, /admin page, "widened" tense, terms | PROPOSE FIX (most) / DECLINE (NCH5773, two H1s: history section is intended) | |
| codebase-2-1,4,5 | Nit | plan-beside conditions; pinned tag needs rules.py guard change; HOME is a host setting | PROPOSE FIX | Added |
| codebase-2-2,3 | Nit | Dead ORG_CAP code/comments in loop.py; login regex unused | DECLINE | Code cleanup, outside this doc PR |

# Round 3 (fresh reviewers): not clean (comprehension Majors); codebase clean (Nits only)

| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-3-1 | Major | Finished-case text still names "a logout hold" | PROPOSE FIX | "(a re-login hold)" |
| comprehension-3-2 | Major | Popup line still lists "Select Parts did not load" (now a note) | PROPOSE FIX | Removed |
| comprehension-3-3 | Major | Risks say plate files are shared with the owner's runs | PROPOSE FIX | One scoping note at the top of Risks (normal HOME only) |
| comprehension-3-4 | Major | Own copy said to end the pull wait | PROPOSE FIX | Q5 and Risks: the host-lock wait stays; fix is a per-job rules copy |
| comprehension-3-5 | Major | Q10 decision silent on case (a) / folder check | PROPOSE FIX | Q10 says what stays open |
| comprehension-3-6 | Major | Decided items still under A5 | PROPOSE FIX | Moved to A4 |
| comprehension-3-7..14 | Nit | open-question count, "one per host", long sentence, two lanes, 5.8 h note, host setting, login pauses, paths | PROPOSE FIX (7, 8, 11, 12, 13) / DECLINE (9, 10, 14: wording, PR refs suffice) | |
| codebase-3-1..4 | Nit | HOME source, held_relogin scope, 5.8 h bound, R2 idle limit | PROPOSE FIX | Reworded |

# Round 4: codebase pending at fix time; comprehension not clean

| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-4-1 | Major | plan A3 "never stop" reads as if only duplicate case stops | PROPOSE FIX | A3 names the kept safety stops and points to egm-260 §9 |
| comprehension-4-2 | Major | `~` means two homes | PROPOSE FIX | Defined once: worker paths mean worker `$HOME` |
| comprehension-4-3 | Major | Risks still cite Q8 as fix for WebSearch | PROPOSE FIX | Recorded as accepted risk |
| comprehension-4-4 | Major | Pinned tag: who moves it, rollback, allow-rule check | PROPOSE FIX | Rollback = move tag back; suggestions recorded, settled at build |
| comprehension-4-5..10 | Nit | Q10 partly, hold triggers in header, relogin.py "holds", 6-24 h, PR number, line 55 | PROPOSE FIX | Reworded |
| codebase-4-1 | Major | Own mrm-bot attributed to setup.sh's HOME; it is the worker's launch HOME | PROPOSE FIX | Q5, pull bullet and plan N1.1 name the launch HOME (host setting) |
| codebase-4-2..4 | Nit | header hold triggers, beside-plan discard reason, R2 rewrite timing | PROPOSE FIX | Reworded |

# Round 5: not clean
| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-5-1 | Major | "logouts do not stop a case" drops the re-login-hold exception | PROPOSE FIX | Qualified; says which part of the old 2-tries rule still holds |
| comprehension-5-2 | Major | N1.1 promised no case files can mix, but plate-keyed files stay shared | PROPOSE FIX | N1.1 scoped to planner runs; plate files wait instead |
| comprehension-5-3 | Major | Header lists only some hold triggers | PROPOSE FIX | Header points to Stops for the list |
| codebase-5-1 | Major | Logout stop shows Retry ("Stopped after N tries" → kind ours), not Try again | PROPOSE FIX | Moved to the Retry list |
| comprehension-5-4..12 | Nit | stop list, garbled sentence, web search hedge, Q10 refs, plan path, ~ path, R2 idle, Q5 decision text | PROPOSE FIX (all but 8 merged into 5-1) | |
Project rule (owner 2026-11-28): no round cap; loop continues.

# Round 6: not clean (comprehension Majors); codebase pending at fix time
| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-6-1 | Major | Plan promises planner read isolation not designed | PROPOSE FIX | N1.1: own folder + read limit still to design (owner 2026-12-15 limited the planner's folder) |
| comprehension-6-2 | Major | Plan merges 24 h re-login block with 6 h org pause | PROPOSE FIX | Split in A1 |
| comprehension-6-3 | Major | "Re-login holds" heading covers two mechanisms | PROPOSE FIX | Heading: blocks vs the 6 h hold |
| comprehension-6-4 | Major | N1.2 drops Q10's open parts | PROPOSE FIX | Caveats added |
| comprehension-6-5..9 | Nit | Q5/Q8 split, rev wording, setup.sh path, who shares plate files, re-login not set up | PROPOSE FIX | |
| codebase-6-1 | Major | `WORKER_PLAN_BESIDE_PHOTOS` missing from Switches | PROPOSE FIX | Added |
| codebase-6-2,3 | Nit | hold sources (FORCE_TTL, cred); LIVE_MAX wording | PROPOSE FIX | Reworded |

# Round 7: not clean
| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-7-1 | Major | Flow 3 still strictly sequential | PROPOSE FIX | Flow 3 notes the plan beside the photo work |
| comprehension-7-2 | Major | Does plan-beside count toward 6? | PROPOSE FIX | No (code: `_PlanBeside` has no limit); up to 20 live planner runs stated |
| comprehension-7-3 | Major | Logout stop text ambiguous | PROPOSE FIX | error vs event text, Retry |
| comprehension-7-4 | Major | Stale-catalogue "owner's run" not scoped | PROPOSE FIX | Scoped to normal HOME |
| comprehension-7-5..10 | Nit | head-start need, Q5 original, plan file-delete gaps, pause causes, doc-only, loose "Also decided" | PROPOSE FIX | |
| codebase-7-1..3 | Nit | exception scope in header, plan pause trigger, failed beside-plan | PROPOSE FIX | Codebase round 7 clean (Nits only) |

# Round 8: comprehension not clean
| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-8-1 | Major | owner_rules_context.md still has "at most 2 tries" | PROPOSE FIX | Superseded note added there |
| comprehension-8-2 | Major | HOME setting unchecked; Q5 remaining work unclear | PROPOSE FIX | Start check added to Q5 and N1.1 |
| comprehension-8-3 | Major | `~/Library` ambiguous after `~` rule | PROPOSE FIX | "the real home's" |
| comprehension-8-4 | Major | Purge text ignores N1.4 record | PROPOSE FIX | Cross-reference |
| comprehension-8-5,6 | Nit | head-start need, Q10 covers (b) | PROPOSE FIX | |
| comprehension-8-7,8 | Nit | tab registry location; clone URL in history | DECLINE | registry is `state/run.lock` under the scripts' folder, covered by the HOME note; the URL fix keeps the history usable |
| codebase-8-1 | Major | Head start actually starts inside Phase A (`HEADSTART_EARLY`), not after it | PROPOSE FIX | Flow 2 and Switches corrected (old text, found now) |
| codebase-8-2,3 | Nit | `_live_max()` read per start; 20 + 6 planner runs | PROPOSE FIX | |

# Round 9 (changed lines only): comprehension not clean
| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-9-1 | Major | rules file says logouts never stop; drops "notify" | PROPOSE FIX | Exceptions named; mail still sent (relogin.py MAIL_KINDS) |
| comprehension-9-2,3 | Major | Early head start vs freshness check, limit, host lock | PROPOSE FIX | Same `start()` checks: needs final names, counts in the limit, outside host lock (mac_headstart.py:140-201, 315) |
| comprehension-9-4 | Major | "two unclear answers" vs 24 h block | PROPOSE FIX | Both stated |
| comprehension-9-5,8,9,10 | Nit | pointer, Q6 dependency, "real home", default 6 | PROPOSE FIX | |
| comprehension-9-6,7 | Nit | idle case files (intended, keep-open-case-files.ts); Q5/Q8 cross-refs | DECLINE | plan row states the rule; Q5 says "the per-run folder is Q8" |
| codebase-9-1 | Nit | early head-start order with two lanes | PROPOSE FIX | Codebase round 9 clean |

# Round 10 (changed lines only): codebase pending; comprehension not clean
| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-10-1 | Major | "mailed when refused" overstated | PROPOSE FIX | Lists the mail kinds (relogin.py:41, 389-401) |
| comprehension-10-2 | Major | Beside-plan "planned again" vs "Phase B stops" | PROPOSE FIX | Split the two outcomes |
| comprehension-10-3 | Major | Owner script calls worker code; owner runs counted? | PROPOSE FIX | Only with `MRM_WORKER` (phase_a.py:23, 688) |
| comprehension-10-4,6,7 | Nit | limit naming; start check placement; "not set up" | PROPOSE FIX | N1.1b added |
| comprehension-10-5 | Nit | `~/Library` exception | DECLINE | Spelled out as the host user's own home |
| codebase-10-1..4 | Nit | lane order, HEADSTART_EARLY value, final checks note, 'not set up' | PROPOSE FIX | Codebase round 10 clean |

# Round 11: comprehension not clean (2 Majors, wording)
| Id | Severity | Finding | Decision | Fix |
|---|---|---|---|---|
| comprehension-11-1 | Major | header "not ready" list differs from Stops | PROPOSE FIX | Header points to Stops for the switches |
| comprehension-11-2 | Major | early head start timing unclear in Switches | PROPOSE FIX | "first lane, after step 12, once step 9's names exist" |
| comprehension-11-4..7 | Nit | org hold wording, unclear block, "lost try", "working number" | PROPOSE FIX | |
| comprehension-11-3,8,9 | Nit | LIVE_MAX name; RM4.4 source; consent thread | DECLINE | Switches says which governs; cost source is pricing-per-case review 2026-12-08 (memory); thread is the coordinator's |
| codebase-11-1 | Major | Mail kinds misdescribed (OTP missing, "failed tries" is the put-back streak) | PROPOSE FIX | Reworded from relogin.py:41, 219-228 |
| codebase-11-2,3 | Nit | `_live_max()` everywhere; end-of-Phase-A start may restart | PROPOSE FIX | |

## Round 12 (head 1a38b7d) — not clean (4 Major)

| id | reviewer | sev | finding | decision |
|---|---|---|---|---|
| comp-12-1 | comprehension | Major | owner_rules "Superseded" did not say what of the old 2-tries rule still binds | PROPOSE FIX: listed rejected password / 24 h unclear block / second unclear stop; "4 logouts count as 4 tries" for both cases |
| comp-12-2 | comprehension | Major | early head start placement: Flow vs Switches unclear (which lane runs step 12) | PROPOSE FIX: both now say lane 1 runs 12 after lane 2's step 9, head start, then 7; LANES=0 order spelled out (phase_a.py run_lanes) |
| comp-12-3 | comprehension | Nit | N1.1 promise vs plate-keyed shared files | DECLINE |
| comp-12-4 | comprehension | Nit | credits deducted missing from N2 | PROPOSE FIX: added to N2 |
| comp-12-5 | comprehension | Nit | A1 login row omits 4-tries in hold | DECLINE (design.md / owner_rules carry it) |
| code-12-1 | codebase | Major | every logout pauses the org up to 25 min (`FORCE_RELOGIN`, `paused_orgs`, `FORCE_TTL`), doc said only the hold pauses | PROPOSE FIX: rev header, Stops bullet, plan.md A1 |
| code-12-2 | codebase | Major | mails for rejected password / locked / second unclear are outside `MAIL_KINDS` | PROPOSE FIX: owner_rules lists them (`relogin.finish`) |
| code-12-3 | codebase | Nit | plan beside photos is joined when phase_b.py ends, not "before apply_plan" | PROPOSE FIX |

## Round 13 (head 1a05065) — not clean (4 Major, all comprehension); codebase reviewer: 0 Blocker / 0 Major

| id | reviewer | sev | finding | decision |
|---|---|---|---|---|
| comp-13-1 | comprehension | Major | lanes and step numbers not defined in Flow 2 | PROPOSE FIX: Flow 2 now says what each lane runs (`run_lanes`) |
| comp-13-2 | comprehension | Major | how the 25 min pause relates to the 6 h hold | PROPOSE FIX: "if no re-login works in 25 min, the org is held 6 h" in rev note and plan.md A1 |
| comp-13-3 | comprehension | Major | rev 23 note one unreadable sentence | PROPOSE FIX: split into a bullet list |
| comp-13-4 | comprehension | Major | Targets parenthetical carries the whole plan-beside feature | PROPOSE FIX: replaced by a pointer to Flow 3 |
| comp-13-5..13 | comprehension | Nit | duplicate hold trigger lists, `~` meanings, "normal HOME", "limit that governs", dropped stops, terms, R2 rule wording | DECLINE |
| code-13-3 | codebase | Nit | 25 min pause only with >1 slot | PROPOSE FIX: plan.md A1 says so (rev note already does) |
| code-13-4 | codebase | Nit | "every head-start attempt ends an earlier one" contradicts `_same_run` keep | PROPOSE FIX: exception added |
| code-13-1,2,5 | codebase | Nit | HOME launch record, `~/Library`, child PYTHONPATH | DECLINE |

## Round 14 (head d514190) — not clean (5 Major, all comprehension); codebase reviewer: 0 Blocker / 0 Major (second clean codebase round)

| id | reviewer | sev | finding | decision |
|---|---|---|---|---|
| comp-14-1 | comprehension | Major | Flow 2 head-start sentence unparseable; `LANES` not in Switches | PROPOSE FIX: split into 4 bullets (lanes / early start / end-of-Phase-A / limit); `LANES` added to Switches |
| comp-14-2 | comprehension | Major | Flow 4 "except … also" reads as excepting skipped attempts | PROPOSE FIX: "including one then skipped"; exception moved to its own clause |
| comp-14-3 | comprehension | Major | 25 min pause missing from Stops "Put back"; pause vs hold not defined | PROPOSE FIX: added there, with "pause" (25 min) vs "hold" (6 h) |
| comp-14-4 | comprehension | Major | "books a re-login" not tied to forced re-login; why >1 slot | PROPOSE FIX: "books a forced re-login (`FORCE_RELOGIN`)"; one slot has no other job to hold back |
| comp-14-5 | comprehension | Major | "part that still holds" parenthetical misplaced | PROPOSE FIX: moved right after "superseded … for logouts" |
| comp-14-8 | comprehension | Nit | worklist check not built yet | PROPOSE FIX: "once built, plan N1.2" |
| comp-14-12 | comprehension | Nit | "4 logouts count as 4 tries" | PROPOSE FIX: "a logout counts as a try, 4 counted tries stop" |
| comp-14-6,7,9,10,11 | comprehension | Nit | wording | DECLINE |
| code-14-2,3,4 | codebase | Nit | 25 min from latest logout; held org pauses only after login form; step 9 failure path; beside-planner waited for, not ended | PROPOSE FIX |
| code-14-1,5 | codebase | Nit | cooldown sets no hold; old "logged out N times" mapping kept in case-stop.ts | DECLINE |

## Round 15 (head 0455d10) — CLEAN (0 Blocker / 0 Major in both reviewers)

| id | reviewer | sev | finding | decision |
|---|---|---|---|---|
| code-15-1 | codebase | Nit | 25 min limit and 6 h hold also apply with one slot; only the claim pause needs >1 | PROPOSE FIX (rev note, Stops) |
| code-15-2 | codebase | Nit | step 2 photo model runs in background, step 9 waits | PROPOSE FIX (Flow 2) |
| comp-15-1..8 | comprehension | Nit | wording (beside-plan "no head start", 25 min pause case line, setup.sh copy, mail once, A1 density, egm paths) | DECLINE |

## Round 16 (head 95b82dc) — CLEAN (0 Blocker / 0 Major in both reviewers). Converged: rounds 15 and 16 clean.

| id | reviewer | sev | finding | decision |
|---|---|---|---|---|
| code-16-1 | codebase | Nit | 6 h hold starts at the next session check that reaches the org | DECLINE (edge case) |
| code-16-2 | codebase | Nit | person-stop list omits "CP not in catalogue" and "finish.py ended with code N" | DECLINE (both in Stops list and egm-260 §9) |
| code-16-3 | codebase | Nit | head-start limit named twice in Targets | DECLINE (settled) |
| comp-16-1..6 | comprehension | Nit | "loop hold" vs "re-login hold", pause/hold wording, lane head start conditional, beside planner not started, wait doubling scope, Q8/10/11 old-question labels | DECLINE |
