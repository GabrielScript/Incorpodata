"""Ranking over geo.lote_score: weights, filters, reasons and warnings.

Pure tests need no database. The SQL tests run with INCORPODATA_DB_TESTS=1 on the local copy:
they insert fake lots (negative ids, bairro "Teste Busca") inside a transaction and roll back.
"""
from __future__ import annotations

import os

import pytest

from src.busca.criterios import Criterios, Pesos
from src.busca.ranking import atencao, eixo_mar, motivos


def test_eixo_mar_cai_linear_ate_3_km():
    assert eixo_mar(0) == 10
    assert eixo_mar(1500) == 5
    assert eixo_mar(3000) == 0 and eixo_mar(8000) == 0
    assert eixo_mar(None) == 0


def _linha(**over) -> dict:
    base = {
        "residual_total": 3_200_000.0, "area_projecao_m2": 900.0, "dist_orla_m": 250.0,
        "vgv_total": 48_000_000.0, "direto": False, "fonte_preco": "raio", "n_comps": 40,
        "pavimentos_max": None, "em_centro_historico": False, "em_barreira": False,
    }
    return base | over


def test_motivos_trazem_os_numeros_do_lote():
    m = motivos(_linha(direto=True), margem_alvo=0.2)
    assert any("R$ 3,2 mi" in x and "20%" in x for x in m)
    assert any("900 m²" in x for x in m)
    assert any("250 m do mar" in x for x in m)
    assert any("Proprietário direto" in x for x in m)


def test_motivos_nao_citam_mar_longe():
    assert not any("do mar" in x for x in motivos(_linha(dist_orla_m=5000), margem_alvo=0.2))


def test_atencao_poucos_comps_orla_e_residual_negativo():
    a = atencao(_linha(n_comps=6, fonte_preco="bairro", pavimentos_max=9, residual_total=-1.0))
    assert any("6 comparáveis" in x for x in a)
    assert any("bairro" in x for x in a)
    assert any("9 pavimentos" in x for x in a)
    assert any("não fecha" in x for x in a)
    assert atencao(_linha()) == []


DB = pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")


@pytest.fixture
def conn():
    from src.db.database import get_engine

    with get_engine().connect() as c:
        tx = c.begin()
        try:
            yield c
        finally:
            tx.rollback()


def _insere(conn, lote_id: int, **over) -> None:
    from sqlalchemy import text

    row = {
        "lote_id": lote_id, "logradouro": f"Rua {lote_id}", "bairro": "Teste Busca",
        "bairro_chave": "TESTEBUSCA", "area_m2": 1000.0, "sigla": "ZA3", "area_projecao_m2": 600.0,
        "vgv_total": 30e6, "residual_total": 2e6, "residual_por_pavimento": 0.2e6,
        "terreno_pct_vgv": 0.15, "preco_m2_ref": 8000.0, "fonte_preco": "raio", "n_comps": 30,
        "score_total": 60.0, "rentabilidade": 5.0, "aproveitamento": 5.0, "localizacao": 5.0,
        "confianca": 5.0, "dist_orla_m": 2000.0, "pavimentos_max": None,
        "em_centro_historico": False, "em_barreira": False, "lng": -34.8, "lat": -7.1,
        "custo_obra_total": 12e6, "custo_obra_pct_vgv": 0.4, "roi_exposicao": 0.5, "tir_anual": 0.3,
        "vpl": 1e6, "payback_mes": 40,
    } | over
    cols = ", ".join(row)
    conn.execute(text(f"INSERT INTO geo.lote_score ({cols}) VALUES ({', '.join(':' + k for k in row)})"), row)


@DB
def test_ordem_segue_os_pesos(conn):
    from src.busca.ranking import ranquear

    _insere(conn, -1, rentabilidade=9.0, dist_orla_m=2900.0)
    _insere(conn, -2, rentabilidade=4.0, dist_orla_m=100.0)
    base = Criterios(bairros=["Teste Busca"])
    total, r = ranquear(conn, base, limite=10)
    assert total == 2 and [x.lote_id for x in r] == [-1, -2]
    mar = Criterios(bairros=["Teste Busca"], pesos=Pesos(rentabilidade=1, aproveitamento=0, localizacao=0, confianca=0, mar=3))
    _, r = ranquear(conn, mar, limite=10)
    assert [x.lote_id for x in r] == [-2, -1]
    assert r[0].posicao == 1 and r[0].nota > r[1].nota and 0 <= r[1].nota <= 100


@DB
def test_filtros_de_area_orla_orcamento_e_pavimentos(conn):
    from src.busca.ranking import ranquear

    _insere(conn, -1, area_m2=500.0, residual_total=1e6, dist_orla_m=400.0, pavimentos_max=5)
    _insere(conn, -2, area_m2=1500.0, residual_total=3e6, dist_orla_m=900.0)
    _insere(conn, -3, area_m2=2500.0, residual_total=9e6, dist_orla_m=4000.0)

    def ids(**kw):
        return [x.lote_id for x in ranquear(conn, Criterios(bairros=["Teste Busca"], **kw), 10)[1]]

    assert sorted(ids(area_min=1000, area_max=2000)) == [-2]
    assert sorted(ids(dist_orla_max_m=1000)) == [-2, -1]
    assert sorted(ids(orcamento_terreno=2.5e6)) == [-2]  # residual within 0.75x–1.5x
    assert sorted(ids(pavimentos_min=8)) == [-3, -2]      # -1 is capped at 5 floors by the orla


@DB
def test_sem_resultado_devolve_total_zero(conn):
    from src.busca.ranking import ranquear

    total, r = ranquear(conn, Criterios(bairros=["Teste Busca"], area_min=999_999), 10)
    assert total == 0 and r == []


@DB
def test_filtros_de_indicadores_de_incorporacao(conn):
    from src.busca.ranking import ranquear

    _insere(conn, -1, custo_obra_total=8e6, custo_obra_pct_vgv=0.35, roi_exposicao=0.8, tir_anual=0.45, vpl=3e6, payback_mes=30)
    _insere(conn, -2, custo_obra_total=15e6, custo_obra_pct_vgv=0.5, roi_exposicao=0.3, tir_anual=0.18, vpl=-2e5, payback_mes=44)
    # A lot that closes no cash flow: no indicators, so any indicator filter drops it.
    _insere(conn, -3, roi_exposicao=None, tir_anual=None, vpl=None, payback_mes=None)

    def ids(**kw):
        return sorted(x.lote_id for x in ranquear(conn, Criterios(bairros=["Teste Busca"], **kw), 10)[1])

    assert ids(roi_min=0.5) == [-1]
    assert ids(tir_anual_min=0.2) == [-1]
    assert ids(vpl_min=0) == [-1]
    assert ids(payback_max_meses=36) == [-1]
    assert ids(custo_obra_max=13e6) == [-3, -1]
    assert ids(custo_vgv_max=0.45) == [-3, -1]
    r = ranquear(conn, Criterios(bairros=["Teste Busca"], roi_min=0.5), 10)[1][0]
    assert (r.roi_exposicao, r.tir_anual, r.vpl, r.payback_mes) == (0.8, 0.45, 3e6, 30)
