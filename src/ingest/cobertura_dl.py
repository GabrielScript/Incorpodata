"""Load the DL land cover of big vacant lots into geo.lote_cobertura_dl.

Input: the offline inference run's `cobertura_lotes.parquet` (D:/IncorpoData/area_util/dl/
inferencia/<rodada>/), one row per lot with class shares of the 2021 orthophoto. The table feeds
the vacant-lot alerts (paved yards, parking, sheds, water: viability.tem_alerta_dl).

Dry run by default (prints what would change); `--aplicar` replaces the table's rows in ONE
transaction (DELETE + INSERT), so a reload never leaves it half-written. Lots no longer in
geo.lotes and lots without a counted share (no photo) are skipped.

    python -m src.ingest.cobertura_dl [--parquet PATH] [--aplicar]
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.api.viability import DL_FOTO_ANO, tem_alerta_dl
from src.db.database import get_engine

RODADA_PADRAO = "2026-12-11"
PARQUET_PADRAO = Path(f"D:/IncorpoData/area_util/dl/inferencia/{RODADA_PADRAO}/cobertura_lotes.parquet")

_COLUNAS = ["pct_edificacao", "pct_pavimento", "pct_agua", "pct_vegetacao"]

_INSERT = text(
    """
    INSERT INTO geo.lote_cobertura_dl
      (lote_id, pct_edificacao, pct_pavimento, pct_construido, pct_agua, pct_vegetacao,
       categoria, foto_ano, rodada)
    VALUES (:lote_id, :pct_edificacao, :pct_pavimento, :pct_construido, :pct_agua, :pct_vegetacao,
            :categoria, :foto_ano, :rodada)
    """
)


def linhas_cobertura(df: pd.DataFrame, rodada: str, ids_existentes: set[int]) -> list[dict[str, object]]:
    """Rows for geo.lote_cobertura_dl: known lots with every share counted, shares rounded to 0.1."""
    linhas: list[dict[str, object]] = []
    for r in df.itertuples(index=False):
        lote_id = int(r.lote_id)
        if lote_id not in ids_existentes:
            continue
        vals = {c: getattr(r, c) for c in _COLUNAS}
        if any(v is None or (isinstance(v, float) and math.isnan(v)) for v in vals.values()):
            continue  # no photo under the lot: nothing measured
        edif = round(float(vals["pct_edificacao"]), 1)
        pav = round(float(vals["pct_pavimento"]), 1)
        linhas.append({
            "lote_id": lote_id,
            "pct_edificacao": edif,
            "pct_pavimento": pav,
            "pct_construido": round(edif + pav, 1),
            "pct_agua": round(float(vals["pct_agua"]), 1),
            "pct_vegetacao": round(float(vals["pct_vegetacao"]), 1),
            "categoria": getattr(r, "categoria", None),
            "foto_ano": DL_FOTO_ANO,
            "rodada": rodada,
        })
    return linhas


def gravar(engine: Engine, linhas: list[dict[str, object]]) -> int:
    """Replace all rows in one transaction; returns rows written."""
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM geo.lote_cobertura_dl"))
        if linhas:
            conn.execute(_INSERT, linhas)
        n = conn.execute(text("SELECT count(*) FROM geo.lote_cobertura_dl")).scalar_one()
    if n != len(linhas):
        raise RuntimeError(f"wrote {n} rows, expected {len(linhas)}")
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description="Carrega geo.lote_cobertura_dl (cobertura do solo por DL)")
    ap.add_argument("--parquet", type=Path, default=PARQUET_PADRAO)
    ap.add_argument("--rodada", default=None, help="nome da rodada; padrão = pasta do parquet")
    ap.add_argument("--aplicar", action="store_true", help="grava (sem isso, só mostra)")
    args = ap.parse_args()

    rodada = args.rodada or args.parquet.parent.name
    df = pd.read_parquet(args.parquet)
    engine = get_engine()
    with engine.connect() as conn:
        ids = {r[0] for r in conn.execute(text("SELECT id FROM geo.lotes WHERE id = ANY(:ids)"),
                                          {"ids": [int(i) for i in df["lote_id"]]})}
    linhas = linhas_cobertura(df, rodada, ids)
    alertas = sum(tem_alerta_dl(r["pct_construido"], r["pct_agua"]) for r in linhas)  # type: ignore[arg-type]
    print(f"{args.parquet}: {len(df)} lotes no arquivo, {len(linhas)} gravaveis "
          f"({len(df) - len(linhas)} fora do cadastro ou sem foto); {alertas} com alerta DL")
    if not args.aplicar:
        print("simulacao: nada gravado (use --aplicar)")
        return
    print(f"geo.lote_cobertura_dl: {gravar(engine, linhas)} linhas (rodada {rodada})")


if __name__ == "__main__":
    main()
