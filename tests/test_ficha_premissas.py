"""Lot sheet premises (POST body, never the URL), the cash-flow block and their PDF (no DB)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api import lots
from src.api.db import get_conn
from src.api.lots import PremissasIn, _fluxo_ficha
from src.api.main import app
from src.api.pdf import build_ficha_pdf
from src.api.schemas import LotFicha, Residual, Restricao
from src.api.viability import CUSTO_OBRA_M2_PADRAO, Premissas


@pytest.fixture
def client():
    app.dependency_overrides[get_conn] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.pop(get_conn, None)


@pytest.mark.parametrize(
    "corpo",
    [{"custo_obra_m2": 100}, {"custo_obra_m2": 99999}, {"margem_alvo": 0.9}, {"eficiencia": 0.1},
     {"taxa": 1}],  # unknown field: refused, not silently ignored
)
@pytest.mark.parametrize("rota", ["/api/lots/1/ficha", "/api/lots/1/pdf"])
def test_premissa_invalida_no_corpo_e_422(client, rota, corpo):
    assert client.post(rota, json=corpo).status_code == 422


def test_premissas_parciais_mantem_os_padroes():
    assert PremissasIn(custo_obra_m2=3000.0).premissas() == Premissas(custo_obra_m2=3000.0)
    assert PremissasIn().premissas().padrao
    assert Premissas().custo_obra_m2 == CUSTO_OBRA_M2_PADRAO


@pytest.fixture
def premissas_vistas(monkeypatch):
    """Records the premises each sheet/PDF request computed with (no DB, lot not found)."""
    vistas: list[Premissas] = []

    def fake_load(lot_id, conn, premissas=None):
        vistas.append(premissas)  # returns None: the route answers 404

    monkeypatch.setattr(lots, "_load_ficha", fake_load)
    return vistas


def test_premissas_vao_no_corpo_do_post(client, premissas_vistas):
    corpo = {"custo_obra_m2": 3100, "margem_alvo": 0.25}
    assert client.post("/api/lots/7/ficha", json=corpo).status_code == 404
    assert client.post("/api/lots/7/pdf", json=corpo).status_code == 404
    esperado = Premissas(custo_obra_m2=3100.0, margem_alvo=0.25)
    assert premissas_vistas == [esperado, esperado]


def test_get_ignora_premissas_na_url(client, premissas_vistas):
    """The GET routes compute at the defaults: premises in a URL would land in the logs."""
    client.get("/api/lots/7?custo_obra_m2=3100&margem_alvo=0.25")
    client.get("/api/lots/7/pdf?eficiencia=0.7")
    assert premissas_vistas == [Premissas(), Premissas()]


def test_fluxo_usa_residual_sem_anuncio_e_pedido_com_anuncio():
    sem = _fluxo_ficha(10e6, 5e6, 1.5e6, None)
    assert sem is not None and sem.fonte_terreno == "residual" and sem.custo_terreno == 1.5e6
    com = _fluxo_ficha(10e6, 5e6, 1.5e6, 2e6)
    assert com is not None and com.fonte_terreno == "pedido" and com.custo_terreno == 2e6
    assert com.lucro < sem.lucro


def test_fluxo_none_quando_lote_inviavel_e_sem_anuncio():
    assert _fluxo_ficha(10e6, 9e6, -500_000.0, None) is None


def test_pdf_mostra_custo_equilibrio_e_retorno():
    fluxo = _fluxo_ficha(10e6, 5e6, 1.5e6, None)
    ficha = LotFicha(
        id=1,
        restricao=Restricao(altura_label="Livre"),
        residual=Residual(
            custo_obra_m2=2760.0, margem_alvo=0.2, custos_indiretos_pct=0.16,
            residual_por_pavimento=375_000.0, residual_total=1.5e6, terreno_pct_vgv=0.15,
            custo_obra_total=5e6, custo_obra_pct_vgv=0.5, preco_equilibrio_m2=5390.0,
            sensibilidade_custo_pct=0.1, residual_total_custo_menor=2e6, residual_total_custo_maior=1e6,
            cub_pb_r8n=1727.12, cub_ref="out/2026", cub_base_ref="mai/2026",
            cub_variacao_pct=0.0208, cub_variacao_anual_pct=0.05, premissas="teste",
        ),
        fluxo=fluxo,
    )
    pdf = build_ficha_pdf(ficha)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1500
