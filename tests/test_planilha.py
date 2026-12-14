"""Excel (.xlsx) export of the lot sheet and of the landbank. Pure: builds bytes, no database."""
from __future__ import annotations

import io

import pytest

from openpyxl import load_workbook

from src.api.lots import _fluxo_ficha
from src.api.planilha import ItemLandbank, build_ficha_xlsx, build_landbank_xlsx
from src.api.schemas import VGV, LotFicha, Residual, Restricao, Viability


def _ficha(**over) -> LotFicha:
    base = dict(
        id=199917,
        logradouro="Rua Exemplo",
        bairro="BANCÁRIOS",
        area_geom_m2=723.0,
        viability=Viability(sigla="ZH1", nome_zona="Zona Habitacional 1", to_max_pct=50, tap_min_pct=25,
                            area_projecao_max_m2=362.0, area_permeavel_min_m2=181.0),
        restricao=Restricao(altura_label="Livre — limitada pelos recuos"),
        vgv=VGV(
            preco_m2_venda=6345.0, n_comps=468, eficiencia=0.8, pavimentos=4,
            area_projecao_m2=362.0, area_privativa_pavto_m2=289.6, vgv_por_pavimento=1_836_164.0,
            area_construida_m2=1448.0, area_privativa_total_m2=1158.4, vgv_total=7_344_658.0,
            premissas="mediana de 468 comps; eficiência 80%; 4 pavimentos (premissa)",
        ),
        residual=Residual(
            custo_obra_m2=2760.0, margem_alvo=0.2, custos_indiretos_pct=0.16,
            residual_por_pavimento=375_000.0, residual_total=1.5e6, terreno_pct_vgv=0.15,
            premissas="custo R$ 2.760/m²; margem 20%",
        ),
    )
    base.update(over)
    return LotFicha(**base)


def _abre(dados: bytes):
    assert dados[:2] == b"PK"  # xlsx is a zip
    return load_workbook(io.BytesIO(dados))


def _valores(ws) -> dict[str, object]:
    """First column label → second column value, for the key/value sheet."""
    return {r[0]: r[1] for r in ws.iter_rows(values_only=True) if r and isinstance(r[0], str)}


def test_ficha_tem_numeros_como_numeros():
    wb = _abre(build_ficha_xlsx(_ficha()))
    ws = wb["Ficha"]
    v = _valores(ws)
    assert v["Lote"] == 199917
    assert v["Bairro"] == "BANCÁRIOS"
    assert v["VGV total"] == 7_344_658.0
    assert v["Quanto pagar (valor residual)"] == 1_500_000.0
    assert v["Terreno / VGV"] == 0.15
    celula = next(c for row in ws.iter_rows() for c in row if c.value == 7_344_658.0)
    assert "R$" in celula.number_format


def test_ficha_com_fluxo_tem_aba_mensal():
    fluxo = _fluxo_ficha(10e6, 5e6, 1.5e6, None)
    wb = _abre(build_ficha_xlsx(_ficha(fluxo=fluxo)))
    ws = wb["Fluxo mensal"]
    linhas = list(ws.iter_rows(values_only=True))
    assert linhas[0] == ("Mês", "Receita", "Custos", "Fluxo", "Acumulado")
    assert len(linhas) == 1 + len(fluxo.meses)
    assert _valores(wb["Ficha"])["TIR anual"] == pytest.approx(fluxo.tir_anual)


def test_ficha_minima_sem_vgv_nao_quebra():
    wb = _abre(build_ficha_xlsx(LotFicha(id=1, restricao=Restricao(altura_label="A confirmar"))))
    assert "Fluxo mensal" not in wb.sheetnames
    assert _valores(wb["Ficha"])["Lote"] == 1


def test_texto_que_parece_formula_fica_texto():
    wb = _abre(build_ficha_xlsx(_ficha(logradouro='=HYPERLINK("http://x","clique")')))
    celula = next(c for row in wb["Ficha"].iter_rows() for c in row if c.value and "HYPERLINK" in str(c.value))
    assert celula.data_type == "s"


def test_landbank_uma_linha_por_lote_na_ordem_e_lote_sem_numeros():
    itens = [
        ItemLandbank(lote_id=2, estagio="opcao", notas="=1+1 ligar pro dono"),
        ItemLandbank(lote_id=9, estagio="triagem"),
    ]
    numeros = {2: {"logradouro": "Rua A", "bairro": "CABO BRANCO", "area_m2": 900.0, "sigla": "ZA2",
                   "vgv_total": 9e6, "residual_total": 2e6, "terreno_pct_vgv": 0.22,
                   "score_total": 71.5, "dist_orla_m": 250.0}}
    wb = _abre(build_landbank_xlsx(itens, numeros))
    ws = wb["Landbank"]
    linhas = list(ws.iter_rows(values_only=True))
    cab = linhas[0]
    assert cab[:4] == ("Lote", "Endereço", "Bairro", "Estágio")
    assert len(linhas) == 3
    lote2 = dict(zip(cab, linhas[1]))
    assert lote2["Lote"] == 2 and lote2["Estágio"] == "Opção" and lote2["VGV total"] == 9e6
    assert lote2["Notas"] == "=1+1 ligar pro dono"
    nota = next(c for c in ws[2] if c.value == "=1+1 ligar pro dono")
    assert nota.data_type == "s"
    lote9 = dict(zip(cab, linhas[2]))
    assert lote9["Lote"] == 9 and lote9["VGV total"] is None


def test_landbank_formata_numeros_que_vem_como_decimal():
    from decimal import Decimal

    numeros = {2: {"logradouro": "Rua A", "bairro": "BESSA", "area_m2": Decimal("900.5"),
                   "vgv_total": Decimal("9000000.12"), "residual_total": Decimal("2000000"),
                   "terreno_pct_vgv": Decimal("0.22"), "score_total": Decimal("71.5"),
                   "dist_orla_m": Decimal("250")}}
    ws = _abre(build_landbank_xlsx([ItemLandbank(lote_id=2)], numeros))["Landbank"]
    cab = [c.value for c in ws[1]]
    vgv = ws.cell(row=2, column=cab.index("VGV total") + 1)
    assert isinstance(vgv.value, float) and vgv.number_format != "General"
