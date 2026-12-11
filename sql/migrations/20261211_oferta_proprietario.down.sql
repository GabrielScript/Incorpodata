-- Revert 20261211_oferta_proprietario.up.sql. Deploy code that no longer reads the table first.
-- This deletes every owner offer: export them first if any must be kept
--   (\copy market.oferta_proprietario TO 'ofertas_backup.csv' CSV HEADER).
DROP TABLE IF EXISTS market.oferta_proprietario;
