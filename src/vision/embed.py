"""Embeddings DINOv3 congelados por lote (sem fine-tuning: rótulos são poucos e fracos).

Backbone padrão: `vit_large_patch16_dinov3.sat493m` (timm, sem gate) — pré-treinado em 493 M
chips de satélite/aéreo, o domínio da ortofoto. A cabeça (src/vision/train.py) é que aprende.

Por lote sai a concatenação de três vetores (3 × D):
  cls      token global do chip (contexto: quadra, rua, vizinhos)
  dentro   média dos tokens de patch ponderada pela fração do patch DENTRO do polígono
  entorno  média dos tokens fora do polígono
"dentro" é o que distingue o lote vago do vizinho construído no mesmo chip.

Depende só de data/vision/{lotes.parquet, chips/} → roda igual no Kaggle/Colab com GPU:
    python -m src.vision.embed                                 # ViT-L sat (GPU recomendado)
    python -m src.vision.embed --modelo vit_small_patch16_dinov3.lvd1689m   # rápido, CPU
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import timm
import torch
import torch.nn.functional as F
from PIL import Image
from torch.utils.data import DataLoader, Dataset

from src.vision import DIR_VISAO
from src.vision.chips import CAMADA_ORTO, CHIP_PX, INDICE, caminho_chip, janela_da_linha, mascara_lote

MODELO_PADRAO = "vit_large_patch16_dinov3.sat493m"
PATCH = 16


def arquivo_embeddings(modelo: str) -> Path:
    return DIR_VISAO / f"emb_{modelo.split('.')[0]}_{modelo.split('.')[-1]}.npz"


class ChipsLotes(Dataset):
    """(imagem normalizada (3, H, W), fração do patch dentro do lote (G, G), lote_id)."""

    def __init__(self, indice: gpd.GeoDataFrame, mean: tuple, std: tuple, camada: str = CAMADA_ORTO) -> None:
        existe = [caminho_chip(int(i), camada).exists() for i in indice.lote_id]
        self.linhas = indice[existe].reset_index(drop=True)
        self.camada = camada
        self.mean = torch.tensor(mean).view(3, 1, 1)
        self.std = torch.tensor(std).view(3, 1, 1)

    def __len__(self) -> int:
        return len(self.linhas)

    def __getitem__(self, i: int) -> tuple[torch.Tensor, torch.Tensor, int]:
        r = self.linhas.iloc[i]
        img = Image.open(caminho_chip(int(r.lote_id), self.camada)).convert("RGB")
        if img.size != (CHIP_PX, CHIP_PX):
            img = img.resize((CHIP_PX, CHIP_PX), Image.BICUBIC)
        x = torch.from_numpy(np.asarray(img, dtype=np.float32) / 255.0).permute(2, 0, 1)  # (3, H, W)
        x = (x - self.mean) / self.std
        m = torch.from_numpy(mascara_lote(r.geometry, janela_da_linha(r)).astype(np.float32))  # (H, W)
        frac = F.avg_pool2d(m[None, None], PATCH)[0, 0]  # (G, G), G = H / 16
        return x, frac, int(r.lote_id)


def _media_ponderada(tokens: torch.Tensor, w: torch.Tensor) -> torch.Tensor:
    """tokens (B, N, D), w (B, N) ≥ 0 → (B, D). Peso todo zero cai na média simples."""
    soma = w.sum(1, keepdim=True)
    w = torch.where(soma > 1e-6, w / soma.clamp_min(1e-6), torch.full_like(w, 1.0 / w.shape[1]))
    return torch.einsum("bn,bnd->bd", w, tokens)


@torch.inference_mode()
def extrair(
    modelo: torch.nn.Module, loader: DataLoader, device: torch.device, amp: bool
) -> tuple[np.ndarray, np.ndarray]:
    modelo.eval()
    feats, ids = [], []
    n_prefix = modelo.num_prefix_tokens  # CLS + 4 registradores no DINOv3
    t0, vistos = time.time(), 0
    for x, frac, lote_id in loader:
        x, frac = x.to(device, non_blocking=True), frac.to(device)
        with torch.autocast(device.type, dtype=torch.float16 if device.type == "cuda" else torch.bfloat16, enabled=amp):
            tok = modelo.forward_features(x)  # (B, prefix + G*G, D)
        tok = tok.float()
        cls = tok[:, 0]  # (B, D)
        patches = tok[:, n_prefix:]  # (B, G*G, D)
        w = frac.flatten(1)  # (B, G*G)
        dentro = _media_ponderada(patches, w)
        entorno = _media_ponderada(patches, 1.0 - w)
        feats.append(torch.cat([cls, dentro, entorno], dim=1).cpu().numpy().astype(np.float16))
        ids.append(lote_id.numpy())
        vistos += len(x)
        if len(ids) % 20 == 0:
            print(f"  {vistos}/{len(loader.dataset)} — {vistos / (time.time() - t0):.1f} img/s")
    return np.concatenate(feats), np.concatenate(ids)


def main() -> None:
    ap = argparse.ArgumentParser(description="Embeddings DINOv3 por lote")
    ap.add_argument("--modelo", default=MODELO_PADRAO)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--camada", default=CAMADA_ORTO)
    args = ap.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    modelo = timm.create_model(args.modelo, pretrained=True, num_classes=0).to(device)
    cfg = timm.data.resolve_data_config(model=modelo)
    ds = ChipsLotes(gpd.read_parquet(INDICE), cfg["mean"], cfg["std"], args.camada)
    loader = DataLoader(
        ds, batch_size=args.batch, shuffle=False, num_workers=args.workers,
        pin_memory=device.type == "cuda", persistent_workers=args.workers > 0,
    )
    print(f"{args.modelo} em {device}; {len(ds)} chips; normalização {cfg['mean']} / {cfg['std']}")
    feats, ids = extrair(modelo, loader, device, amp=device.type == "cuda")
    destino = arquivo_embeddings(args.modelo)
    np.savez_compressed(destino, feats=feats, lote_id=ids, modelo=args.modelo, dim=modelo.num_features)
    print(f"{feats.shape} → {destino}")


if __name__ == "__main__":
    main()
