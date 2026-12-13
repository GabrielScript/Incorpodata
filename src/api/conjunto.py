"""Assemblage ("somar lotes vizinhos", DECISOES 32): 2–4 adjacent lots studied as one site.

Courses on land sourcing call assemblage the main source of good tower sites: three old lots side
by side, one owner each. This module answers two questions for the developer:

- What does the joined site give? The same sheet as one lot (`lots._montar_ficha`) on a row that
  aggregates the lots: areas and LUOS footprint add up, the orla height comes from the lot nearest
  the sea (the tangent line is measured there), alerts are area-weighted, comps sit around the
  union. The lots must touch (≤ 1 m, cadastre slivers) and share one LUOS zone.
- How much goes to each owner? Each lot keeps its own "quanto pagar" alone, and the joined
  site's "quanto pagar" is split by land area (the usual basis of a barter per owner). Who the
  owners are stays out of the app (LGPD, DECISOES 26): the certidão dossier of each lot is the way.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.auth import get_optional_plan
from src.api.db import get_conn
from src.api.lots import PremissasIn, _load_ficha, _montar_ficha, esconde_por_plano
from src.api.proprietarios import oferta_do_lote
from src.api.schemas import LotFicha

router = APIRouter(prefix="/api", tags=["conjunto"])

TOLERANCIA_M = 1.0  # lots this close count as neighbours (gaps and slivers between cadastre polygons)
MIN_LOTES, MAX_LOTES = 2, 4
MAX_VIZINHOS = 12
_NORM = "regexp_replace(upper({}), '[^A-Z0-9]', '', 'g')"


class ConjuntoIn(PremissasIn):
    """The lots to join, plus the user's premises (in the body, never in the URL)."""

    model_config = ConfigDict(extra="forbid")

    ids: list[int] = Field(min_length=MIN_LOTES, max_length=MAX_LOTES)

    @field_validator("ids")
    @classmethod
    def _distintos(cls, ids: list[int]) -> list[int]:
        if len(set(ids)) != len(ids):
            raise ValueError("cada lote entra uma vez só")
        return ids


class LoteDoConjunto(BaseModel):
    id: int
    inscricao: str | None = None          # tells same-street lots apart; the certidão asks for it
    logradouro: str | None = None
    bairro: str | None = None
    area_m2: float | None = None
    sigla: str | None = None
    direto: bool = False                  # verified direct-owner offer on this lot
    residual_sozinho: float | None = None  # this lot's own "quanto pagar"
    parte_area_pct: float                  # share of the joined land (0–1)
    parte_residual: float | None = None    # joined "quanto pagar" × parte_area_pct


class ConjuntoFicha(BaseModel):
    ficha: LotFicha                        # the joined site; id = first lot
    lotes: list[LoteDoConjunto]
    residual_separados: float | None = None  # sum of each lot alone (None if any lot has none)
    ganho_residual: float | None = None      # joined − separados
    nota: str


class Vizinho(BaseModel):
    id: int
    logradouro: str | None = None
    bairro: str | None = None
    area_m2: float | None = None
    sigla: str | None = None
    vago: bool                              # cadastre type TERRITORIAL
    mesma_zona: bool


def _pond(col: str) -> str:
    """Area-weighted mean of a per-lot percentage; NULL when no lot has the measure."""
    return (
        f"CASE WHEN count({col}) = 0 THEN NULL "
        f"ELSE sum(coalesce({col}, 0) * area_geom_m2) / nullif(sum(area_geom_m2), 0) END"
    )


