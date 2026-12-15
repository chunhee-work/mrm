-- Plan #330 (owner 2026-12-15): the customer firm's signed authorisation to store its Merimen login and use it to prepare claims.
-- Additive only. One row per signing; deleting the saved login sets revoked_at (the row is never deleted).
CREATE TABLE IF NOT EXISTS login_authorisations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id text NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  user_id text NOT NULL, -- no foreign key on purpose: the signed record outlives the person's account
  firm_name text NOT NULL,
  ssm_no text,
  signer_name text NOT NULL,
  signer_position text NOT NULL,
  account_email text NOT NULL,
  locale text NOT NULL,
  wording_version text NOT NULL,
  wording_text text NOT NULL,
  agreed_at timestamp NOT NULL DEFAULT now(),
  user_agent text,
  revoked_at timestamp,
  revoked_by text,
  revoke_reason text
);
--> statement-breakpoint
-- the business rule "one active authorisation per organisation", enforced by the database (two parallel signings cannot both win)
CREATE UNIQUE INDEX IF NOT EXISTS login_authorisations_one_active ON login_authorisations (org_id) WHERE revoked_at IS NULL;
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS login_authorisations_agreed_idx ON login_authorisations (agreed_at DESC);
