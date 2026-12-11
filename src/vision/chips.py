"""Chips da ortofoto 2021 (20 cm/px) do Filipeia, um por lote, + máscara do polígono.

Fonte: camada `digeoc:2021_20cm` do WMS público da PMJP (cobre a cidade inteira; há também
`digeoc:JoaoPessoa2012`, útil p/ change detection depois). O GeoServer devolve 403 p/ IP fora
do Brasil — Roboflow, Colab e Kaggle não conseguem baixar direto; os chips saem daqui.

O chip é um quadrado centrado no lote com margem de entorno (a rede precisa ver a rua e os
vizinhos p/ distinguir terreno de quintal). Lado varia com o lote, a saída é sempre CHIP_PX,
então a resolução efetiva vai de ~0,16 m/px (lote pequeno) a ~1,2 m/px (gleba).

    python -m src.vision.chips --vagos 3000 --construidos 3000   # amostra do POC
    python -m src.vision.chips --todos-vagos                      # os 23,7 mil TERRITORIAL
    python -m src.vision.chips --candidatos                       # cidade: onde pode haver terreno
"""
from __future__ import annotations

import argparse
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from PIL import Image, ImageDraw
from shapely.geometry.base import BaseGeometry
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.db.database import INTERNAL_SRID, get_engine
from src.vision import DIR_VISAO

WMS_URL = "https://filipeia.joaopessoa.pb.gov.br/geoserver/wms"
CAMADA_ORTO = "digeoc:2021_20cm"
CHIP_PX = 256            # múltiplo de 16 (patch do DINOv3) → grade 16×16 de tokens
MARGEM = 1.4             # lado do chip = maior lado do envelope do lote × MARGEM
LADO_MIN_M = 40.0        # lote minúsculo ainda mostra a quadra em volta
LADO_MAX_M = 300.0       # gleba: recorte no ponto interno em vez de afogar em 1 px/m²
TENTATIVAS = 3

DIR_CHIPS = DIR_VISAO / "chips"
INDICE = DIR_VISAO / "lotes.parquet"
_UA = {"User-Agent": "IncorpoData/1.0 (pesquisa - visao computacional)"}
_local = threading.local()


@dataclass(frozen=True)
class Janela:
    """Recorte quadrado em coordenadas métricas (EPSG:31985)."""

    minx: float
    miny: float
    maxx: float
    maxy: float

    @property
    def lado(self) -> float:
        return self.maxx - self.minx


def janela_do_lote(geom: BaseGeometry) -> Janela:
    """Quadrado centrado no lote, lado = maior lado do envelope × MARGEM, limitado."""
    minx, miny, maxx, maxy = geom.bounds
    bruto = max(maxx - minx, maxy - miny) * MARGEM
    lado = float(np.clip(bruto, LADO_MIN_M, LADO_MAX_M))
    if bruto > LADO_MAX_M:
        # Centro do envelope de uma gleba em "L" pode cair fora dela; o ponto interno não.
        c = geom.representative_point()
        cx, cy = c.x, c.y
    else:
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    h = lado / 2
    return Janela(cx - h, cy - h, cx + h, cy + h)


def mascara_lote(geom: BaseGeometry, jan: Janela, px: int = CHIP_PX) -> np.ndarray:
    """Máscara booleana (px, px) do polígono do lote no referencial do chip (linha 0 = norte)."""
    escala = px / jan.lado

    def para_px(coords) -> list[tuple[float, float]]:
        return [((x - jan.minx) * escala, (jan.maxy - y) * escala) for x, y, *_ in coords]

    img = Image.new("L", (px, px), 0)
    draw = ImageDraw.Draw(img)
    partes = getattr(geom, "geoms", [geom])
    for poly in partes:
        if poly.geom_type != "Polygon" or poly.is_empty:
            continue
        draw.polygon(para_px(poly.exterior.coords), fill=1)
        for furo in poly.interiors:
            draw.polygon(para_px(furo.coords), fill=0)
    return np.asarray(img, dtype=bool)


def params_getmap(jan: Janela, camada: str = CAMADA_ORTO, px: int = CHIP_PX) -> dict[str, str | int]:
    return {
        "service": "WMS",
        "version": "1.1.1",
        "request": "GetMap",
        "layers": camada,
        "styles": "",
        "srs": f"EPSG:{INTERNAL_SRID}",
        "bbox": f"{jan.minx:.2f},{jan.miny:.2f},{jan.maxx:.2f},{jan.maxy:.2f}",
        "width": px,
        "height": px,
        "format": "image/jpeg",
    }


def caminho_chip(lote_id: int, camada: str = CAMADA_ORTO) -> Path:
    return DIR_CHIPS / camada.split(":")[-1] / f"{lote_id}.jpg"


def _sessao() -> requests.Session:
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
        _local.s.headers.update(_UA)
    return _local.s


def baixar_chip(lote_id: int, jan: Janela, camada: str = CAMADA_ORTO) -> bool:
    """Baixa o chip se ainda não existe. True se o arquivo está no disco ao final."""
    destino = caminho_chip(lote_id, camada)
    if destino.exists():
        return True
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            resp = _sessao().get(WMS_URL, params=params_getmap(jan, camada), timeout=60)
            resp.raise_for_status()
            # Erro de WMS vem com HTTP 200 e XML no corpo (ServiceException).
            if not resp.headers.get("Content-Type", "").startswith("image/"):
                raise ValueError(f"WMS devolveu {resp.headers.get('Content-Type')}: {resp.text[:200]}")
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_suffix(".tmp")
            tmp.write_bytes(resp.content)
            tmp.replace(destino)
            return True
        except (requests.RequestException, ValueError) as exc:
            if tentativa == TENTATIVAS:
                print(f"  lote {lote_id}: falhou ({type(exc).__name__}: {str(exc)[:120]})")
                return False
            time.sleep(5 * tentativa)
    return False


