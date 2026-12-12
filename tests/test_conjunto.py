"""Assemblage ("somar lotes vizinhos", DECISOES 32): viability of 2–4 adjacent lots as one site.

DB tests: INCORPODATA_DB_TESTS=1 on the local copy of prod. They only read; pairs of lots are
found in the data, so they hold after a cadastre refresh.
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

DB = pytest.mark.skipif(os.getenv("INCORPODATA_DB_TESTS") != "1", reason="needs the local copy of prod")

_NORM = "regexp_replace(upper({}), '[^A-Z0-9]', '', 'g')"


@pytest.fixture(scope="module")
def cli():
    from src.api.main import app

    return TestClient(app)


def _par(mesma_zona: bool, vizinhos: bool = True) -> tuple[int, int]:
    """Two vacant lots in an ordinary zone: touching (≤ 1 m) or far apart; same zone or not."""
    from src.api.db import engine

    perto = "ST_DWithin(a.geom, b.geom, 1.0)" if vizinhos else "NOT ST_DWithin(a.geom, b.geom, 200.0)"
    zona = "=" if mesma_zona else "<>"
    sql = f"""
        SELECT a.id, b.id
        FROM geo.lotes a
        JOIN geo.lote_zona za ON za.lote_id = a.id
        JOIN geo.lotes b ON b.id > a.id AND {perto}
        JOIN geo.lote_zona zb ON zb.lote_id = b.id
        WHERE a.tipo = 'TERRITORIAL' AND b.tipo = 'TERRITORIAL'
          AND a.bairro = 'BESSA' AND b.bairro = 'BESSA'
          AND za.area_projecao_max_m2 IS NOT NULL AND zb.area_projecao_max_m2 IS NOT NULL
          AND a.area_geom_m2 BETWEEN 200 AND 2000 AND b.area_geom_m2 BETWEEN 200 AND 2000
          AND {_NORM.format('za.sigla')} {zona} {_NORM.format('zb.sigla')}
        LIMIT 1
    """
    with engine().connect() as c:
        row = c.execute(text(sql)).first()
    if row is None:
        pytest.skip("no such pair of lots in the local data")
    return int(row[0]), int(row[1])


def _ficha(cli, lot_id: int) -> dict:
    r = cli.post(f"/api/lots/{lot_id}/ficha", json={})
    assert r.status_code == 200, r.text
    return r.json()


@DB
def test_conjunto_soma_area_e_projecao_e_divide_por_area(cli):
    a, b = _par(mesma_zona=True)
    fa, fb = _ficha(cli, a), _ficha(cli, b)
    r = cli.post("/api/lots/conjunto", json={"ids": [a, b]})
    assert r.status_code == 200, r.text
    c = r.json()
    ficha = c["ficha"]
    assert ficha["area_geom_m2"] == pytest.approx(fa["area_geom_m2"] + fb["area_geom_m2"], rel=1e-6)
    assert ficha["viability"]["area_projecao_max_m2"] == pytest.approx(
        fa["viability"]["area_projecao_max_m2"] + fb["viability"]["area_projecao_max_m2"], rel=1e-6
    )
    assert [lote["id"] for lote in c["lotes"]] == [a, b]
    assert sum(lote["parte_area_pct"] for lote in c["lotes"]) == pytest.approx(1.0)
    if ficha["residual"] is not None:
        total = ficha["residual"]["residual_total"]
        assert sum(lote["parte_residual"] for lote in c["lotes"]) == pytest.approx(total, rel=1e-6)
        assert c["lotes"][0]["parte_residual"] == pytest.approx(total * c["lotes"][0]["parte_area_pct"])
    # each lot's own "quanto pagar" comes along, for the talk with each owner
    assert c["lotes"][0]["residual_sozinho"] == pytest.approx((fa["residual"] or {}).get("residual_total"))


@DB
def test_conjunto_usa_a_altura_do_lote_mais_perto_do_mar(cli):
    from src.api.db import engine

    with engine().connect() as c:
        row = c.execute(text(
            """
            SELECT a.id, b.id, least(ra.dist_orla_m, rb.dist_orla_m)
            FROM geo.lotes a
            JOIN geo.lote_restricao ra ON ra.lote_id = a.id AND ra.faixa_orla IS NOT NULL
            JOIN geo.lote_zona za ON za.lote_id = a.id
            JOIN geo.lotes b ON b.id > a.id AND ST_DWithin(a.geom, b.geom, 1.0)
            JOIN geo.lote_restricao rb ON rb.lote_id = b.id AND rb.faixa_orla IS NOT NULL
            JOIN geo.lote_zona zb ON zb.lote_id = b.id
            WHERE abs(ra.dist_orla_m - rb.dist_orla_m) > 5
              AND NOT coalesce(ra.em_centro_historico, false) AND NOT coalesce(rb.em_centro_historico, false)
              AND NOT coalesce(ra.em_barreira, false) AND NOT coalesce(rb.em_barreira, false)
              AND regexp_replace(upper(za.sigla), '[^A-Z0-9]', '', 'g')
                = regexp_replace(upper(zb.sigla), '[^A-Z0-9]', '', 'g')
            LIMIT 1
            """
        )).first()
    if row is None:
        pytest.skip("no adjacent orla pair at different distances")
    r = cli.post("/api/lots/conjunto", json={"ids": [int(row[0]), int(row[1])]})
    assert r.status_code == 200, r.text
    assert r.json()["ficha"]["restricao"]["dist_orla_m"] == pytest.approx(float(row[2]), abs=0.01)


@DB
def test_conjunto_recusa_lotes_que_nao_se_tocam(cli):
    a, b = _par(mesma_zona=True, vizinhos=False)
    r = cli.post("/api/lots/conjunto", json={"ids": [a, b]})
    assert r.status_code == 422
    assert "vizinh" in r.json()["detail"]


@DB
def test_conjunto_recusa_zonas_diferentes(cli):
    a, b = _par(mesma_zona=False)
    r = cli.post("/api/lots/conjunto", json={"ids": [a, b]})
    assert r.status_code == 422
    assert "zona" in r.json()["detail"]


@DB
def test_conjunto_pede_de_2_a_4_lotes_distintos(cli):
    assert cli.post("/api/lots/conjunto", json={"ids": [1]}).status_code == 422
    assert cli.post("/api/lots/conjunto", json={"ids": [1, 2, 3, 4, 5]}).status_code == 422
    assert cli.post("/api/lots/conjunto", json={"ids": [7, 7]}).status_code == 422


@DB
def test_vizinhos_lista_os_lotes_colados(cli):
    a, b = _par(mesma_zona=True)
    r = cli.get(f"/api/lots/{a}/vizinhos")
    assert r.status_code == 200, r.text
    viz = {v["id"]: v for v in r.json()}
    assert b in viz and a not in viz
    assert viz[b]["mesma_zona"] is True


@DB
def test_ficha_de_um_lote_continua_igual(cli):
    """The refactor shares the sheet code with the assemblage: one lot keeps its numbers."""
    a, _ = _par(mesma_zona=True)
    f = _ficha(cli, a)
    assert f["id"] == a and f["viability"] is not None
