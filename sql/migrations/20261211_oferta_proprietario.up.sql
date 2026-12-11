-- Schema migration (additive, new table only). Run in ONE transaction:
--   psql "$DATABASE_URL" -1 -f sql/migrations/20261211_oferta_proprietario.up.sql
-- Must run BEFORE deploying the code that reads it (/lots, tiles and the ficha join it).
-- Revert: sql/migrations/20261211_oferta_proprietario.down.sql (revert the code first).
--
-- Owners who choose to offer their land on IncorpoData ("proprietário direto"), with consent.
-- No FK to geo.lotes: the cadastre sync deletes and re-creates lots; the link is kept by
-- lote_id + the cartographic code, and re-checked by hand when an offer is verified.
-- Nothing here is public: an offer shows to the app's users only after Gabriel verifies it.
CREATE TABLE IF NOT EXISTS market.oferta_proprietario (
  id                    bigserial PRIMARY KEY,
  criado_em             timestamptz NOT NULL DEFAULT now(),
  pedido                text NOT NULL DEFAULT 'ofertar'
                        CHECK (pedido IN ('ofertar', 'retirar')),
  relacao               text NOT NULL
                        CHECK (relacao IN ('proprietario', 'coproprietario', 'herdeiro', 'procurador')),
  nome                  text NOT NULL,
  telefone              text,
  email                 text,
  endereco              text NOT NULL,
  bairro                text,
  inscricao_informada   text,                -- as typed by the owner (IPTU bill)
  lote_id               bigint,              -- geo.lotes.id matched by the 9-digit code, or set by hand
  area_m2               numeric,
  preco_pedido          numeric,
  mensagem              text,
  consentimento_versao  text NOT NULL,       -- version of the notice the owner accepted
  consentimento_em      timestamptz NOT NULL,
  status                text NOT NULL DEFAULT 'pendente'
                        CHECK (status IN ('pendente', 'verificado', 'recusado', 'retirado')),
  status_em             timestamptz,
  nota_interna          text,
  CHECK (telefone IS NOT NULL OR email IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_oferta_proprietario_lote
  ON market.oferta_proprietario (lote_id) WHERE status = 'verificado';
