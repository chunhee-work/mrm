-- Owner 2026-12-05 (admin Workflow page): show the Mac mini's CPU, GPU, memory and how many cases it can run at once.
-- Additive only. The worker writes this next to its heartbeat; the website only reads it.
-- host_stats: {"at": epoch seconds, "cpu": 0-100, "gpu": 0-100 or null, "mem_used_gb", "mem_total_gb", "cores", "chip", "slots"}
ALTER TABLE worker_runtimes ADD COLUMN IF NOT EXISTS host_stats jsonb;
