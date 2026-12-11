"""Testes da lógica pura do sync do cadastro (sem DB)."""
import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Polygon, box

from src.ingest.sync_lotes import (
    REMOVIDOS_MAX,
    VARIACAO_TOTAL_MAX,
    atribuir_bairro,
    calcular_diff,
    completar_atributos,
    manter_construidos,
    normalizar,
    resumo,
    tem_atributos,
    validar,
)

SRID = 31985


def _lotes(rows: list[tuple[str, str, float]], **extra) -> gpd.GeoDataFrame:
    """rows = (inscricao, tipo, x0): lote quadrado de 20×20 m começando em x0."""
    return gpd.GeoDataFrame(
        {
            "inscricao": [r[0] for r in rows],
            "tipo": [r[1] for r in rows],
            "logradouro": extra.get("logradouro", ["RUA A"] * len(rows)),
            "bairro": extra.get("bairro", ["CENTRO"] * len(rows)),
        },
        geometry=[MultiPolygon([box(r[2], 0, r[2] + 20, 20)]) for r in rows],
        crs=SRID,
    )


def test_normalizar_mapeia_colunas_do_filipeia_e_limpa():
    bruto = gpd.GeoDataFrame(
        {
            "CODI_CART": ["011450183", " 011450184 ", None],
            "DESC_LOGR": ["TERTULIANO CASTRO", "", "X"],
            "TIPO_IMOVE": ["territorial", "PREDIAL", "PREDIAL"],
        },
        geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10), box(20, 0, 30, 10)],
        crs=SRID,
    )
    out = normalizar(bruto)
    assert list(out["inscricao"]) == ["011450183", "011450184"]  # sem inscrição cai fora
    assert list(out["tipo"]) == ["TERRITORIAL", "PREDIAL"]
    assert out["logradouro"].isna().tolist() == [False, True]  # "" vira nulo
    assert set(out.geom_type) == {"MultiPolygon"}


def test_normalizar_descarta_pedaco_nao_poligonal_do_make_valid():
    col = GeometryCollection([box(0, 0, 10, 10), LineString([(0, 0), (50, 50)])])
    bruto = gpd.GeoDataFrame(
        {"CODI_CART": ["1"], "DESC_LOGR": ["R"], "TIPO_IMOVE": ["PREDIAL"]}, geometry=[col], crs=SRID
    )
    out = normalizar(bruto)
    assert out.geom_type.tolist() == ["MultiPolygon"]
    assert out.area.iloc[0] == pytest.approx(100.0)


def test_normalizar_exige_colunas_e_crs():
    sem_col = gpd.GeoDataFrame({"CODI_CART": ["1"]}, geometry=[box(0, 0, 1, 1)], crs=SRID)
    with pytest.raises(ValueError, match="desc_logr"):
        normalizar(sem_col)
    sem_crs = gpd.GeoDataFrame(
        {"CODI_CART": ["1"], "DESC_LOGR": ["R"], "TIPO_IMOVE": ["PREDIAL"]}, geometry=[box(0, 0, 1, 1)]
    )
    with pytest.raises(ValueError, match="CRS"):
        normalizar(sem_crs)


def test_atribuir_bairro_pelo_ponto_interno():
    lotes = _lotes([("1", "PREDIAL", 0), ("2", "PREDIAL", 200)]).drop(columns="bairro")
    bairros = gpd.GeoDataFrame({"N_BAIRRO": ["TORRE"]}, geometry=[box(-5, -5, 100, 100)], crs=SRID)
    out = atribuir_bairro(lotes, bairros)
    assert out["bairro"].iloc[0] == "TORRE"
    assert out["bairro"].isna().iloc[1]  # fora de qualquer bairro


def test_diff_classifica_novo_removido_alterado_e_igual():
    atual = _lotes([("A", "TERRITORIAL", 0), ("B", "TERRITORIAL", 100), ("C", "PREDIAL", 200)])
    novo = _lotes([("A", "TERRITORIAL", 0), ("B", "PREDIAL", 100), ("D", "TERRITORIAL", 300)])
    d = calcular_diff(atual, novo)
    assert d.novos == ["D"]
    assert d.removidos == ["C"]
    assert d.alterados == ["B"]
    linha = d.detalhe.set_index("inscricao").loc["B"]
    assert (linha["tipo_antes"], linha["tipo_depois"], linha["mudou"]) == ("TERRITORIAL", "PREDIAL", "tipo")


