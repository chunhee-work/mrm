-- Owner 2026-12-01 (DCD4004 check): every case's photos are named by the on-site DINOv2 model, never by Claude silently.
-- Additive only.
-- named_by: who gave model_name (dinov2 | claude | rule). model_rev: the photo model's Hugging Face commit for dinov2.
ALTER TABLE case_photos ADD COLUMN IF NOT EXISTS named_by text;
--> statement-breakpoint
ALTER TABLE case_photos ADD COLUMN IF NOT EXISTS model_rev text;
--> statement-breakpoint
-- Until now no photo_model job ever ran (0 rows in jobs), so every stored model name came from Claude.
-- how = 'rule' only marks an opening shot: Claude still picked that name.
UPDATE case_photos SET named_by = 'claude' WHERE named_by IS NULL AND model_name IS NOT NULL;
--> statement-breakpoint
-- photo_fallback: what happens when the on-site model cannot name a case's photos. off = nothing (retry only), ask = the user may press
-- "Name with Claude instead". Claude never names photos by itself while PHOTO_WORKER=on.
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS photo_fallback text NOT NULL DEFAULT 'off';
--> statement-breakpoint
-- noted_at: when the case was told its photo model is not available (one line and one owner email per photo_model job; a stuck job Retry replaces gets a fresh one with its own).
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS noted_at timestamptz;
--> statement-breakpoint
-- photos_claude_at: when the user pressed "Name with Claude instead" (photo_fallback = ask). Retry clears it. The worker writes no
-- photo of a photo_model job created before it.
ALTER TABLE cases ADD COLUMN IF NOT EXISTS photos_claude_at timestamptz;
--> statement-breakpoint
-- photos_arranged_rev: photos_rev right after the website arranged the opening shots (its own reorder). photos_rev above it = the user
-- moved photos. The worker asks for the opening to be arranged again after it replaced Claude's names only while the two are equal.
ALTER TABLE cases ADD COLUMN IF NOT EXISTS photos_arranged_rev integer;
--> statement-breakpoint
-- Cases arranged before this with nobody's move since (rev 0). A rev of 1 could be the website's or the user's: left NULL, so a user's
-- order is never arranged over.
UPDATE cases SET photos_arranged_rev = 0 WHERE photos_arranged_rev IS NULL AND photos_arranged_at IS NOT NULL AND photos_rev = 0;
