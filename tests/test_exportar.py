"""Excel export routes: the lot sheet (premises in the body, like the PDF) and the landbank."""
from __future__ import annotations

import io
import os

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from src.api import lots
from src.api.db import get_conn
from src.api.main import app
from src.api.schemas import LotFicha, Restricao
from src.api.viability import Premissas

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("EXIGE_CONTA", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    app.dependency_overrides[get_conn] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.pop(get_conn, None)


def test_ficha_xlsx_usa_as_premissas_do_corpo(client, monkeypatch):
    vistas: list[Premissas] = []

    def fake_load(lot_id, conn, premissas=None):
        vistas.append(premissas)
        return LotFicha(id=lot_id, restricao=Restricao(altura_label="Livre"))

    monkeypatch.setattr(lots, "_load_ficha", fake_load)
    r = client.post("/api/lots/7/xlsx", json={"custo_obra_m2": 3100})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == XLSX
    assert 'filename="ficha-lote-7.xlsx"' in r.headers["content-disposition"]
    assert vistas == [Premissas(custo_obra_m2=3100.0)]
    assert load_workbook(io.BytesIO(r.content))["Ficha"]["A1"].value


def test_ficha_xlsx_lote_inexistente_404(client, monkeypatch):
    monkeypatch.setattr(lots, "_load_ficha", lambda lot_id, conn, premissas=None: None)
    assert client.post("/api/lots/7/xlsx", json={}).status_code == 404


def test_ficha_xlsx_premissa_invalida_422(client):
    assert client.post("/api/lots/7/xlsx", json={"margem_alvo": 0.9}).status_code == 422


@pytest.mark.parametrize(
    "corpo",
    [{"itens": []}, {"itens": [{"lote_id": 1}] * 2001}, {}],
)
def test_landbank_xlsx_corpo_invalido_422(client, corpo):
    assert client.post("/api/landbank/xlsx", json=corpo).status_code == 422


@pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")
def test_landbank_xlsx_puxa_os_numeros_da_tabela_de_notas(monkeypatch):
    from src.db.database import get_engine
    from tests.test_busca_ranking import _insere

    monkeypatch.delenv("EXIGE_CONTA", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    with get_engine().connect() as c:
        tx = c.begin()
        _insere(c, -1, area_m2=1500.0)
        app.dependency_overrides[get_conn] = lambda: c
        try:
            r = TestClient(app).post("/api/landbank/xlsx", json={"itens": [
                {"lote_id": -1, "estagio": "analise", "notas": "visitar"},
                {"lote_id": -999, "estagio": "triagem"},
            ]})
        finally:
            app.dependency_overrides.clear()
            tx.rollback()
    assert r.status_code == 200, r.text
    assert 'filename="landbank-incorpodata.xlsx"' in r.headers["content-disposition"]
    linhas = list(load_workbook(io.BytesIO(r.content))["Landbank"].iter_rows(values_only=True))
    cab = linhas[0]
    primeira = dict(zip(cab, linhas[1]))
    assert primeira["Lote"] == -1 and primeira["Área"] == 1500.0 and primeira["Estágio"] == "Análise"
    assert dict(zip(cab, linhas[2]))["Área"] is None


def test_landbank_xlsx_nota_longa_e_cortada_nao_recusada():
    from src.api.planilha import NOTAS_MAX, ItemLandbank

    assert len(ItemLandbank(lote_id=1, notas="x" * (NOTAS_MAX + 500)).notas) == NOTAS_MAX


def test_busca_e_landbank_xlsx_respeitam_o_gate_de_plano(client, monkeypatch):
    # PLANS_ENFORCED on and no paid plan: VGV/residual routes answer 402, like the lot sheet's PDF.
    monkeypatch.setenv("PLANS_ENFORCED", "1")
    assert client.post("/api/landbank/xlsx", json={"itens": [{"lote_id": 1}]}).status_code == 402
    assert client.post("/api/busca", json={"prompt": "terreno no Bessa"}).status_code == 402
