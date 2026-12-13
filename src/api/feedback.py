"""Feedback tab (DECISOES 29): any logged-in account (incorporadora or owner) sends a short
message; Gabriel reads them with `python -m src.ingest.feedback`. The path is outside the
gate (owners use it too) and checks the session itself.
"""
from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api import access
from src.api.contas import conta_da_requisicao
from src.api.db import get_conn

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/feedback", tags=["feedback"])

MAX_POR_HORA = 10
freio_feedback = access._Freio(MAX_POR_HORA, 3600.0)

Tipo = Literal["sugestao", "problema", "elogio", "outro"]


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: Tipo
    mensagem: str = Field(max_length=2000)
    # Which screen it came from (frontend view id), for context. Never a URL.
    pagina: str | None = Field(None, max_length=40, pattern=r"^[a-z0-9_-]*$")

    @field_validator("mensagem")
    @classmethod
    def _nao_vazia(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("escreva sua mensagem")
        return v


class FeedbackRecebido(BaseModel):
    id: int


@router.post("", status_code=status.HTTP_201_CREATED, response_model=FeedbackRecebido)
def enviar(corpo: FeedbackIn, request: Request, conn: Connection = Depends(get_conn)) -> FeedbackRecebido:
    conta = conta_da_requisicao(request)
    if conta is None and access.trava_ativa():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Entre com sua conta para enviar.")
    chave = f"conta:{conta.id}" if conta else f"ip:{access._ip_cliente(request)}"
    if freio_feedback.bloqueado(chave):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas mensagens em pouco tempo. Tente mais tarde.")
    freio_feedback.falhou(chave)  # every message counts toward the hourly cap
    novo = conn.execute(
        text(
            "INSERT INTO app.feedback (conta_id, tipo, mensagem, pagina) "
            "VALUES (:c, :t, :m, :p) RETURNING id"
        ),
        {"c": conta.id if conta else None, "t": corpo.tipo, "m": corpo.mensagem, "p": corpo.pagina or None},
    ).scalar_one()
    conn.commit()
    log.info("feedback id=%s tipo=%s", novo, corpo.tipo)  # never the message itself
    return FeedbackRecebido(id=novo)
