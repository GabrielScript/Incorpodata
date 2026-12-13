"""Street View preview of a lot (src/api/streetview.py): free metadata check, image proxy, cost cap.

No network and no database: Google is a fake `get`, the lot point a monkeypatched lookup.
"""
from __future__ import annotations

import pytest
import requests
from fastapi.testclient import TestClient

from src.api import streetview as sv
from src.api.db import get_conn
from src.api.main import app

PONTO = (-7.0950, -34.8300)  # lat, lng of a lot in João Pessoa


class _Resp:
    def __init__(self, status: int = 200, dados: dict | None = None, conteudo: bytes = b"",
                 headers: dict | None = None):
        self.status_code = status
        self._dados = dados or {}
        self.content = conteudo
        self.headers = headers or {}

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    def json(self) -> dict:
        return self._dados


class _Get:
    """Records each call (url + params) and answers from a queue."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas: list[dict] = []

    def __call__(self, url, *, params, timeout):
        self.chamadas.append({"url": url, "params": dict(params), "timeout": timeout})
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "chave-teste")
    monkeypatch.setattr(sv, "ponto_do_lote", lambda conn, lot_id: PONTO if lot_id == 1 else None)
    monkeypatch.setattr(sv, "limite", sv.LimiteDiario(3))
    app.dependency_overrides[get_conn] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.pop(get_conn, None)


def _meta(lat: float, lng: float, **extra) -> _Resp:
    return _Resp(dados={"status": "OK", "pano_id": "CAoSLEFGMVFpcE1abc_-123", "date": "2023-05",
                        "location": {"lat": lat, "lng": lng}, **extra})


# ───────── geometry ─────────
def test_rumo_aponta_para_o_lote():
    assert sv.rumo(-7.0, -34.8, -6.9, -34.8) == pytest.approx(0, abs=0.5)      # north
    assert sv.rumo(-7.0, -34.8, -7.0, -34.7) == pytest.approx(90, abs=0.5)     # east
    assert sv.rumo(-7.0, -34.8, -7.1, -34.8) == pytest.approx(180, abs=0.5)    # south
    assert sv.rumo(-7.0, -34.8, -7.0, -34.9) == pytest.approx(270, abs=0.5)    # west


def test_distancia_em_metros():
    # 0.001° of latitude ≈ 111 m
    assert sv.distancia_m(-7.0, -34.8, -7.001, -34.8) == pytest.approx(111, abs=1)


# ───────── metadata ─────────
def test_sem_chave_fica_desligado_e_nao_chama_o_google(cli, monkeypatch):
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY")
    get = _Get()
    monkeypatch.setattr(sv, "_get", get)
    r = cli.get("/api/lots/1/streetview")
    assert r.status_code == 200
    assert r.json() == {"disponivel": False, "motivo": "desligado", "pano": None, "heading": None,
                        "data": None, "distancia_m": None}
    assert get.chamadas == []


def test_lote_inexistente_404(cli, monkeypatch):
    monkeypatch.setattr(sv, "_get", _Get())
    assert cli.get("/api/lots/999/streetview").status_code == 404


def test_foto_encontrada_aponta_a_camera_para_o_lote(cli, monkeypatch):
    # panorama 0.0003° south of the lot (~33 m): the camera must look north
    get = _Get(_meta(PONTO[0] - 0.0003, PONTO[1]))
    monkeypatch.setattr(sv, "_get", get)
    j = cli.get("/api/lots/1/streetview").json()
    assert j["disponivel"] is True and j["motivo"] is None
    assert j["pano"] == "CAoSLEFGMVFpcE1abc_-123"
    assert j["data"] == "2023-05"
    assert j["heading"] == pytest.approx(0, abs=1)
    assert j["distancia_m"] == pytest.approx(33, abs=2)
    chamada = get.chamadas[0]
    assert chamada["url"] == sv.URL_METADATA
    assert chamada["params"]["location"] == f"{PONTO[0]},{PONTO[1]}"
    assert chamada["params"]["source"] == "outdoor"
    assert chamada["params"]["radius"] == sv.RAIO_M
    assert chamada["params"]["key"] == "chave-teste"


def test_panorama_em_cima_do_lote_nao_forca_direcao(cli, monkeypatch):
    monkeypatch.setattr(sv, "_get", _Get(_meta(*PONTO)))
    j = cli.get("/api/lots/1/streetview").json()
    assert j["disponivel"] is True and j["heading"] is None


def test_sem_foto_por_perto(cli, monkeypatch):
    monkeypatch.setattr(sv, "_get", _Get(_Resp(dados={"status": "ZERO_RESULTS"})))
    j = cli.get("/api/lots/1/streetview").json()
    assert j["disponivel"] is False and j["motivo"] == "sem_foto"


@pytest.mark.parametrize("resposta", [
    _Resp(dados={"status": "REQUEST_DENIED"}),
    _Resp(status=500),
    requests.ConnectionError("https://maps.googleapis.com/...key=chave-teste"),
])
def test_falha_do_google_vira_erro_sem_vazar_a_chave(cli, monkeypatch, caplog, resposta):
    monkeypatch.setattr(sv, "_get", _Get(resposta))
    r = cli.get("/api/lots/1/streetview")
    assert r.status_code == 200
    assert r.json()["disponivel"] is False and r.json()["motivo"] == "erro"
    assert "chave-teste" not in caplog.text
    assert "chave-teste" not in r.text


# ───────── image proxy ─────────
def test_imagem_passa_pelo_servidor_com_a_chave_e_o_cache_do_google(cli, monkeypatch):
    get = _Get(_Resp(conteudo=b"\xff\xd8jpeg", headers={"Content-Type": "image/jpeg",
                                                         "Cache-Control": "public, max-age=86400"}))
    monkeypatch.setattr(sv, "_get", get)
    r = cli.get("/api/streetview/imagem", params={"pano": "CAoSLEFGMVFpcE1abc_-123", "heading": 12.5})
    assert r.status_code == 200
    assert r.content == b"\xff\xd8jpeg"
    assert r.headers["content-type"] == "image/jpeg"
    # never stored by us; the browser may keep it only as long as Google says, privately
    assert r.headers["cache-control"] == "private, max-age=86400"
    p = get.chamadas[0]["params"]
    assert get.chamadas[0]["url"] == sv.URL_IMAGEM
    assert p["pano"] == "CAoSLEFGMVFpcE1abc_-123" and p["heading"] == 12.5
    assert p["key"] == "chave-teste" and p["return_error_code"] == "true"
    assert p["size"] == sv.TAMANHO


def test_imagem_sem_direcao_deixa_o_google_escolher(cli, monkeypatch):
    get = _Get(_Resp(conteudo=b"x", headers={"Content-Type": "image/jpeg"}))
    monkeypatch.setattr(sv, "_get", get)
    r = cli.get("/api/streetview/imagem", params={"pano": "CAoSLEFGMVFpcE1abc_-123"})
    assert r.status_code == 200
    assert "heading" not in get.chamadas[0]["params"]
    assert r.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize("params", [
    {"pano": "x"},                                         # too short
    {"pano": "abc/../../etc?key=1"},                       # not an id
    {"pano": "CAoSLEFGMVFpcE1abc_-123", "heading": 400},   # out of range
])
def test_imagem_recusa_parametros_invalidos(cli, monkeypatch, params):
    get = _Get()
    monkeypatch.setattr(sv, "_get", get)
    assert cli.get("/api/streetview/imagem", params=params).status_code == 422
    assert get.chamadas == []


def test_imagem_desligada_sem_chave(cli, monkeypatch):
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY")
    monkeypatch.setattr(sv, "_get", _Get())
    assert cli.get("/api/streetview/imagem", params={"pano": "CAoSLEFGMVFpcE1abc_-123"}).status_code == 404


def test_imagem_que_o_google_nao_tem_vira_404(cli, monkeypatch):
    monkeypatch.setattr(sv, "_get", _Get(_Resp(status=404)))
    assert cli.get("/api/streetview/imagem", params={"pano": "CAoSLEFGMVFpcE1abc_-123"}).status_code == 404


def test_limite_diario_de_imagens_corta_o_custo(cli, monkeypatch):
    ok = _Resp(conteudo=b"x", headers={"Content-Type": "image/jpeg"})
    get = _Get(ok, ok, ok)
    monkeypatch.setattr(sv, "_get", get)
    for _ in range(3):
        assert cli.get("/api/streetview/imagem", params={"pano": "CAoSLEFGMVFpcE1abc_-123"}).status_code == 200
    r = cli.get("/api/streetview/imagem", params={"pano": "CAoSLEFGMVFpcE1abc_-123"})
    assert r.status_code == 429
    assert len(get.chamadas) == 3  # the 4th never reached Google


def test_metadado_informa_limite_esgotado(cli, monkeypatch):
    monkeypatch.setattr(sv, "limite", sv.LimiteDiario(0))
    get = _Get()
    monkeypatch.setattr(sv, "_get", get)
    j = cli.get("/api/lots/1/streetview").json()
    assert j["disponivel"] is False and j["motivo"] == "limite"
    assert get.chamadas == []  # no metadata call when no image could be shown anyway


def test_limite_diario_vira_o_dia():
    lim = sv.LimiteDiario(1)
    assert lim.consome(hoje="2026-12-12") is True
    assert lim.consome(hoje="2026-12-12") is False
    assert lim.consome(hoje="2026-12-13") is True
