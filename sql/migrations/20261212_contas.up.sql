-- Schema migration (additive: new columns with defaults, one new table). Run in ONE transaction:
--   psql "$DATABASE_URL" -1 -f sql/migrations/20261212_contas.up.sql
-- Must run BEFORE deploying the code that reads it (/api/contas, owner panel, interest).
-- Revert: sql/migrations/20261212_contas.down.sql (revert the code first).
--
-- Accounts per company and per landowner (DECISOES 29). Existing rows keep working: they become
-- active incorporadora accounts.
ALTER TABLE app.users
  ADD COLUMN IF NOT EXISTS tipo text NOT NULL DEFAULT 'incorporadora',
  ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'ativo',
  ADD COLUMN IF NOT EXISTS empresa text,
  ADD COLUMN IF NOT EXISTS cnpj text,
  ADD COLUMN IF NOT EXISTS telefone text,
  ADD COLUMN IF NOT EXISTS termos_versao text,
  ADD COLUMN IF NOT EXISTS termos_em timestamptz,
  ADD COLUMN IF NOT EXISTS sessao_versao integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS ultimo_login_em timestamptz;

ALTER TABLE app.users DROP CONSTRAINT IF EXISTS users_tipo_chk;
ALTER TABLE app.users ADD CONSTRAINT users_tipo_chk CHECK (tipo IN ('incorporadora', 'proprietario'));
ALTER TABLE app.users DROP CONSTRAINT IF EXISTS users_status_chk;
ALTER TABLE app.users ADD CONSTRAINT users_status_chk CHECK (status IN ('pendente', 'ativo', 'bloqueado'));
ALTER TABLE app.users DROP CONSTRAINT IF EXISTS users_incorporadora_cnpj_chk;
-- New incorporadora sign-ups carry a CNPJ; rows created before 2026-12-12 may not.
ALTER TABLE app.users ADD CONSTRAINT users_incorporadora_cnpj_chk
  CHECK (tipo <> 'incorporadora' OR cnpj IS NOT NULL OR criado_em < '2026-12-12');

-- Offers sent by a logged-in owner are linked to the account (status shown in their panel).
ALTER TABLE market.oferta_proprietario
  ADD COLUMN IF NOT EXISTS conta_id bigint REFERENCES app.users(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_oferta_proprietario_conta
  ON market.oferta_proprietario (conta_id) WHERE conta_id IS NOT NULL;
