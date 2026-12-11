"""Cash flow (workbook port): consistency with the residual, IRR, timing, edge cases."""
from __future__ import annotations

import pytest

from src.api.fluxo import FluxoPremissas, meses_para_vender, simular_fluxo, tir
from src.api.viability import estimar_residual, estimar_vgv


def test_tir_conhecida() -> None:
    # -100 now, +110 in one period → 10%.
    assert tir([-100.0, 110.0]) == pytest.approx(0.10, abs=1e-8)
    # Two-period annuity: -100, +60, +60 → ~13.07%.
    assert tir([-100.0, 60.0, 60.0]) == pytest.approx(0.130662, abs=1e-5)


def test_tir_sem_raiz_e_none() -> None:
    assert tir([100.0, 50.0]) is None
    assert tir([-100.0, -50.0]) is None


def test_lucro_com_terreno_no_residual_e_a_margem_alvo() -> None:
    """Land at the residual, no permuta/outorga/distratos: profit = margem_alvo × VGV."""
    vgv = estimar_vgv(400.0, 9000.0, pavimentos=10, eficiencia=0.8)
    assert vgv is not None
    res = estimar_residual(vgv, custo_obra_m2=2760.0, margem_alvo=0.20)
    assert res.residual_total > 0
    r = simular_fluxo(vgv.vgv_total, res.custo_obra_total, res.residual_total)
    assert r.receita == pytest.approx(vgv.vgv_total)
    assert r.lucro == pytest.approx(0.20 * vgv.vgv_total, rel=1e-9)
    assert r.margem_liquida == pytest.approx(0.20)


def test_metricas_de_caixa() -> None:
    r = simular_fluxo(10_000_000.0, 5_000_000.0, 1_500_000.0)
    p = FluxoPremissas()
    assert r.mes_entrega == p.meses_ate_lancamento + p.prazo_obra_meses
    assert r.mes_repasse == r.mes_entrega + p.meses_entrega_repasse
    assert r.exposicao_maxima > 1_500_000.0       # land plus works before the repasse
    assert r.payback_mes is not None and r.payback_mes > r.mes_exposicao_maxima
    assert r.tir_anual is not None and r.tir_mensal is not None
    assert r.tir_anual == pytest.approx((1 + r.tir_mensal) ** 12 - 1)
    assert r.roi_exposicao == pytest.approx(r.lucro / r.exposicao_maxima)
    assert r.moic == pytest.approx(1 + r.roi_exposicao)
    # NPV at the IRR is zero; at the hurdle it has the sign of (IRR − hurdle).
    assert (r.vpl > 0) == (r.tir_anual > p.tma_anual)
    assert r.meses[-1].acumulado == pytest.approx(r.lucro)


def test_tir_cai_com_prazo_maior_e_lucro_igual() -> None:
    curto = simular_fluxo(10e6, 5e6, 1.5e6, FluxoPremissas(prazo_obra_meses=24))
    longo = simular_fluxo(10e6, 5e6, 1.5e6, FluxoPremissas(prazo_obra_meses=42))
    assert curto.lucro == pytest.approx(longo.lucro)
    assert curto.tir_anual > longo.tir_anual


def test_permuta_e_distratos_reduzem_receita() -> None:
    base = simular_fluxo(10e6, 5e6, 1.5e6)
    perm = simular_fluxo(10e6, 5e6, 1.5e6, FluxoPremissas(permuta_pct=0.10, distratos_pct=0.05))
    assert perm.receita == pytest.approx(10e6 * 0.90 * 0.95)
    assert perm.lucro < base.lucro


def test_horizonte_cobre_vendas_depois_da_entrega() -> None:
    # Sales last longer than the works: every sale still gets its repasse.
    p = FluxoPremissas(prazo_obra_meses=12, meses_vender_restante=36)
    r = simular_fluxo(10e6, 5e6, 1e6, p)
    assert r.receita == pytest.approx(10e6)
    assert r.meses[-1].mes == p.meses_ate_lancamento + 36 + p.meses_entrega_repasse


def test_vso() -> None:
    r = simular_fluxo(10e6, 5e6, 1e6, FluxoPremissas(pct_vendido_lancamento=0.30, meses_vender_restante=24))
    assert r.vso_lancamento == 0.30
    assert r.meses_vender_premissa == 24


def test_meses_para_vender_no_ritmo_do_mercado() -> None:
    # JP market VSO 4.67%/month (Creci 360°, set/2026): 90% of a fresh stock takes ~48 months.
    assert meses_para_vender(0.0467) == pytest.approx(48.1, abs=0.1)
    assert meses_para_vender(0.5, 0.75) == pytest.approx(2.0)
    assert meses_para_vender(0.0) is None


def test_premissas_invalidas() -> None:
    with pytest.raises(ValueError):
        FluxoPremissas(meses_ate_lancamento=0)
    with pytest.raises(ValueError):
        FluxoPremissas(sinal_pct=0.6, parcelas_obra_pct=0.6)
