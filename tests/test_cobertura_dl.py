"""DL land-cover loader: row mapping (no DB)."""
from __future__ import annotations

import math

import pandas as pd

from src.ingest.cobertura_dl import linhas_cobertura


def _df() -> pd.DataFrame:
    return pd.DataFrame([
        {"lote_id": 1, "pct_edificacao": 10.04, "pct_pavimento": 30.0, "pct_agua": 0.0,
         "pct_vegetacao": 59.96, "categoria": "construido_2021"},
        {"lote_id": 2, "pct_edificacao": math.nan, "pct_pavimento": math.nan, "pct_agua": math.nan,
         "pct_vegetacao": math.nan, "categoria": "sem_dado"},
        {"lote_id": 3, "pct_edificacao": 0.0, "pct_pavimento": 0.0, "pct_agua": 40.0,
         "pct_vegetacao": 60.0, "categoria": "estavel"},
    ])


def test_mapeia_e_soma_construido():
    linhas = linhas_cobertura(_df(), "2026-12-11", {1, 2, 3})
    assert [r["lote_id"] for r in linhas] == [1, 3]  # lot 2 had no photo
    assert linhas[0]["pct_construido"] == 40.0
    assert linhas[0]["pct_edificacao"] == 10.0
    assert linhas[0]["foto_ano"] == 2021 and linhas[0]["rodada"] == "2026-12-11"


def test_pula_lote_fora_do_cadastro():
    assert [r["lote_id"] for r in linhas_cobertura(_df(), "r", {3})] == [3]
