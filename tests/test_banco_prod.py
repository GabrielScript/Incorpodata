"""`--prod` / `--destino-prod` must reach Neon even when DATABASE_URL points at the local copy.

Regression (2026-12-12): `engine_producao()` returns DATABASE_URL when it is set, so
`lote_score --destino-prod` run as documented (DATABASE_URL = local copy) wrote to the local copy.
"""
from __future__ import annotations

from src.scrapers.portais import banco

NEON = "postgresql://u:p@ep-exemplo.neon.tech/neondb"
LOCAL = "postgresql://terraiq:terraiq@localhost:5432/incorpodata_prod"


def test_engine_neon_ignora_o_database_url_local(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", LOCAL)
    monkeypatch.setattr(banco, "_database_url_do_cloud_run", lambda: NEON)
    eng = banco.engine_neon()
    assert eng.url.host == "ep-exemplo.neon.tech"


def test_lote_score_destino_prod_usa_o_neon(monkeypatch):
    from src.ingest import lote_score

    monkeypatch.setenv("DATABASE_URL", LOCAL)
    monkeypatch.setattr(banco, "_database_url_do_cloud_run", lambda: NEON)
    usados: dict = {}
    monkeypatch.setattr(lote_score, "construir", lambda o, d, limite=None: usados.update(o=o, d=d) or 0)
    lote_score.main(["--destino-prod"])
    assert usados["o"].url.host == "localhost"
    assert usados["d"].url.host == "ep-exemplo.neon.tech"


def test_contas_prod_usa_o_neon(monkeypatch):
    from src.ingest import contas

    monkeypatch.setenv("DATABASE_URL", LOCAL)
    monkeypatch.setattr(banco, "_database_url_do_cloud_run", lambda: NEON)
    assert contas.engine_para(True).url.host == "ep-exemplo.neon.tech"
    assert contas.engine_para(False).url.host == "localhost"
