"""Empacota o experimento p/ rodar os embeddings DINOv3 na GPU do Kaggle.

O WMS da prefeitura bloqueia IP estrangeiro, então os chips saem daqui num dataset PRIVADO
(código + chips + índice); o kernel roda src/vision/embed.py na GPU e devolve o .npz.

    python -m src.vision.kaggle preparar --usuario SEU_USER     # monta data/vision/kaggle/
    python -m kaggle datasets create -p data/vision/kaggle/dataset       # 1ª vez
    python -m kaggle datasets version -p data/vision/kaggle/dataset -m "mais chips"  # depois
    python -m kaggle kernels push -p data/vision/kaggle/kernel
    python -m kaggle kernels status SEU_USER/incorpodata-embed-dinov3
    python -m kaggle kernels output SEU_USER/incorpodata-embed-dinov3 -p data/vision

Credencial: kaggle.com → Settings → API → Create New Token → C:\\Users\\<você>\\.kaggle\\kaggle.json.
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

from src.vision import DIR_VISAO
from src.vision.chips import CAMADA_ORTO, DIR_CHIPS, INDICE
from src.vision.embed import MODELO_PADRAO

SLUG_DATASET = "incorpodata-chips-jp"
SLUG_KERNEL = "incorpodata-embed-dinov3"
DIR_KAGGLE = DIR_VISAO / "kaggle"
# Só o necessário p/ embed.py importar; nada de API, .env ou credencial vai junto.
CODIGO = ["src/__init__.py", "src/db/__init__.py", "src/db/database.py",
          "src/vision/__init__.py", "src/vision/chips.py", "src/vision/embed.py"]

KERNEL = '''"""Gerado por src/vision/kaggle.py — embeddings DINOv3 dos chips de lotes (JP) na GPU."""
import os, shutil, subprocess, sys, zipfile
from pathlib import Path

MODELOS = {modelos!r}
ENTRADA, WORK = Path("/kaggle/input"), Path("/kaggle/working")
VIS, REPO = WORK / "vision", WORK / "repo"

def achar(nome):
    return next(iter(sorted(ENTRADA.rglob(nome))), None)

for p in sorted(ENTRADA.rglob("*"))[:15]:
    print(" ", p)
# O Kaggle descompacta os .zip do dataset ao publicar; aceita as duas formas.
if (z := achar("codigo.zip")) is not None:
    zipfile.ZipFile(z).extractall(REPO)
else:
    raiz = achar("embed.py").parents[2]   # .../src/vision/embed.py → raiz do código
    shutil.copytree(raiz, REPO, dirs_exist_ok=True)
destino_chips = VIS / "chips" / "{pasta}"
destino_chips.parent.mkdir(parents=True, exist_ok=True)
pasta = next((p for p in ENTRADA.rglob("{pasta}") if p.is_dir()), None)
if pasta is not None:          # Kaggle já descompactou o zip de chips
    os.symlink(pasta, destino_chips)
else:
    zipfile.ZipFile(achar("chips_{pasta}.zip")).extractall(destino_chips.parent)
shutil.copy(achar("lotes.parquet"), VIS / "lotes.parquet")
print(len(list(destino_chips.glob("*.jpg"))), "chips")

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "timm>=1.0.20", "geopandas", "pyarrow"], check=True)
env = dict(os.environ, INCORPODATA_VISAO_DIR=str(VIS), PYTHONIOENCODING="utf-8")
for modelo in MODELOS:
    subprocess.run([sys.executable, "-m", "src.vision.embed", "--modelo", modelo, "--batch", "128",
                    "--workers", "4"], cwd=REPO, env=env, check=True)
for npz in VIS.glob("emb_*.npz"):
    shutil.copy(npz, WORK / npz.name)   # raiz do /kaggle/working = saída baixável
'''


def preparar(usuario: str, modelos: list[str]) -> None:
    ds, kn = DIR_KAGGLE / "dataset", DIR_KAGGLE / "kernel"
    ds.mkdir(parents=True, exist_ok=True)
    kn.mkdir(parents=True, exist_ok=True)
    pasta = CAMADA_ORTO.split(":")[-1]

    with zipfile.ZipFile(ds / "codigo.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for arq in CODIGO:
            z.write(arq, arq)
    # JPEG já é comprimido: ZIP_STORED poupa CPU sem perder tamanho.
    chips = sorted((DIR_CHIPS / pasta).glob("*.jpg"))
    with zipfile.ZipFile(ds / f"chips_{pasta}.zip", "w", zipfile.ZIP_STORED) as z:
        for c in chips:
            z.write(c, f"{pasta}/{c.name}")
    (ds / "lotes.parquet").write_bytes(INDICE.read_bytes())
    (ds / "dataset-metadata.json").write_text(json.dumps({
        "title": "IncorpoData chips JP", "id": f"{usuario}/{SLUG_DATASET}",
        "licenses": [{"name": "other"}],
    }, indent=1), encoding="utf-8")

    (kn / "embed_kaggle.py").write_text(KERNEL.format(modelos=modelos, pasta=pasta), encoding="utf-8")
    (kn / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{usuario}/{SLUG_KERNEL}", "title": SLUG_KERNEL, "code_file": "embed_kaggle.py",
        "language": "python", "kernel_type": "script", "is_private": True,
        "enable_gpu": True, "enable_internet": True,  # internet: baixar pesos do HF Hub
        "dataset_sources": [f"{usuario}/{SLUG_DATASET}"], "competition_sources": [], "kernel_sources": [],
    }, indent=1), encoding="utf-8")
    print(f"{len(chips)} chips + código + índice em {ds}; kernel em {kn}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Empacota embeddings p/ o Kaggle")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preparar")
    p.add_argument("--usuario", required=True, help="username do Kaggle")
    p.add_argument("--modelos", nargs="+", default=[MODELO_PADRAO])
    args = ap.parse_args()
    preparar(args.usuario, args.modelos)


if __name__ == "__main__":
    main()
