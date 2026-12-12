"""Landbank export to Excel. The landbank itself lives in the browser (localStorage, private to
the company's machine); the browser sends its list and gets back a workbook with each lot's
numbers from geo.lote_score (default premises). Nothing is stored here.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.db import get_conn
from src.api.planilha import XLSX_MIME, ItemLandbank, build_landbank_xlsx

router = APIRouter(prefix="/api/landbank", tags=["landbank"])  # beside src/api/landbank.py (server-side landbank of the old accounts)

MAX_ITENS = 500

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
def exportar(corpo: LandbankIn, conn: Connection = Depends(get_conn)) -> Response:
    ids = sorted({i.lote_id for i in corpo.itens})
    numeros = {r["lote_id"]: dict(r) for r in conn.execute(_NUMEROS, {"ids": ids}).mappings()}
    return Response(
        content=build_landbank_xlsx(corpo.itens, numeros),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="landbank-incorpodata.xlsx"'},
    )
