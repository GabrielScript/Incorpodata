"""Rótulos fracos de ocupação por lote: cadastro (IPTU) × footprint EDIFICACOES do Filipeia.

Nenhuma das duas fontes é verdade de campo — o cadastro atrasa (lote TERRITORIAL já com
prédio) e a camada de edificações tem data desconhecida e lacunas. Só vira rótulo onde as
duas CONCORDAM; o resto fica fora do treino e é justamente onde a visão agrega:
  vago       = TERRITORIAL  e  área sob edificação < VAGO_MAX_PCT
  construído = área sob edificação ≥ CONSTRUIDO_MIN_PCT (qualquer tipo)
A validação de verdade é a revisão à mão (src/vision/review.py), não estes rótulos.

    python -m src.vision.labels     # lê data/vision/lotes.parquet, grava rotulos_fracos.parquet
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

from src.ingest.alertas_lotes import EDIFICACAO_MIN_M2, _area_coberta, _validas
from src.ingest.filipeia_wfs import baixar_camada
from src.vision import DIR_VISAO
from src.vision.chips import INDICE

VAGO_MAX_PCT = 2.0
CONSTRUIDO_MIN_PCT = 20.0

CACHE_EDIF = DIR_VISAO / "edificacoes.parquet"
ROTULOS = DIR_VISAO / "rotulos_fracos.parquet"


def medir_edificado(lotes: gpd.GeoDataFrame, edificacoes: gpd.GeoDataFrame) -> pd.DataFrame:
    """pct da área de cada lote sob edificação mapeada (mesma conta de geo.lote_alerta)."""
    lt = _validas(lotes[["lote_id", "geometry"]]).reset_index(drop=True)
    edif = _validas(edificacoes[["geometry"]])
    edif = edif[edif.area >= EDIFICACAO_MIN_M2]
    pct = (_area_coberta(lt, edif).reindex(lt.index, fill_value=0.0) / lt.area * 100).clip(upper=100)
    return pd.DataFrame({"lote_id": lt["lote_id"].astype(int), "pct_edificado": pct.round(1)})


def rotular(tipo: pd.Series, pct_edificado: pd.Series) -> pd.Series:
    """1 = vago, 0 = construído, NaN = fontes discordam/ambíguo (fora do treino)."""
    vago = (tipo == "TERRITORIAL") & (pct_edificado < VAGO_MAX_PCT)
    construido = pct_edificado >= CONSTRUIDO_MIN_PCT
    return pd.Series(np.select([vago, construido], [1.0, 0.0], default=np.nan), index=tipo.index)


def carregar_edificacoes() -> gpd.GeoDataFrame:
    if CACHE_EDIF.exists():
        return gpd.read_parquet(CACHE_EDIF)
    edif = baixar_camada("EDIFICACOES", ["N_PAVIM"])
    CACHE_EDIF.parent.mkdir(parents=True, exist_ok=True)
    edif.to_parquet(CACHE_EDIF)
    return edif


def main() -> None:
    lotes = gpd.read_parquet(INDICE)
    edif = carregar_edificacoes()
    print(f"{len(lotes)} lotes no índice; {len(edif)} edificações")
    med = medir_edificado(lotes, edif)
    df = lotes[["lote_id", "tipo", "bairro"]].merge(med, on="lote_id", how="left")
    df["pct_edificado"] = df["pct_edificado"].fillna(0.0)
    df["rotulo_fraco"] = rotular(df["tipo"], df["pct_edificado"])
    df.to_parquet(ROTULOS)
    tab = pd.crosstab(df["tipo"], df["rotulo_fraco"].map({1.0: "vago", 0.0: "construido"}).fillna("ambiguo"))
    print(tab)
    print(f"gravado {ROTULOS}")


if __name__ == "__main__":
    main()
