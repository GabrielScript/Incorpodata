"""Owner offers ("proprietário direto"): public form, validation, anti-abuse, lot match, review CLI.

API tests use a fake connection (no database). The review CLI test runs against Postgres only
with INCORPODATA_DB_TESTS=1 (local copy with the migration applied) and cleans up after itself.
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from src.api import access, proprietarios
from src.api.db import get_conn
from src.api.lots import _LOTES_FILTRADOS, _filtro_params
from src.api.main import app
from src.api.proprietarios import CONSENTIMENTO_VERSAO, codigo_lote

URL = "/api/proprietarios/ofertas"


def _oferta(**over) -> dict:
    body = {
        "pedido": "ofertar",
        "relacao": "proprietario",
        "nome": "Maria da Silva",
        "telefone": "(83) 9 9876-5432",
        "endereco": "Rua das Acácias, 120",
        "bairro": "Altiplano",
        "inscricao": "05.046.0330.001",
        "preco_pedido": 850000,
        "consentimento": True,
        "consentimento_versao": CONSENTIMENTO_VERSAO,
    }
    return body | over


class _Res:
    def __init__(self, ids):
        self._ids = ids

    def scalars(self):
        return self

    def all(self):
        return self._ids


class _FakeConn:
    """Answers the lot lookup with `ids` and records the INSERT."""

    def __init__(self, ids=(187_001,)):
        self.ids = list(ids)
        self.inserts: list[dict] = []
        self.commits = 0

    def execute(self, sql, params=None):
        if "INSERT INTO market.oferta_proprietario" in str(sql):
            self.inserts.append(params)
            return _Res([])
        return _Res(self.ids)

    def commit(self):
        self.commits += 1


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    monkeypatch.delenv("ACCESS_PASSWORD", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    proprietarios.freio_ofertas._falhas.clear()
    yield
    proprietarios.freio_ofertas._falhas.clear()
    app.dependency_overrides.clear()


@pytest.fixture
def api():
    conn = _FakeConn()
    app.dependency_overrides[get_conn] = lambda: conn
    return TestClient(app), conn


def test_codigo_lote_pega_os_9_primeiros_digitos():
    assert codigo_lote("05.046.0330.001") == "050460330"
    assert codigo_lote("050460330") == "050460330"
    assert codigo_lote("12.34") is None
    assert codigo_lote(None) is None


def test_oferta_valida_grava_pendente_com_lote_casado(api):
    client, conn = api
    r = client.post(URL, json=_oferta())
    assert r.status_code == 201
    assert r.json() == {"recebido": True, "lote_encontrado": True}
    (row,) = conn.inserts
    assert row["lote_id"] == 187_001
    assert row["telefone"] == "83998765432"  # digits only
    assert row["versao"] == CONSENTIMENTO_VERSAO
    assert conn.commits == 1


def test_codigo_ambiguo_ou_ausente_nao_casa_lote(api):
    client, conn = api
    conn.ids = [1, 2]
    assert client.post(URL, json=_oferta()).json()["lote_encontrado"] is False
    assert conn.inserts[-1]["lote_id"] is None


@pytest.mark.parametrize(
    "over",
    [
        {"telefone": None, "email": None},  # no contact at all
        {"consentimento": False},
        {"consentimento_versao": "v0"},  # notice changed since the page loaded
        {"telefone": "123"},
        {"relacao": "corretor"},  # brokers are not owners
        {"nome": "Jo"},
    ],
)
def test_validacao_recusa(api, over):
    client, conn = api
    assert client.post(URL, json=_oferta(**over)).status_code == 422
    assert conn.inserts == []


def test_honeypot_responde_ok_e_nao_grava(api):
    client, conn = api
    r = client.post(URL, json=_oferta(site="http://spam.example"))
    assert r.status_code == 201
    assert conn.inserts == []


def test_freio_por_ip(api):
    client, _ = api
    for _ in range(proprietarios.MAX_ENVIOS):
        assert client.post(URL, json=_oferta()).status_code == 201
    assert client.post(URL, json=_oferta()).status_code == 429


def test_formulario_fica_fora_da_senha_e_o_resto_nao():
    assert not access.caminho_travado(URL)
    assert access.caminho_travado("/api/lots")
    assert access.caminho_travado("/api/proprietarios/qualquer")


def test_formulario_aceito_com_trava_ligada(api, monkeypatch):
    monkeypatch.setenv("ACCESS_PASSWORD", "k7mq-4tzr-9hxw")
    client, _ = api
    assert client.post(URL, json=_oferta()).status_code == 201
    assert client.get("/api/lots").status_code == 401


def test_filtro_so_direto_vai_para_o_sql():
    assert _filtro_params("", True, False, None, None, so_direto=True)["so_direto"] is True
    assert "market.oferta_proprietario" in _LOTES_FILTRADOS
    assert "o.status = 'verificado'" in _LOTES_FILTRADOS


@pytest.mark.skipif(
    os.getenv("INCORPODATA_DB_TESTS") != "1",
    reason="integração DB: export INCORPODATA_DB_TESTS=1 (local copy with the migration)",
)
def test_cli_verifica_e_ficha_mostra_contato():
    from sqlalchemy import text

    from src.api.proprietarios import oferta_do_lote
    from src.db.database import get_engine
    from src.ingest import ofertas_proprietario as cli

    eng = get_engine()
    with eng.begin() as c:
        lote_id = c.execute(text("SELECT id FROM geo.lotes ORDER BY id LIMIT 1")).scalar_one()
        oid = c.execute(
            text(
                """INSERT INTO market.oferta_proprietario
                   (relacao, nome, telefone, endereco, consentimento_versao, consentimento_em)
                   VALUES ('proprietario', '__teste__', '83999990000', 'Rua X', 'v1', now())
                   RETURNING id"""
            )
        ).scalar_one()
    try:
        with eng.connect() as c:
            assert oferta_do_lote(c, lote_id) is None or oferta_do_lote(c, lote_id).nome != "__teste__"
        with pytest.raises(SystemExit):  # no lot linked yet
            cli.main(["--verificar", str(oid)])
        assert cli.main(["--verificar", str(oid), "--lote", str(lote_id), "--nota", "IPTU ok"]) == 0
        with eng.connect() as c:
            d = oferta_do_lote(c, lote_id)
        assert d is not None and d.nome == "__teste__" and d.telefone == "83999990000"
        assert cli.main(["--retirar", str(oid)]) == 0
        with eng.connect() as c:
            d = oferta_do_lote(c, lote_id)
        assert d is None or d.nome != "__teste__"
    finally:
        cli.main(["--apagar", str(oid)])
