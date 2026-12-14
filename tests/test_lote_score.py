"""Score table builder: row mapping from the ficha (no DB) and a build on the local copy.

The DB test runs only with INCORPODATA_DB_TESTS=1 and DATABASE_URL on the local copy of prod
with sql/migrations/20261212_lote_score.up.sql applied. It rebuilds the table with 300 lots, then
restores the full table it found.
"""
from __future__ import annotations

import os

import pytest

from src.api.schemas import VGV, LotFicha, Residual, Restricao, Score, Viability
from src.ingest.lote_score import linha_score


def _ficha(**over) -> LotFicha:
    base = LotFicha(
        id=42,
        logradouro="Rua A",
        bairro="Jardim Oceânia",
        area_geom_m2=1500.0,
        centroid=[-34.8, -7.1],
        viability=Viability(sigla="ZA3"),
        restricao=Restricao(altura_label="livre", pavimentos_max=None, em_barreira=False),
        vgv=VGV(
            preco_m2_venda=9000, n_comps=40, fonte_preco="raio", eficiencia=0.7, pavimentos=12,
            area_projecao_m2=900, area_privativa_pavto_m2=630, vgv_por_pavimento=5.67e6,
            area_construida_m2=10800, area_privativa_total_m2=7560, vgv_total=68e6, premissas="p",
        ),
        residual=Residual(
            custo_obra_m2=2763, margem_alvo=0.2, custos_indiretos_pct=0.15,
            residual_por_pavimento=0.9e6, residual_total=10.8e6, terreno_pct_vgv=0.16, premissas="p",
        ),
        score=Score(total=71, rentabilidade=7.5, aproveitamento=6, localizacao=8, confianca=9, nota_metodo="m"),
    )
    return base.model_copy(update=over)


def test_linha_score_copia_os_numeros_da_ficha():
    r = linha_score(_ficha(), dist_mar_m=640.4)
    assert r["lote_id"] == 42 and r["bairro_chave"] == "JARDIMOCEANIA" and r["sigla"] == "ZA3"
    assert r["vgv_total"] == 68e6 and r["residual_total"] == 10.8e6 and r["residual_por_pavimento"] == 0.9e6
    assert r["score_total"] == 71 and r["rentabilidade"] == 7.5 and r["confianca"] == 9
    assert r["preco_m2_ref"] == 9000 and r["n_comps"] == 40 and r["fonte_preco"] == "raio"
    assert r["area_projecao_m2"] == 900 and r["dist_orla_m"] == 640.4
    assert (r["lng"], r["lat"]) == (-34.8, -7.1)


def test_linha_score_copia_indicadores_do_custo_e_do_fluxo():
    from src.api.schemas import Fluxo

    residual = _ficha().residual.model_copy(update={"custo_obra_total": 29.8e6, "custo_obra_pct_vgv": 0.44})
    fluxo = Fluxo(
        custo_terreno=10.8e6, fonte_terreno="residual", receita=68e6, custos=50e6, impostos=4e6,
        lucro=13.6e6, tir_anual=0.31, tma_anual=0.15, vpl=4.2e6, exposicao_maxima=20e6,
        mes_exposicao_maxima=18, payback_mes=41, roi_exposicao=0.68, mes_entrega=36, mes_repasse=39,
        vso_lancamento=0.3, meses_vender_premissa=24, vso_mercado=0.0467, vso_mercado_ref="r",
        meses=[], premissas="p",
    )
    r = linha_score(_ficha(residual=residual, fluxo=fluxo), dist_mar_m=None)
    assert (r["custo_obra_total"], r["custo_obra_pct_vgv"]) == (29.8e6, 0.44)
    assert (r["roi_exposicao"], r["tir_anual"], r["vpl"], r["payback_mes"]) == (0.68, 0.31, 4.2e6, 41)
    assert r["fonte_terreno"] == "residual" and r["lucro"] == 13.6e6 and r["exposicao_maxima"] == 20e6
    sem_fluxo = linha_score(_ficha(), dist_mar_m=None)
    assert sem_fluxo["roi_exposicao"] is None and sem_fluxo["payback_mes"] is None


def test_linha_score_sem_nota_nao_entra():
    assert linha_score(_ficha(score=None), dist_mar_m=None) is None
    assert linha_score(_ficha(vgv=None), dist_mar_m=None) is None
    assert linha_score(_ficha(residual=None), dist_mar_m=None) is None


@pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")
def test_construir_na_copia_local():
    from sqlalchemy import text

    from src.db.database import get_engine
    from src.ingest.lote_score import construir

    eng = get_engine()
    # The build replaces the whole table; keep the full one (a 25-minute build) and put it back.
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS geo.lote_score_teste_bkp"))
        c.execute(text("CREATE TABLE geo.lote_score_teste_bkp AS TABLE geo.lote_score"))
    try:
        n = construir(eng, eng, limite=300)
        assert 100 < n <= 300
        with eng.connect() as c:
            assert c.execute(text("SELECT count(*) FROM geo.lote_score")).scalar_one() == n
            sem_mar = c.execute(text("SELECT count(*) FROM geo.lote_score WHERE dist_orla_m IS NULL")).scalar_one()
            assert sem_mar == 0
    finally:
        with eng.begin() as c:
            c.execute(text("DELETE FROM geo.lote_score"))
            c.execute(text("INSERT INTO geo.lote_score SELECT * FROM geo.lote_score_teste_bkp"))
            c.execute(text("DROP TABLE geo.lote_score_teste_bkp"))