def test_diff_ignora_ruido_de_geometria_mas_pega_mudanca_real():
    atual = _lotes([("A", "PREDIAL", 0), ("B", "PREDIAL", 100)])
    novo = atual.copy()
    novo.loc[0, "geometry"] = MultiPolygon([box(0.0001, 0, 20, 20)])       # 0,002 m² de diferença
    novo.loc[1, "geometry"] = MultiPolygon([box(100, 0, 125, 20)])          # +100 m² (desmembramento)
    d = calcular_diff(atual, novo)
    assert d.alterados == ["B"]
    assert d.detalhe.set_index("inscricao").loc["B", "mudou"] == "geom"


def test_diff_inscricao_duplicada_vai_para_apaga_e_reinsere():
    atual = _lotes([("A", "PREDIAL", 0), ("A", "PREDIAL", 100), ("B", "PREDIAL", 200)])
    novo = _lotes([("A", "PREDIAL", 0), ("B", "PREDIAL", 200), ("B", "PREDIAL", 300)])
    d = calcular_diff(atual, novo)
    assert d.duplicadas == ["A", "B"]
    assert d.novos == d.removidos == d.alterados == []
    assert set(d.apagar) == set(d.inserir) == {"A", "B"}


def test_diff_inscricao_duplicada_identica_nao_e_mexida():
    atual = _lotes([("A", "PREDIAL", 0), ("A", "PREDIAL", 100)])
    novo = atual.iloc[::-1].reset_index(drop=True)  # mesma coisa, outra ordem
    d = calcular_diff(atual, novo)
    assert d.duplicadas == d.apagar == d.inserir == []


def test_validar_passa_base_saudavel():
    atual = _lotes([(str(i), "TERRITORIAL" if i % 8 == 0 else "PREDIAL", i * 30) for i in range(100)])
    assert validar(len(atual), atual, calcular_diff(atual, atual)) == []


def test_validar_barra_base_que_encolhe_e_perde_lotes():
    """Cenário do WFS em 09/2026: recorte mais velho, ~5% menor que o cadastro atual."""
    atual = _lotes([(str(i), "TERRITORIAL" if i % 8 == 0 else "PREDIAL", i * 30) for i in range(100)])
    n_manter = int(100 * (1 - VARIACAO_TOTAL_MAX)) - 1
    novo = atual.iloc[:n_manter].copy()
    problemas = validar(len(atual), novo, calcular_diff(atual, novo))
    assert any("variou" in p for p in problemas)
    assert any("sairiam" in p for p in problemas)
    assert (100 - n_manter) / 100 > REMOVIDOS_MAX


def test_validar_barra_tipo_desconhecido_e_bairro_faltando():
    atual = _lotes([(str(i), "TERRITORIAL" if i % 8 == 0 else "PREDIAL", i * 30) for i in range(100)])
    novo = atual.copy()
    novo.loc[0, "tipo"] = "GLEBA"
    novo.loc[:9, "bairro"] = None
    problemas = validar(len(atual), novo, calcular_diff(atual, novo))
    assert any("GLEBA" in p for p in problemas)
    assert any("sem bairro" in p for p in problemas)


def test_validar_barra_fracao_de_vagos_implausivel():
    atual = _lotes([(str(i), "PREDIAL", i * 30) for i in range(100)])
    problemas = validar(len(atual), atual, calcular_diff(atual, atual))
    assert any("fração de vagos" in p for p in problemas)


def test_resumo_de_base_identica():
    atual = _lotes([("A", "TERRITORIAL", 0), ("B", "PREDIAL", 100)])
    texto = resumo(calcular_diff(atual, atual), atual, len(atual))
    assert "novos: 0 | removidos: 0 | alterados: 0" in texto
    assert "geometria mudou: 0" in texto


def test_normalizar_aceita_polygon_simples():
    bruto = gpd.GeoDataFrame(
        {"CODI_CART": ["1"], "DESC_LOGR": ["R"], "TIPO_IMOVE": ["PREDIAL"]},
        geometry=[Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])], crs=SRID,
    )
    assert normalizar(bruto).geom_type.tolist() == ["MultiPolygon"]


# ───────── formato do portal desde 10/2026 (lotesMerge): só CODICART + geometria ─────────


