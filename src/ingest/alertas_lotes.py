"""Alertas por lote vago (geo.lote_alerta) a partir de camadas do próprio Filipeia.

"Vago" no cadastro é TIPO_IMOVE = TERRITORIAL — dado de IPTU, que atrasa. Cruzamos cada
lote vago com três camadas do GeoServer público da prefeitura:
  EDIFICACOES  → % da área sob edificação mapeada e nº de edificações (ponto interno no lote)
  MassasDagua  → % da área dentro de rio/lagoa/área alagada
  Rios         → se algum eixo de rio atravessa o lote
  MassasDagua + Rios → % da área na faixa de preservação (APP): a água + APP_FAIXA_M em volta
  UC + Parques_Municip → % inside an integral-protection conservation unit or municipal park,
                      plus the name of the one covering most of the lot
A regra de quando isso vira alerta (limiares) vive em src/api/viability.py; aqui só medimos.

Refaz a tabela inteira numa transação. Rodar depois de cada `sync_lotes --aplicar`:

    python -m src.ingest.alertas_lotes            # baixa as camadas do WFS e grava
    python -m src.ingest.alertas_lotes --simular  # só mostra a distribuição
    python -m src.ingest.alertas_lotes --so-app   # only refreshes pct_app (skips EDIFICACOES)
    python -m src.ingest.alertas_lotes --so-protegidas  # only pct_protegida/protegida_nome
"""
from __future__ import annotations

import argparse
import re

import pandas as pd
import shapely
from sqlalchemy import text
from sqlalchemy.engine import Engine

