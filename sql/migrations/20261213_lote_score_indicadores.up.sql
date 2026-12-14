-- Schema migration (additive: nullable columns only). Run in ONE transaction:
--   psql "$DATABASE_URL" -1 -f sql/migrations/20261213_lote_score_indicadores.up.sql
-- Then rebuild the table: python -m src.ingest.lote_score (on the local copy, --destino-prod
-- for Neon). Must run BEFORE deploying the code that filters on these columns (/api/busca).
-- Revert: sql/migrations/20261213_lote_score_indicadores.down.sql (revert the code first).
--
-- Development indicators of each lot at the DEFAULT premises, copied from the same ficha the API
-- builds (residual + monthly cash flow), so the search can filter on them (DECISOES 36).
-- Ratios are fractions (0.18 = 18%). NULL when the lot does not close a cash flow.
ALTER TABLE geo.lote_score
  ADD COLUMN IF NOT EXISTS custo_obra_total    numeric,
  ADD COLUMN IF NOT EXISTS custo_obra_pct_vgv  numeric,
  ADD COLUMN IF NOT EXISTS fonte_terreno       text,     -- 'pedido' | 'residual'
  ADD COLUMN IF NOT EXISTS lucro               numeric,
  ADD COLUMN IF NOT EXISTS roi_exposicao       numeric,
  ADD COLUMN IF NOT EXISTS tir_anual           numeric,
  ADD COLUMN IF NOT EXISTS vpl                 numeric,
  ADD COLUMN IF NOT EXISTS payback_mes         integer,
  ADD COLUMN IF NOT EXISTS exposicao_maxima    numeric;
