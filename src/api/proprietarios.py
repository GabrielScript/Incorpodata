"""Owners who offer their land directly ("proprietário direto"), with consent (LGPD).

- `POST /api/proprietarios/ofertas` is PUBLIC (outside the access password): the owner fills the
  form at /proprietario. Anti-abuse: a hidden honeypot field, a per-IP brake and size limits.
  The offer is stored as `pendente`; nothing shows to the app's users until Gabriel verifies it
  (`python -m src.ingest.ofertas_proprietario`), e.g. by checking the IPTU bill or a certidão.
- /lots and the map tiles carry `direto` (lot with a verified offer) and the `so_direto` filter.
- The ficha shows the verified offer (contact the owner consented to share) via `oferta_do_lote`.

Model: classifieds, not brokerage. IncorpoData shows the owner's offer and contact to the
incorporadoras that use it and takes no commission on the sale (brokerage needs a CRECI).
"""
from __future__ import annotations

import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.access import _Freio, _ip_cliente
from src.api.db import get_conn
from src.api.schemas import ProprietarioDireto

router = APIRouter(prefix="/api/proprietarios", tags=["proprietarios"])

# Version of the consent notice shown on the form (frontend `ProprietarioPage`). Bump both
# together whenever the notice text changes, so each row records what the owner accepted.
CONSENTIMENTO_VERSAO = "v1-2026-12-11"

RELACOES = ("proprietario", "coproprietario", "herdeiro", "procurador")
PEDIDOS = ("ofertar", "retirar")

# At most 5 submissions per IP per hour (per instance). Real owners send one or two.
MAX_ENVIOS = 5
JANELA_ENVIOS_S = 60 * 60
freio_ofertas = _Freio(MAX_ENVIOS, JANELA_ENVIOS_S)

# Cartographic code in geo.lotes.inscricao: 9 digits = setor(2) + quadra(3) + lote(4). The IPTU
# bill may print it with dots and a unit suffix; the first 9 digits identify the lot.
DIGITOS_CODIGO = 9

# A verified offer on the lot (SQL fragment; needs `l` = geo.lotes in the FROM).
DIRETO_SQL = """EXISTS (
    SELECT 1 FROM market.oferta_proprietario o
    WHERE o.lote_id = l.id AND o.status = 'verificado' AND o.pedido = 'ofertar'
)"""


