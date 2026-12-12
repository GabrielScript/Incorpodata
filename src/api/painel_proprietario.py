"""Owner panel (DECISOES 29): the owner's own offers, their status and a free technical sheet
of each verified lot. The other incentive is the "proprietário direto verificado" badge.

Incentives without hurting the paying developers: the technical sheet shows what the zoning
allows (zone, ground coverage, projection, setbacks, height rule) and never a price, a residual
or a VGV. Only the account that sent an offer sees it.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.contas import ContaSessao, exige_proprietario
from src.api.db import get_conn
from src.api.lots import _load_ficha

router = APIRouter(prefix="/api/painel-proprietario", tags=["proprietarios"])


class FichaTecnica(BaseModel):
    """What can be built on the lot. Deliberately no price fields."""

    logradouro: str | None = None
    bairro: str | None = None
    area_m2: float | None = None
    sigla: str | None = None
    nome_zona: str | None = None
    to_max_pct: float | None = None
    area_projecao_max_m2: float | None = None
    area_permeavel_min_m2: float | None = None
    recuo_frontal_m: float | None = None
    recuo_lateral: str | None = None
    recuo_fundo: str | None = None
    usos: str | None = None
    altura: str
    pavimentos_max: int | None = None
    alertas: list[str] = []


class OfertaPainel(BaseModel):
    id: int
    criado_em: datetime
    pedido: str
    status: str
    endereco: str
    bairro: str | None = None
    lote_id: int | None = None
    ficha_tecnica: FichaTecnica | None = None


class Painel(BaseModel):
    nome: str | None
    # The owner's own contact, to prefill a new offer. Only ever returned to that owner.
    email: str | None = None
    telefone: str | None = None
    ofertas: list[OfertaPainel]


def ficha_tecnica(conn: Connection, lote_id: int) -> FichaTecnica | None:
    ficha = _load_ficha(lote_id, conn)
    if ficha is None:
        return None
    v = ficha.viability
    return FichaTecnica(
        logradouro=ficha.logradouro,
        bairro=ficha.bairro,
        area_m2=ficha.area_geom_m2,
        sigla=v.sigla if v else None,
        nome_zona=v.nome_zona if v else None,
        to_max_pct=v.to_max_pct if v else None,
        area_projecao_max_m2=v.area_projecao_max_m2 if v else None,
        area_permeavel_min_m2=v.area_permeavel_min_m2 if v else None,
        recuo_frontal_m=v.recuo_frontal_m if v else None,
        recuo_lateral=v.recuo_lateral if v else None,
        recuo_fundo=v.recuo_fundo if v else None,
        usos=v.usos_obs if v else None,
        altura=ficha.restricao.altura_label,
        pavimentos_max=ficha.restricao.pavimentos_max,
        alertas=ficha.alertas,
    )


@router.get("", response_model=Painel)
def painel(conta: ContaSessao = Depends(exige_proprietario), conn: Connection = Depends(get_conn)) -> Painel:
    rows = conn.execute(
        text(
            """
            SELECT id, criado_em, pedido, status, endereco, bairro, lote_id
            FROM market.oferta_proprietario
            WHERE conta_id = :c
            ORDER BY criado_em DESC
            """
        ),
        {"c": conta.id},
    ).mappings().all()
    ofertas = [
        OfertaPainel(
            **r,
            ficha_tecnica=(
                ficha_tecnica(conn, r["lote_id"])
                if r["status"] == "verificado" and r["lote_id"] is not None else None
            ),
        )
        for r in rows
    ]
    contato = conn.execute(
        text("SELECT email, telefone FROM app.users WHERE id = :c"), {"c": conta.id}
    ).mappings().first()
    return Painel(
        nome=conta.nome,
        email=contato["email"] if contato else None,
        telefone=contato["telefone"] if contato else None,
        ofertas=ofertas,
    )