# One row shaped like `_load_ficha`'s, for the union of the lots.
SQL_CONJUNTO = f"""
    WITH sel AS (
      SELECT l.id, l.area_cad_m2, l.area_geom_m2, l.geom,
             lz.sigla, lz.area_projecao_max_m2, lz.area_permeavel_min_m2,
             lr.faixa_orla, lr.em_centro_historico, lr.em_barreira, lr.altura_livre, lr.dist_orla_m,
             la.pct_edificado, la.n_edificacoes, la.pct_agua, la.corta_rio, la.pct_app,
             la.pct_protegida, la.protegida_nome,
             dl.pct_edificacao AS dl_edificacao, dl.pct_pavimento AS dl_pavimento, dl.pct_agua AS dl_agua
      FROM geo.lotes l
      LEFT JOIN geo.lote_zona lz ON lz.lote_id = l.id
      LEFT JOIN geo.lote_restricao lr ON lr.lote_id = l.id
      LEFT JOIN geo.lote_alerta la ON la.lote_id = l.id
      LEFT JOIN geo.lote_cobertura_dl dl ON dl.lote_id = l.id
      WHERE l.id = ANY(:ids)
    ), agg AS (
      SELECT
        count(*) AS n,
        count(DISTINCT {_NORM.format('sigla')}) AS n_zonas,
        bool_or(sigla IS NULL) AS sem_zona,
        string_agg(DISTINCT sigla, ', ') AS siglas,
        ST_NumGeometries(ST_Union(ST_Buffer(geom, :tol))) AS n_partes,
        min(sigla) AS sigla,
        sum(area_cad_m2) AS area_cad_m2,
        sum(area_geom_m2) AS area_geom_m2,
        ST_X(ST_Transform(ST_PointOnSurface(ST_Union(geom)), 4326)) AS lng,
        ST_Y(ST_Transform(ST_PointOnSurface(ST_Union(geom)), 4326)) AS lat,
        sum(area_projecao_max_m2) AS area_projecao_max_m2,
        sum(area_permeavel_min_m2) AS area_permeavel_min_m2,
        (array_agg(faixa_orla ORDER BY dist_orla_m NULLS LAST)
           FILTER (WHERE faixa_orla IS NOT NULL))[1] AS faixa_orla,
        bool_or(em_centro_historico) AS em_centro_historico,
        bool_or(em_barreira) AS em_barreira,
        bool_and(altura_livre) AS altura_livre,
        min(dist_orla_m) FILTER (WHERE faixa_orla IS NOT NULL) AS dist_orla_m,
        {_pond('pct_edificado')} AS pct_edificado,
        sum(n_edificacoes) AS n_edificacoes,
        {_pond('pct_agua')} AS pct_agua,
        bool_or(corta_rio) AS corta_rio,
        {_pond('pct_app')} AS pct_app,
        {_pond('pct_protegida')} AS pct_protegida,
        max(protegida_nome) AS protegida_nome,
        {_pond('dl_edificacao')} AS dl_edificacao,
        {_pond('dl_pavimento')} AS dl_pavimento,
        {_pond('dl_agua')} AS dl_agua
      FROM sel
    )
    SELECT agg.*, p.nome AS nome_zona, p.to_max_pct, p.tap_min_pct,
           p.recuo_frontal_m, p.recuo_lateral, p.recuo_fundo, p.usos_obs
    FROM agg
    LEFT JOIN zoning.parametros p ON {_NORM.format('p.sigla')} = {_NORM.format('agg.sigla')}
"""


