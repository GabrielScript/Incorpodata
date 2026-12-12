-- Feedback tab (DECISOES 29): messages from logged-in accounts, read by Gabriel with
-- `python -m src.ingest.feedback`. The account link is cleared (not the message) if the
-- account is deleted.
CREATE TABLE IF NOT EXISTS app.feedback (
  id        bigserial PRIMARY KEY,
  criado_em timestamptz NOT NULL DEFAULT now(),
  conta_id  bigint REFERENCES app.users(id) ON DELETE SET NULL,
  tipo      text NOT NULL CHECK (tipo IN ('sugestao', 'problema', 'elogio', 'outro')),
  mensagem  text NOT NULL CHECK (char_length(mensagem) BETWEEN 1 AND 2000),
  pagina    text CHECK (pagina IS NULL OR char_length(pagina) <= 40),
  lido      boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS idx_feedback_criado ON app.feedback (criado_em DESC);
