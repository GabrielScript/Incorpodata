"""Monthly cash flow of an incorporação and its return metrics (pure logic, no DB).

Port of the "Viabilidade de incorporação.xlsx" workbook (tabs Premissas, Fluxo, Indicadores):
same timing rules, same metrics (IRR, NPV at the hurdle rate, peak cash exposure, payback,
profit over exposure, MOIC). Differences from the workbook, on purpose:
- design/approvals are a % of VGV (the workbook uses % of construction cost), so the default
  premises add up to the same 16% of VGV the residual uses (taxes 6 + sales 5 + indirect 5);
- the horizon grows to the last cash event instead of stopping at month 60.

With land priced at the residual and no permuta/outorga/distratos, the nominal profit equals
margem_alvo × VGV: the flow then answers "what does that margin earn per month of capital?".
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from src.api.viability import (
    COMERCIALIZACAO_PCT_PADRAO,
    IMPOSTOS_PCT_PADRAO,
    INDIRETOS_PCT_PADRAO,
)

# Default timing and sales premises (to calibrate per developer; shown on the lot sheet).
MESES_ATE_LANCAMENTO = 6      # land bought at month 0; works start at launch
PRAZO_OBRA_MESES = 30
MESES_ENTREGA_REPASSE = 3
PCT_VENDIDO_LANCAMENTO = 0.30  # VSO at launch
MESES_VENDER_RESTANTE = 24     # equal monthly sales after launch
SINAL_PCT = 0.10
PARCELAS_OBRA_PCT = 0.20       # the bank transfer (repasse) is the rest
TMA_ANUAL = 0.15               # hurdle rate (taxa mínima de atratividade)
# Market sales speed, João Pessoa, monthly VSO (sales ÷ stock on offer), Índice Creci 360°,
# CRECI-PB, September/2026 (published 25/11/2026). Update monthly from creci-pb.gov.br.
VSO_MERCADO_JP = 0.0467
VSO_MERCADO_REF = "set/2026, Índice Creci 360° (CRECI-PB)"
# Split of the residual's % of VGV so both models charge the same costs.
CORRETAGEM_PCT = 0.035         # of each sale
MARKETING_PCT = COMERCIALIZACAO_PCT_PADRAO - CORRETAGEM_PCT  # of VGV, at launch
PROJETOS_PCT = 0.02            # of VGV, month 0 to launch
INCORPORACAO_PCT = INDIRETOS_PCT_PADRAO - PROJETOS_PCT       # of VGV, month 0 to delivery


@dataclass(frozen=True)
class FluxoPremissas:
    meses_ate_lancamento: int = MESES_ATE_LANCAMENTO
    prazo_obra_meses: int = PRAZO_OBRA_MESES
    meses_entrega_repasse: int = MESES_ENTREGA_REPASSE
    pct_vendido_lancamento: float = PCT_VENDIDO_LANCAMENTO
    meses_vender_restante: int = MESES_VENDER_RESTANTE
    sinal_pct: float = SINAL_PCT
    parcelas_obra_pct: float = PARCELAS_OBRA_PCT
    tma_anual: float = TMA_ANUAL
    corretagem_pct: float = CORRETAGEM_PCT
    marketing_pct: float = MARKETING_PCT
    projetos_pct: float = PROJETOS_PCT
    incorporacao_pct: float = INCORPORACAO_PCT
    impostos_pct: float = IMPOSTOS_PCT_PADRAO   # RET on receipts
    distratos_pct: float = 0.0                  # of gross sales; cuts revenue
    permuta_pct: float = 0.0                    # units handed to the land owner; cuts the VGV
    outorga: float = 0.0                        # R$, paid at launch

    def __post_init__(self) -> None:
        if self.meses_ate_lancamento < 1:
            raise ValueError("meses_ate_lancamento must be >= 1 (works start at launch)")
        if self.prazo_obra_meses < 1 or self.meses_vender_restante < 1:
            raise ValueError("prazo_obra_meses and meses_vender_restante must be >= 1")
        if self.meses_entrega_repasse < 0:
            raise ValueError("meses_entrega_repasse must be >= 0")
        if not 0.0 <= self.sinal_pct + self.parcelas_obra_pct <= 1.0:
            raise ValueError("sinal + parcelas must stay within 0..100% of the price")

    @property
    def repasse_pct(self) -> float:
        return 1.0 - self.sinal_pct - self.parcelas_obra_pct

    @property
    def tma_mensal(self) -> float:
        return (1.0 + self.tma_anual) ** (1.0 / 12.0) - 1.0


@dataclass(frozen=True)
class MesFluxo:
    mes: int
    receita: float
    custos: float        # negative: land, design, works, sales, incorporação and taxes
    fluxo: float
    acumulado: float


@dataclass(frozen=True)
class FluxoResultado:
    custo_terreno: float
    receita: float
    custos: float               # positive total, taxes excluded
    impostos: float
    lucro: float
    margem_bruta: float | None  # (revenue − land, outorga, design, works) ÷ revenue
    margem_liquida: float | None
    tir_mensal: float | None
    tir_anual: float | None
    vpl: float
    exposicao_maxima: float     # equity needed at the worst month (no production loan)
    mes_exposicao_maxima: int
    payback_mes: int | None     # first month after the peak where the cumulative is ≥ 0
    roi_exposicao: float | None  # profit ÷ peak exposure (return on equity, whole period)
    moic: float | None
    mes_entrega: int
    mes_repasse: int
    vso_lancamento: float
    meses_vender_premissa: int  # months after launch until the last unit is sold (premise)
    meses: list[MesFluxo]


def meses_para_vender(vso_mensal: float, fracao: float = 0.90) -> float | None:
    """Months for a constant monthly VSO to sell `fracao` of a fresh stock: 1 − (1 − vso)^n."""
    if not 0 < vso_mensal < 1 or not 0 < fracao < 1:
        return None
    return math.log(1.0 - fracao) / math.log(1.0 - vso_mensal)


def tir(fluxos: list[float], lo: float = -0.99, hi: float = 1.0, tol: float = 1e-10) -> float | None:
    """Periodic IRR by bisection. None when NPV has the same sign at both ends (no single root)."""
    def vpl(taxa: float) -> float:
        return sum(f / (1.0 + taxa) ** t for t, f in enumerate(fluxos))

    v_lo, v_hi = vpl(lo), vpl(hi)
    if v_lo == 0:
        return lo
    if v_lo * v_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2.0
        v_mid = vpl(mid)
        if abs(v_mid) < tol or hi - lo < tol:
            return mid
        if v_lo * v_mid < 0:
            hi = mid
        else:
            lo, v_lo = mid, v_mid
    return (lo + hi) / 2.0


def simular_fluxo(
    vgv: float,
    custo_obra: float,
    custo_terreno: float,
    p: FluxoPremissas = FluxoPremissas(),
) -> FluxoResultado:
    """Month-by-month flow of one project, workbook rules (see the module docstring).

    vgv is the gross sales value (all units), custo_obra the total construction cost and
    custo_terreno what is paid for the land at month 0.
    """
    lanc, obra_m, rep_m = p.meses_ate_lancamento, p.prazo_obra_meses, p.meses_entrega_repasse
    entrega = lanc + obra_m
    repasse_mes = entrega + rep_m
    ultimo_venda = lanc + p.meses_vender_restante
    horizonte = max(repasse_mes, ultimo_venda + rep_m)

    vgv_inc = vgv * (1.0 - p.permuta_pct)

    def venda_bruta(t: int) -> float:  # share of the developer's VGV sold in month t
        if t == lanc:
            return p.pct_vendido_lancamento
        if lanc < t <= ultimo_venda:
            return (1.0 - p.pct_vendido_lancamento) / p.meses_vender_restante
        return 0.0

    vendas_liq: list[float] = []
    vendas_acum: list[float] = []
    pre_soluto: list[float] = []
    meses: list[MesFluxo] = []
    fluxos: list[float] = []
    receita_tot = custos_tot = impostos_tot = obra_terreno_tot = 0.0
    acumulado = 0.0
    entrada_parcelas = p.sinal_pct + p.parcelas_obra_pct

    for t in range(horizonte + 1):
        bruta = venda_bruta(t) * vgv_inc
        liq = bruta * (1.0 - p.distratos_pct)
        vendas_liq.append(liq)
        acum = liq + (vendas_acum[-1] if vendas_acum else 0.0)
        vendas_acum.append(acum)

        # Pre-soluto (down payment + instalments until the keys; balance due at delivery).
        if t < entrega:
            e = p.sinal_pct * liq + (p.parcelas_obra_pct * acum / obra_m if t > lanc else 0.0)
        elif t == entrega:
            e = entrada_parcelas * acum - sum(pre_soluto)
        else:
            e = entrada_parcelas * liq
        pre_soluto.append(e)

        # Bank transfer: everything sold by delivery is transferred `rep_m` months later.
        if t < repasse_mes:
            f = 0.0
        elif t == repasse_mes:
            f = p.repasse_pct * vendas_acum[t - rep_m]
        else:
            f = p.repasse_pct * vendas_liq[t - rep_m]
        receita = e + f

        terreno = (custo_terreno if t == 0 else 0.0) + (p.outorga if t == lanc else 0.0)
        projetos = p.projetos_pct * vgv_inc / lanc if t < lanc else 0.0
        obra = custo_obra / obra_m if lanc < t <= entrega else 0.0
        comercial = p.corretagem_pct * bruta + (p.marketing_pct * vgv_inc if t == lanc else 0.0)
        incorporacao = p.incorporacao_pct * vgv_inc / (entrega + 1) if t <= entrega else 0.0
        impostos = p.impostos_pct * receita

        custos = terreno + projetos + obra + comercial + incorporacao
        fluxo = receita - custos - impostos
        acumulado += fluxo

        receita_tot += receita
        custos_tot += custos
        impostos_tot += impostos
        obra_terreno_tot += terreno + projetos + obra
        fluxos.append(fluxo)
        meses.append(MesFluxo(t, receita, -(custos + impostos), fluxo, acumulado))

    lucro = sum(fluxos)
    acumulados = [m.acumulado for m in meses]
    pior = min(acumulados)
    mes_pior = acumulados.index(pior)
    exposicao = max(-pior, 0.0)
    payback = next((m.mes for m in meses if m.mes > mes_pior and m.acumulado >= 0), None)

    tir_m = tir(fluxos)
    vpl = sum(f / (1.0 + p.tma_mensal) ** t for t, f in enumerate(fluxos))

    return FluxoResultado(
        custo_terreno=custo_terreno,
        receita=receita_tot,
        custos=custos_tot,
        impostos=impostos_tot,
        lucro=lucro,
        margem_bruta=(receita_tot - obra_terreno_tot) / receita_tot if receita_tot else None,
        margem_liquida=lucro / receita_tot if receita_tot else None,
        tir_mensal=tir_m,
        tir_anual=(1.0 + tir_m) ** 12 - 1.0 if tir_m is not None else None,
        vpl=vpl,
        exposicao_maxima=exposicao,
        mes_exposicao_maxima=mes_pior,
        payback_mes=payback,
        roi_exposicao=lucro / exposicao if exposicao else None,
        moic=(exposicao + lucro) / exposicao if exposicao else None,
        mes_entrega=entrega,
        mes_repasse=repasse_mes,
        vso_lancamento=p.pct_vendido_lancamento,
        meses_vender_premissa=p.meses_vender_restante,
        meses=meses,
    )