class OfertaIn(BaseModel):
    pedido: str = Field("ofertar", pattern="^(ofertar|retirar)$")
    relacao: str = Field(pattern="^(proprietario|coproprietario|herdeiro|procurador)$")
    nome: str = Field(min_length=3, max_length=120)
    telefone: str | None = Field(None, max_length=30)
    email: EmailStr | None = None
    endereco: str = Field(min_length=5, max_length=200)
    bairro: str | None = Field(None, max_length=80)
    inscricao: str | None = Field(None, max_length=40)
    area_m2: float | None = Field(None, gt=0, le=5_000_000)
    preco_pedido: float | None = Field(None, gt=0, le=10_000_000_000)
    mensagem: str | None = Field(None, max_length=1000)
    consentimento: bool
    consentimento_versao: str = Field(max_length=40)
    # Honeypot: hidden on the form; people leave it empty, bots fill it.
    site: str | None = Field(None, max_length=200)

    @field_validator("telefone")
    @classmethod
    def _telefone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        digitos = re.sub(r"\D", "", v)
        if not 10 <= len(digitos) <= 13:
            raise ValueError("telefone com DDD, só números (10 a 13 dígitos)")
        return digitos

    @field_validator("nome", "endereco", "bairro", "inscricao", "mensagem")
    @classmethod
    def _limpa(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = " ".join(v.split())
        return v or None

    @model_validator(mode="after")
    def _regras(self) -> OfertaIn:
        if not self.telefone and not self.email:
            raise ValueError("informe telefone ou e-mail para contato")
        if not self.consentimento:
            raise ValueError("é preciso aceitar o aviso de privacidade")
        if self.consentimento_versao != CONSENTIMENTO_VERSAO:
            raise ValueError("o aviso de privacidade mudou; recarregue a página")
        return self


class OfertaRecebida(BaseModel):
    recebido: bool = True
    lote_encontrado: bool = False


def codigo_lote(inscricao: str | None) -> str | None:
    """First 9 digits of what the owner typed (IPTU bill), or None if there are fewer."""
    if not inscricao:
        return None
    digitos = re.sub(r"\D", "", inscricao)
    return digitos[:DIGITOS_CODIGO] if len(digitos) >= DIGITOS_CODIGO else None


def lote_pelo_codigo(conn: Connection, codigo: str | None) -> int | None:
    """geo.lotes.id with this cartographic code, only when exactly one lot has it."""
    if codigo is None:
        return None
    ids = conn.execute(
        text("SELECT id FROM geo.lotes WHERE inscricao = :c LIMIT 2"), {"c": codigo}
    ).scalars().all()
    return int(ids[0]) if len(ids) == 1 else None


@router.post("/ofertas", response_model=OfertaRecebida, status_code=status.HTTP_201_CREATED)
def receber_oferta(
    body: OfertaIn, request: Request, conn: Connection = Depends(get_conn)
) -> OfertaRecebida:
    ip = _ip_cliente(request)
    if freio_ofertas.bloqueado(ip):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Muitos envios. Tente de novo em uma hora."
        )
    freio_ofertas.falhou(ip)  # every submission counts against the brake
    if body.site:  # honeypot filled: answer like success, store nothing
        return OfertaRecebida()

    lote_id = lote_pelo_codigo(conn, codigo_lote(body.inscricao))
    # Sent while logged in as an owner: linked to the account, so its status shows in the panel.
    from src.api.contas import conta_da_requisicao  # late import: contas imports this module's deps

    conta = conta_da_requisicao(request)
    conta_id = conta.id if conta is not None and conta.tipo == "proprietario" else None
    conn.execute(
        text(
            """
            INSERT INTO market.oferta_proprietario (
                pedido, relacao, nome, telefone, email, endereco, bairro, inscricao_informada,
                lote_id, area_m2, preco_pedido, mensagem, consentimento_versao, consentimento_em,
                conta_id
            ) VALUES (
                :pedido, :relacao, :nome, :telefone, :email, :endereco, :bairro, :inscricao,
                :lote_id, :area_m2, :preco_pedido, :mensagem, :versao, :agora, :conta_id
            )
            """
        ),
        {
            "conta_id": conta_id,
            "pedido": body.pedido,
            "relacao": body.relacao,
            "nome": body.nome,
            "telefone": body.telefone,
            "email": str(body.email) if body.email else None,
            "endereco": body.endereco,
            "bairro": body.bairro,
            "inscricao": body.inscricao,
            "lote_id": lote_id,
            "area_m2": body.area_m2,
            "preco_pedido": body.preco_pedido,
            "mensagem": body.mensagem,
            "versao": body.consentimento_versao,
            "agora": datetime.now(UTC),
        },
    )
    conn.commit()
    return OfertaRecebida(lote_encontrado=lote_id is not None)


def oferta_do_lote(conn: Connection, lote_id: int) -> ProprietarioDireto | None:
    """Most recent verified offer for the lot, or None."""
    row = conn.execute(
        text(
            """
            SELECT relacao, nome, telefone, email, preco_pedido, area_m2, mensagem,
                   COALESCE(status_em, criado_em) AS desde
            FROM market.oferta_proprietario
            WHERE lote_id = :id AND status = 'verificado' AND pedido = 'ofertar'
            ORDER BY COALESCE(status_em, criado_em) DESC
            LIMIT 1
            """
        ),
        {"id": lote_id},
    ).mappings().first()
    if row is None:
        return None
    return ProprietarioDireto(
        relacao=row["relacao"],
        nome=row["nome"],
        telefone=row["telefone"],
        email=row["email"],
        preco_pedido=float(row["preco_pedido"]) if row["preco_pedido"] is not None else None,
        area_m2=float(row["area_m2"]) if row["area_m2"] is not None else None,
        mensagem=row["mensagem"],
        desde=row["desde"],
    )
