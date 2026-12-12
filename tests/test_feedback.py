"""Feedback tab: who may send, validation, per-account brake, and Gabriel's CLI listing."""
from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from src.api import contas, feedback
from src.api.main import app

DB = pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")
DOMINIO = "@exemplo-teste.com.br"
MARCA = "[teste-feedback]"


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("EXIGE_CONTA", "1")
    feedback.freio_feedback._falhas.clear()
    contas.limpa_cache()
    yield
    feedback.freio_feedback._falhas.clear()


@pytest.fixture
def cli():
    yield TestClient(app)
    if os.getenv("INCORPODATA_DB_TESTS") == "1":
        from sqlalchemy import text

        from src.api.db import engine

        with engine().begin() as c:
            c.execute(text("DELETE FROM app.feedback WHERE mensagem LIKE :m"), {"m": f"%{MARCA}%"})
            c.execute(text("DELETE FROM app.users WHERE email LIKE :d"), {"d": "%" + DOMINIO})
        contas.limpa_cache()


def _corpo(**over) -> dict:
    return {"tipo": "sugestao", "mensagem": f"Queria filtrar por testada {MARCA}", "pagina": "busca"} | over


def test_sem_conta_com_trava_ligada_e_401(cli):
    assert cli.post("/api/feedback", json=_corpo()).status_code == 401


@pytest.mark.parametrize(
    "over",
    [{"mensagem": "  "}, {"mensagem": "x" * 2001}, {"tipo": "spam"}, {"pagina": "<script>"}, {"extra": 1}],
)
def test_corpo_invalido_e_422(cli, monkeypatch, over):
    monkeypatch.delenv("EXIGE_CONTA")
    assert cli.post("/api/feedback", json=_corpo(**over)).status_code == 422


def _proprietario(cli: TestClient) -> None:
    corpo = {
        "tipo": "proprietario", "nome": "Rui Lima", "email": f"t{uuid.uuid4().hex[:10]}{DOMINIO}",
        "senha": "meu-terreno-2026", "telefone": "(83) 97777-6666", "aceite_termos": True,
        "termos_versao": contas.TERMOS_VERSAO,
    }
    assert cli.post("/api/contas/registro", json=corpo).status_code == 201


@DB
def test_proprietario_logado_envia_e_fica_gravado_com_a_conta(cli):
    from sqlalchemy import text

    from src.api.db import engine

    _proprietario(cli)
    r = cli.post("/api/feedback", json=_corpo())
    assert r.status_code == 201, r.text
    with engine().connect() as c:
        row = c.execute(
            text("SELECT tipo, pagina, conta_id FROM app.feedback WHERE id = :i"), {"i": r.json()["id"]}
        ).mappings().one()
    assert row["tipo"] == "sugestao" and row["pagina"] == "busca" and row["conta_id"] is not None


@DB
def test_freio_por_conta(cli):
    _proprietario(cli)
    for _ in range(feedback.MAX_POR_HORA):
        assert cli.post("/api/feedback", json=_corpo()).status_code == 201
    assert cli.post("/api/feedback", json=_corpo()).status_code == 429


@DB
def test_cli_lista_os_ultimos(cli, capsys):
    from src.ingest import feedback as cli_feedback

    _proprietario(cli)
    cli.post("/api/feedback", json=_corpo(tipo="problema", mensagem=f"Mapa não carrega {MARCA}"))
    cli_feedback.main(["--ultimos", "5"])
    saida = capsys.readouterr().out
    assert "problema" in saida and "Mapa não carrega" in saida and DOMINIO in saida
