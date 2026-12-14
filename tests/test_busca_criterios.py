"""Search criteria: validation/clamping of what the LLM returns, manual overrides, rule parser."""
from __future__ import annotations

from src.busca.criterios import Criterios, CriteriosManuais, Pesos, mesclar
from src.busca.regras import criterios_por_regras
from src.busca.texto import chave_bairro

BAIRROS = ["Bessa", "Jardim Oceania", "Manaíra", "Altiplano Cabo Branco", "Cabo Branco", "Cristo Redentor"]


def test_chave_bairro_tira_acento_e_simbolos():
    assert chave_bairro("Jardim Oceânia") == "JARDIMOCEANIA"
    assert chave_bairro(" manaíra ") == "MANAIRA"
    assert chave_bairro(None) == ""


def test_saneado_descarta_bairro_desconhecido_e_casa_sem_acento():
    c = Criterios(bairros=["manaira", "Bairro Inventado"]).saneado(BAIRROS)
    assert c.bairros == ["Manaíra"]


def test_saneado_inverte_faixa_de_area_trocada_e_corta_negativo():
    c = Criterios(area_min=2000, area_max=1000).saneado(BAIRROS)
    assert (c.area_min, c.area_max) == (1000, 2000)
    c = Criterios(area_min=-5, dist_orla_max_m=-1, orcamento_terreno=0).saneado(BAIRROS)
    assert c.area_min is None and c.dist_orla_max_m is None and c.orcamento_terreno is None


def test_pesos_fora_da_faixa_sao_cortados_e_todos_zero_voltam_ao_padrao():
    p = Pesos.model_validate({"rentabilidade": 9, "mar": -2})
    assert p.rentabilidade == 3 and p.mar == 0
    c = Criterios(pesos=Pesos(rentabilidade=0, aproveitamento=0, localizacao=0, confianca=0, mar=0))
    assert c.saneado(BAIRROS).pesos == Pesos()


def test_pesos_padrao():
    assert Pesos() == Pesos(rentabilidade=3, aproveitamento=2, localizacao=2, confianca=1, mar=0)


def test_entendi_longo_e_cortado():
    c = Criterios(entendi="x" * 1000).saneado(BAIRROS)
    assert len(c.entendi) <= 300


def test_filtro_manual_sobrepoe_o_que_o_modelo_inferiu():
    base = Criterios(bairros=["Bessa"], area_min=1000, so_direto=False)
    m = mesclar(base, CriteriosManuais(bairros=["Manaíra"], area_max=5000, so_direto=True))
    assert m.bairros == ["Manaíra"] and m.area_min == 1000 and m.area_max == 5000 and m.so_direto


def test_filtro_manual_perto_da_praia_liga_peso_do_mar():
    m = mesclar(Criterios(), CriteriosManuais(perto_da_praia=True))
    assert m.dist_orla_max_m == 1000 and m.pesos.mar == 3


def test_regras_faixa_de_area_bairro_e_praia():
    c = criterios_por_regras("terreno de 1.000 a 2.000 m² no Bessa, perto da praia", BAIRROS)
    assert c.bairros == ["Bessa"]
    assert (c.area_min, c.area_max) == (1000, 2000)
    assert c.dist_orla_max_m == 1000 and c.pesos.mar == 3


def test_regras_orcamento_em_milhoes_e_area_minima():
    c = criterios_por_regras("acima de 800 m2 em Manaira, tenho até R$ 3,5 mi pro terreno", BAIRROS)
    assert c.bairros == ["Manaíra"]
    assert c.area_min == 800 and c.area_max is None
    assert c.orcamento_terreno == 3_500_000


def test_regras_bairro_mais_longo_ganha_do_contido():
    c = criterios_por_regras("lote no Altiplano Cabo Branco", BAIRROS)
    assert c.bairros == ["Altiplano Cabo Branco"]


def test_regras_proprietario_direto_e_texto_sem_criterio():
    assert criterios_por_regras("só proprietário direto", BAIRROS).so_direto
    vazio = criterios_por_regras("quero um terreno bom", BAIRROS)
    assert vazio.bairros == [] and vazio.area_min is None and vazio.pesos == Pesos()


def test_filtros_manuais_de_indicadores_passam_para_os_criterios():
    manual = CriteriosManuais(
        vgv_min=10e6, vgv_max=50e6, pavimentos_min=8, custo_obra_max=20e6, custo_vgv_max=0.5,
        terreno_pct_vgv_max=0.2, roi_min=0.3, tir_anual_min=0.25, vpl_min=0, payback_max_meses=48,
    )
    m = mesclar(Criterios(), manual).saneado(BAIRROS)
    assert (m.vgv_min, m.vgv_max, m.pavimentos_min) == (10e6, 50e6, 8)
    assert (m.custo_obra_max, m.custo_vgv_max, m.terreno_pct_vgv_max) == (20e6, 0.5, 0.2)
    assert (m.roi_min, m.tir_anual_min, m.vpl_min, m.payback_max_meses) == (0.3, 0.25, 0, 48)


def test_indicadores_fora_da_faixa_sao_recusados_no_manual_e_cortados_no_saneado():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        CriteriosManuais(roi_min=-0.1)
    with pytest.raises(ValidationError):
        CriteriosManuais(payback_max_meses=0)
    c = Criterios(roi_min=-1, tir_anual_min=1e9, vpl_min=-5e6, payback_max_meses=10_000).saneado(BAIRROS)
    assert c.roi_min is None and c.tir_anual_min == 100 and c.vpl_min == 0 and c.payback_max_meses == 240


def test_resumo_cita_os_indicadores():
    from src.busca.criterios import resumo

    texto = resumo(Criterios(roi_min=0.3, tir_anual_min=0.25, vpl_min=0, payback_max_meses=48, custo_vgv_max=0.5))
    assert "ROI de pelo menos 30%" in texto and "TIR de pelo menos 25% ao ano" in texto
    assert "VPL positivo" in texto and "payback em até 48 meses" in texto and "custo/VGV até 50%" in texto


def test_vpl_minimo_zero_conta_como_filtro_preenchido():
    # "Só VPL positivo" sends vpl_min=0; 0 == False must not make the filters look empty.
    assert not CriteriosManuais(vpl_min=0).vazio()
    assert CriteriosManuais().vazio() and CriteriosManuais(so_direto=False, bairros=[]).vazio()
