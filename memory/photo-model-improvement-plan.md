---
name: photo-model-improvement-plan
description: User-approved plan (2026-11-04) to improve the photo-naming model: ideas 1-7 in order, then a 30h+ bigger-backbone run on the Mac mini
metadata:
  type: project
---
User approved (2026-11-04, "ok go ahead" + "after all these 1-7 done … try 6 use this device and train for 30 小时以上"):
1. clean training labels (2-fold cross-check `typesafe/photo_train/audit_folds.sh` -> suspects). DONE 2026-11-04: 139 recurring pairs, 92 decided by Claude from photos (label_fixes_audit5.json: 245 relabels + merges in name_decisions.json), 47 on the 标签核对台 https://claude.ai/artifact/VfvfpNfPMkHrcYZxFSpuhF (db audit5). The next label build (n4) MUST apply label_fixes_audit5.json + the user's audit5 decisions. ~1,100 single-photo suspects in audit_suspects.json not reviewed yet
2. LH/RH mirror augmentation (flip + swap LH/RH)  3. impact side / vehicle as model input
4. test-time augmentation (orig + flip + centre zoom)  5. targeted labelling of the most-confused pairs (rare_pick.py)
6. bigger backbone (DINOv2-L / SigLIP2-L) ON THIS Mac mini, 30h+ is OK (user does not want cloud upload for now)
7. confidence calibration so 要确认 (<90%) flags the right photos
Baseline (live, round 1): whole 82.3/92.8, crop 81.2/92.3 on the 3,306-photo test split. Error analysis 2026-11-04: only 5% of errors are LH/RH-only, 3% Front/Rear-only; most are same-area parts (Rear Bumper vs Spoiler/Sensor/Moulding, Front Panel Assembly vs Headlamp Panel/Upper/Reinforcement, Grille Front vs Lower Grille, Tailgate/Boot Lid vs Rear View).
**Why:** user wants fewer photos to fix on the 照片命名台. **How to apply:** do 1-7 in order when the machine is free (no Merimen batch running), compare on the same test split, swap a model in only if top-1 improves; then start 6. See [[photo-confirm-workflow]].

## 2026-11-05 results ideas 2+4 (mirrored photos)
- Test-time mirror (TTA=1) on the current crop model: top1 81.2 -> 81.9, top3 92.3 -> 92.8 (no retrain). Costs a 2nd backbone pass per photo (~+1 min per batch), not in case_report.py yet.
- Mirror-augmented training (FLIP_AUG 0.25/0.5, 4-8 epochs, + TTA): best 82.0/92.7 — same as TTA alone (noise). Not swapped.
- Next: idea 6 (bigger backbone on this Mac, 30 h+), then decide TTA in production.

## 2026-11-06 label audit round 6 (1,691 single suspect photos, 6 agents, contact sheets)
- keep 592 · model 638 · other 51 · unsure 410 → 689 relabels in typesafe/photo_train/label_fixes_audit6.json (local, like audit5).
- Apply audit5 + audit6 fixes at the next label build (n4), then retrain stage 2 and compare.
- Rare parts: 466 of 910 labels have < 100 train photos (test top1 21%) -> rare_lt100.json; harvest.py RARE_ONLY=1 grabs only those (+neighbours), never logs in, pauses on ~/mrm-bot/state/PAUSE_HARVEST. Blocked until Chrome "Allow JavaScript from Apple Events" is ticked again.

