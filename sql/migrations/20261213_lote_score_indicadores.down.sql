-- Revert 20261213_lote_score_indicadores.up.sql (revert the code that reads it first).
ALTER TABLE geo.lote_score
  DROP COLUMN IF EXISTS custo_obra_total,
  DROP COLUMN IF EXISTS custo_obra_pct_vgv,
  DROP COLUMN IF EXISTS fonte_terreno,
  DROP COLUMN IF EXISTS lucro,
  DROP COLUMN IF EXISTS roi_exposicao,
  DROP COLUMN IF EXISTS tir_anual,
  DROP COLUMN IF EXISTS vpl,
  DROP COLUMN IF EXISTS payback_mes,
  DROP COLUMN IF EXISTS exposicao_maxima;
