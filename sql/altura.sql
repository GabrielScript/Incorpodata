-- Restrições de altura (espacial) e flag por lote.
-- Pré-requisito: staging.faixas, staging.centrohist, staging.barreira + geo.lotes + tabelas criadas.

TRUNCATE geo.restricao_altura RESTART IDENTITY;
INSERT INTO geo.restricao_altura (tipo, rotulo, geom)
  SELECT 'faixa_orla', faixas, ST_Multi(ST_Force2D(geom)) FROM staging.faixas;
INSERT INTO geo.restricao_altura (tipo, rotulo, geom)
  SELECT 'centro_historico', 'centro_historico', ST_Multi(ST_Force2D(geom)) FROM staging.centrohist;
INSERT INTO geo.restricao_altura (tipo, rotulo, geom)
  SELECT 'barreira_cabo_branco', 'barreira', ST_Multi(ST_Force2D(geom)) FROM staging.barreira;

-- Flag por lote: faixa da orla (se houver), patrimônio, barreira.
TRUNCATE geo.lote_restricao;
INSERT INTO geo.lote_restricao (lote_id, faixa_orla, em_centro_historico, em_barreira)
SELECT l.id,
       max(rf.rotulo) FILTER (WHERE rf.tipo = 'faixa_orla'),
       COALESCE(bool_or(rf.tipo = 'centro_historico'), false),
       COALESCE(bool_or(rf.tipo = 'barreira_cabo_branco'), false)
FROM geo.lotes l
LEFT JOIN geo.restricao_altura rf
       ON ST_Contains(rf.geom, ST_PointOnSurface(l.geom))
GROUP BY l.id;

UPDATE geo.lote_restricao
SET altura_livre = (faixa_orla IS NULL AND NOT em_centro_historico AND NOT em_barreira);

-- Orla tangent line (TAC MPPB × Prefeitura, 09/12/2026 + Decreto 9.718/2021, art. 54 §2º): the
-- height grows with the distance from the START of the 500 m strip. The start line = the sea
-- edge of band 1 (its boundary minus the edge it shares with band 2). The distance is taken
-- from the lot's point nearest the sea (the most restrictive one). Same rule in
-- src/ingest/sync_lotes.py (_SQL_DIST_ORLA).
WITH f1 AS (SELECT ST_Union(geom) AS g FROM geo.restricao_altura
            WHERE tipo = 'faixa_orla' AND rotulo LIKE '1%'),
     f2 AS (SELECT ST_Union(geom) AS g FROM geo.restricao_altura
            WHERE tipo = 'faixa_orla' AND rotulo LIKE '2%'),
     inicio AS (SELECT ST_Difference(ST_Boundary(f1.g), ST_Buffer(f2.g, 1.0)) AS g FROM f1, f2)
UPDATE geo.lote_restricao r
SET dist_orla_m = ST_Distance(l.geom, inicio.g)
FROM geo.lotes l, inicio
WHERE l.id = r.lote_id AND r.faixa_orla IS NOT NULL;
