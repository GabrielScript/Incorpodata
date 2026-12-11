"""Review owner offers sent through /proprietario (Gabriel's desk; no admin screen yet).

Nothing an owner sends is shown in the app until it is verified here. Before verifying, check
that the person is the owner (IPTU bill in their name, or the certidão de matrícula) and that
`lote_id` points to the right lot (the form matches it by the 9-digit cartographic code).

    python -m src.ingest.ofertas_proprietario --listar              # pending ones
    python -m src.ingest.ofertas_proprietario --listar --todas
    python -m src.ingest.ofertas_proprietario --verificar 12 [--lote 187001] [--nota "IPTU ok"]
    python -m src.ingest.ofertas_proprietario --recusar 12 --nota "não é o dono"
    python -m src.ingest.ofertas_proprietario --retirar 12          # owner asked to withdraw
    python -m src.ingest.ofertas_proprietario --apagar 12           # LGPD erasure request

Add `--prod` to run against production (DATABASE_URL read from Cloud Run, in memory).
A "retirar" request arrives as its own row: retire the owner's live offer, then that row.

Every run first erases offers refused or withdrawn more than PRAZO_APAGAR_DIAS days ago: the
consent notice promises they are deleted within 30 days. Run it at least once a month.
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

PRAZO_APAGAR_DIAS = 30

_COLUNAS = (
    "id, criado_em, pedido, status, relacao, nome, telefone, email, endereco, bairro, "
    "inscricao_informada, lote_id, area_m2, preco_pedido, mensagem"
)


def _engine(prod: bool) -> Engine:
    if prod:
        from src.scrapers.portais.banco import engine_producao

        return engine_producao()
    from src.db.database import get_engine

    return get_engine()


def listar(conn: Connection, todas: bool) -> list[dict]:
    where = "" if todas else "WHERE status = 'pendente'"
    rows = conn.execute(
        text(f"SELECT {_COLUNAS} FROM market.oferta_proprietario {where} ORDER BY id")
    ).mappings().all()
    return [dict(r) for r in rows]


def mudar_status(
    conn: Connection, oferta_id: int, status: str, nota: str | None, lote_id: int | None = None
) -> bool:
    """Set the status (and optionally the lot). False when the offer does not exist."""
    if lote_id is not None:
        existe = conn.execute(text("SELECT 1 FROM geo.lotes WHERE id = :l"), {"l": lote_id}).first()
        if existe is None:
            raise SystemExit(f"lote {lote_id} não existe em geo.lotes")
    res = conn.execute(
        text(
            """
            UPDATE market.oferta_proprietario
            SET status = :status, status_em = now(),
                lote_id = COALESCE(:lote_id, lote_id),
                nota_interna = COALESCE(:nota, nota_interna)
            WHERE id = :id
            """
        ),
        {"status": status, "nota": nota, "lote_id": lote_id, "id": oferta_id},
    )
    return res.rowcount == 1


def expurgar(conn: Connection, dias: int = PRAZO_APAGAR_DIAS) -> int:
    """Delete offers refused or withdrawn more than `dias` days ago; returns how many."""
    res = conn.execute(
        text(
            """
            DELETE FROM market.oferta_proprietario
            WHERE status IN ('recusado', 'retirado')
              AND status_em < now() - make_interval(days => :dias)
            """
        ),
        {"dias": dias},
    )
    return res.rowcount


def apagar(conn: Connection, oferta_id: int) -> bool:
    res = conn.execute(text("DELETE FROM market.oferta_proprietario WHERE id = :id"), {"id": oferta_id})
    return res.rowcount == 1


def _imprime(rows: list[dict]) -> None:
    if not rows:
        print("nenhuma oferta")
        return
    for r in rows:
        contato = " / ".join(x for x in (r["telefone"], r["email"]) if x)
        preco = (
            f"R$ {r['preco_pedido']:,.0f}".replace(",", ".")
            if r["preco_pedido"] is not None
            else "sem preço"
        )
        print(
            f"#{r['id']} [{r['status']}] {r['pedido']} · {r['criado_em']:%d/%m/%Y %H:%M} · "
            f"{r['relacao']} {r['nome']} · {contato}\n"
            f"    {r['endereco']} · {r['bairro'] or '—'} · código {r['inscricao_informada'] or '—'} "
            f"→ lote {r['lote_id'] or 'NÃO ENCONTRADO'} · {preco}"
            + (f"\n    \"{r['mensagem']}\"" if r["mensagem"] else "")
        )


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    acao = ap.add_mutually_exclusive_group(required=True)
    acao.add_argument("--listar", action="store_true")
    acao.add_argument("--verificar", type=int, metavar="ID")
    acao.add_argument("--recusar", type=int, metavar="ID")
    acao.add_argument("--retirar", type=int, metavar="ID")
    acao.add_argument("--apagar", type=int, metavar="ID")
    ap.add_argument("--todas", action="store_true", help="com --listar: todas, não só pendentes")
    ap.add_argument("--lote", type=int, help="com --verificar: liga a oferta a este geo.lotes.id")
    ap.add_argument("--nota", help="nota interna (como verificou, por que recusou)")
    ap.add_argument("--prod", action="store_true", help="banco de produção (Neon)")
    args = ap.parse_args(argv)
    # Windows consoles and pipes default to cp1252, which cannot print "→" or "·".
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    with _engine(args.prod).begin() as conn:
        apagadas = expurgar(conn)
        if apagadas:
            print(f"{apagadas} oferta(s) recusada(s)/retirada(s) há mais de {PRAZO_APAGAR_DIAS} dias apagada(s)")
        if args.listar:
            _imprime(listar(conn, args.todas))
            return 0
        if args.apagar is not None:
            ok = apagar(conn, args.apagar)
        else:
            oferta_id, status = next(
                (v, s)
                for v, s in (
                    (args.verificar, "verificado"),
                    (args.recusar, "recusado"),
                    (args.retirar, "retirado"),
                )
                if v is not None
            )
            if status == "verificado":
                row = conn.execute(
                    text("SELECT pedido, lote_id FROM market.oferta_proprietario WHERE id = :id"),
                    {"id": oferta_id},
                ).first()
                if row is not None and row.pedido == "retirar":
                    raise SystemExit("pedido de retirada não se verifica: use --retirar")
                if row is not None and row.lote_id is None and args.lote is None:
                    raise SystemExit("oferta sem lote: informe --lote <geo.lotes.id>")
            ok = mudar_status(conn, oferta_id, status, args.nota, args.lote)
    print("ok" if ok else "oferta não encontrada")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
