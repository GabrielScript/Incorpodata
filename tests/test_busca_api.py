"""POST /api/busca on the local copy: fake lots in a rolled-back transaction, rule parser (no key)."""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from src.api import busca

pytestmark = pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")


@pytest.fixture
def api(monkeypatch):
    from src.api.db import get_conn
    from src.api.main import app
    from src.db.database import get_engine
    from tests.test_busca_ranking import _insere

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("EXIGE_CONTA", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    busca.freio_busca._falhas.clear()
    busca.limpa_cache_bairros()
    with get_engine().connect() as c:
        tx = c.begin()
        _insere(c, -1, area_m2=1500.0, rentabilidade=9.0, dist_orla_m=300.0)
        _insere(c, -2, area_m2=1800.0, rentabilidade=4.0, dist_orla_m=2500.0)
        _insere(c, -3, area_m2=4000.0, rentabilidade=8.0)
        app.dependency_overrides[get_conn] = lambda: c
        try:
            yield TestClient(app)
        finally:
            app.dependency_overrides.clear()
            busca.limpa_cache_bairros()
            tx.rollback()


def test_prompt_vira_criterios_e_ranking(api):
    r = api.post("/api/busca", json={"prompt": "terreno de 1.000 a 2.000 m² no Teste Busca"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["fonte"] == "regras" and j["criterios"]["bairros"] == ["Teste Busca"]
    assert j["total"] == 2 and [x["lote_id"] for x in j["resultados"]] == [-1, -2]
    assert j["resultados"][0]["motivos"] and j["entendi"]


def test_filtro_manual_sobrepoe_o_prompt(api):
    corpo = {"prompt": "terreno no Teste Busca", "filtros": {"area_min": 3000}}
    j = api.post("/api/busca", json=corpo).json()
    assert [x["lote_id"] for x in j["resultados"]] == [-3]


def test_so_filtros_sem_prompt(api):
    j = api.post("/api/busca", json={"filtros": {"bairros": ["Teste Busca"], "perto_da_praia": True}}).json()
    assert j["fonte"] == "filtros" and [x["lote_id"] for x in j["resultados"]] == [-1]


def test_prompt_vazio_e_sem_filtro_da_422(api):
    r = api.post("/api/busca", json={"prompt": "   "})
    assert r.status_code == 422 and "Descreva o terreno" in r.json()["detail"]


def test_sem_resultado(api):
    j = api.post("/api/busca", json={"prompt": "acima de 900.000 m² no Teste Busca"}).json()
    assert j["total"] == 0 and j["resultados"] == []


def test_prompt_longo_da_422(api):
    assert api.post("/api/busca", json={"prompt": "x" * 501}).status_code == 422


def test_limite_de_buscas_por_hora(api):
    for _ in range(busca.MAX_BUSCAS_HORA):
        assert api.post("/api/busca", json={"prompt": "terreno no Teste Busca"}).status_code == 200
    assert api.post("/api/busca", json={"prompt": "terreno no Teste Busca"}).status_code == 429


def test_lista_de_bairros_vem_da_tabela(api):
    assert "Teste Busca" in api.get("/api/busca/bairros").json()
