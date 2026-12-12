"""Read the Feedback tab's messages (Gabriel, support).

    python -m src.ingest.feedback                 # unread, oldest first
    python -m src.ingest.feedback --ultimos 20    # last 20, read or not
    python -m src.ingest.feedback --marcar-lido 12 13
    python -m src.ingest.feedback --prod ...      # same, on the production database

`--prod` connects like src/ingest/contas.py (engine_producao); without it, DATABASE_URL.
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import text

from src.ingest.contas import engine_para

_SQL_LISTA = """
SELECT f.id, f.criado_em, f.tipo, f.pagina, f.lido, f.mensagem,
       u.email, u.empresa, u.tipo AS tipo_conta
FROM app.feedback f
LEFT JOIN app.users u ON u.id = f.conta_id
{onde}
ORDER BY f.criado_em {ordem}
LIMIT :n
"""


def _imprime(rows) -> None:
    if not rows:
        print("Nenhuma mensagem.")
        return
    for r in rows:
        quem = r["email"] or "sem conta"
        if r["empresa"]:
            quem += f" ({r['empresa']})"
        marca = " " if r["lido"] else "*"
        print(f"{marca} #{r['id']}  {r['criado_em']:%d/%m/%Y %H:%M}  {r['tipo']}  [{r['pagina'] or '-'}]  {quem}")
        print(f"    {r['mensagem']}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ultimos", type=int, metavar="N", help="last N messages, read or not")
    p.add_argument("--marcar-lido", type=int, nargs="+", metavar="ID")
    p.add_argument("--prod", action="store_true")
    a = p.parse_args(argv)

    with engine_para(a.prod).begin() as c:
        if a.marcar_lido:
            n = c.execute(
                text("UPDATE app.feedback SET lido = true WHERE id = ANY(:ids)"), {"ids": a.marcar_lido}
            ).rowcount
            print(f"{n} marcada(s) como lida(s).")
            return 0
        if a.ultimos:
            sql = _SQL_LISTA.format(onde="", ordem="DESC")
            rows = c.execute(text(sql), {"n": a.ultimos}).mappings().all()
        else:
            sql = _SQL_LISTA.format(onde="WHERE NOT f.lido", ordem="ASC")
            rows = c.execute(text(sql), {"n": 200}).mappings().all()
    _imprime(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
