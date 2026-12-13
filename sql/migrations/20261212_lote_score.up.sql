-- Schema migration (additive, new table only). Run in ONE transaction:
--   psql "$DATABASE_URL" -1 -f sql/migrations/20261212_lote_score.up.sql
-- Then fill it: python -m src.ingest.lote_score (see the module for computing on the local copy
-- and writing to Neon). Must exist BEFORE deploying the code that reads it (/api/busca).
-- Revert: sql/migrations/20261212_lote_score.down.sql (revert the code first).
--
-- One row per vacant, zoned lot without alert, scored at the DEFAULT premises by the same
-- _load_ficha the API uses. The prompt search ranks over this table. Rebuild after any cadastre
-- sync, comps reload or CUB update (DECISOES 29). No FK: the cadastre sync re-creates lots.
CREATE TABLE IF NOT EXISTS geo.lote_score (
  lote_id                 bigint PRIMARY KEY,
  logradouro              text,
  bairro                  text,
  bairro_chave            text NOT NULL,      -- src.busca.texto.chave_bairro(bairro)
  area_m2                 numeric,
  sigla                   text,
  area_projecao_m2        numeric,
  vgv_total               numeric NOT NULL,
  residual_total          numeric NOT NULL,
  residual_por_pavimento  numeric NOT NULL,
  terreno_pct_vgv         numeric,
  preco_m2_ref            numeric,
  fonte_preco             text,
  n_comps                 integer,
  score_total             numeric NOT NULL,
  rentabilidade           numeric NOT NULL,
  aproveitamento          numeric NOT NULL,
  localizacao             numeric NOT NULL,
  confianca               numeric NOT NULL,
  dist_orla_m             numeric,
  pavimentos_max          integer,
  em_centro_historico     boolean NOT NULL DEFAULT false,
  em_barreira             boolean NOT NULL DEFAULT false,
  lng                     double precision,
  lat                     double precision,
  calculado_em            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_lote_score_bairro ON geo.lote_score (bairro_chave);
