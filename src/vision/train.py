"""Cabeça p(vago) sobre embeddings DINOv3 congelados, com CV espacial por bairro.

Dois modelos lado a lado, mesmo split:
  linear  regressão logística (linear probe — a régua padrão p/ features DINO)
  mlp     cabeça PyTorch pequena (LayerNorm → 256 → 1); só fica se bater o linear
Treino nos rótulos fracos (src/vision/labels.py). Métrica honesta = out-of-fold com
GroupKFold por bairro (vizinho não vaza p/ o teste — mesma lição do modelo hedônico) e,
quando existir, a revisão à mão (data/vision/revisao.csv), que é a que decide.

    python -m src.vision.train                     # usa o embedding padrão (ViT-L sat)
    python -m src.vision.train --emb data/vision/emb_vit_small_patch16_dinov3_lvd1689m.npz
"""
from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from torch import nn

from src.vision import DIR_VISAO
from src.vision.embed import MODELO_PADRAO, arquivo_embeddings
from src.vision.labels import ROTULOS

REVISAO = DIR_VISAO / "revisao.csv"
SAIDA = DIR_VISAO / "p_vago.parquet"
CHECKPOINT = DIR_VISAO / "cabeca_vago.pt"
SAM3 = DIR_VISAO / "sam3_lotes.parquet"
SAM3_VAGO_MAX_PCT = 10.0  # SAM 3 vê < 10% do lote com edificação e com obra → vago
N_FOLDS = 5
# Na revisão, terreno com mato é terreno: vago p/ originação. Obra já tem dono construindo.
CLASSES_VAGAS = {"vago", "vegetacao"}


@dataclass(frozen=True)
class ConfigMLP:
    oculta: int = 256
    dropout: float = 0.2
    lr: float = 1e-3
    weight_decay: float = 1e-2
    epocas: int = 60
    batch: int = 256
    seed: int = 42


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


class CabecaVago(nn.Module):
    def __init__(self, dim: int, cfg: ConfigMLP) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(dim),
            nn.Dropout(cfg.dropout),
            nn.Linear(dim, cfg.oculta),
            nn.GELU(),
            nn.Dropout(cfg.dropout),
            nn.Linear(cfg.oculta, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, dim) → logit (B,)
        return self.net(x).squeeze(-1)


def treinar_mlp(x: np.ndarray, y: np.ndarray, cfg: ConfigMLP, device: torch.device) -> CabecaVago:
    set_seed(cfg.seed)
    modelo = CabecaVago(x.shape[1], cfg).to(device)
    opt = torch.optim.AdamW(modelo.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg.epocas)
    pos = y.mean()
    crit = nn.BCEWithLogitsLoss(pos_weight=torch.tensor((1 - pos) / max(pos, 1e-6), device=device))
    xt = torch.from_numpy(x).to(device)
    yt = torch.from_numpy(y.astype(np.float32)).to(device)
    gerador = torch.Generator().manual_seed(cfg.seed)
    for _ in range(cfg.epocas):
        modelo.train()
        for idx in torch.randperm(len(xt), generator=gerador).split(cfg.batch):
            idx = idx.to(device)
            opt.zero_grad(set_to_none=True)
            loss = crit(modelo(xt[idx]), yt[idx])
            loss.backward()
            nn.utils.clip_grad_norm_(modelo.parameters(), max_norm=1.0)
            opt.step()
        sched.step()
    return modelo


@torch.inference_mode()
def prever_mlp(modelo: CabecaVago, x: np.ndarray, device: torch.device) -> np.ndarray:
    modelo.eval()
    return torch.sigmoid(modelo(torch.from_numpy(x).to(device))).cpu().numpy()


def _padronizar(treino: np.ndarray, *outros: np.ndarray) -> tuple[np.ndarray, ...]:
    mu, sd = treino.mean(0), treino.std(0) + 1e-6
    return tuple(((a - mu) / sd).astype(np.float32) for a in (treino, *outros))


def metricas(y: np.ndarray, p: np.ndarray, limiar: float = 0.5) -> dict[str, float]:
    yhat = p >= limiar
    return {
        "n": int(len(y)),
        "f1_vago": round(float(f1_score(y, yhat)), 3),
        "precisao": round(float(precision_score(y, yhat, zero_division=0)), 3),
        "recall": round(float(recall_score(y, yhat)), 3),
        "auc": round(float(roc_auc_score(y, p)), 3) if len(set(y)) > 1 else float("nan"),
        "ap": round(float(average_precision_score(y, p)), 3) if len(set(y)) > 1 else float("nan"),
    }


def validacao_cruzada(
    x: np.ndarray, y: np.ndarray, grupos: np.ndarray, cfg: ConfigMLP, device: torch.device
) -> tuple[np.ndarray, np.ndarray]:
    """Probabilidades out-of-fold (linear, mlp) com GroupKFold por bairro."""
    oof_lin, oof_mlp = np.zeros(len(y)), np.zeros(len(y))
    for k, (tr, te) in enumerate(GroupKFold(n_splits=N_FOLDS).split(x, y, grupos)):
        xtr, xte = _padronizar(x[tr], x[te])
        lin = LogisticRegression(C=0.1, max_iter=3000, class_weight="balanced").fit(xtr, y[tr])
        oof_lin[te] = lin.predict_proba(xte)[:, 1]
        oof_mlp[te] = prever_mlp(treinar_mlp(xtr, y[tr], cfg, device), xte, device)
        print(f"  fold {k + 1}/{N_FOLDS}: teste {len(te)} lotes, {len(set(grupos[te]))} bairros")
    return oof_lin, oof_mlp


