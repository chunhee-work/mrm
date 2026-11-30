-- Owner 2026-11-30 (decision "加开关"): a switch on the Cases page, "I am using Merimen". While it is on, the worker does not log in
-- to Merimen at all (no re-login, no save-time login check), so it never pushes the owner out of the one Merimen session. It ends
-- by itself 2 hours after it was turned on, or when it is turned off. NULL = off. Additive; the worker already reads this table.
ALTER TABLE merimen_credentials ADD COLUMN IF NOT EXISTS owner_busy_until timestamp;