def _fonte(rows: list[tuple[str, str | None, str | None]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["inscricao", "logradouro", "tipo"])


def test_completar_atributos_respeita_a_ordem_das_fontes():
    insc = pd.Series(["A", "B", "C", "D"])
    wfs = _fonte([("A", "RUA WFS", "PREDIAL"), ("B", "RUA WFS B", "TERRITORIAL")])
    base = _fonte([("A", "RUA BASE", "TERRITORIAL"), ("C", "RUA BASE C", "TERRITORIAL")])
    out = completar_atributos(insc, wfs, base)
    # A: WFS ganha da base (mais nova); C: só a base tem; D: ninguém tem → nulo, não chuta
    assert out["tipo"].tolist()[:3] == ["PREDIAL", "TERRITORIAL", "TERRITORIAL"]
    assert out["logradouro"].tolist()[:3] == ["RUA WFS", "RUA WFS B", "RUA BASE C"]
    assert out.loc[3].isna().all()


def test_completar_atributos_inscricao_repetida_na_fonte_usa_a_primeira():
    out = completar_atributos(pd.Series(["A"]), _fonte([("A", "R1", "PREDIAL"), ("A", "R2", "TERRITORIAL")]))
    assert out.iloc[0].tolist() == ["R1", "PREDIAL"]


def test_normalizar_formato_sem_atributos_completa_pela_inscricao():
    bruto = gpd.GeoDataFrame(
        {"codicart": ["011450183", "099999999", None], "area_m2": [100.0, 100.0, 100.0]},
        geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10), box(20, 0, 30, 10)],
        crs=SRID,
    )
    assert not tem_atributos(bruto)
    out = normalizar(bruto, atributos=(_fonte([("011450183", "TERTULIANO CASTRO", "territorial")]),))
    assert out["inscricao"].tolist() == ["011450183", "099999999"]  # sem inscrição cai fora
    assert out["tipo"].tolist()[0] == "TERRITORIAL"
    assert out["logradouro"].tolist()[0] == "TERTULIANO CASTRO"
    assert pd.isna(out["tipo"].iloc[1])  # lote que nenhuma fonte conhece fica sem tipo


def test_normalizar_formato_sem_atributos_e_sem_fontes_falha_alto():
    bruto = gpd.GeoDataFrame({"codicart": ["1"]}, geometry=[box(0, 0, 1, 1)], crs=SRID)
    with pytest.raises(ValueError, match="desc_logr"):
        normalizar(bruto)


def test_completar_atributos_null_in_one_source_falls_through_per_column():
    """A WFS row with a blank TIPO_IMOVE must not erase the tipo the DB holds (review 2026-12-11)."""
    insc = pd.Series(["A", "B"])
    wfs = _fonte([("A", "RUA WFS", None), ("B", None, "  ")])
    base = _fonte([("A", "RUA BASE", "TERRITORIAL"), ("B", "RUA BASE B", "PREDIAL")])
    out = completar_atributos(insc, wfs, base)
    assert out["tipo"].tolist() == ["TERRITORIAL", "PREDIAL"]
    assert out["logradouro"].tolist() == ["RUA WFS", "RUA BASE B"]


def test_manter_construidos_blocks_built_to_vacant_but_lets_construction_through():
    atual = _lotes([("A", "PREDIAL", 0), ("B", "TERRITORIAL", 30), ("C", "TERRITORIAL", 60)])
    novo = _lotes([("A", "TERRITORIAL", 0), ("B", "PREDIAL", 30), ("C", "TERRITORIAL", 60), ("D", "TERRITORIAL", 90)])
    out, n = manter_construidos(novo, atual)
    assert out["tipo"].tolist() == ["PREDIAL", "PREDIAL", "TERRITORIAL", "TERRITORIAL"]
    assert n == 1


def test_validar_barra_muitos_construidos_virando_vagos():
    atual = _lotes([(str(i), "TERRITORIAL" if i % 8 == 0 else "PREDIAL", i * 30) for i in range(400)])
    novo = atual.copy()
    novo.loc[[1, 2, 3], "tipo"] = "TERRITORIAL"  # 3 flips over ~53 vacant lots: far above the limit
    problemas = validar(len(atual), novo, calcular_diff(atual, novo))
    assert any("would become vacant" in p for p in problemas)