def carregar_revisao() -> pd.DataFrame | None:
    if not REVISAO.exists():
        return None
    rev = pd.read_csv(REVISAO)
    rev = rev[rev["classe"] != "incerto"]
    rev["vago_verdade"] = rev["classe"].isin(CLASSES_VAGAS).astype(int)
    return rev[["lote_id", "classe", "estrato", "vago_verdade"]]


def sam3_vago(s: pd.DataFrame) -> np.ndarray:
    """SAM 3 (Roboflow) diz vago: < 10% do lote com edificação e com obra."""
    return ((s["pct_sam3_edificacao"] < SAM3_VAGO_MAX_PCT) & (s["pct_sam3_obra"] < SAM3_VAGO_MAX_PCT)).astype(int).to_numpy()


def main() -> None:
    ap = argparse.ArgumentParser(description="Treina p(vago) sobre embeddings DINOv3")
    ap.add_argument("--emb", type=Path, default=arquivo_embeddings(MODELO_PADRAO))
    args = ap.parse_args()
    cfg = ConfigMLP()
    set_seed(cfg.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    z = np.load(args.emb)
    emb = pd.DataFrame({"lote_id": z["lote_id"]})
    feats = z["feats"].astype(np.float32)
    df = emb.merge(pd.read_parquet(ROTULOS), on="lote_id", how="left")
    df["bairro"] = df["bairro"].fillna("?")
    rot = df["rotulo_fraco"].notna().to_numpy()
    x, y, g = feats[rot], df.loc[rot, "rotulo_fraco"].to_numpy().astype(int), df.loc[rot, "bairro"].to_numpy()
    print(f"{str(z['modelo'])}: {len(df)} lotes, {rot.sum()} com rótulo fraco ({y.mean():.0%} vagos), "
          f"{len(set(g))} bairros")

    oof_lin, oof_mlp = validacao_cruzada(x, y, g, cfg, device)
    relatorio: dict[str, dict] = {"fraco_oof_linear": metricas(y, oof_lin), "fraco_oof_mlp": metricas(y, oof_mlp)}

    # Modelo final em todos os rotulados → prevê os ambíguos (nunca vistos no treino).
    xall, xrest = _padronizar(x, feats[~rot])
    lin = LogisticRegression(C=0.1, max_iter=3000, class_weight="balanced").fit(xall, y)
    mlp = treinar_mlp(xall, y, cfg, device)
    df["p_vago_linear"], df["p_vago_mlp"] = np.nan, np.nan
    df.loc[rot, "p_vago_linear"], df.loc[rot, "p_vago_mlp"] = oof_lin, oof_mlp
    df.loc[~rot, "p_vago_linear"] = lin.predict_proba(xrest)[:, 1]
    df.loc[~rot, "p_vago_mlp"] = prever_mlp(mlp, xrest, device)
    df["origem_p"] = np.where(rot, "oof", "final")

    escolhido = "mlp" if relatorio["fraco_oof_mlp"]["ap"] > relatorio["fraco_oof_linear"]["ap"] else "linear"
    df["p_vago"] = df[f"p_vago_{escolhido}"]

    # Revisão à mão: a métrica que decide. Por estrato, porque a média esconde onde erra
    # (os estratos de conflito cadastro × footprint são os que importam p/ originação).
    rev = carregar_revisao()
    if rev is not None:
        r = df.merge(rev, on="lote_id")
        y_rev = r["vago_verdade"].to_numpy()
        for nome in ("linear", "mlp"):
            relatorio[f"revisao_{nome}"] = metricas(y_rev, r[f"p_vago_{nome}"].to_numpy())
        relatorio["revisao_so_cadastro"] = metricas(y_rev, (r["tipo"] == "TERRITORIAL").astype(float).to_numpy())
        if SAM3.exists():
            rs = r.merge(pd.read_parquet(SAM3), on="lote_id")
            relatorio["revisao_sam3"] = metricas(rs["vago_verdade"].to_numpy(), sam3_vago(rs).astype(float))
        relatorio["revisao_por_estrato"] = {
            est: {"vagos": int(g["vago_verdade"].sum()), **metricas(g["vago_verdade"].to_numpy(), g["p_vago"].to_numpy())}
            for est, g in r.groupby("estrato")
        }

    # SAM 3 (Roboflow) nos lotes da amostra: referência independente do footprint, contemporânea
    # da foto. Não é verdade de campo — a revisão à mão é —, mas pega o que os dois deixam passar.
    if SAM3.exists():
        s = df.merge(pd.read_parquet(SAM3), on="lote_id")
        ref = sam3_vago(s)
        for nome in ("linear", "mlp"):
            relatorio[f"sam3_{nome}"] = metricas(ref, s[f"p_vago_{nome}"].to_numpy())
        relatorio["sam3_so_cadastro"] = metricas(ref, (s["tipo"] == "TERRITORIAL").astype(float).to_numpy())
    df[["lote_id", "tipo", "bairro", "pct_edificado", "rotulo_fraco", "p_vago", "p_vago_linear", "p_vago_mlp",
        "origem_p"]].to_parquet(SAIDA)
    torch.save(
        {"state_dict": mlp.state_dict(), "config": asdict(cfg), "dim": x.shape[1], "emb": str(args.emb),
         "mu": x.mean(0), "sd": x.std(0) + 1e-6, "relatorio": relatorio, "escolhido": escolhido},
        CHECKPOINT,
    )
    print(json.dumps(relatorio, indent=1, ensure_ascii=False))
    print(f"escolhido: {escolhido} → {SAIDA}")


if __name__ == "__main__":
    main()
