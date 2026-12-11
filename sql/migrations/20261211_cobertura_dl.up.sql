-- Schema migration (additive). Run in ONE transaction:
--   psql "$DATABASE_URL" -1 -f sql/migrations/20261211_cobertura_dl.up.sql
-- Then load the rows: python -m src.ingest.cobertura_dl --aplicar
-- Revert: sql/migrations/20261211_cobertura_dl.down.sql (the app reads the table through LEFT JOIN
-- only; the code needs the table to exist, so revert the code first or keep the table empty).
-- Land cover of the 2021 orthophoto on big vacant lots, from the DL model (offline run, loaded by
-- src/ingest/cobertura_dl.py). Feeds the vacant-lot alerts: paved yards, parking, sheds, water.
CREATE TABLE IF NOT EXISTS geo.lote_cobertura_dl (
  lote_id         bigint PRIMARY KEY REFERENCES geo.lotes(id) ON DELETE CASCADE,
  pct_edificacao  numeric NOT NULL,          -- % of the lot under buildings
  pct_pavimento   numeric NOT NULL,          -- % paved (yards, parking, roads)
  pct_construido  numeric NOT NULL,          -- edificação + pavimento
  pct_agua        numeric NOT NULL,          -- % water (pond, lake, flooded)
  pct_vegetacao   numeric NOT NULL,          -- % grass + trees
  categoria       text,                      -- crossed with Sentinel-2 2021→2026 (construido_2021...)
  foto_ano        smallint NOT NULL DEFAULT 2021,
  rodada          text NOT NULL,             -- inference run, e.g. 2026-12-11
  carregado_em    timestamptz NOT NULL DEFAULT now()
);
