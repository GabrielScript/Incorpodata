"""Accounts: sign-up, login, session cookie, approval, brute-force brake, access to the app.

Pure tests (CNPJ, password policy, token) need no database. The API tests run with
INCORPODATA_DB_TESTS=1 on the local copy with sql/migrations/20261212_contas.up.sql applied; they
use e-mails under @exemplo-teste.com.br and delete those accounts afterwards.
"""
from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from src.api import contas
from src.api.contas import TERMOS_VERSAO, cnpj_valido, problema_senha

CNPJ_OK = "11.222.333/0001-81"


def test_cnpj_digitos_verificadores():
    assert cnpj_valido(CNPJ_OK) and cnpj_valido("11222333000181")
    assert not cnpj_valido("11.222.333/0001-82")
    assert not cnpj_valido("11.111.111/1111-11")
    assert not cnpj_valido("123")


def test_politica_de_senha():
    assert problema_senha("curta", "a@b.com") is not None
    assert problema_senha("x" * 80, "a@b.com") is not None  # bcrypt reads only 72 bytes
    assert problema_senha("maria@empresa.com", "maria@empresa.com") is not None
    assert problema_senha("1234567890", "a@b.com") is not None
    assert problema_senha("terreno-bom-2026", "a@b.com") is None


def test_token_de_sessao_nao_vale_como_bearer_e_vice_versa():
    from src.api import security

    tok = contas.cria_token_sessao(7, "incorporadora", 1)
    assert contas.le_token_sessao(tok) == (7, 1)
    assert security.decodifica_token(tok) is None
    assert contas.le_token_sessao(security.cria_token("7")) is None
    assert contas.le_token_sessao(tok + "x") is None


DB = pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")
DOMINIO = "@exemplo-teste.com.br"


@pytest.fixture
def cli(monkeypatch):
    from sqlalchemy import text

    from src.api.db import engine
    from src.api.main import app

    monkeypatch.setenv("EXIGE_CONTA", "1")  # gate on, as in production
    contas.freio_ip._falhas.clear()
    contas.freio_email._falhas.clear()
    contas.freio_registro._falhas.clear()
    contas.limpa_cache()
    yield TestClient(app)
    with engine().begin() as c:
        c.execute(text("DELETE FROM app.users WHERE email LIKE :d"), {"d": "%" + DOMINIO})
    contas.limpa_cache()


def _email() -> str:
    return f"t{uuid.uuid4().hex[:10]}{DOMINIO}"


def _incorporadora(email: str, **over) -> dict:
    return {
        "tipo": "incorporadora", "nome": "Ana Souza", "email": email, "senha": "terreno-bom-2026",
        "telefone": "(83) 98888-7777", "empresa": "Construtora Teste Ltda", "cnpj": CNPJ_OK,
        "aceite_termos": True, "termos_versao": TERMOS_VERSAO,
    } | over


def _aprovar(email: str) -> None:
    from sqlalchemy import text

    from src.api.db import engine

    with engine().begin() as c:
        c.execute(text("UPDATE app.users SET status = 'ativo' WHERE email = :e"), {"e": email})
    contas.limpa_cache()


@DB
def test_incorporadora_nova_fica_pendente_e_nao_ve_dados(cli):
    email = _email()
    r = cli.post("/api/contas/registro", json=_incorporadora(email))
    assert r.status_code == 201, r.text
    eu = cli.get("/api/contas/eu").json()
    assert eu["tipo"] == "incorporadora" and eu["status"] == "pendente"
    assert cli.get("/api/bairros").status_code == 401
    assert cli.post("/api/busca", json={"prompt": "terreno no Bessa"}).status_code == 401
    _aprovar(email)
    assert cli.get("/api/bairros").status_code == 200


@DB
def test_cadastro_exige_cnpj_valido_termos_e_senha_forte(cli):
    assert cli.post("/api/contas/registro", json=_incorporadora(_email(), cnpj="11.222.333/0001-82")).status_code == 422
    assert cli.post("/api/contas/registro", json=_incorporadora(_email(), aceite_termos=False)).status_code == 422
    assert cli.post("/api/contas/registro", json=_incorporadora(_email(), termos_versao="v0")).status_code == 422
    assert cli.post("/api/contas/registro", json=_incorporadora(_email(), senha="123")).status_code == 422
    sem_empresa = _incorporadora(_email())
    del sem_empresa["empresa"]
    assert cli.post("/api/contas/registro", json=sem_empresa).status_code == 422


@DB
def test_email_repetido_da_409(cli):
    email = _email()
    assert cli.post("/api/contas/registro", json=_incorporadora(email)).status_code == 201
    assert cli.post("/api/contas/registro", json=_incorporadora(email.upper())).status_code == 409


@DB
def test_proprietario_entra_mas_nao_abre_o_app(cli):
    email = _email()
    corpo = {"tipo": "proprietario", "nome": "José Lima", "email": email, "senha": "meu-lote-2026",
             "telefone": "83999990000", "aceite_termos": True, "termos_versao": TERMOS_VERSAO}
    assert cli.post("/api/contas/registro", json=corpo).status_code == 201
    eu = cli.get("/api/contas/eu").json()
    assert eu["tipo"] == "proprietario" and eu["status"] == "ativo"
    assert cli.get("/api/bairros").status_code == 401