def carregar_lotes(engine: Engine, n_vagos: int | None, n_construidos: int, seed: int) -> gpd.GeoDataFrame:
    """Amostra determinística por tipo do cadastro. n_vagos=None → todos os TERRITORIAL.

    Ordem por md5(id||seed): estável entre execuções e sem depender de random() do Postgres.
    """
    sql = """
        (SELECT id AS lote_id, bairro, tipo, area_geom_m2, geom FROM geo.lotes
          WHERE tipo = 'TERRITORIAL' AND geom IS NOT NULL
          ORDER BY md5(id::text || :seed) LIMIT :nv)
        UNION ALL
        (SELECT id AS lote_id, bairro, tipo, area_geom_m2, geom FROM geo.lotes
          WHERE tipo = 'PREDIAL' AND geom IS NOT NULL
          ORDER BY md5(id::text || :seed) LIMIT :nc)
    """
    params = {"seed": str(seed), "nv": n_vagos if n_vagos is not None else 10**9, "nc": n_construidos}
    return gpd.read_postgis(text(sql), engine, geom_col="geom", crs=INTERNAL_SRID, params=params).rename_geometry(
        "geometry"
    )


def carregar_candidatos(engine: Engine) -> gpd.GeoDataFrame:
    """Cidade inteira, só onde pode haver terreno: todo TERRITORIAL + PREDIAL com pouco footprint.

    PREDIAL com footprint denso é prédio/casa com altíssima chance — baixar 140 mil chips p/
    confirmar isso gasta o servidor da prefeitura à toa.
    """
    from src.vision.labels import CONSTRUIDO_MIN_PCT, carregar_edificacoes, medir_edificado  # labels importa chips

    sql = "SELECT id AS lote_id, bairro, tipo, area_geom_m2, geom FROM geo.lotes WHERE geom IS NOT NULL"
    lotes = gpd.read_postgis(text(sql), engine, geom_col="geom", crs=INTERNAL_SRID).rename_geometry("geometry")
    pct = lotes[["lote_id"]].merge(medir_edificado(lotes, carregar_edificacoes()), on="lote_id", how="left")
    manter = (lotes["tipo"] == "TERRITORIAL").to_numpy() | (pct["pct_edificado"].fillna(0.0) < CONSTRUIDO_MIN_PCT).to_numpy()
    print(f"candidatos: {manter.sum()} de {len(lotes)} lotes")
    return lotes[manter].reset_index(drop=True)


def montar_indice(lotes: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Acrescenta a janela do chip a cada lote (colunas jan_minx..jan_maxy)."""
    jans = [janela_do_lote(g) for g in lotes.geometry]
    out = lotes.copy()
    out["jan_minx"] = [j.minx for j in jans]
    out["jan_miny"] = [j.miny for j in jans]
    out["jan_maxx"] = [j.maxx for j in jans]
    out["jan_maxy"] = [j.maxy for j in jans]
    return out


def janela_da_linha(row) -> Janela:
    return Janela(row.jan_minx, row.jan_miny, row.jan_maxx, row.jan_maxy)


def baixar_todos(indice: gpd.GeoDataFrame, camada: str, workers: int) -> int:
    """Baixa em paralelo (I/O). Poucos workers: o servidor é da prefeitura, não um CDN."""
    ok = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(baixar_chip, int(r.lote_id), janela_da_linha(r), camada) for r in indice.itertuples()]
        for i, fut in enumerate(as_completed(futs), 1):
            ok += fut.result()
            if i % 500 == 0 or i == len(futs):
                print(f"  {i}/{len(futs)} chips ({ok} ok) — {i / (time.time() - t0):.1f}/s")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description="Baixa chips da ortofoto por lote")
    ap.add_argument("--vagos", type=int, default=3000, help="nº de lotes TERRITORIAL na amostra")
    ap.add_argument("--construidos", type=int, default=3000, help="nº de lotes PREDIAL na amostra")
    ap.add_argument("--todos-vagos", action="store_true", help="todos os TERRITORIAL (ignora --vagos)")
    ap.add_argument("--candidatos", action="store_true",
                    help="cidade inteira: todo TERRITORIAL + PREDIAL com footprint < 20%%")
    ap.add_argument("--camada", default=CAMADA_ORTO)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    engine = get_engine()
    if args.candidatos:
        lotes = carregar_candidatos(engine)
    else:
        lotes = carregar_lotes(engine, None if args.todos_vagos else args.vagos, args.construidos, args.seed)
    novo = montar_indice(lotes)
    if INDICE.exists():
        # Acumula: rodar de novo com outra amostra amplia o índice sem perder o que já baixou.
        antigo = gpd.read_parquet(INDICE)
        novo = gpd.GeoDataFrame(
            pd.concat([antigo, novo[~novo.lote_id.isin(antigo.lote_id)]], ignore_index=True),
            geometry="geometry", crs=antigo.crs,
        )
    INDICE.parent.mkdir(parents=True, exist_ok=True)
    novo.to_parquet(INDICE)
    print(f"índice: {len(novo)} lotes ({(novo.tipo == 'TERRITORIAL').sum()} TERRITORIAL) em {INDICE}")
    ok = baixar_todos(novo, args.camada, args.workers)
    print(f"{ok}/{len(novo)} chips em {DIR_CHIPS / args.camada.split(':')[-1]}")


if __name__ == "__main__":
    main()
