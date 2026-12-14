"""Landbank export to Excel. The landbank itself lives in the browser (localStorage, private to
the company's machine); the browser sends its list and gets back a workbook with each lot's
numbers from geo.lote_score (default premises). Nothing is stored here.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.auth import get_optional_plan
from src.api.db import get_conn
from src.api.planilha import XLSX_MIME, ItemLandbank, build_landbank_xlsx
from src.api.plans import limits_for

router = APIRouter(prefix="/api/landbank", tags=["landbank"])  # beside src/api/landbank.py (server-side landbank of the old accounts)

MAX_ITENS = 2000  # the browser landbank has no cap; one export covers any real portfolio

_NUMEROS = text(
    """
    SELECT lote_id, logradouro, bairro, area_m2, sigla, vgv_total, residual_total,
           terreno_pct_vgv, score_total, dist_orla_m
    FROM geo.lote_score
    WHERE lote_id = ANY(:ids)
    """
)


class LandbankIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    itens: list[ItemLandbank] = Field(min_length=1, max_length=MAX_ITENS)


@router.post("/xlsx")
def exportar(
    corpo: LandbankIn, plano: str = Depends(get_optional_plan), conn: Connection = Depends(get_conn)
) -> Response:
    # Same gate as the lot sheet's money fields: dormant until PLANS_ENFORCED is on.
    if not limits_for(plano).vgv_detalhado:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "exportação com VGV e valor residual nos planos pagos")
    ids = sorted({i.lote_id for i in corpo.itens})
    numeros = {r["lote_id"]: dict(r) for r in conn.execute(_NUMEROS, {"ids": ids}).mappings()}
    return Response(
        content=build_landbank_xlsx(corpo.itens, numeros),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="landbank-incorpodata.xlsx"'},
    )
