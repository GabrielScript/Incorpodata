-- Revert 20261212_contas.up.sql (revert the code that reads it first).
DROP INDEX IF EXISTS market.idx_oferta_proprietario_conta;
ALTER TABLE market.oferta_proprietario DROP COLUMN IF EXISTS conta_id;
ALTER TABLE app.users DROP CONSTRAINT IF EXISTS users_incorporadora_cnpj_chk;
ALTER TABLE app.users DROP CONSTRAINT IF EXISTS users_status_chk;
ALTER TABLE app.users DROP CONSTRAINT IF EXISTS users_tipo_chk;
ALTER TABLE app.users
  DROP COLUMN IF EXISTS ultimo_login_em,
  DROP COLUMN IF EXISTS sessao_versao,
  DROP COLUMN IF EXISTS termos_em,
  DROP COLUMN IF EXISTS termos_versao,
  DROP COLUMN IF EXISTS telefone,
  DROP COLUMN IF EXISTS cnpj,
  DROP COLUMN IF EXISTS empresa,
  DROP COLUMN IF EXISTS status,
  DROP COLUMN IF EXISTS tipo;