def carregar_conjunto(ids: list[int], conn: Connection, corpo: PremissasIn) -> ConjuntoFicha:
    """Joined sheet plus each lot alone. Raises 404/422 with a reason the developer can act on."""
    premissas = corpo.premissas()
    row = conn.execute(text(SQL_CONJUNTO), {"ids": ids, "tol": TOLERANCIA_M / 2}).mappings().one()
    if row["n"] != len(ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Algum dos lotes não foi encontrado.")
    if row["sem_zona"] or row["n_zonas"] != 1:
        raise HTTPException(
            422,
            f"Os lotes precisam estar na mesma zona da LUOS para somar (zonas: {row['siglas'] or 'sem zona'}).",
        )
    if row["n_partes"] != 1:
        raise HTTPException(
            422,
            "Os lotes não são vizinhos: escolha lotes que se tocam, formando um terreno só.",
        )

    sozinhos = [_load_ficha(i, conn, premissas) for i in ids]
    if any(f is None for f in sozinhos):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Algum dos lotes não foi encontrado.")
    ancora = sozinhos[0]
    linha = dict(row) | {
        "id": ancora.id, "inscricao": None, "setor": ancora.setor, "quadra": ancora.quadra, "lote": None,
        "logradouro": ancora.logradouro, "bairro": ancora.bairro, "tipo": ancora.tipo,
    }
    ficha = _montar_ficha(linha, ids, conn, premissas, None)

    area_total = sum(f.area_geom_m2 or 0.0 for f in sozinhos) or 1.0
    total = ficha.residual.residual_total if ficha.residual is not None else None
    lotes = []
    for f in sozinhos:
        parte = (f.area_geom_m2 or 0.0) / area_total
        lotes.append(LoteDoConjunto(
            id=f.id, inscricao=f.inscricao, logradouro=f.logradouro, bairro=f.bairro, area_m2=f.area_geom_m2,
            sigla=f.viability.sigla if f.viability else None,
            direto=oferta_do_lote(conn, f.id) is not None,
            residual_sozinho=f.residual.residual_total if f.residual is not None else None,
            parte_area_pct=parte,
            parte_residual=total * parte if total is not None else None,
        ))
    separados = (
        sum(lt.residual_sozinho for lt in lotes)  # type: ignore[misc]
        if all(lt.residual_sozinho is not None for lt in lotes) else None
    )
    return ConjuntoFicha(
        ficha=ficha,
        lotes=lotes,
        residual_separados=separados,
        ganho_residual=(total - separados) if total is not None and separados is not None else None,
        nota=(
            "Terreno somado: áreas e projeção da LUOS somadas; altura da orla pelo lote mais perto do "
            "mar; alertas ponderados pela área. A parte de cada dono divide o 'quanto pagar' do "
            "conjunto pela área de cada lote. Remembramento depende de aprovação na prefeitura e de "
            "acordo com todos os proprietários. Preliminar."
        ),
    )


@router.post("/lots/conjunto", response_model=ConjuntoFicha)
def post_conjunto(
    corpo: ConjuntoIn,
    plano: str = Depends(get_optional_plan),
    conn: Connection = Depends(get_conn),
) -> ConjuntoFicha:
    """Viability of 2–4 adjacent lots of one LUOS zone as one site, with each owner's share."""
    c = carregar_conjunto(corpo.ids, conn, corpo)
    c.ficha = esconde_por_plano(c.ficha, plano)
    if c.ficha.residual is None:  # plan without the decision outputs: no money per owner either
        for lt in c.lotes:
            lt.residual_sozinho = lt.parte_residual = None
        c.residual_separados = c.ganho_residual = None
    return c


@router.get("/lots/{lot_id}/vizinhos", response_model=list[Vizinho])
def get_vizinhos(lot_id: int = Path(..., ge=1), conn: Connection = Depends(get_conn)) -> list[Vizinho]:
    """Lots touching this one (≤ 1 m), largest first: candidates to join into one site."""
    rows = conn.execute(
        text(
            f"""
            SELECT b.id, b.logradouro, b.bairro, b.area_geom_m2, zb.sigla,
                   b.tipo = 'TERRITORIAL' AS vago,
                   coalesce({_NORM.format('za.sigla')} = {_NORM.format('zb.sigla')}, false) AS mesma_zona
            FROM geo.lotes a
            LEFT JOIN geo.lote_zona za ON za.lote_id = a.id
            JOIN geo.lotes b ON b.id <> a.id AND ST_DWithin(a.geom, b.geom, :tol)
            LEFT JOIN geo.lote_zona zb ON zb.lote_id = b.id
            WHERE a.id = :id
            ORDER BY b.area_geom_m2 DESC NULLS LAST
            LIMIT :lim
            """
        ),
        {"id": lot_id, "tol": TOLERANCIA_M, "lim": MAX_VIZINHOS},
    ).mappings().all()
    return [
        Vizinho(
            id=r["id"], logradouro=r["logradouro"], bairro=r["bairro"],
            area_m2=float(r["area_geom_m2"]) if r["area_geom_m2"] is not None else None,
            sigla=r["sigla"], vago=bool(r["vago"]), mesma_zona=bool(r["mesma_zona"]),
        )
        for r in rows
    ]
