"""Alertas por lote vago (geo.lote_alerta) a partir de camadas do próprio Filipeia.

"Vago" no cadastro é TIPO_IMOVE = TERRITORIAL — dado de IPTU, que atrasa. Cruzamos cada
lote vago com três camadas do GeoServer público da prefeitura:
  EDIFICACOES  → % da área sob edificação mapeada e nº de edificações (ponto interno no lote)
  MassasDagua  → % da área dentro de rio/lagoa/área alagada
  Rios         → se algum eixo de rio atravessa o lote
  MassasDagua + Rios → % da área na faixa de preservação (APP): a água + APP_FAIXA_M em volta
A regra de quando isso vira alerta (limiares) vive em src/api/viability.py; aqui só medimos.

Refaz a tabela inteira numa transação. Rodar depois de cada `sync_lotes --aplicar`:

    python -m src.ingest.alertas_lotes            # baixa as camadas do WFS e grava
    python -m src.ingest.alertas_lotes --simular  # só mostra a distribuição
    python -m src.ingest.alertas_lotes --so-app   # only refreshes pct_app (skips EDIFICACOES)
"""
from __future__ import annotations

import argparse

import pandas as pd
import shapely
from sqlalchemy import text
from sqlalchemy.engine import Engine

import geopandas as gpd
from src.api.viability import (
    ALERTA_AGUA_PCT,
    ALERTA_APP_PCT,
    ALERTA_EDIFICADO_PCT,
    tem_alerta,
)
from src.db.database import INTERNAL_SRID, get_engine
from src.ingest.filipeia_wfs import baixar_camada

# Footprint menor que isso é ruído de desenho (poste, caixa d'água, lasca de vizinho).
EDIFICACAO_MIN_M2 = 20.0

# APP strip (Código Florestal, Lei 12.651/2012 art. 4º): 30 m is the minimum for rivers under 10 m
# wide and for urban lakes. We buffer the river AXIS (the law measures from the channel edge) and
# use the minimum for every river, so the strip is a floor, not the legal width of the Paraíba.
APP_FAIXA_M = 30.0

_DDL = """
CREATE TABLE IF NOT EXISTS geo.lote_alerta (
  lote_id        bigint PRIMARY KEY REFERENCES geo.lotes(id) ON DELETE CASCADE,
  pct_edificado  numeric NOT NULL,
  n_edificacoes  integer NOT NULL,
  pct_agua       numeric NOT NULL,
  corta_rio      boolean NOT NULL,
  pct_app        numeric NOT NULL DEFAULT 0,
  calculado_em   timestamptz NOT NULL DEFAULT now()
)"""
_DDL_APP = "ALTER TABLE geo.lote_alerta ADD COLUMN IF NOT EXISTS pct_app numeric NOT NULL DEFAULT 0"