import geopandas as gpd
from src.api.viability import (
    ALERTA_AGUA_PCT,
    ALERTA_APP_PCT,
    ALERTA_EDIFICADO_PCT,
    ALERTA_PROTEGIDA_PCT,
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

# SNUC (Lei 9.985/2000 art. 8): the integral-protection categories. The UC layer only has the name,
# so the category is read from it; sustainable-use units (APA, ARIE...) allow building under their
# management plan and are not alerted.
UC_PROTECAO_INTEGRAL = re.compile(
    r"^\s*(PARQUE|ESTA[CÇ][AÃ]O ECOL[OÓ]GICA|RESERVA BIOL[OÓ]GICA|MONUMENTO NATURAL|REF[UÚ]GIO)", re.IGNORECASE
)
_MINUSCULAS = {"da", "de", "do", "das", "dos", "e"}
# The source field holds 50 bytes, so long names arrive cut mid-word.
_NOMES_TRUNCADOS = {
    "Parque da Cidade Governador José Targino Maranhã": "Parque da Cidade Governador José Targino Maranhão",
}

_DDL = """
CREATE TABLE IF NOT EXISTS geo.lote_alerta (
  lote_id        bigint PRIMARY KEY REFERENCES geo.lotes(id) ON DELETE CASCADE,
  pct_edificado  numeric NOT NULL,
  n_edificacoes  integer NOT NULL,
  pct_agua       numeric NOT NULL,
  corta_rio      boolean NOT NULL,
  pct_app        numeric NOT NULL DEFAULT 0,
  pct_protegida  numeric NOT NULL DEFAULT 0,
  protegida_nome text,
  calculado_em   timestamptz NOT NULL DEFAULT now()
)"""
_DDL_APP = "ALTER TABLE geo.lote_alerta ADD COLUMN IF NOT EXISTS pct_app numeric NOT NULL DEFAULT 0"
_DDL_PROTEGIDA = (
    "ALTER TABLE geo.lote_alerta ADD COLUMN IF NOT EXISTS pct_protegida numeric NOT NULL DEFAULT 0",
    "ALTER TABLE geo.lote_alerta ADD COLUMN IF NOT EXISTS protegida_nome text",
)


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


def nome_legivel(nome: str | None) -> str | None:
    """'REFÚGIO DA VIDA SILVESTRE MATA DO BURAQUINHO' → 'Refúgio da Vida Silvestre Mata do Buraquinho'.

    Mixed-case names are kept (only repeated spaces collapse and known cut names are completed);
    blank → None.
    """
    if not nome or not nome.strip():
        return None
    palavras = nome.split()
    if nome.isupper():
        palavras = [p.lower() if i and p.lower() in _MINUSCULAS else p.capitalize() for i, p in enumerate(palavras)]
    legivel = " ".join(palavras)
    return _NOMES_TRUNCADOS.get(legivel, legivel)


def areas_protegidas(uc: gpd.GeoDataFrame, parques: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Integral-protection UCs (`UC.NOME`) and municipal parks (`Parques_Municip.Layer`): nome, geometry."""
    integral = uc[uc["NOME"].fillna("").str.match(UC_PROTECAO_INTEGRAL)]
    return gpd.GeoDataFrame(
        {"nome": [*integral["NOME"].map(nome_legivel), *parques["Layer"].map(nome_legivel)]},
        geometry=[*integral.geometry, *parques.geometry],
        crs=uc.crs,
    )


def calcular_pct_protegida(vagos: gpd.GeoDataFrame, protegidas: gpd.GeoDataFrame) -> pd.DataFrame:
    """lote_id, pct_protegida (% of the lot inside any protected area, overlaps not double counted)
    and protegida_nome (the area covering most of the lot; None when none touches it)."""
    lotes = _validas(vagos[["id", "geometry"]]).reset_index(drop=True)
    prot = _validas(protegidas[["nome", "geometry"]])
    pct = _pct_coberto(lotes, prot.union_all())
    nome = pd.Series(None, index=lotes.index, dtype=object)
    pares = gpd.sjoin(prot, lotes[["geometry"]], predicate="intersects")
    if not pares.empty:
        inter = shapely.area(
            shapely.intersection(pares.geometry.to_numpy(), lotes.geometry.loc[pares["index_right"]].to_numpy())
        )
        maior = (
            pd.DataFrame({"lote": pares["index_right"].to_numpy(), "nome": pares["nome"].to_numpy(), "m2": inter})
            .query("m2 > 0")
            .sort_values("m2")
            .groupby("lote")
            .tail(1)  # the row with the largest overlap, even when its name is blank (.last() would skip it)
            .set_index("lote")
        )
        nome.loc[maior.index] = maior["nome"]
    return pd.DataFrame({
        "lote_id": lotes["id"].astype(int),
        "pct_protegida": pct.round(1),
        "protegida_nome": nome.where(pct > 0, None),
    })


def calcular_alertas(
    vagos: gpd.GeoDataFrame,
    edificacoes: gpd.GeoDataFrame,
    agua: gpd.GeoDataFrame,
    rios: gpd.GeoDataFrame,
    protegidas: gpd.GeoDataFrame | None = None,
) -> pd.DataFrame:
    """Uma linha por lote vago: lote_id, pct_edificado, n_edificacoes, pct_agua, corta_rio, pct_app,
    pct_protegida, protegida_nome (zeros/None when `protegidas` is not given).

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

    alertas = pd.DataFrame({
        "lote_id": lotes["id"].astype(int),
        "pct_edificado": pct_edif.round(1),
        "n_edificacoes": n_edif.reindex(lotes.index, fill_value=0).astype(int),
        "pct_agua": pct_agua.round(1),
        "corta_rio": lotes.index.isin(rio),
        "pct_app": pct_app.round(1),
    })
    if protegidas is None:
        return alertas.assign(pct_protegida=0.0, protegida_nome=None)
    return alertas.merge(calcular_pct_protegida(vagos, protegidas), on="lote_id", how="left")


def gravar(engine: Engine, alertas: pd.DataFrame) -> None:
    with engine.begin() as conn:
        conn.execute(text(_DDL))
        conn.execute(text(_DDL_APP))
        for ddl in _DDL_PROTEGIDA:
            conn.execute(text(ddl))
        conn.execute(text("DELETE FROM geo.lote_alerta"))
        conn.execute(
            text("INSERT INTO geo.lote_alerta (lote_id, pct_edificado, n_edificacoes, pct_agua, corta_rio, pct_app, "
                 "pct_protegida, protegida_nome) "
                 "VALUES (:lote_id, :pct_edificado, :n_edificacoes, :pct_agua, :corta_rio, :pct_app, "
                 ":pct_protegida, :protegida_nome)"),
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


def gravar_protegidas(engine: Engine, prot: pd.DataFrame) -> int:
    """Refresh only pct_protegida/protegida_nome of the existing rows, in one transaction.
    Returns the number of lots touching a protected area."""
    com = prot[prot["pct_protegida"] > 0]
    with engine.begin() as conn:
        for ddl in _DDL_PROTEGIDA:
            conn.execute(text(ddl))
        conn.execute(text("UPDATE geo.lote_alerta SET pct_protegida = 0, protegida_nome = NULL"))
        conn.execute(text(
            "CREATE TEMP TABLE _prot (lote_id bigint, pct_protegida numeric, protegida_nome text) ON COMMIT DROP"
        ))
        if not com.empty:
            conn.execute(text("INSERT INTO _prot VALUES (:lote_id, :pct_protegida, :protegida_nome)"),
                         com.to_dict("records"))
        conn.execute(text(
            "UPDATE geo.lote_alerta la SET pct_protegida = p.pct_protegida, protegida_nome = p.protegida_nome "
            "FROM _prot p WHERE p.lote_id = la.lote_id"
        ))
    return len(com)


def vagos_sem_linha(engine: Engine, ids: pd.Series) -> int:
    """Vacant lots without a geo.lote_alerta row. The partial refreshes only UPDATE existing rows."""
    with engine.connect() as conn:
        return int(conn.execute(text(
            "SELECT count(*) FROM unnest(CAST(:ids AS bigint[])) AS v(id) "
            "WHERE NOT EXISTS (SELECT 1 FROM geo.lote_alerta la WHERE la.lote_id = v.id)"
        ), {"ids": [int(i) for i in ids]}).scalar())


def _baixar_protegidas() -> gpd.GeoDataFrame:
    return areas_protegidas(baixar_camada("UC", ["NOME"]), baixar_camada("Parques_Municip", ["Layer"]))


def main() -> None:
    ap = argparse.ArgumentParser(description="Recalcula geo.lote_alerta (vagos × camadas do Filipeia)")
    ap.add_argument("--simular", action="store_true", help="só mostra a distribuição, não grava")
    parcial = ap.add_mutually_exclusive_group()
    parcial.add_argument("--so-app", action="store_true",
                         help="recalcula só pct_app (faixa de preservação), sem baixar EDIFICACOES")
    parcial.add_argument("--so-protegidas", action="store_true",
                         help="refresh only pct_protegida/protegida_nome (integral-protection UCs and parks)")
    args = ap.parse_args()

    engine = get_engine()
    vagos = gpd.read_postgis(
        "SELECT id, geom FROM geo.lotes WHERE tipo = 'TERRITORIAL'", engine, geom_col="geom", crs=INTERNAL_SRID
    ).rename_geometry("geometry")
    print(f"{len(vagos)} lotes vagos; baixando camadas do Filipeia …")
    if (args.so_app or args.so_protegidas) and not args.simular:
        sem_linha = vagos_sem_linha(engine, vagos["id"])
        if sem_linha:
            raise SystemExit(f"{sem_linha} vacant lots have no geo.lote_alerta row (new or newly vacant since the "
                             "last full run); a partial refresh would leave them alert-free. Run the full refresh.")
    if args.so_app:
        app = calcular_pct_app(vagos, baixar_camada("MassasDagua", ["nm_generic"]), baixar_camada("Rios", ["Nome"]))
        print(f"APP >{ALERTA_APP_PCT:.0f}%: {int((app['pct_app'] > ALERTA_APP_PCT).sum())} de {len(app)}")
        if args.simular:
            print("simulação — nada gravado")
            return
        print(f"geo.lote_alerta: pct_app gravado ({gravar_app(engine, app)} lotes com alguma faixa)")
        return
    if args.so_protegidas:
        prot = calcular_pct_protegida(vagos, _baixar_protegidas())
        acima = prot[prot["pct_protegida"] > ALERTA_PROTEGIDA_PCT]
        print(f"área protegida >{ALERTA_PROTEGIDA_PCT:.0f}%: {len(acima)} de {len(prot)}")
        print(acima["protegida_nome"].value_counts().to_string())
        if args.simular:
            print("simulação — nada gravado")
            return
        print(f"geo.lote_alerta: pct_protegida gravado ({gravar_protegidas(engine, prot)} lotes com alguma área)")
        return
    edif = baixar_camada("EDIFICACOES", ["N_PAVIM"])
    agua = baixar_camada("MassasDagua", ["nm_generic"])
    rios = baixar_camada("Rios", ["Nome"])
    protegidas = _baixar_protegidas()
    print(f"  {len(edif)} edificações, {len(agua)} massas d'água, {len(rios)} rios, {len(protegidas)} áreas protegidas")

    al = calcular_alertas(vagos, edif, agua, rios, protegidas)
    alerta = [
        tem_alerta(e, a, r, p, pr)
        for e, a, r, p, pr in zip(al["pct_edificado"], al["pct_agua"], al["corta_rio"], al["pct_app"],
                                  al["pct_protegida"], strict=True)
    ]
    print(f"com edificação >{ALERTA_EDIFICADO_PCT:.0f}%: {int((al['pct_edificado'] > ALERTA_EDIFICADO_PCT).sum())}"
          f" | água >{ALERTA_AGUA_PCT:.0f}%: {int((al['pct_agua'] > ALERTA_AGUA_PCT).sum())}"
          f" | cortados por rio: {int(al['corta_rio'].sum())}"
          f" | APP >{ALERTA_APP_PCT:.0f}%: {int((al['pct_app'] > ALERTA_APP_PCT).sum())}"
          f" | área protegida >{ALERTA_PROTEGIDA_PCT:.0f}%: {int((al['pct_protegida'] > ALERTA_PROTEGIDA_PCT).sum())}"
          f" | com algum alerta: {sum(alerta)} de {len(al)}")
    if args.simular:
        print("simulação — nada gravado")
        return
    gravar(engine, al)
    print(f"geo.lote_alerta: {len(al)} linhas gravadas")


if __name__ == "__main__":
    main()
