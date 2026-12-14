"""Build geo.lote_score: every vacant, zoned lot without alert, scored at the default premises.

The prompt search (src/busca) ranks over this table, so it must agree with the ficha: each row
comes from the same `_load_ficha` the API uses. The distance to the sea is taken for every lot
from the sea edge of the orla strip (the start line of the tangent rule, sql/altura.sql).

    python -m src.ingest.lote_score                  # compute and write on DATABASE_URL
    python -m src.ingest.lote_score --destino-prod   # compute on DATABASE_URL, write to Neon

Computing against Neon lot by lot takes hours (a few round-trips per lot), so for production
point DATABASE_URL at the local copy (src/db/copia_local.py, same data) and write with
--destino-prod. The write is one transaction (DELETE + INSERT): readers never see half a table.
Rebuild after any cadastre sync, comps reload or CUB update (DECISOES 29).
"""
from __future__ import annotations

import argparse
import sys
import time

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from src.api.lots import _ALERTA_PARAMS, _ALERTA_SQL, _load_ficha
from src.api.schemas import LotFicha
from src.busca.texto import chave_bairro

LOTE_INSERT = 500

# Same candidates as /api/oportunidades (vacant, zoned, no alert), with the distance to the sea.
_CANDIDATOS = f"""
WITH f1 AS (SELECT ST_Union(geom) AS g FROM geo.restricao_altura
            WHERE tipo = 'faixa_orla' AND rotulo LIKE '1%'),
     f2 AS (SELECT ST_Union(geom) AS g FROM geo.restricao_altura
            WHERE tipo = 'faixa_orla' AND rotulo LIKE '2%'),
     mar AS (SELECT ST_Difference(ST_Boundary(f1.g), ST_Buffer(f2.g, 1.0)) AS g FROM f1, f2)
SELECT l.id, ST_Distance(l.geom, mar.g) AS dist_mar_m
FROM geo.lotes l
JOIN geo.lote_zona lz ON lz.lote_id = l.id
LEFT JOIN geo.lote_alerta la ON la.lote_id = l.id
LEFT JOIN geo.lote_cobertura_dl dl ON dl.lote_id = l.id
CROSS JOIN mar
WHERE l.tipo = 'TERRITORIAL'
  AND lz.area_projecao_max_m2 IS NOT NULL
  AND NOT {_ALERTA_SQL}
ORDER BY l.id
LIMIT :limite
"""

_COLUNAS = (
    "lote_id", "logradouro", "bairro", "bairro_chave", "area_m2", "sigla", "area_projecao_m2",
    "vgv_total", "residual_total", "residual_por_pavimento", "terreno_pct_vgv", "preco_m2_ref",
    "fonte_preco", "n_comps", "score_total", "rentabilidade", "aproveitamento", "localizacao",
    "confianca", "dist_orla_m", "pavimentos_max", "em_centro_historico", "em_barreira", "lng", "lat",
    "custo_obra_total", "custo_obra_pct_vgv", "fonte_terreno", "lucro", "roi_exposicao", "tir_anual",
    "vpl", "payback_mes", "exposicao_maxima",
)
_INSERT = text(
    f"INSERT INTO geo.lote_score ({', '.join(_COLUNAS)}) "
    f"VALUES ({', '.join(':' + c for c in _COLUNAS)})"
)