## 2026-11-07 idea 6 result: ViT-L backbone (2 stage-1 epochs, ~50 h incl. feature extraction on the Mac mini)
- stage 1: 74.1/89.2 (ViT-B big11: 77.1/90.9). Group model (stage 2, 6 epochs, no TTA): best 79.2/91.7 vs current 81.2/92.3 -> NOT swapped.
- Only plus: rare items 36.8% vs 21% on the 38 rare test photos (ViT-L sees rare parts better).
- Next: label build n4 = audit5 + audit6 fixes (689+252 relabels) + 35,827 harvested rare-part photos ("General View Left/Right" renamed or dropped), retrain the ViT-B path (hours, not days).
- 2026-11-07 ViT-B + ViT-L combined (average of the two models' answers, weight 0.6 on B): 82.1% top1 vs B alone 81.2% (3,306 test photos). Routing rare answers to L alone did not help. User wants ViT-L trained more (believes it will beat B) -> after n4, continue ViT-L stage 1 (warm start dinov2_l_big12) + re-extract.
- n4 labels built (build_n4.py): audit5 252 + audit6 535 relabels, 46,755 new train photos (+22,967 context), 892 train labels, 312 still < 100. train_n4.sh running.
- 2026-11-07 idea 4 (car-make prior) TESTED: on 2,556 test photos with a known make, top-1 83.72% -> 83.76% (4 changes) = no real gain; the model already follows the make. Not added (naming.py make rules stay).
- idea 3 done: add_to_training.py after every batch -> train_queue.tsv (batches 8+9 = 1,183 photos queued).
- idea 7 done: 🎯 每日确认台 https://claude.ai/artifact/JBn4fJi8FAvqTX9qErLEnh (daily_pick.py pick/apply, db `daily`, 30 photos/day, cron 09:13 in-session, 7-day limit).
- 2026-11-07 user chose 分两步走: (1) if DINOv3 ViT-B (frozen probe, probe_v3.py) is not worse than DINOv2 ViT-B -> stop the DINOv2 ViT-L run and fine-tune DINOv3 ViT-B (fast, ~3 h/epoch) and swap it in when it beats 81.2/92.3; (2) then train DINOv3 ViT-L slowly in the background and swap when it beats DINOv3 ViT-B. DINOv3 licence read: commercial use OK (no military/sanctions use; attach licence if redistributed). Weights in models/dinov3_vitb16, models/dinov3_vitl16 (HF transformers 4.57).
- 2026-11-07 frozen probe, same 48,192 train / 3,262 test photos, linear head: DINOv2 ViT-B 28.8/48.4 · DINOv3 ViT-B 28.5/48.7 · DINOv3 ViT-L 28.7/51.4 -> no gain from DINOv3 on our photos. User: "you decide" -> DECISION: stay on DINOv2 ViT-L (big13 running, not restarted). Next ViT-L round uses TEACHER=models/dinov2_b_big10a.pt (KD now in finetune2.py). Replace ViT-B only when ViT-L's group model beats 81.2/92.3.

## 2026-11-09 ViT-L big14 result + n5
- Same 3,306 test photos: ViT-B production pair 82.2/92.9; ViT-L L14+L14c 80.1/92.1 (not better -> no swap); B+L all four averaged 82.8/93.9.
- n5 labels = n4 + 名字对应台 (label_map100.json) + 每日确认台 + train_queue (build_n5.py). train_n5.sh: part 1 group models on existing features (B5/B5c, L5/L5c, ~3 h), part 2 ViT-L big15 one more epoch (~45 h).
- 2026-11-09 23:35 n5 part 1 (3,306 test photos, n5 names): production (old) 82.3/92.9 · **B5+B5c 82.5/93.2 -> now production** (seq_best*.pt; old kept as *_prev20261109.pt) · L5+L5c 80.9/92.2 · B5+B5c+L5+L5c 83.3/93.6. Part 2 (ViT-L big15) running, ETA ~2026-11-11 22:00.
- 2026-11-10 Jev (TypeSafe) tests: model variant (pick_model 16/16, Jev 7/7 when conf>=0.70 -> second vote in phase_a); loss desc 93% / coll type 96% (second vote in phase_a); part condition: rules 1974/1978 vs Jev 67% (NOT used); labour N/R vs applied plans: Jev 82% (91% at conf>=0.8) vs keyword 74% (only as a cross-check idea). Scripts typesafe/jev_*test.py.
- **2026-11-10 DECISION (user: "decide if worth to keep training"): stop extra ViT-L rounds after L15.** ViT-L stage 1 flat (76.7 -> 76.9 for ~45 h), group 80.9 vs ViT-B 82.5. Gains come from labels -> next: n6 labels + ONE ViT-B stage-1 epoch (warm from big10a) + whole/crop features + B6/B6c (train_next.sh, ~14 h). From then on: after each batch / weekly, rebuild labels and retrain ONLY the ViT-B group models (~3 h). ViT-L kept only for a possible B+L vote (83.3%).
- **2026-11-11 user overrode the 11-10 decision: "use vit l to keep training, I believe it will pass over vit b".** train_next.sh now runs ViT-L rounds 16-20 back to back after L15 (n6 labels each round, teacher ViT-B, whole features only, ~28 h/round). Stop early: `touch typesafe/photo_train/STOP_VITL`. Compare each round with B5+B5c; swap only if better.
- **2026-11-11 AUTOPILOT (user: "without my instruction what will you do next"):** round_watch.sh (background) wakes Claude at each ViT-L round end. Then, without asking:
  1. Score the round on the same 3,306 test photos vs production (B5+B5c) and vs B+L vote.
  2. Swap (swap_model.py set …, production.json) when ViT-L alone, or the B+L vote, beats production by >= 0.3 top-1 — the vote only if photo naming per case stays under ~30 s.
  3. Stop rule: 2 rounds in a row with < +0.3 group top-1 -> `touch STOP_VITL`, switch to weekly ViT-B group retrains on the newest labels (~3 h).
  4. After every batch: add_to_training.py; next round picks up the new photos/labels automatically (n6 rebuild). Daily: 每日确认台 cron.
  5. Push one line to the user per round (result + what was done).
- 2026-11-11 autopilot swap #1: production.json = ViT-B (seq_best + seq_best_crop) + ViT-L (big15 + seq_L15) vote: 83.1/93.6 vs 82.5/93.2; 53 photos 23 s vs 9 s (rule: < 30 s/case). Undo: `.venv/bin/python swap_model.py set models/production.json.prev`. Never delete dinov2_l_big15.pt / seq_L15.pt while they are in production.json.
- **2026-11-11 after the last ViT-L round (round 20 or the stop rule), default without asking = MAINTENANCE MODE:** after every batch (at least weekly) retrain ONLY the group models of B and L on the newest labels (~3 h total), swap if >= +0.3. A new stage-1 epoch only when new/renamed photos > 5% of training (~17k), for the backbone that gained most last round. Daily 每日确认台; report one line per training.
- 2026-11-12 round 16: L16 alone 81.2/92.0 (L15 80.4); vote B5+B5c+L16 83.7/94.0 vs 83.1 -> autopilot swap #2: production = B + L16. Round 17 running.
- 2026-11-12 MEMORY (user: training >20 GB crashed the 16 GB Mac mini, logged the user out): train_next.sh now BS=16, LOADERS=2, MPS watermark 0.5/0.4; mem_guard.sh pauses training above 10 GB (top MEM incl. GPU — ps RSS misses MPS memory) and kills it after 10 min over. Keep total < 10 GB; don't run the photo model and training heavy steps at the same time.

**Model safety (user 2026-11-12):** checkpoints are written crash-safe (save_util.atomic_save: .tmp + fsync + os.replace). The production set is copied to `models/frozen/` (training never writes there) and uploaded to the PRIVATE Hugging Face repo `chunhee00/mrm-photo-model` (account chunhee00; the claude.ai HF connector is a different account, limchunhee - not used for this) (folder production/, one commit per version) by `swap_model.py set` automatically; by hand: `python3 typesafe/photo_train/backup_model.py upload`. New Mac / crash: `typesafe/photo_train/restore_model.sh`. Old big12–15 deleted 2026-11-12 (only production + the newest round are kept).
- 2026-11-13 round 17: L17 alone 80.6% (L16 81.2%, stage 1 77.0 vs 77.6) -> worse, NO swap (a vote with L17 cannot beat B+L16 83.7 by +0.3 when L17 alone is lower). Stop-rule count 1 of 2 (round 16 had gained). Round 18 started 11-13 13:45, final score ~11-14 17:00 (~27 h).
- 2026-11-14 round 18: L18 alone 81.2% (= L16 81.2, stage 1 77.5) -> +0.0, NO swap. Stop-rule count 2 of 2 -> STOP_VITL touched, round 19 killed at stage 1 (17:40). Production stays ViT-B big10a (+seq_best, seq_best_crop) + ViT-L big16 (+seq_L16) vote, 83.7%. **Maintenance mode from now:** after a batch / weekly rebuild labels (incl. 每日确认台 decisions, 214 on 11-14) and retrain only the group models (~3 h); no more ViT-L stage-1 rounds unless the user asks. feats_big18.npy can be deleted when disk is needed.
- 2026-11-15 user picked ideas 1, 3, 5, 6 to try:
  - 6 DONE: `case_metric.py` (per-case score). Production vote: 75 photos/case, 12.3 wrong/case, 0.36 silent wrong/case (conf >= 90%), 4 of 44 cases fully right. Use it for every future model comparison.
  - 3 NO GAIN: specialist logistic heads on 4 confusion clusters (rear bumper, front panel, grille, rear end), with whole + crop + neighbour features: net -8 photos -> not adopted. Same 224 px features add nothing; needs higher resolution first.
  - 5 NOTHING LEFT: harvest_rare already scanned all 56,085 company cases; 285 labels still < 100 train photos (test acc 11%). Growth only via new batches + 每日确认台.
  - 1 WEAK at 256 px: Claude re-checked 150 low-confidence (< 60%) test photos with top-3 candidates + neighbours. Model 86/150, Claude alone 77, Claude only when its confidence >= 60: 90 (+4, threshold tuned on the same sample, so optimistic) -> about +0.7 top-1 overall. Not adopted. Retest on full-resolution photos from real batches (user's final names as truth) before deciding.
- 2026-11-15 user: remove Jev from photo naming -> predict_case.py no longer asks Jev for unsure photos (only our model). Jev stays for page triage, RC check, insurer check, sync_check (not image naming).