def _validas(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    g = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    g["geometry"] = shapely.make_valid(shapely.force_2d(g.geometry.to_numpy()))
    return g


def _area_coberta(lotes: gpd.GeoDataFrame, camada: gpd.GeoDataFrame) -> pd.Series:
    """Área (m²) de cada lote coberta pela camada, somada par a par via índice espacial.

    Sem dissolver a camada: rápido p/ ~290 mil edificações. Onde a camada se sobrepõe a si
    mesma a soma conta em dobro — por isso quem usa limita a 100% da área do lote.
    """
    pares = gpd.sjoin(camada[["geometry"]], lotes[["geometry"]], predicate="intersects")
    if pares.empty:
        return pd.Series(0.0, index=lotes.index)
    inter = shapely.intersection(pares.geometry.to_numpy(), lotes.geometry.loc[pares["index_right"]].to_numpy())
    return pd.Series(shapely.area(inter), index=pares["index_right"].to_numpy()).groupby(level=0).sum()


def _pct_coberto(lotes: gpd.GeoDataFrame, geom: shapely.Geometry) -> pd.Series:
    """% of each lot's area under one (already dissolved) geometry, capped at 100."""
    camada = gpd.GeoDataFrame(geometry=[geom], crs=lotes.crs)
    return (_area_coberta(lotes, camada).reindex(lotes.index, fill_value=0.0) / lotes.area * 100).clip(upper=100)


def faixa_app(agua: gpd.GeoDataFrame, rios: gpd.GeoDataFrame) -> shapely.Geometry:
    """The mapped water plus APP_FAIXA_M around it and around the river axes, as one geometry."""
    agua_g = _validas(agua[["geometry"]]).union_all()
    rios_g = _validas(rios[["geometry"]]).union_all()
    return shapely.union(shapely.buffer(agua_g, APP_FAIXA_M), shapely.buffer(rios_g, APP_FAIXA_M))


def calcular_pct_app(vagos: gpd.GeoDataFrame, agua: gpd.GeoDataFrame, rios: gpd.GeoDataFrame) -> pd.DataFrame:
    """lote_id, pct_app for each vacant lot (`vagos` needs `id`; metric CRS)."""
    lotes = _validas(vagos[["id", "geometry"]]).reset_index(drop=True)
    return pd.DataFrame({
        "lote_id": lotes["id"].astype(int),
        "pct_app": _pct_coberto(lotes, faixa_app(agua, rios)).round(1),
    })


def calcular_alertas(
    vagos: gpd.GeoDataFrame,
    edificacoes: gpd.GeoDataFrame,
    agua: gpd.GeoDataFrame,
    rios: gpd.GeoDataFrame,
) -> pd.DataFrame:
    """Uma linha por lote vago: lote_id, pct_edificado, n_edificacoes, pct_agua, corta_rio, pct_app.

    `vagos` precisa da coluna `id`; todas as camadas no mesmo CRS métrico.
    """
    lotes = _validas(vagos[["id", "geometry"]]).reset_index(drop=True)
    area = lotes.area

    edif = _validas(edificacoes[["geometry"]])
    edif = edif[edif.area >= EDIFICACAO_MIN_M2]
    pct_edif = (_area_coberta(lotes, edif).reindex(lotes.index, fill_value=0.0) / area * 100).clip(upper=100)
    pts = gpd.GeoDataFrame(geometry=edif.representative_point(), crs=edif.crs)
    n_edif = gpd.sjoin(pts, lotes[["geometry"]], predicate="within").groupby("index_right").size()

    # Massas d'água se sobrepõem (lagoa dentro de área alagada): dissolve antes de medir.
    pct_agua = _pct_coberto(lotes, _validas(agua[["geometry"]]).union_all())
    pct_app = _pct_coberto(lotes, faixa_app(agua, rios))

    rio = gpd.sjoin(lotes[["geometry"]], _validas(rios[["geometry"]]), predicate="intersects").index.unique()

    return pd.DataFrame({
        "lote_id": lotes["id"].astype(int),
        "pct_edificado": pct_edif.round(1),
        "n_edificacoes": n_edif.reindex(lotes.index, fill_value=0).astype(int),
        "pct_agua": pct_agua.round(1),
        "corta_rio": lotes.index.isin(rio),
        "pct_app": pct_app.round(1),
    })


def gravar(engine: Engine, alertas: pd.DataFrame) -> None:
    with engine.begin() as conn:
        conn.execute(text(_DDL))
        conn.execute(text(_DDL_APP))
        conn.execute(text("DELETE FROM geo.lote_alerta"))
        conn.execute(
            text("INSERT INTO geo.lote_alerta (lote_id, pct_edificado, n_edificacoes, pct_agua, corta_rio, pct_app) "
                 "VALUES (:lote_id, :pct_edificado, :n_edificacoes, :pct_agua, :corta_rio, :pct_app)"),
            alertas.to_dict("records"),
        )


def gravar_app(engine: Engine, app: pd.DataFrame) -> int:
    """Refresh only pct_app of the existing rows, in one transaction. Returns rows above 0."""
    com_app = app[app["pct_app"] > 0]
    with engine.begin() as conn:
        conn.execute(text(_DDL_APP))
        conn.execute(text("UPDATE geo.lote_alerta SET pct_app = 0"))
        conn.execute(text("CREATE TEMP TABLE _app (lote_id bigint, pct_app numeric) ON COMMIT DROP"))
        if not com_app.empty:
            conn.execute(text("INSERT INTO _app VALUES (:lote_id, :pct_app)"), com_app.to_dict("records"))
        conn.execute(text("UPDATE geo.lote_alerta la SET pct_app = a.pct_app FROM _app a WHERE a.lote_id = la.lote_id"))
    return len(com_app)


def main() -> None:
    ap =argparse.ArgumentParser(description="Recalcula geo.lote_alerta (vagos × camadas do Filipeia)")
    ap.add_argument("--simular", action="store_true", help="só mostra a distribuição, não grava")
    ap.add_argument("--so-app", action="store_true",
                    help="recalcula só pct_app (faixa de preservação), sem baixar EDIFICACOES")
    args = ap.parse_args()

    engine = get_engine()
    vagos = gpd.read_postgis(
        "SELECT id, geom FROM geo.lotes WHERE tipo = 'TERRITORIAL'", engine, geom_col="geom", crs=INTERNAL_SRID
    ).rename_geometry("geometry")
    print(f"{len(vagos)} lotes vagos; baixando camadas do Filipeia …")
    if args.so_app:
        app = calcular_pct_app(vagos, baixar_camada("MassasDagua", ["nm_generic"]), baixar_camada("Rios", ["Nome"]))
        print(f"APP >{ALERTA_APP_PCT:.0f}%: {int((app['pct_app'] > ALERTA_APP_PCT).sum())} de {len(app)}")
        if args.simular:
            print("simulação — nada gravado")
            return
        print(f"geo.lote_alerta: pct_app gravado ({gravar_app(engine, app)} lotes com alguma faixa)")
        return
    edif = baixar_camada("EDIFICACOES", ["N_PAVIM"])
    agua = baixar_camada("MassasDagua", ["nm_generic"])
    rios = baixar_camada("Rios", ["Nome"])
    print(f"  {len(edif)} edificações, {len(agua)} massas d'água, {len(rios)} rios")

    al = calcular_alertas(vagos, edif, agua, rios)
    alerta = [tem_alerta(e, a, r, p) for e, a, r, p in zip(al["pct_edificado"], al["pct_agua"], al["corta_rio"], al["pct_app"])]
    print(f"com edificação >{ALERTA_EDIFICADO_PCT:.0f}%: {int((al['pct_edificado'] > ALERTA_EDIFICADO_PCT).sum())}"
          f" | água >{ALERTA_AGUA_PCT:.0f}%: {int((al['pct_agua'] > ALERTA_AGUA_PCT).sum())}"
          f" | cortados por rio: {int(al['corta_rio'].sum())}"
          f" | APP >{ALERTA_APP_PCT:.0f}%: {int((al['pct_app'] > ALERTA_APP_PCT).sum())}"
          f" | com algum alerta: {sum(alerta)} de {len(al)}")
    if args.simular:
        print("simulação — nada gravado")
        return
    gravar(engine, al)
    print(f"geo.lote_alerta: {len(al)} linhas gravadas")


if __name__ == "__main__":
    main()
