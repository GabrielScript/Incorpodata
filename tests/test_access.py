"""Shared access password: gate rules, cookie, password rotation and brute-force brake.

No database: /openapi.json is a gated path that answers without touching Postgres.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.api import access, security
from src.api.main import app

SENHA = "k7mq-4tzr-9hxw"
TRAVADO = "/openapi.json"


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    monkeypatch.delenv("ACCESS_PASSWORD", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    access.freio._falhas.clear()
    yield
    access.freio._falhas.clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def com_senha(monkeypatch):
    monkeypatch.setenv("ACCESS_PASSWORD", SENHA)


@pytest.mark.parametrize(
    ("path", "travado"),
    [
        ("/api/lots", True),
        ("/api/lots/123/pdf", True),
        ("/api/tiles/lotes/1/2/3.pbf", True),
        ("/api/auth/login", True),
        ("/docs", True),
        ("/openapi.json", True),
        ("/api/health", False),
        ("/api/acesso", False),
        ("/apix", False),
        ("/", False),
        ("/assets/index-abc.js", False),
    ],
)
def test_caminho_travado(path, travado):
    assert access.caminho_travado(path) is travado


def test_sem_senha_fora_do_cloud_run_fica_aberto(client):
    assert client.get(TRAVADO).status_code == 200
    assert client.get("/api/acesso").json() == {"liberado": True}


def test_cloud_run_sem_senha_fecha_tudo(client, monkeypatch):
    # A deploy that loses ACCESS_PASSWORD must lock the app, not open it.
    monkeypatch.setenv("K_SERVICE", "incorpodata")
    assert client.get(TRAVADO).status_code == 401
    assert client.get("/api/acesso").json() == {"liberado": False}
    assert client.post("/api/acesso", json={"senha": "qualquer"}).status_code == 401


def test_sem_cookie_401_com_headers_de_seguranca(client, com_senha):
    r = client.get(TRAVADO)
    assert r.status_code == 401
    assert r.json()["detail"] == "Senha de acesso necessária."
    assert r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/health").status_code == 200


def test_senha_errada_401(client, com_senha):
    r = client.post("/api/acesso", json={"senha": "errada"})
    assert r.status_code == 401
    assert access.COOKIE not in r.cookies
    assert client.get(TRAVADO).status_code == 401


def test_senha_certa_libera_com_cookie_httponly(client, com_senha):
    r = client.post("/api/acesso", json={"senha": f"  {SENHA} "})  # tolerates spaces
    assert r.status_code == 204
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "max-age=2592000" in set_cookie
    assert client.get(TRAVADO).status_code == 200
    assert client.get("/api/acesso").json() == {"liberado": True}


def test_cookie_secure_atras_de_https(client, com_senha):
    r = client.post("/api/acesso", json={"senha": SENHA}, headers={"x-forwarded-proto": "https"})
    assert r.status_code == 204
    assert "secure" in r.headers["set-cookie"].lower()


def test_trocar_a_senha_desloga_todo_mundo(client, com_senha, monkeypatch):
    assert client.post("/api/acesso", json={"senha": SENHA}).status_code == 204
    assert client.get(TRAVADO).status_code == 200
    monkeypatch.setenv("ACCESS_PASSWORD", "outra-senha-nova")
    assert client.get(TRAVADO).status_code == 401


def test_jwt_de_usuario_nao_vale_como_acesso(client, com_senha):
    client.cookies.set(access.COOKIE, security.cria_token("1"))
    assert client.get(TRAVADO).status_code == 401


def test_cookie_adulterado_nao_vale(client, com_senha):
    client.cookies.set(access.COOKIE, access.cria_token_acesso() + "x")
    assert client.get(TRAVADO).status_code == 401


def test_sair_apaga_o_cookie(client, com_senha):
    client.post("/api/acesso", json={"senha": SENHA})
    assert client.get(TRAVADO).status_code == 200
    assert client.delete("/api/acesso").status_code == 204
    assert client.get(TRAVADO).status_code == 401


def test_freio_bloqueia_apos_10_erros_ate_com_a_senha_certa(client, com_senha):
    ip = {"x-forwarded-for": "203.0.113.7"}
    for _ in range(access.MAX_FALHAS):
        assert client.post("/api/acesso", json={"senha": "chute"}, headers=ip).status_code == 401
    assert client.post("/api/acesso", json={"senha": SENHA}, headers=ip).status_code == 429
    # another client is not affected
    outro = {"x-forwarded-for": "198.51.100.9"}
    assert client.post("/api/acesso", json={"senha": SENHA}, headers=outro).status_code == 204


def test_freio_usa_o_ultimo_ip_do_xff(client, com_senha):
    # The client controls the first XFF entries; Cloud Run appends the real IP last.
    for i in range(access.MAX_FALHAS):
        h = {"x-forwarded-for": f"10.0.0.{i}, 203.0.113.7"}
        client.post("/api/acesso", json={"senha": "chute"}, headers=h)
    h = {"x-forwarded-for": "10.9.9.9, 203.0.113.7"}
    assert client.post("/api/acesso", json={"senha": SENHA}, headers=h).status_code == 429


def test_senha_vazia_422(client, com_senha):
    assert client.post("/api/acesso", json={"senha": ""}).status_code == 422
