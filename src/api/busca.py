"""Prompt-first search: POST /api/busca → top lots by the developer's criteria (DECISOES 29).

The prompt (≤ 500 chars) goes to DeepSeek only as masked text and is never logged; the ranking
is deterministic SQL over geo.lote_score (src/busca/ranking.py). Behind the access gate: an
approved incorporadora account or the shared password. 30 searches per account (or per IP for a
shared-password guest) per hour, per instance: it caps the DeepSeek bill.
"""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.access import _Freio, _ip_cliente
from src.api.auth import get_optional_plan
from src.api.contas import ContaSessao, exige_incorporadora
from src.api.db import get_conn
from src.api.plans import limits_for
from src.api.viability import Premissas
from src.busca.criterios import Criterios, CriteriosManuais, mesclar, resumo
from src.busca.llm import interpretar
from src.busca.ranking import LoteRanqueado, ranquear
from src.busca.texto import reais

router = APIRouter(prefix="/api/busca", tags=["busca"])

MAX_BUSCAS_HORA = 30
freio_busca = _Freio(MAX_BUSCAS_HORA, 60 * 60)
PROMPT_MAX = 500
BAIRROS_CACHE_S = 3600.0

_bairros: tuple[float, list[str]] | None = None
_bairros_lock = threading.Lock()


def limpa_cache_bairros() -> None:
    global _bairros
    with _bairros_lock:
        _bairros = None


def bairros_do_ranking(conn: Connection) -> list[str]:
    """Bairros present in geo.lote_score (sorted), cached for an hour: it is part of the LLM's
    constant system prompt, so it must not change between calls."""
    global _bairros
    with _bairros_lock:
        if _bairros and _bairros[0] > time.monotonic():
            return _bairros[1]
    nomes = conn.execute(
        text("SELECT DISTINCT bairro FROM geo.lote_score WHERE bairro IS NOT NULL ORDER BY bairro")
    ).scalars().all()
    with _bairros_lock:
        _bairros = (time.monotonic() + BAIRROS_CACHE_S, list(nomes))
    return list(nomes)


class BuscaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str | None = Field(None, max_length=PROMPT_MAX)
    filtros: CriteriosManuais | None = None
    limite: int = Field(10, ge=1, le=20)


class ResultadoBusca(BaseModel):
    entendi: str
    fonte: str  # "deepseek" | "regras" | "filtros"
    criterios: Criterios
    total: int
    resultados: list[LoteRanqueado]
    premissas: str


def _chave_limite(conta: ContaSessao | None, request: Request) -> str:
    return f"conta:{conta.id}" if conta is not None else f"ip:{_ip_cliente(request)}"


@router.get("/bairros")
def listar_bairros(conn: Connection = Depends(get_conn)) -> list[str]:
    return bairros_do_ranking(conn)


@router.post("", response_model=ResultadoBusca)
def buscar(
    body: BuscaIn,
    request: Request,
    conta: ContaSessao | None = Depends(exige_incorporadora),
    plano: str = Depends(get_optional_plan),
    conn: Connection = Depends(get_conn),
) -> ResultadoBusca:
    # Every result carries VGV and residual: same gate as the lot sheet, dormant until
    # PLANS_ENFORCED is on (ultra-review 2026-12-13).
    if not limits_for(plano).vgv_detalhado:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "busca com VGV e valor residual nos planos pagos")
    prompt = (body.prompt or "").strip()
    sem_filtros = body.filtros is None or body.filtros.vazio()
    if not prompt and sem_filtros:
        raise HTTPException(
            422,
            "Descreva o terreno que você procura ou use os filtros.",
        )
    chave = _chave_limite(conta, request)
    if freio_busca.bloqueado(chave):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Limite de {MAX_BUSCAS_HORA} buscas por hora atingido. Tente de novo mais tarde.",
        )
    freio_busca.falhou(chave)

    bairros = bairros_do_ranking(conn)
    if prompt:
        base, fonte = interpretar(prompt, bairros)
    else:
        base, fonte = Criterios(), "filtros"
    criterios = mesclar(base, body.filtros).saneado(bairros)
    entendi = criterios.entendi if sem_filtros and criterios.entendi else resumo(criterios)
    criterios = criterios.model_copy(update={"entendi": entendi})

    padrao = Premissas()
    total, resultados = ranquear(conn, criterios, body.limite, padrao.margem_alvo)
    return ResultadoBusca(
        entendi=entendi,
        fonte=fonte,
        criterios=criterios,
        total=total,
        resultados=resultados,
        premissas=(
            f"Ranking nas premissas padrão (custo de obra {reais(padrao.custo_obra_m2)}/m², margem "
            f"{padrao.margem_alvo:.0%}). Ajuste as suas na ficha completa do lote."
        ),
    )

