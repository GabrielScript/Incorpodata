"""Owner panel and "Tenho interesse" on the local copy (INCORPODATA_DB_TESTS=1).

Creates accounts under @exemplo-teste.com.br and their offers, and deletes both afterwards.
"""
from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.api import contas, proprietarios
from src.api.contas import TERMOS_VERSAO
from src.api.proprietarios import CONSENTIMENTO_VERSAO

pytestmark = pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")
DOMINIO = "@exemplo-teste.com.br"
PRECOS = {"preco_pedido", "residual", "vgv", "residual_total", "vgv_total", "preco_m2"}


@pytest.fixture
def app_(monkeypatch):
    from src.api.db import engine
    from src.api.main import app

    monkeypatch.delenv("EXIGE_CONTA", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    for f in (contas.freio_ip, contas.freio_email, contas.freio_registro, proprietarios.freio_ofertas):
        f._falhas.clear()
    contas.limpa_cache()
    yield app
    with engine().begin() as c:
        ids = "SELECT id FROM app.users WHERE email LIKE :d"
        c.execute(text(f"DELETE FROM market.oferta_proprietario WHERE conta_id IN ({ids})"), {"d": "%" + DOMINIO})
        c.execute(text("DELETE FROM app.users WHERE email LIKE :d"), {"d": "%" + DOMINIO})
    contas.limpa_cache()


def _registra(app, tipo: str) -> TestClient:
    cli = TestClient(app)
    corpo = {
        "tipo": tipo, "nome": "Pessoa Teste", "email": f"t{uuid.uuid4().hex[:10]}{DOMINIO}",
        "senha": "senha-boa-2026", "telefone": "83999990000", "aceite_termos": True,
        "termos_versao": TERMOS_VERSAO,
    }
    if tipo == "incorporadora":
        corpo |= {"empresa": "Incorporadora Teste SA", "cnpj": "11.222.333/0001-81"}
    assert cli.post("/api/contas/registro", json=corpo).status_code == 201
    return cli


def _oferta(cli: TestClient) -> int:
    r = cli.post("/api/proprietarios/ofertas", json={
        "relacao": "proprietario", "nome": "Pessoa Teste", "telefone": "83999990000",
        "endereco": "Rua Teste, 10", "preco_pedido": 900000, "consentimento": True,
        "consentimento_versao": CONSENTIMENTO_VERSAO,
    })
    assert r.status_code == 201, r.text
    painel = cli.get("/api/painel-proprietario").json()
    return painel["ofertas"][0]["id"]


def _verifica(oferta_id: int) -> int:
    from src.api.db import engine

    with engine().begin() as c:
        lote = c.execute(text("SELECT lote_id FROM geo.lote_score ORDER BY lote_id LIMIT 1")).scalar_one()
        c.execute(
            text("UPDATE market.oferta_proprietario SET status = 'verificado', lote_id = :l, status_em = now() WHERE id = :o"),
            {"l": lote, "o": oferta_id},
        )
    return lote


def test_oferta_enviada_logado_aparece_no_painel_com_ficha_tecnica_sem_preco(app_):
    dono = _registra(app_, "proprietario")
    oid = _oferta(dono)
    o = dono.get("/api/painel-proprietario").json()["ofertas"][0]
    assert o["status"] == "pendente" and o["ficha_tecnica"] is None
    lote = _verifica(oid)
    o = dono.get("/api/painel-proprietario").json()["ofertas"][0]
    assert o["status"] == "verificado" and o["lote_id"] == lote
    ft = o["ficha_tecnica"]
    assert ft["sigla"] and ft["altura"]
    assert not (PRECOS & set(ft))


def test_outro_proprietario_nao_ve_a_oferta(app_):
    _oferta(_registra(app_, "proprietario"))
    outro = _registra(app_, "proprietario")
    assert outro.get("/api/painel-proprietario").json()["ofertas"] == []


def test_painel_traz_o_proprio_contato_para_preencher_a_oferta(app_):
    dono = _registra(app_, "proprietario")
    p = dono.get("/api/painel-proprietario").json()
    assert p["telefone"] == "83999990000"
    assert p["email"].endswith(DOMINIO)


def test_painel_exige_conta_de_proprietario(app_):
    assert TestClient(app_).get("/api/painel-proprietario").status_code == 401
    assert _registra(app_, "incorporadora").get("/api/painel-proprietario").status_code == 401