@DB
def test_entrar_sair_e_erro_generico(cli):
    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))
    _aprovar(email)
    cli.post("/api/contas/sair")
    assert cli.get("/api/contas/eu").status_code == 401
    errado = cli.post("/api/contas/entrar", json={"email": email, "senha": "outra-senha-qualquer"})
    inexistente = cli.post("/api/contas/entrar", json={"email": _email(), "senha": "outra-senha-qualquer"})
    assert errado.status_code == inexistente.status_code == 401
    assert errado.json() == inexistente.json()
    assert cli.post("/api/contas/entrar", json={"email": email, "senha": "terreno-bom-2026"}).status_code == 204
    assert cli.get("/api/bairros").status_code == 200


@DB
def test_cinco_erros_no_mesmo_email_travam(cli):
    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))
    cli.post("/api/contas/sair")
    for _ in range(contas.MAX_FALHAS_EMAIL):
        cli.post("/api/contas/entrar", json={"email": email, "senha": "senha-errada-123"})
    r = cli.post("/api/contas/entrar", json={"email": email, "senha": "terreno-bom-2026"})
    assert r.status_code == 429


@DB
def test_sair_de_todos_invalida_o_cookie(cli):
    from sqlalchemy import text

    from src.api.db import engine

    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))
    _aprovar(email)
    assert cli.get("/api/bairros").status_code == 200
    with engine().begin() as c:
        c.execute(text("UPDATE app.users SET sessao_versao = sessao_versao + 1 WHERE email = :e"), {"e": email})
    contas.limpa_cache()
    assert cli.get("/api/bairros").status_code == 401


@DB
def test_conta_bloqueada_perde_acesso(cli):
    from sqlalchemy import text

    from src.api.db import engine

    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))
    _aprovar(email)
    with engine().begin() as c:
        c.execute(text("UPDATE app.users SET status = 'bloqueado' WHERE email = :e"), {"e": email})
    contas.limpa_cache()
    assert cli.get("/api/bairros").status_code == 401
    assert cli.get("/api/contas/eu").status_code == 401


@DB
def test_cli_aprova_conta(cli):
    from src.ingest import contas as cli_contas

    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))
    conta_id = cli.get("/api/contas/eu").json()["id"]
    assert cli_contas.main(["--aprovar", str(conta_id)]) == 0
    contas.limpa_cache()
    assert cli.get("/api/bairros").status_code == 200


@DB
def test_cli_nova_senha_troca_a_senha_e_encerra_as_sessoes(cli, monkeypatch):
    from src.ingest import contas as cli_contas

    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))
    _aprovar(email)
    conta_id = cli.get("/api/contas/eu").json()["id"]
    digitadas = iter(["nova-senha-do-suporte", "nova-senha-do-suporte"])
    monkeypatch.setattr(cli_contas.getpass, "getpass", lambda *_: next(digitadas))
    assert cli_contas.main(["--nova-senha", str(conta_id)]) == 0
    contas.limpa_cache()
    assert cli.get("/api/contas/eu").status_code == 401  # the old session ended
    assert cli.post("/api/contas/entrar", json={"email": email, "senha": "terreno-bom-2026"}).status_code == 401
    assert cli.post("/api/contas/entrar", json={"email": email, "senha": "nova-senha-do-suporte"}).status_code == 204


@DB
def test_cli_nova_senha_recusa_senha_fraca_ou_diferente(cli, monkeypatch):
    from src.ingest import contas as cli_contas

    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))
    conta_id = cli.get("/api/contas/eu").json()["id"]
    for primeira, segunda in (("123456789012", "123456789012"), ("senha-boa-2026", "senha-boa-2027")):
        digitadas = iter([primeira, segunda])
        monkeypatch.setattr(cli_contas.getpass, "getpass", lambda *_: next(digitadas))
        with pytest.raises(SystemExit):
            cli_contas.main(["--nova-senha", str(conta_id)])
    assert cli.get("/api/contas/eu").status_code == 200  # nothing changed


@DB
def test_cli_reativar_nao_aprova_incorporadora(cli):
    from sqlalchemy import text

    from src.api.db import engine
    from src.ingest import contas as cli_contas

    email = _email()
    cli.post("/api/contas/registro", json=_incorporadora(email))  # pendente, CNPJ never checked
    conta_id = cli.get("/api/contas/eu").json()["id"]
    assert cli_contas.main(["--bloquear", str(conta_id)]) == 0
    assert cli_contas.main(["--reativar", str(conta_id)]) == 0
    with engine().connect() as c:
        situacao = c.execute(text("SELECT status FROM app.users WHERE id = :i"), {"i": conta_id}).scalar_one()
    assert situacao == "pendente"
    cli.post("/api/contas/entrar", json={"email": email, "senha": "terreno-bom-2026"})
    contas.limpa_cache()
    assert cli.get("/api/bairros").status_code == 401  # still no data until --aprovar
