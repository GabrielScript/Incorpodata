"""Rank geo.lote_score by the developer's criteria. Deterministic: no LLM here.

Rank value 0–100 = weighted mean of the axes (the four IncorpoScore axes, 0–10, plus `mar`:
10 at the shore falling linearly to 0 at 3 km) times 10. Tie-break: residual, lot id.
Every number shown comes from the score table, which comes from the ficha.
"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.proprietarios import DIRETO_SQL
from src.busca.criterios import Criterios
from src.busca.texto import chave_bairro, m2, metros, reais

MAR_ZERO_M = 3000.0
# Land budget: lots whose residual is in this band of the budget still close the target margin
# when bought near the budget (DECISOES 29).
ORCAMENTO_FAIXA = (0.75, 1.5)
POUCOS_COMPS = 10

_EIXO_MAR_SQL = f"GREATEST(0, 10 - COALESCE(s.dist_orla_m, {MAR_ZERO_M}) * 10 / {MAR_ZERO_M})"
# DIRETO_SQL needs `l.id`; here the lot is s.lote_id.
_DIRETO = DIRETO_SQL.replace("l.id", "s.lote_id")

_SQL = f"""
WITH base AS (
    SELECT s.*, {_EIXO_MAR_SQL} AS eixo_mar, {_DIRETO} AS direto
    FROM geo.lote_score s
    WHERE (cardinality(CAST(:bairros AS text[])) = 0 OR s.bairro_chave = ANY(CAST(:bairros AS text[])))
      AND (:area_min IS NULL OR s.area_m2 >= :area_min)
      AND (:area_max IS NULL OR s.area_m2 <= :area_max)
      AND (:dist_max IS NULL OR s.dist_orla_m <= :dist_max)
      AND (:vgv_min IS NULL OR s.vgv_total >= :vgv_min)
      AND (:vgv_max IS NULL OR s.vgv_total <= :vgv_max)
      AND (:pav_min IS NULL OR s.pavimentos_max IS NULL OR s.pavimentos_max >= :pav_min)
      AND (:orc IS NULL OR s.residual_total BETWEEN :orc * {ORCAMENTO_FAIXA[0]} AND :orc * {ORCAMENTO_FAIXA[1]})
      AND (NOT :so_direto OR {_DIRETO})
      AND (:custo_max IS NULL OR s.custo_obra_total <= :custo_max)
      AND (:custo_vgv_max IS NULL OR s.custo_obra_pct_vgv <= :custo_vgv_max)
      AND (:terreno_vgv_max IS NULL OR s.terreno_pct_vgv <= :terreno_vgv_max)
      AND (:roi_min IS NULL OR s.roi_exposicao >= :roi_min)
      AND (:tir_min IS NULL OR s.tir_anual >= :tir_min)
      AND (:vpl_min IS NULL OR s.vpl >= :vpl_min)
      AND (:payback_max IS NULL OR s.payback_mes <= :payback_max)
)
SELECT base.*,
       10 * (:w_r * rentabilidade + :w_a * aproveitamento + :w_l * localizacao
             + :w_c * confianca + :w_m * eixo_mar) / :w_soma AS nota,
       count(*) OVER () AS total
FROM base
ORDER BY nota DESC, residual_total DESC, lote_id
LIMIT :limite
"""


class Eixos(BaseModel):
    rentabilidade: float
    aproveitamento: float
    localizacao: float
    confianca: float
    mar: float


class LoteRanqueado(BaseModel):
    posicao: int
    lote_id: int
    logradouro: str | None = None
    bairro: str | None = None
    area_m2: float | None = None
    sigla: str | None = None
    area_projecao_m2: float | None = None
    vgv_total: float
    residual_total: float
    terreno_pct_vgv: float | None = None
    dist_orla_m: float | None = None
    pavimentos_max: int | None = None
    # Indicators at the default premises (None when the lot does not close a cash flow).
    custo_obra_total: float | None = None
    custo_obra_pct_vgv: float | None = None
    roi_exposicao: float | None = None
    tir_anual: float | None = None
    vpl: float | None = None
    payback_mes: int | None = None
    nota: float
    eixos: Eixos
    direto: bool = False
    centroid: list[float] | None = None
    motivos: list[str]
    atencao: list[str]


def eixo_mar(dist_m: float | None) -> float:
    """Python mirror of the SQL `mar` axis (tests, docs)."""
    if dist_m is None:
        return 0.0
    return max(0.0, 10 - dist_m * 10 / MAR_ZERO_M)


def motivos(r: dict, margem_alvo: float) -> list[str]:
    """Why the lot ranks where it does, from its own numbers."""
    m: list[str] = []
    if r["residual_total"] > 0:
        m.append(
            f"Vale até {reais(r['residual_total'])} pelo terreno e ainda fecha a margem de "
            f"{margem_alvo:.0%} (valor residual)"
        )
    if r["area_projecao_m2"]:
        m.append(f"Projeção de {m2(r['area_projecao_m2'])} no térreo pela LUOS")
    if r["dist_orla_m"] is not None and r["dist_orla_m"] < MAR_ZERO_M:
        m.append(f"A {metros(r['dist_orla_m'])} do mar")
    m.append(f"VGV estimado de {reais(r['vgv_total'])}")
    if r["direto"]:
        m.append("Proprietário direto verificado: dá para negociar sem intermediário")
    return m


def atencao(r: dict) -> list[str]:
    """What to check before trusting the lot's place in the ranking."""
    a: list[str] = []
    if r["residual_total"] <= 0:
        a.append("Nas premissas padrão o projeto não fecha a margem")
    if r["fonte_preco"] == "bairro":
        a.append("Preço de venda pela mediana do bairro (poucos comparáveis perto do lote)")
    if r["n_comps"] is not None and r["n_comps"] < POUCOS_COMPS:
        a.append(f"Só {r['n_comps']} comparáveis: preço de venda menos confiável")
    if r["pavimentos_max"] is not None:
        a.append(f"Altura limitada pela orla: até {r['pavimentos_max']} pavimentos")
    if r["em_centro_historico"]:
        a.append("Centro histórico: altura e uso dependem do IPHAEP")
    if r["em_barreira"]:
        a.append("Barreira do Cabo Branco: altura restrita")
    return a


