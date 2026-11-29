---
name: website-stage0-cloud-browser
description: 2026-11-14 website plan (Vercel+Neon+Resend, cloud browser) and stage-0 result: Merimen works from a Browserbase Singapore cloud browser
metadata:
  type: project
---
2026-11-14 user decided to build a pay-per-case website for Malaysian adjusters (option 3 = current service continues). Stack: Vercel (Next.js), Neon, Resend email+password sign-up, Browserbase-style cloud browser (user logs in to Merimen in a live view; our ~/mrm-bot scripts drive it over CDP), worker = this Mac mini first.
Stage 0 (11-14): Browserbase session ap-southeast-1 (IP SG, AWS) -> Merimen login page loads, user logged in by hand with no extra check, caselist.mjs read 126 cases in 11 s and rows.mjs read a case in 7 s, scripts unchanged (CDP=$(node tools/cloud-test/bb.mjs cdp)). Key in ~/.browserbase.env (Mac mini, chmod 600; user's screenshot showed it -> user to rotate).
**Why:** cloud browser path confirmed; no Chrome-extension rewrite needed for MVP.
**How to apply:** next = stage 1 (site, auth, DB, case upload). Pricing ideas: RM25-30/case. Keep API cost < RM10/case (fresh short context per case). Subscription must not power the website (API key needed). Related: [[batch-timing-log]].
Stage 0b write demo (11-14, spare case 22322366): via cloud — uploadphotos 2 photos 14 s + chkorder mismatch 0; relabel saved 11 s; revokephotos removed both 11 s (case back to 0 photos); 3 cases read in parallel tabs 7 s. Note: relabel_ui/revokephotos only accept a photo page with > 20 photos (heuristic) -> demo used copies with >= 1. Not tested: Select Parts / estimate writes (the spare case has no estimate), DOC upload, a full case. User confirmed 11-14: the cloud login did NOT sign them out elsewhere.
Hand-over plan for the website build: plan.md (repo root, 2026-11-14).
