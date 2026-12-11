"""Ocupação do lote segundo o SAM 3 (auto-label no Roboflow), a partir do export COCO.

Fluxo no Roboflow (projeto público incorpodata-lotes-jp-ortofoto-2021): chips da amostra de
revisão → auto-label SAM 3 (prompts building/roof → edificacao, construction site → obra,
vacant lot → terreno-vago) → aceitar no dataset → versão SEM resize → export COCO.

Aqui cada máscara é rasterizada no tamanho do chip e cruzada com a máscara do polígono:
  pct_sam3_edificacao / pct_sam3_obra / pct_sam3_vago = % da área DO LOTE coberta pela classe.
É uma terceira fonte, contemporânea da foto (o footprint EDIFICACOES tem data incerta).

    python -m src.vision.sam3 data/vision/roboflow/coco/train/_annotations.coco.json
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw

from src.vision import DIR_VISAO
from src.vision.chips import CHIP_PX, INDICE, janela_da_linha, mascara_lote

CLASSES = ("edificacao", "obra", "terreno-vago")
SAIDA = DIR_VISAO / "sam3_lotes.parquet"
_RE_LOTE = re.compile(r"lote_(\d+)")


def lote_do_arquivo(nome: str) -> int | None:
    """'lote_305676_jpg.rf.<hash>.jpg' (nome que o Roboflow devolve) → 305676."""
    m = _RE_LOTE.search(nome)
    return int(m.group(1)) if m else None


def rasterizar(segmentacoes: list[list[float]], largura: int, altura: int, px: int = CHIP_PX) -> np.ndarray:
    """União dos polígonos COCO ([x1, y1, x2, y2, ...] em px da imagem) → máscara (px, px)."""
    img = Image.new("L", (px, px), 0)
    draw = ImageDraw.Draw(img)
    sx, sy = px / largura, px / altura
    for seg in segmentacoes:
        pts = [(seg[i] * sx, seg[i + 1] * sy) for i in range(0, len(seg) - 1, 2)]
        if len(pts) >= 3:
            draw.polygon(pts, fill=1)
    return np.asarray(img, dtype=bool)


def medir(coco: dict, indice: gpd.GeoDataFrame) -> pd.DataFrame:
    cat = {c["id"]: c["name"] for c in coco["categories"]}
    segs: dict[int, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for a in coco["annotations"]:
        nome = cat.get(a["category_id"])
        if nome in CLASSES and a.get("segmentation"):
            segs[a["image_id"]][nome].extend(a["segmentation"])

    por_lote = indice.set_index("lote_id")
    linhas = []
    for im in coco["images"]:
        lote_id = lote_do_arquivo(im["file_name"])
        if lote_id is None or lote_id not in por_lote.index:
            continue
        r = por_lote.loc[lote_id]
        lote = mascara_lote(r.geometry, janela_da_linha(r))
        area = max(int(lote.sum()), 1)
        linha = {"lote_id": lote_id}
        for c in CLASSES:
            m = rasterizar(segs[im["id"]][c], im["width"], im["height"])
            linha[f"pct_sam3_{c.replace('-', '_')}"] = round(100 * float((m & lote).sum()) / area, 1)
        linhas.append(linha)
    return pd.DataFrame(linhas)


def main() -> None:
    ap = argparse.ArgumentParser(description="Mede ocupação por lote a partir do COCO do SAM 3")
    ap.add_argument("coco", type=Path, nargs="+", help="_annotations.coco.json (um por split)")
    args = ap.parse_args()
    indice = gpd.read_parquet(INDICE)
    df = pd.concat([medir(json.loads(p.read_text(encoding="utf-8")), indice) for p in args.coco])
    df.to_parquet(SAIDA)
    print(df.describe().round(1).to_string())
    print(f"{len(df)} lotes → {SAIDA}")


if __name__ == "__main__":
    main()
