"""Review accounts (DECISOES 29): approve incorporadoras after checking the CNPJ, block, log out.

    python -m src.ingest.contas --listar [--status pendente]
    python -m src.ingest.contas --aprovar ID       # pendente → ativo (check the CNPJ first)
    python -m src.ingest.contas --bloquear ID      # ends every session at once
    python -m src.ingest.contas --reativar ID     # incorporadora back to 'pendente'; landowner 'ativo'
    python -m src.ingest.contas --sair-de-todos ID # ends every session, keeps the account
    python -m src.ingest.contas --nova-senha ID    # support: set a new password (typed twice,
                                                   # never echoed) and end every session

Add `--prod` to run against production (DATABASE_URL read from Cloud Run, in memory). Sessions
of a blocked account end within 60 s (the API's account cache).
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine


def engine_para(prod: bool) -> Engine:
    if prod:
        from src.scrapers.portais.banco import engine_neon

        return engine_neon()
    from src.db.database import get_engine

    return get_engine()


def _formata_cnpj(c: str | None) -> str:
    if not c or len(c) != 14:
        return c or "—"
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


def listar(conn: Connection, status: str | None) -> None:
    rows = conn.execute(
        text(
            "SELECT id, tipo, status, nome, email, empresa, cnpj, telefone, criado_em "
            "FROM app.users WHERE (:s IS NULL OR status = :s) ORDER BY criado_em DESC"
        ),
        {"s": status},
    ).mappings().all()
    if not rows:
        print("nenhuma conta")
    for r in rows:
        empresa = f" · {r['empresa']} · CNPJ {_formata_cnpj(r['cnpj'])}" if r["tipo"] == "incorporadora" else ""
        print(
            f"#{r['id']} [{r['status']}] {r['tipo']} · {r['nome']} <{r['email']}> · tel {r['telefone'] or '—'}"
            f"{empresa} · {r['criado_em']:%d/%m/%Y %H:%M}"
        )


def _muda(conn: Connection, conta_id: int, sql: str, extra: dict | None = None) -> None:
    n = conn.execute(text(sql), {"i": conta_id} | (extra or {})).rowcount
    if n != 1:
        raise SystemExit(f"conta #{conta_id} não encontrada")


def reativar(conn: Connection, conta_id: int) -> str:
    """Unblock an account. An incorporadora goes back to 'pendente' (the block does not remember
    whether its CNPJ had been approved, so only --aprovar opens the app); a landowner goes back
    to 'ativo'. Accounts that are not blocked are left as they are."""
    row = conn.execute(
        text(
            "UPDATE app.users SET status = CASE WHEN tipo = 'incorporadora' THEN 'pendente' "
            "ELSE 'ativo' END, ativo = true WHERE id = :i AND status = 'bloqueado' RETURNING status"
        ),
        {"i": conta_id},
    ).first()
    if row is None:
        if conn.execute(text("SELECT 1 FROM app.users WHERE id = :i"), {"i": conta_id}).first() is None:
            raise SystemExit(f"conta #{conta_id} não encontrada")
        return "não estava bloqueada; nada mudou"
    if row[0] == "pendente":
        return "desbloqueada como pendente; para abrir o app, confira o CNPJ e rode --aprovar"
    return "reativada"


def nova_senha(conn: Connection, conta_id: int) -> None:
    """Support resets a password: same rules and hash as sign-up; every open session ends."""
    from src.api import security
    from src.api.contas import problema_senha

    email = conn.execute(text("SELECT email FROM app.users WHERE id = :i"), {"i": conta_id}).scalar()
    if email is None:
        raise SystemExit(f"conta #{conta_id} não encontrada")
    senha = getpass.getpass("Nova senha: ")
    if getpass.getpass("Repita a senha: ") != senha:
        raise SystemExit("as senhas não conferem; nada mudou")
    if problema := problema_senha(senha, email):
        raise SystemExit(f"{problema}; nada mudou")
    _muda(
        conn, conta_id,
        "UPDATE app.users SET senha_hash = :h, sessao_versao = sessao_versao + 1 WHERE id = :i",
        {"h": security.hash_senha(senha)},
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--listar", action="store_true")
    g.add_argument("--aprovar", type=int, metavar="ID")
    g.add_argument("--bloquear", type=int, metavar="ID")
    g.add_argument("--reativar", type=int, metavar="ID")
    g.add_argument("--sair-de-todos", type=int, metavar="ID")
    g.add_argument("--nova-senha", type=int, metavar="ID")
    ap.add_argument("--status", choices=("pendente", "ativo", "bloqueado"))
    ap.add_argument("--prod", action="store_true", help="banco de produção (Neon)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    with engine_para(args.prod).begin() as conn:
        if args.listar:
            listar(conn, args.status)
        elif args.aprovar is not None:
            _muda(conn, args.aprovar, "UPDATE app.users SET status = 'ativo', ativo = true WHERE id = :i")
            print(f"conta #{args.aprovar} aprovada")
        elif args.bloquear is not None:
            _muda(
                conn, args.bloquear,
                "UPDATE app.users SET status = 'bloqueado', sessao_versao = sessao_versao + 1 WHERE id = :i",
            )
            print(f"conta #{args.bloquear} bloqueada (sessões encerradas)")
        elif args.reativar is not None:
            print(f"conta #{args.reativar}: {reativar(conn, args.reativar)}")
        elif args.nova_senha is not None:
            nova_senha(conn, args.nova_senha)
            print(f"conta #{args.nova_senha}: senha trocada (sessões encerradas)")
        else:
            _muda(conn, args.sair_de_todos, "UPDATE app.users SET sessao_versao = sessao_versao + 1 WHERE id = :i")
            print(f"conta #{args.sair_de_todos}: todas as sessões encerradas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
