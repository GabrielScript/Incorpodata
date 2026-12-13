"""Access gate (accounts only since 2026-12-12): which paths are gated, when the gate is on, the
401 with security headers, and the brute-force brake helpers. No database: /openapi.json is a
gated path that answers without Postgres, and no request here carries a session.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api import access
from src.api.main import app

TRAVADO = "/openapi.json"


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    monkeypatch.delenv("EXIGE_CONTA", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.mark.parametrize(
    ("path", "travado"),
    [
        ("/api/lots", True),
        ("/api/lots/123/pdf", True),
        ("/api/tiles/lotes/1/2/3.pbf", True),
        ("/api/busca", True),
        ("/api/auth/login", True),
        ("/api/acesso", True),  # the retired shared-password route is just another gated path
        ("/docs", True),
        ("/openapi.json", True),
        ("/api/health", False),
        ("/api/proprietarios/ofertas", False),
        ("/api/contas/entrar", False),
        ("/api/contas/eu", False),
        ("/api/painel-proprietario", False),
        ("/api/contasx", True),
        ("/apix", False),
        ("/", False),
        ("/assets/index-abc.js", False),
    ],
)
def test_caminho_travado(path, travado):
    assert access.caminho_travado(path) is travado


def test_dev_local_fica_aberto(client):
    assert client.get(TRAVADO).status_code == 200


def test_cloud_run_sempre_trava(client, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "incorpodata")
    r = client.get(TRAVADO)
    assert r.status_code == 401
    assert r.json()["detail"] == "Entre com sua conta para continuar."
    assert r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/health").status_code == 200


def test_exige_conta_trava_fora_do_cloud_run(client, monkeypatch):
    monkeypatch.setenv("EXIGE_CONTA", "1")
    assert client.get(TRAVADO).status_code == 401


def test_senha_unica_aposentada(client, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "incorpodata")
    monkeypatch.setenv("ACCESS_PASSWORD", "qualquer")
    assert client.post("/api/acesso", json={"senha": "qualquer"}).status_code == 401
    client.cookies.set(access.COOKIE_LEGADO, "token-antigo")
    assert client.get(TRAVADO).status_code == 401


def test_freio_conta_por_chave_e_janela():
    f = access._Freio(3, 60)
    for _ in range(3):
        f.falhou("a")
    assert f.bloqueado("a") and not f.bloqueado("b")
    f.zera("a")
    assert not f.bloqueado("a")


def test_ip_do_cliente_e_o_ultimo_do_xff():
    from starlette.requests import Request

    escopo = {"type": "http", "headers": [(b"x-forwarded-for", b"10.9.9.9, 203.0.113.7")], "client": ("1.1.1.1", 1)}
    assert access._ip_cliente(Request(escopo)) == "203.0.113.7"