def _f(v: object) -> float | None:
    return float(v) if v is not None else None  # type: ignore[arg-type]


def ranquear(
    conn: Connection, c: Criterios, limite: int = 10, margem_alvo: float = 0.2
) -> tuple[int, list[LoteRanqueado]]:
    """(lots matching the filters, top `limite` of them by rank value)."""
    p = c.pesos
    soma = p.rentabilidade + p.aproveitamento + p.localizacao + p.confianca + p.mar
    params = {
        "bairros": [chave_bairro(b) for b in c.bairros],
        "area_min": c.area_min,
        "area_max": c.area_max,
        "dist_max": c.dist_orla_max_m,
        "vgv_min": c.vgv_min,
        "vgv_max": c.vgv_max,
        "pav_min": c.pavimentos_min,
        "orc": c.orcamento_terreno,
        "so_direto": c.so_direto,
        "custo_max": c.custo_obra_max,
        "custo_vgv_max": c.custo_vgv_max,
        "terreno_vgv_max": c.terreno_pct_vgv_max,
        "roi_min": c.roi_min,
        "tir_min": c.tir_anual_min,
        "vpl_min": c.vpl_min,
        "payback_max": c.payback_max_meses,
        "w_r": p.rentabilidade,
        "w_a": p.aproveitamento,
        "w_l": p.localizacao,
        "w_c": p.confianca,
        "w_m": p.mar,
        "w_soma": soma or 1,
        "limite": limite,
    }
    rows = conn.execute(text(_SQL), params).mappings().all()
    total = int(rows[0]["total"]) if rows else 0
    resultados: list[LoteRanqueado] = []
    for i, row in enumerate(rows, 1):
        r = {k: (_f(v) if k in _NUMERICAS else v) for k, v in row.items()}
        resultados.append(
            LoteRanqueado(
                posicao=i,
                lote_id=int(r["lote_id"]),
                logradouro=r["logradouro"],
                bairro=r["bairro"],
                area_m2=r["area_m2"],
                sigla=r["sigla"],
                area_projecao_m2=r["area_projecao_m2"],
                vgv_total=r["vgv_total"],
                residual_total=r["residual_total"],
                terreno_pct_vgv=r["terreno_pct_vgv"],
                dist_orla_m=r["dist_orla_m"],
                pavimentos_max=r["pavimentos_max"],
                custo_obra_total=r.get("custo_obra_total"),
                custo_obra_pct_vgv=r.get("custo_obra_pct_vgv"),
                roi_exposicao=r.get("roi_exposicao"),
                tir_anual=r.get("tir_anual"),
                vpl=r.get("vpl"),
                payback_mes=int(r["payback_mes"]) if r.get("payback_mes") is not None else None,
                nota=round(r["nota"], 1),
                eixos=Eixos(
                    rentabilidade=r["rentabilidade"], aproveitamento=r["aproveitamento"],
                    localizacao=r["localizacao"], confianca=r["confianca"], mar=round(r["eixo_mar"], 1),
                ),
                direto=bool(r["direto"]),
                centroid=[r["lng"], r["lat"]] if r["lng"] is not None else None,
                motivos=motivos(r, margem_alvo),
                atencao=atencao(r),
            )
        )
    return total, resultados


_NUMERICAS = frozenset({
    "area_m2", "area_projecao_m2", "vgv_total", "residual_total", "residual_por_pavimento",
    "terreno_pct_vgv", "preco_m2_ref", "score_total", "rentabilidade", "aproveitamento",
    "localizacao", "confianca", "dist_orla_m", "eixo_mar", "nota",
    "custo_obra_total", "custo_obra_pct_vgv", "roi_exposicao", "tir_anual", "vpl",
})
