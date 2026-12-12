"""Prepare Neon for the 2026-12-12 deploy (DECISOES 29/32). Run from the repo root.

    python deploy/prep_neon_20261212.py estado   # what exists in Neon now (read only)
    python deploy/prep_neon_20261212.py migrar   # 3 additive migrations, one transaction each
    python deploy/prep_neon_20261212.py scores   # copy geo.lote_score local -> Neon (one transaction)
    python deploy/prep_neon_20261212.py contas   # list accounts in Neon (read only)

The Neon URL is read from Cloud Run in memory (src.scrapers.portais.banco.engine_neon); the local
copy comes from DATABASE_URL. Nothing secret is printed.
"""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path.cwd()))
from src.scrapers.portais.banco import engine_neon  # noqa: E402

MIGRACOES = ["20261212_contas", "20261212_lote_score", "20261212_feedback"]


def estado(neon) -> None:
    with neon.connect() as c:
        cols = c.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='app' AND table_name='users' ORDER BY ordinal_position"
        )).scalars().all()
        print("app.users:", ", ".join(cols))
        for t in ("geo.lote_score", "app.feedback"):
            existe = c.execute(text("SELECT to_regclass(:t)"), {"t": t}).scalar()
            n = c.execute(text(f"SELECT count(*) FROM {t}")).scalar() if existe else None
            print(f"{t}: {'existe, ' + str(n) + ' linhas' if existe else 'não existe'}")
        print("usuarios:", c.execute(text("SELECT count(*) FROM app.users")).scalar())


def migrar(neon) -> None:
    for nome in MIGRACOES:
        sql = Path(f"sql/migrations/{nome}.up.sql").read_text(encoding="utf-8")
        with neon.begin() as c:
            c.exec_driver_sql(sql)
        print(f"{nome}: aplicada")


def scores(neon) -> None:
    from src.db.database import get_engine
    from src.ingest.lote_score import _COLUNAS, gravar

    with get_engine().connect() as local:
        linhas = [dict(r) for r in local.execute(
            text(f"SELECT {', '.join(_COLUNAS)} FROM geo.lote_score")
        ).mappings()]
    print(f"local: {len(linhas)} linhas")
    gravar(neon, linhas)
    with neon.connect() as c:
        print("neon:", c.execute(text("SELECT count(*) FROM geo.lote_score")).scalar(), "linhas")


def contas(neon) -> None:
    with neon.connect() as c:
        for r in c.execute(text(
            "SELECT id, tipo, status, coalesce(empresa, nome) AS quem, criado_em FROM app.users ORDER BY id"
        )).mappings():
            print(f"#{r['id']} {r['tipo']} {r['status']} · {r['quem']} · {r['criado_em']:%d/%m/%Y}")


if __name__ == "__main__":
    acao = sys.argv[1]
    {"estado": estado, "migrar": migrar, "scores": scores, "contas": contas}[acao](engine_neon())
