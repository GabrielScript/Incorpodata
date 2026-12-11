"""Precifica os lotes que a visão diz estarem vagos pelo VGV potencial (método involutivo).

Não reinventa a conta: cada lote passa pela MESMA ficha do app (src/api/lots._load_ficha) —
VGV = projeção LUOS × eficiência × R$/m² de apartamento no raio, residual = o que sobra p/
o terreno depois de obra, custos e margem-alvo. A visão entra em dois pontos:
  1. QUAIS lotes: p(vago) da ortofoto em vez do TIPO do IPTU (que atrasa);
  2. QUANTO confiar: valor_esperado = p(vago) × residual (um "vago" a 60% vale menos na fila).

--calibrar compara o residual com o preço PEDIDO dos anúncios de terreno casados a lotes:
anúncio ≠ transação, mas se residual e pedido nem se correlacionam, a premissa está errada.

    python -m src.vision.precificar                 # lotes com p_vago ≥ 0,5
    python -m src.vision.precificar --calibrar
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.lots import _load_ficha
from src.db.database import get_engine
from src.vision import DIR_VISAO
from src.vision.train import SAIDA as P_VAGO

LIMIAR_VAGO = 0.5
SAIDA = DIR_VISAO / "precificacao.parquet"
RANKING_CSV = DIR_VISAO / "ranking_vagos.csv"


def linha_ficha(lote_id: int, conn: Connection) -> dict | None:
    f = _load_ficha(lote_id, conn)
    if f is None:
        return None
    v, r, s = f.vgv, f.residual, f.score
    return {
        "lote_id": lote_id,
        "logradouro": f.logradouro,
        "area_m2": f.area_geom_m2,
        "zona": f.viability.sigla if f.viability else None,
        "geometria_suspeita": f.geometria_suspeita,
        "alertas": "; ".join(f.alertas) if f.alertas else None,
        "preco_m2_apto": v.preco_m2_venda if v else None,
        "fonte_preco": v.fonte_preco if v else None,
        "vgv_total": v.vgv_total if v else None,
        "vgv_min": v.vgv_total_min if v else None,
        "vgv_max": v.vgv_total_max if v else None,
        "residual_total": r.residual_total if r else None,
        "residual_min": r.residual_total_min if r else None,
        "residual_max": r.residual_total_max if r else None,
        "terreno_pct_vgv": r.terreno_pct_vgv if r else None,
        "score": s.total if s else None,
    }


def precificar(lotes: pd.DataFrame, conn: Connection) -> pd.DataFrame:
    linhas = []
    for i, lote_id in enumerate(lotes["lote_id"], 1):
        if (row := linha_ficha(int(lote_id), conn)) is not None:
            linhas.append(row)
        if i % 500 == 0:
            print(f"  {i}/{len(lotes)} fichas")
    df = lotes.merge(pd.DataFrame(linhas), on="lote_id", how="left")
    df["residual_m2"] = df["residual_total"] / df["area_m2"]
    df["valor_esperado"] = df["p_vago"] * df["residual_total"].clip(lower=0)
    # Onde visão e IPTU discordam é onde mora a oportunidade (ou o erro do modelo) — revisar.
    df["cadastro_discorda"] = (df["tipo"] == "PREDIAL") & (df["p_vago"] >= LIMIAR_VAGO)
    return df.sort_values("valor_esperado", ascending=False, na_position="last")


def calibrar(conn: Connection) -> pd.DataFrame:
    """Residual (app) × preço pedido dos anúncios de terreno casados a lote."""
    anuncios = pd.read_sql(text("""
        SELECT DISTINCT ON (al.lote_id) al.lote_id, a.preco, a.area_anunc_m2, a.tipo, al.score
        FROM market.anuncio_lote al
        JOIN market.anuncios a ON a.id = al.anuncio_id
        WHERE (a.tipo ILIKE '%terreno%' OR a.tipo ILIKE '%lote%') AND a.preco > 0
        ORDER BY al.lote_id, al.score DESC NULLS LAST
    """), conn)
    fichas = pd.DataFrame([r for r in (linha_ficha(int(i), conn) for i in anuncios["lote_id"]) if r])
    df = anuncios.merge(fichas, on="lote_id")
    df = df[df["residual_total"].notna() & (df["residual_total"] > 0)]
    df["pedido_sobre_residual"] = df["preco"] / df["residual_total"]
    rho, pval = spearmanr(df["preco"], df["residual_total"])
    print(f"{len(df)} anúncios de terreno casados com residual > 0")
    print(f"Spearman(preço pedido, residual) = {rho:.2f} (p={pval:.3g})")
    q = df["pedido_sobre_residual"].quantile([0.25, 0.5, 0.75]).round(2).to_dict()
    print(f"preço pedido ÷ residual — Q1 {q[0.25]} · mediana {q[0.5]} · Q3 {q[0.75]}")
    print(f"pedido ≤ residual ('cabe no bolso'): {(df['pedido_sobre_residual'] <= 1).mean():.0%}")
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description="Precifica lotes vagos (visão) pelo VGV/residual")
    ap.add_argument("--limiar", type=float, default=LIMIAR_VAGO)
    ap.add_argument("--calibrar", action="store_true")
    args = ap.parse_args()

    with get_engine().connect() as conn:
        if args.calibrar:
            calibrar(conn).to_csv(DIR_VISAO / "calibracao_anuncios.csv", index=False)
            return
        pv = pd.read_parquet(P_VAGO)
        cand = pv[pv["p_vago"] >= args.limiar]
        print(f"{len(cand)} de {len(pv)} lotes com p_vago ≥ {args.limiar} "
              f"({(cand['tipo'] == 'PREDIAL').sum()} são PREDIAL no cadastro)")
        df = precificar(cand, conn)

    df.to_parquet(SAIDA)
    cols = ["lote_id", "bairro", "logradouro", "tipo", "p_vago", "area_m2", "zona", "vgv_total",
            "residual_total", "residual_min", "residual_max", "residual_m2", "valor_esperado", "score",
            "cadastro_discorda", "alertas"]
    df[cols].to_csv(RANKING_CSV, index=False, float_format="%.2f")
    ok = df["residual_total"].notna()
    print(f"{ok.sum()} com VGV/residual; {(df['residual_total'] > 0).sum()} com residual positivo")
    print(f"residual/m² mediano: R$ {np.nanmedian(df['residual_m2']):,.0f}")
    print(df.loc[ok, ["lote_id", "bairro", "tipo", "p_vago", "area_m2", "residual_total", "valor_esperado"]]
          .head(15).to_string(index=False))
    print(f"→ {SAIDA} e {RANKING_CSV}")


if __name__ == "__main__":
    main()