def linha_score(ficha: LotFicha, dist_mar_m: float | None) -> dict | None:
    """Row of geo.lote_score for one lot, or None when the ficha has no score (not rankable)."""
    if ficha.score is None or ficha.vgv is None or ficha.residual is None:
        return None
    lng, lat = ficha.centroid if ficha.centroid else (None, None)
    return {
        "lote_id": ficha.id,
        "logradouro": ficha.logradouro,
        "bairro": ficha.bairro,
        "bairro_chave": chave_bairro(ficha.bairro),
        "area_m2": ficha.area_geom_m2,
        "sigla": ficha.viability.sigla if ficha.viability else None,
        "area_projecao_m2": ficha.vgv.area_projecao_m2,
        "vgv_total": ficha.vgv.vgv_total,
        "residual_total": ficha.residual.residual_total,
        "residual_por_pavimento": ficha.residual.residual_por_pavimento,
        "terreno_pct_vgv": ficha.residual.terreno_pct_vgv,
        "preco_m2_ref": ficha.vgv.preco_m2_venda,
        "fonte_preco": ficha.vgv.fonte_preco,
        "n_comps": ficha.vgv.n_comps,
        "score_total": ficha.score.total,
        "rentabilidade": ficha.score.rentabilidade,
        "aproveitamento": ficha.score.aproveitamento,
        "localizacao": ficha.score.localizacao,
        "confianca": ficha.score.confianca,
        "dist_orla_m": round(dist_mar_m, 1) if dist_mar_m is not None else None,
        "pavimentos_max": ficha.restricao.pavimentos_max,
        "em_centro_historico": ficha.restricao.em_centro_historico,
        "em_barreira": ficha.restricao.em_barreira,
        "lng": lng,
        "lat": lat,
        "custo_obra_total": ficha.residual.custo_obra_total,
        "custo_obra_pct_vgv": ficha.residual.custo_obra_pct_vgv,
        **_indicadores_fluxo(ficha),
    }


def _indicadores_fluxo(ficha: LotFicha) -> dict:
    """Cash-flow indicators of the ficha (all None when the lot does not close a flow)."""
    fx = ficha.fluxo
    return {
        "fonte_terreno": fx.fonte_terreno if fx else None,
        "lucro": fx.lucro if fx else None,
        "roi_exposicao": fx.roi_exposicao if fx else None,
        "tir_anual": fx.tir_anual if fx else None,
        "vpl": fx.vpl if fx else None,
        "payback_mes": fx.payback_mes if fx else None,
        "exposicao_maxima": fx.exposicao_maxima if fx else None,
    }


def calcular(origem: Connection, limite: int | None = None) -> list[dict]:
    candidatos = origem.execute(
        text(_CANDIDATOS), {**_ALERTA_PARAMS, "limite": limite}
    ).all()
    linhas: list[dict] = []
    inicio = time.monotonic()
    for i, (lote_id, dist) in enumerate(candidatos, 1):
        ficha = _load_ficha(int(lote_id), origem)
        if ficha is not None and (linha := linha_score(ficha, float(dist) if dist is not None else None)):
            linhas.append(linha)
        if i % 1000 == 0:
            print(f"  {i}/{len(candidatos)} lotes · {time.monotonic() - inicio:.0f} s", flush=True)
    return linhas


def gravar(destino: Engine, linhas: list[dict]) -> None:
    with destino.begin() as conn:
        conn.execute(text("DELETE FROM geo.lote_score"))
        for i in range(0, len(linhas), LOTE_INSERT):
            conn.execute(_INSERT, linhas[i : i + LOTE_INSERT])


def construir(origem: Engine, destino: Engine, limite: int | None = None) -> int:
    """Compute on `origem`, replace the table on `destino`; returns the rows written."""
    with origem.connect() as conn:
        linhas = calcular(conn, limite)
    gravar(destino, linhas)
    return len(linhas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--destino-prod", action="store_true", help="grava no banco de produção (Neon)")
    ap.add_argument("--limite", type=int, default=None, help="só os N primeiros lotes (teste)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    from src.db.database import get_engine

    origem = get_engine()
    if args.destino_prod:
        from src.scrapers.portais.banco import engine_neon

        destino = engine_neon()  # Neon even with DATABASE_URL on the local copy (origem)
    else:
        destino = origem
    inicio = time.monotonic()
    n = construir(origem, destino, args.limite)
    print(f"geo.lote_score: {n} lotes gravados em {time.monotonic() - inicio:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
