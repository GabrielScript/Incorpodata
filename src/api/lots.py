"""Rotas de lotes: GeoJSON para o mapa + ficha de viabilidade por lote."""
from __future__ import annotations

import json
import os
from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.auth import get_current_plan, get_optional_plan
from src.api.db import get_conn
from src.api.pdf import build_ficha_pdf
from src.api.planilha import XLSX_MIME, build_ficha_xlsx
from src.api.proprietarios import DIRETO_SQL, oferta_do_lote
from src.db.database import INTERNAL_SRID
from src.api.plans import limits_for
from src.api.fluxo import (
    VSO_MERCADO_JP,
    VSO_MERCADO_REF,
    FluxoPremissas,
    meses_para_vender,
    simular_fluxo,
)
from src.api.schemas import (
    VGV,
    Fluxo,
    Listing,
    MesFluxoOut,
    LotFicha,
    Oportunidade,
    Residual,
    Restricao,
    Score,
    Viability,
)
from src.api.viability import (
    ALERTA_AGUA_PCT,
    ALERTA_APP_PCT,
    ALERTA_DL_AGUA_PCT,
    ALERTA_DL_CONSTRUIDO_PCT,
    ALERTA_EDIFICADO_PCT,
    ALERTA_PROTEGIDA_PCT,
    AREA_LOTE_SUSPEITA_M2,
    CUB_PB_R8N,
    CUB_PB_R8N_BASE_REF,
    CUB_PB_R8N_REF,
    CUSTO_OBRA_M2_MAX,
    CUSTO_OBRA_M2_MIN,
    EFICIENCIA_MAX,
    EFICIENCIA_MIN,
    MARGEM_ALVO_MAX,
    MARGEM_ALVO_MIN,
    Premissas,
    PrecoStats,
    altura_label,
    altura_max_orla_m,
    aviso_area_grande,
    avisos_alerta,
    avisos_alerta_dl,
    escolher_preco_ref,
    estimar_residual,
    estimar_vgv,
    geometria_suspeita,
    incorpo_score,
    pavimentos_do_lote,
    pavimentos_max,
    residual_para_ranking,
    variacao_cub,
)

router = APIRouter(prefix="/api", tags=["lots"])

# Camada "à venda" (market.anuncios) DESLIGADA por default: sem scraper agendado o anúncio
# envelhece e um lote "à venda" já vendido queima credibilidade. Schema, scraper e casamento
# continuam existindo; religar = ANUNCIOS_ATIVOS=1 quando houver frescor garantido.
ANUNCIOS_ATIVOS = os.getenv("ANUNCIOS_ATIVOS", "0").strip().lower() in {"1", "true", "sim"}

# Teto de lotes por request do mapa. Cobre TODOS os vagos de JP (23.682 em 09/2026, 64 bairros)
# e o maior bairro com construídos (17.744) — "Todos os bairros" mostra a cidade inteira. Só
# "Todos" + construídos (~187 mil) passa do teto: a resposta sai com truncado=true e a UI avisa.
LIMITE_LOTES_MAPA = 30_000

# Raio (m, SRID 31985) p/ a mediana de R$/m² na MICRO-localização do lote. Mediana do bairro
# inteiro mascara variância intra-bairro (frente-mar × fundo); só caímos nela se o raio for ralo.
RAIO_COMPS_M = 800.0

# Ordenações permitidas pelas variáveis que importam na originação de terreno:
# tamanho do lote, o que cabe no térreo, preço e preço/m² (barganha). As chaves são a
# allowlist — o pattern do Query é derivado delas, então nada fora daqui chega ao SQL
# (seguro injetar). `, l.id` no fim = desempate estável (lista não "pula" ao reordenar).
_ORDER = {
    "none": "l.id",
    "area_desc": "l.area_geom_m2 DESC NULLS LAST, l.id",
    "area_asc": "l.area_geom_m2 ASC NULLS LAST, l.id",
    "proj_desc": "lz.area_projecao_max_m2 DESC NULLS LAST, l.id",
    "proj_asc": "lz.area_projecao_max_m2 ASC NULLS LAST, l.id",
    "preco_asc": "al.preco ASC NULLS LAST, l.id",
    "preco_desc": "al.preco DESC NULLS LAST, l.id",
    "preco_m2_asc": "al.preco_m2 ASC NULLS LAST, l.id",
    "preco_m2_desc": "al.preco_m2 DESC NULLS LAST, l.id",
}
_SORT_PATTERN = "^(" + "|".join(_ORDER) + ")$"

# FROM + anúncio casado (só com ANUNCIOS_ATIVOS) + filtros da UI. Fonte única da lista (/lots,
# GeoJSON) e dos tiles do mapa (/tiles/lotes): os dois têm que mostrar exatamente o mesmo recorte.
# Desligado, o LATERAL nem roda (ON false) e o filtro a_venda não devolve nada.
_LOTES_FILTRADOS = """
    FROM geo.lotes l
    LEFT JOIN geo.lote_zona lz ON lz.lote_id = l.id
    LEFT JOIN geo.lote_alerta la ON la.lote_id = l.id
    LEFT JOIN geo.lote_cobertura_dl dl ON dl.lote_id = l.id
    LEFT JOIN LATERAL (
        SELECT a.id AS anuncio_id, a.preco, a.preco_m2
        FROM market.anuncio_lote al2
        JOIN market.anuncios a ON a.id = al2.anuncio_id AND a.ativo
        WHERE al2.lote_id = l.id
        ORDER BY al2.score DESC NULLS LAST
        LIMIT 1
    ) al ON :anuncios_ativos
    WHERE (:bairro = '' OR l.bairro ILIKE :bairro)
      AND (NOT :only_vacant OR l.tipo = 'TERRITORIAL')
      AND (NOT :a_venda OR al.anuncio_id IS NOT NULL)
      AND (:area_min IS NULL OR l.area_geom_m2 >= :area_min)
      AND (:area_max IS NULL OR l.area_geom_m2 <= :area_max)
      AND (NOT :sem_alerta OR NOT {alerta})
      AND (NOT :so_direto OR {direto})
"""

# Lote vago com alerta (precisa de `la` = geo.lote_alerta, `dl` = geo.lote_cobertura_dl e `l` no FROM): sinal de construção,
# de água, de rio, de faixa de preservação, de área protegida (UC de proteção integral ou parque
# municipal; mesma regra de viability.tem_alerta) ou gleba
# (viability.geometria_suspeita).
# No SQL p/ os tiles e o ranking usarem sem trazer as linhas pro Python.
_ALERTA_SQL = """(
    COALESCE(la.pct_edificado, 0) > :alerta_edif_pct
    OR COALESCE(la.pct_agua, 0) > :alerta_agua_pct
    OR COALESCE(la.corta_rio, false)
    OR COALESCE(la.pct_app, 0) > :alerta_app_pct
    OR COALESCE(la.pct_protegida, 0) > :alerta_protegida_pct
    OR COALESCE(l.area_geom_m2, 0) > :area_suspeita
    OR COALESCE(dl.pct_construido, 0) > :alerta_dl_construido_pct
    OR COALESCE(dl.pct_agua, 0) > :alerta_dl_agua_pct
)"""
# `sem_alerta` hides those lots from the list and the map (the default in the UI since 11/12/2026).
_LOTES_FILTRADOS = _LOTES_FILTRADOS.format(alerta=_ALERTA_SQL, direto=DIRETO_SQL)
_ALERTA_PARAMS: dict[str, object] = {
    "alerta_edif_pct": ALERTA_EDIFICADO_PCT,
    "alerta_agua_pct": ALERTA_AGUA_PCT,
    "alerta_app_pct": ALERTA_APP_PCT,
    "alerta_protegida_pct": ALERTA_PROTEGIDA_PCT,
    "area_suspeita": AREA_LOTE_SUSPEITA_M2,
    "alerta_dl_construido_pct": ALERTA_DL_CONSTRUIDO_PCT,
    "alerta_dl_agua_pct": ALERTA_DL_AGUA_PCT,
}

# Tiles vetoriais (MVT) do mapa: sem teto de lotes — a cidade inteira (~187 mil) aparece.
# Abaixo do z13 um tile ≈ a cidade (z12: 112 mil lotes, 1,3 MB gzip, ~2 s): lá o mapa usa o
# GeoJSON da lista. Acima do z16 o MapLibre amplia o z16 (grade 4096 → ~15 cm: sobra p/ lote).
TILE_MIN_ZOOM = 13
TILE_MAX_ZOOM = 16
TILE_CACHE_S = 600  # lote só muda na carga do cadastro; 10 min poupa o Neon no vai-e-vem do mapa


def _filtro_params(
    bairro: str, only_vacant: bool, a_venda: bool, area_min: float | None, area_max: float | None,
    sem_alerta: bool = False,
    so_direto: bool = False,
) -> dict[str, object]:
    """Parâmetros de `_LOTES_FILTRADOS` (filtros da UI + liga-desliga do anúncio) e de `_ALERTA_SQL`."""
    return {
        "bairro": bairro,
        "only_vacant": only_vacant,
        "a_venda": a_venda,
        "area_min": area_min,
        "area_max": area_max,
        "anuncios_ativos": ANUNCIOS_ATIVOS,
        "sem_alerta": sem_alerta,
        "so_direto": so_direto,
        **_ALERTA_PARAMS,
    }


def _f(v: object) -> float | None:
    """Decimal/None -> float/None (Pydantic aceita, JSON serializa)."""
    return float(v) if v is not None else None  # type: ignore[arg-type]


@router.get("/bairros")
def list_bairros(conn: Connection = Depends(get_conn)) -> list[str]:
    rows = conn.execute(
        text("SELECT DISTINCT bairro FROM geo.lotes WHERE bairro IS NOT NULL ORDER BY bairro")
    ).all()
    return [r[0] for r in rows]


@router.get("/lots")
def list_lots(
    bairro: str = Query("", description="filtro de bairro (ILIKE); '' = todos"),
    only_vacant: bool = Query(True, description="só lotes TERRITORIAL (vagos) — alvo do negócio"),
    a_venda: bool = Query(False, description="só lotes com anúncio casado"),
    area_min: float | None = Query(None, ge=0, description="área mínima do lote (m²)"),
    area_max: float | None = Query(None, ge=0, description="área máxima do lote (m²)"),
    sem_alerta: bool = Query(False, description="oculta lote vago com alerta (construção, água, pátio...)"),
    so_direto: bool = Query(False, description="só lotes com oferta verificada do proprietário"),
    sort: str = Query("none", pattern=_SORT_PATTERN, description="ordenação (ver _ORDER)"),
    limit: int = Query(LIMITE_LOTES_MAPA, ge=1, le=LIMITE_LOTES_MAPA),
    conn: Connection = Depends(get_conn),
) -> Response:
    """Lotes como GeoJSON FeatureCollection (geom reprojetada 31985 -> 4326).

    `truncado` (membro extra da FeatureCollection) = o recorte passou de `limit` e veio cortado.
    """
    # ST_AsGeoJSON com 6 casas ≈ 11 cm: sobra p/ lote; as 9 do default são ruído que não comprime.
    sql = f"""
        SELECT l.id, l.logradouro, l.bairro, l.tipo, l.area_geom_m2, lz.sigla,
               lz.area_projecao_max_m2,
               (al.anuncio_id IS NOT NULL) AS a_venda, al.preco, al.preco_m2,
               {_ALERTA_SQL} AS alerta, {DIRETO_SQL} AS direto,
               ST_AsGeoJSON(ST_Transform(l.geom, 4326), 6) AS geojson
        {_LOTES_FILTRADOS}
        ORDER BY {_ORDER[sort]}
        LIMIT :limit
    """
    params = _filtro_params(bairro, only_vacant, a_venda, area_min, area_max, sem_alerta, so_direto)
    # 1 a mais que o teto = sabe se cortou sem um COUNT(*) à parte
    rows = conn.execute(text(sql), params | {"limit": limit + 1}).mappings().all()
    truncado = len(rows) > limit

    # JSON montado à mão: a geometria já sai do PostGIS como texto GeoJSON e entra crua, sem
    # json.loads + jsonable_encoder — p/ a cidade inteira (~24 mil lotes) o caminho padrão do
    # FastAPI é ~10× mais lento e usa ~3× mais memória.
    features = []
    for r in rows[:limit]:
        if not r["geojson"]:
            continue
        props = {
            "id": r["id"],
            "logradouro": r["logradouro"],
            "bairro": r["bairro"],
            "tipo": r["tipo"],
            "area_m2": _f(r["area_geom_m2"]),
            "area_projecao_max_m2": _f(r["area_projecao_max_m2"]),
            "geometria_suspeita": geometria_suspeita(_f(r["area_geom_m2"])),
            "alerta": bool(r["alerta"]),
            "direto": bool(r.get("direto")),
            "sigla": r["sigla"],
            # desligado, o LATERAL não casa nada: a_venda False e preço None por construção
            "a_venda": bool(r["a_venda"]),
            "preco": _f(r["preco"]),
            "preco_m2": _f(r["preco_m2"]),
        }
        features.append(
            f'{{"type":"Feature","id":{int(r["id"])},"geometry":{r["geojson"]},'
            f'"properties":{json.dumps(props, ensure_ascii=False)}}}'
        )
    body = (
        f'{{"type":"FeatureCollection","truncado":{json.dumps(truncado)},'
        f'"features":[{",".join(features)}]}}'
    )
    return Response(content=body, media_type="application/json")


@router.get("/tiles/lotes/{z}/{x}/{y}.pbf")
def lot_tiles(
    z: int = Path(ge=TILE_MIN_ZOOM, le=TILE_MAX_ZOOM),
    x: int = Path(ge=0),
    y: int = Path(ge=0),
    bairro: str = Query(""),
    only_vacant: bool = Query(True),
    a_venda: bool = Query(False),
    area_min: float | None = Query(None, ge=0),
    area_max: float | None = Query(None, ge=0),
    sem_alerta: bool = Query(False),
    so_direto: bool = Query(False),
    conn: Connection = Depends(get_conn),
) -> Response:
    """Tile MVT (camada `lotes`) com os mesmos filtros de /lots. Só o que o mapa pinta:
    id (feature id, p/ clique e destaque), tipo (vago × construído) e alerta."""
    if x >= 2**z or y >= 2**z:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tile fora da grade")
    # && no SRID interno (índice GIST de geo.lotes); o recorte fino é do ST_AsMVTGeom.
    sql = f"""
        SELECT ST_AsMVT(t, 'lotes', 4096, 'geom', 'id') FROM (
            SELECT l.id, l.tipo, {_ALERTA_SQL} AS alerta, {DIRETO_SQL} AS direto,
                   ST_AsMVTGeom(ST_Transform(l.geom, 3857), ST_TileEnvelope(:z, :x, :y),
                                4096, 64, true) AS geom
            {_LOTES_FILTRADOS}
              AND l.geom && ST_Transform(ST_TileEnvelope(:z, :x, :y), {INTERNAL_SRID})
        ) t
        WHERE t.geom IS NOT NULL
    """
    params = _filtro_params(bairro, only_vacant, a_venda, area_min, area_max, sem_alerta, so_direto)
    mvt = conn.execute(text(sql), params | {"z": z, "x": x, "y": y}).scalar()
    return Response(
        content=bytes(mvt or b""),
        media_type="application/vnd.mapbox-vector-tile",
        headers={"Cache-Control": f"public, max-age={TILE_CACHE_S}"},
    )


class PremissasIn(BaseModel):
    """Premises the user calibrates on the lot sheet, sent in the POST body.

    Never in the URL: Cloud Run request logs keep the full URL, and a developer's cost and
    margin are their business data. Any missing premise keeps its default.
    """

    model_config = ConfigDict(extra="forbid")

    custo_obra_m2: float | None = Field(
        None, ge=CUSTO_OBRA_M2_MIN, le=CUSTO_OBRA_M2_MAX,
        description="custo de obra R$/m² construído; vazio = CUB-PB R8-N × 1,6",
    )
    margem_alvo: float | None = Field(
        None, ge=MARGEM_ALVO_MIN, le=MARGEM_ALVO_MAX, description="margem-alvo sobre o VGV (0–0,6)",
    )
    eficiencia: float | None = Field(
        None, ge=EFICIENCIA_MIN, le=EFICIENCIA_MAX, description="área privativa ÷ construída (0,3–1)",
    )

    def premissas(self) -> Premissas:
        base = Premissas()
        return Premissas(
            custo_obra_m2=self.custo_obra_m2 if self.custo_obra_m2 is not None else base.custo_obra_m2,
            margem_alvo=self.margem_alvo if self.margem_alvo is not None else base.margem_alvo,
            eficiencia=self.eficiencia if self.eficiencia is not None else base.eficiencia,
        )


def _fluxo_ficha(vgv_total: float, custo_obra: float, residual_total: float,
                 preco_pedido: float | None) -> Fluxo | None:
    """Cash flow for the lot sheet. Land = asking price when a listing matches, else the residual.

    None when neither gives a positive land price (the lot does not work at these premises).
    """
    if preco_pedido is not None and preco_pedido > 0:
        terreno, fonte = preco_pedido, "pedido"
    elif residual_total > 0:
        terreno, fonte = residual_total, "residual"
    else:
        return None
    fp = FluxoPremissas()
    r = simular_fluxo(vgv_total, custo_obra, terreno, fp)
    return Fluxo(
        custo_terreno=r.custo_terreno,
        fonte_terreno=fonte,
        receita=r.receita,
        custos=r.custos,
        impostos=r.impostos,
        lucro=r.lucro,
        margem_bruta=r.margem_bruta,
        margem_liquida=r.margem_liquida,
        tir_mensal=r.tir_mensal,
        tir_anual=r.tir_anual,
        tma_anual=fp.tma_anual,
        vpl=r.vpl,
        exposicao_maxima=r.exposicao_maxima,
        mes_exposicao_maxima=r.mes_exposicao_maxima,
        payback_mes=r.payback_mes,
        roi_exposicao=r.roi_exposicao,
        moic=r.moic,
        mes_entrega=r.mes_entrega,
        mes_repasse=r.mes_repasse,
        vso_lancamento=r.vso_lancamento,
        meses_vender_premissa=r.meses_vender_premissa,
        vso_mercado=VSO_MERCADO_JP,
        vso_mercado_ref=VSO_MERCADO_REF,
        meses_vender_90_mercado=meses_para_vender(VSO_MERCADO_JP),
        meses=[MesFluxoOut(mes=m.mes, receita=m.receita, custos=m.custos, fluxo=m.fluxo,
                           acumulado=m.acumulado) for m in r.meses],
        premissas=(
            f"Terreno = {'preço pedido do anúncio' if fonte == 'pedido' else 'valor residual (máximo a pagar)'} "
            f"no mês 0. Lançamento no mês {fp.meses_ate_lancamento}, obra de {fp.prazo_obra_meses} meses, "
            f"repasse {fp.meses_entrega_repasse} meses após a entrega. {fp.pct_vendido_lancamento:.0%} vendido "
            f"no lançamento e o resto em {fp.meses_vender_restante} meses. Recebimento: sinal "
            f"{fp.sinal_pct:.0%}, {fp.parcelas_obra_pct:.0%} em parcelas na obra, {fp.repasse_pct:.0%} no "
            f"repasse. TMA {fp.tma_anual:.0%} a.a. Sem financiamento à produção, permuta, outorga ou "
            f"distratos. Premissas da planilha de viabilidade, preliminar."
        ),
    )


def _load_ficha(lot_id: int, conn: Connection, premissas: Premissas | None = None) -> LotFicha | None:
    """Ficha completa do lote (cadastro + viabilidade + restrição + anúncio + VGV). None se não existe."""
    premissas = premissas or Premissas()
    sql = """
        SELECT l.id, l.inscricao, l.setor, l.quadra, l.lote, l.logradouro,
               l.bairro, l.tipo, l.area_cad_m2, l.area_geom_m2,
               ST_X(ST_Transform(ST_PointOnSurface(l.geom), 4326)) AS lng,
               ST_Y(ST_Transform(ST_PointOnSurface(l.geom), 4326)) AS lat,
               lz.sigla, p.nome AS nome_zona, p.to_max_pct, p.tap_min_pct,
               p.recuo_frontal_m, p.recuo_lateral, p.recuo_fundo, p.usos_obs,
               lz.area_projecao_max_m2, lz.area_permeavel_min_m2,
               lr.faixa_orla, lr.em_centro_historico, lr.em_barreira, lr.altura_livre,
               lr.dist_orla_m,
               la.pct_edificado, la.n_edificacoes, la.pct_agua, la.corta_rio, la.pct_app,
               la.pct_protegida, la.protegida_nome,
               dl.pct_edificacao AS dl_edificacao, dl.pct_pavimento AS dl_pavimento,
               dl.pct_agua AS dl_agua
        FROM geo.lotes l
        LEFT JOIN geo.lote_zona lz ON lz.lote_id = l.id
        LEFT JOIN zoning.parametros p
               ON regexp_replace(upper(p.sigla),  '[^A-Z0-9]', '', 'g')
                = regexp_replace(upper(lz.sigla), '[^A-Z0-9]', '', 'g')
        LEFT JOIN geo.lote_restricao lr ON lr.lote_id = l.id
        LEFT JOIN geo.lote_alerta la ON la.lote_id = l.id
        LEFT JOIN geo.lote_cobertura_dl dl ON dl.lote_id = l.id
        WHERE l.id = :id
    """
    row = conn.execute(text(sql), {"id": lot_id}).mappings().first()
    if row is None:
        return None

    lrow = None
    if ANUNCIOS_ATIVOS:
        lrow = conn.execute(
            text(
                """
                SELECT a.id AS anuncio_id, a.fonte, a.preco, a.area_anunc_m2, a.preco_m2
                FROM market.anuncio_lote al
                JOIN market.anuncios a ON a.id = al.anuncio_id AND a.ativo
                WHERE al.lote_id = :id
                ORDER BY al.score DESC NULLS LAST
                LIMIT 1
                """
            ),
            {"id": lot_id},
        ).mappings().first()

    listing = None
    if lrow is not None:
        listing = Listing(
            anuncio_id=lrow["anuncio_id"],
            fonte=lrow["fonte"],
            preco=_f(lrow["preco"]),
            area_anunc_m2=_f(lrow["area_anunc_m2"]),
            preco_m2=_f(lrow["preco_m2"]),
        )
    return _montar_ficha(row, [lot_id], conn, premissas, listing)


def _montar_ficha(
    row: Mapping[str, Any], ids: list[int], conn: Connection, premissas: Premissas, listing: Listing | None,
) -> LotFicha:
    """Zoning, height, VGV, residual, cash flow and alerts from one cadastre row.

    `row` is one lot (`_load_ficha`) or an assemblage aggregated as one site (`_load_conjunto`);
    `ids` are the lots whose union sets the comps radius. Same numbers either way.
    """
    viability = None
    if row["sigla"] is not None:
        viability = Viability(
            sigla=row["sigla"],
            nome_zona=row["nome_zona"],
            to_max_pct=_f(row["to_max_pct"]),
            tap_min_pct=_f(row["tap_min_pct"]),
            area_projecao_max_m2=_f(row["area_projecao_max_m2"]),
            area_permeavel_min_m2=_f(row["area_permeavel_min_m2"]),
            recuo_frontal_m=_f(row["recuo_frontal_m"]),
            recuo_lateral=row["recuo_lateral"],
            recuo_fundo=row["recuo_fundo"],
            usos_obs=row["usos_obs"],
        )

    em_ch = bool(row["em_centro_historico"]) if row["em_centro_historico"] is not None else False
    em_bar = bool(row["em_barreira"]) if row["em_barreira"] is not None else False
    # Orla: height on the tangent line (TAC 09/12/2026) at the lot's point nearest the sea.
    # IPHAEP/barreira win over the orla (same order as altura_label).
    dist_orla = _f(row["dist_orla_m"]) if row["faixa_orla"] else None
    altura_orla = (
        altura_max_orla_m(dist_orla)
        if dist_orla is not None and not em_ch and not em_bar else None
    )
    restricao = Restricao(
        faixa_orla=row["faixa_orla"],
        em_centro_historico=em_ch,
        em_barreira=em_bar,
        altura_livre=row["altura_livre"],
        altura_label=altura_label(row["faixa_orla"], em_ch, em_bar, row["altura_livre"], dist_orla),
        dist_orla_m=dist_orla,
        altura_max_m=round(altura_orla, 2) if altura_orla is not None else None,
        pavimentos_max=pavimentos_max(altura_orla) if altura_orla is not None else None,
    )

    # VGV: envelope (projeção térreo) × R$/m² mediano de APARTAMENTO (comps de venda).
    # Preferimos a mediana dos comps no RAIO do lote (micro-localização); caímos no bairro
    # quando o raio tem poucos comps. Faixa Q1–Q3 explícita p/ não fingir precisão de ponto.
    vgv = None
    residual = None
    fluxo = None
    score = None
    raio_row = conn.execute(
        text(
            """
            SELECT
              percentile_cont(0.5)  WITHIN GROUP (ORDER BY c.preco_m2) AS mediana,
              percentile_cont(0.25) WITHIN GROUP (ORDER BY c.preco_m2) AS q1,
              percentile_cont(0.75) WITHIN GROUP (ORDER BY c.preco_m2) AS q3,
              count(*) AS n
            FROM market.comps c,
                 (SELECT ST_Union(geom) AS geom FROM geo.lotes WHERE id = ANY(:ids)) l
            WHERE c.tipo = 'Apartamento' AND c.business = 'SALE'
              AND c.geom IS NOT NULL
              -- pino aproximado de portal (dezenas de anúncios no mesmo ponto) distorce a
              -- mediana espacial: fora do raio; segue valendo p/ a mediana de bairro (view)
              AND c.geo_fonte IS DISTINCT FROM 'fonte_aprox'
              AND c.preco_m2 BETWEEN 800 AND 30000
              AND ST_DWithin(c.geom, l.geom, :raio_m)
            """
        ),
        {"ids": ids, "raio_m": RAIO_COMPS_M},
    ).mappings().first()
    # Mesma normalização das siglas (upper + só A-Z0-9) — dispensa unaccent.
    prow = conn.execute(
        text(
            """
            SELECT preco_m2_mediana, preco_m2_q1, preco_m2_q3, n
            FROM market.preco_m2_bairro
            WHERE tipo = 'Apartamento'
              AND regexp_replace(upper(bairro),  '[^A-Z0-9]', '', 'g')
                = regexp_replace(upper(:bairro), '[^A-Z0-9]', '', 'g')
            ORDER BY n DESC
            LIMIT 1
            """
        ),
        {"bairro": row["bairro"] or ""},
    ).mappings().first()

    raio_stats = None
    if raio_row is not None and raio_row["n"] and raio_row["mediana"] is not None:
        raio_stats = PrecoStats(
            _f(raio_row["mediana"]), _f(raio_row["q1"]), _f(raio_row["q3"]), int(raio_row["n"])
        )
    bairro_stats = None
    if prow is not None and prow["preco_m2_mediana"] is not None:
        bairro_stats = PrecoStats(
            _f(prow["preco_m2_mediana"]), _f(prow["preco_m2_q1"]), _f(prow["preco_m2_q3"]), int(prow["n"])
        )

    # Guarda de plausibilidade: gleba/ZEPA NÃO recebe VGV (área × TO% × R$/m² numa área de
    # hectares cospe bilhões sem sentido). O aviso diz por quê, conforme a zona.
    suspeita = geometria_suspeita(_f(row["area_geom_m2"]))
    geometria_aviso = aviso_area_grande(_f(row["area_geom_m2"]), row["sigla"])

    ref = escolher_preco_ref(raio_stats, bairro_stats)
    if ref is not None and row["area_projecao_max_m2"] is not None and not suspeita:
        # Orla: the tangent line's max floors; elsewhere the premise (height not modelled yet).
        pavimentos, pavimentos_fonte = pavimentos_do_lote(restricao.pavimentos_max)
        est = estimar_vgv(
            _f(row["area_projecao_max_m2"]), ref.preco_m2, pavimentos=pavimentos,
            eficiencia=premissas.eficiencia, preco_m2_q1=ref.q1, preco_m2_q3=ref.q3,
        )
        if est is not None:
            origem = (
                f"comps de apartamento à venda num raio de {RAIO_COMPS_M:.0f} m do lote"
                if ref.fonte == "raio"
                else f"comps de apartamento à venda em {row['bairro']} (raio sem comps suficientes)"
            )
            vgv = VGV(
                preco_m2_venda=est.preco_m2_venda,
                preco_m2_q1=ref.q1,
                preco_m2_q3=ref.q3,
                n_comps=ref.n,
                fonte_preco=ref.fonte,
                eficiencia=est.eficiencia,
                pavimentos=est.pavimentos,
                pavimentos_fonte=pavimentos_fonte,
                area_projecao_m2=est.area_projecao_m2,
                area_privativa_pavto_m2=est.area_privativa_pavto_m2,
                vgv_por_pavimento=est.vgv_por_pavimento,
                vgv_por_pavimento_min=est.vgv_por_pavimento_min,
                vgv_por_pavimento_max=est.vgv_por_pavimento_max,
                area_construida_m2=est.area_construida_m2,
                area_privativa_total_m2=est.area_privativa_total_m2,
                vgv_total=est.vgv_total,
                vgv_total_min=est.vgv_total_min,
                vgv_total_max=est.vgv_total_max,
                premissas=(
                    f"R$/m² = mediana de {ref.n} {origem} (faixa Q1–Q3); "
                    f"eficiência {est.eficiencia:.0%}; {est.pavimentos} pavimentos "
                    + (
                        "(máximo pela linha tangente da orla, TAC de 09/12/2026). "
                        if pavimentos_fonte == "orla"
                        else "(premissa — altura é espacial em JP). "
                    )
                    + "VGV preliminar."
                ),
            )

            # Valor residual ("quanto pagar"): inverte o VGV pela margem-alvo. Usa o preço
            # pedido do anúncio (quando casado) p/ o gap de barganha. Mesmas guardas do VGV.
            res = estimar_residual(
                est,
                custo_obra_m2=premissas.custo_obra_m2,
                margem_alvo=premissas.margem_alvo,
                preco_pedido=listing.preco if listing else None,
            )
            cub_var, cub_var_anual = variacao_cub()
            residual = Residual(
                custo_obra_m2=res.custo_obra_m2,
                margem_alvo=res.margem_alvo,
                custos_indiretos_pct=res.custos_indiretos_pct,
                residual_por_pavimento=res.residual_por_pavimento,
                residual_por_pavimento_min=res.residual_por_pavimento_min,
                residual_por_pavimento_max=res.residual_por_pavimento_max,
                residual_total=res.residual_total,
                residual_total_min=res.residual_total_min,
                residual_total_max=res.residual_total_max,
                terreno_pct_vgv=res.terreno_pct_vgv,
                preco_pedido=res.preco_pedido,
                gap_pct=res.gap_pct,
                cabe_no_bolso=res.cabe_no_bolso,
                custo_obra_total=res.custo_obra_total,
                custo_obra_pct_vgv=res.custo_obra_pct_vgv,
                preco_equilibrio_m2=res.preco_equilibrio_m2,
                sensibilidade_custo_pct=res.sensibilidade_custo_pct,
                residual_total_custo_menor=res.residual_total_custo_menor,
                residual_total_custo_maior=res.residual_total_custo_maior,
                cub_pb_r8n=CUB_PB_R8N,
                cub_ref=CUB_PB_R8N_REF,
                cub_base_ref=CUB_PB_R8N_BASE_REF,
                cub_variacao_pct=cub_var,
                cub_variacao_anual_pct=cub_var_anual,
                premissas=(
                    f"Máximo a pagar p/ margem-alvo de {res.margem_alvo:.0%}. Custo de obra "
                    f"R$ {res.custo_obra_m2:.0f}/m² "
                    + (
                        "(padrão: CUB-PB R8-N × 1,6 — calibrar ao seu orçamento) + "
                        if premissas.padrao
                        else "(premissas ajustadas pelo usuário) + "
                    )
                    + f"{res.custos_indiretos_pct:.0%} de custos sobre o VGV. "
                    "Método involutivo, preliminar."
                ),
            )

            fluxo = _fluxo_ficha(est.vgv_total, res.custo_obra_total, res.residual_total, res.preco_pedido)

            # IncorpoScore: nota 0–100 de atratividade (4 eixos). Reusa VGV+residual+comps já
            # calculados; a guarda de suspeita/zona já garante que só chega aqui lote ranqueável.
            sb = incorpo_score(
                vgv_por_pavimento=est.vgv_por_pavimento,
                area_lote_m2=_f(row["area_geom_m2"]) or 0.0,
                preco_m2=ref.preco_m2,
                n_comps=ref.n,
                terreno_pct_vgv=res.terreno_pct_vgv,
                gap_pct=res.gap_pct,
                q1=ref.q1,
                q3=ref.q3,
                em_centro_historico=em_ch,
                em_barreira=em_bar,
            )
            score = Score(
                total=sb.total,
                rentabilidade=sb.rentabilidade,
                aproveitamento=sb.aproveitamento,
                localizacao=sb.localizacao,
                confianca=sb.confianca,
                penalidade_altura=sb.penalidade_altura,
                nota_metodo=(
                    "Nota relativa às premissas e às âncoras de JP — preliminar. Ordena "
                    "oportunidades; não sobrepõe a análise legal/altura nem substitui avaliação."
                ),
            )

    centroid = [row["lng"], row["lat"]] if row["lng"] is not None else None
    return LotFicha(
        id=row["id"],
        inscricao=row["inscricao"],
        setor=row["setor"],
        quadra=row["quadra"],
        lote=row["lote"],
        logradouro=row["logradouro"],
        bairro=row["bairro"],
        tipo=row["tipo"],
        area_cad_m2=_f(row["area_cad_m2"]),
        area_geom_m2=_f(row["area_geom_m2"]),
        geometria_suspeita=suspeita,
        geometria_aviso=geometria_aviso,
        alertas=avisos_alerta(
            _f(row["pct_edificado"]), row["n_edificacoes"], _f(row["pct_agua"]), row["corta_rio"],
            _f(row["pct_app"]), _f(row["area_geom_m2"]),
            _f(row["pct_protegida"]), row["protegida_nome"],
        ) + avisos_alerta_dl(
            _f(row["dl_edificacao"]), _f(row["dl_pavimento"]), _f(row["dl_agua"]),
            ja_tem_edificado=(_f(row["pct_edificado"]) or 0.0) > ALERTA_EDIFICADO_PCT,
            ja_tem_agua=(_f(row["pct_agua"]) or 0.0) > ALERTA_AGUA_PCT,
        ),
        centroid=centroid,
        viability=viability,
        restricao=restricao,
        listing=listing,
        vgv=vgv,
        residual=residual,
        fluxo=fluxo,
        score=score,
    )


@router.get("/lots/{lot_id}", response_model=LotFicha)
def get_lot(
    lot_id: int,
    plano: str = Depends(get_optional_plan),
    conn: Connection = Depends(get_conn),
) -> LotFicha:
    """Lot sheet at the default premises (the user's own premises go by POST .../ficha)."""
    return _ficha_resposta(lot_id, Premissas(), plano, conn)


@router.post("/lots/{lot_id}/ficha", response_model=LotFicha)
def post_lot_ficha(
    lot_id: int,
    corpo: PremissasIn,
    plano: str = Depends(get_optional_plan),
    conn: Connection = Depends(get_conn),
) -> LotFicha:
    """Lot sheet at the user's premises, sent in the body so they stay out of the logs."""
    return _ficha_resposta(lot_id, corpo.premissas(), plano, conn)


def _ficha_resposta(lot_id: int, premissas: Premissas, plano: str, conn: Connection) -> LotFicha:
    ficha = _load_ficha(lot_id, conn, premissas)
    if ficha is None:
        raise HTTPException(status_code=404, detail="lote não encontrado")
    ficha.proprietario_direto = oferta_do_lote(conn, lot_id)
    return esconde_por_plano(ficha, plano)


def esconde_por_plano(ficha: LotFicha, plano: str) -> LotFicha:
    """Gate freemium: tier sem vgv_detalhado vê a ficha, mas VGV e residual viram teaser
    bloqueado (são as saídas de DECISÃO — "quanto vende" e "quanto pagar")."""
    if not limits_for(plano).vgv_detalhado:
        if ficha.vgv is not None:
            ficha.vgv = None
            ficha.vgv_bloqueado = True
        if ficha.residual is not None:
            ficha.residual = None
            ficha.residual_bloqueado = True
        if ficha.fluxo is not None:
            ficha.fluxo = None
            ficha.fluxo_bloqueado = True
        if ficha.score is not None:
            ficha.score = None
            ficha.score_bloqueado = True
    return ficha


@router.get("/oportunidades", response_model=list[Oportunidade])
def list_oportunidades(
    bairro: str = Query("", description="filtro de bairro (ILIKE); '' = todos"),
    limit: int = Query(20, ge=1, le=100, description="top-N retornado"),
    cohort_max: int = Query(120, ge=1, le=300, description="teto de lotes avaliados (custo)"),
    # Freemium, não exige token: com PLANS_ENFORCED desligado (demo) o anônimo enxerga tudo;
    # ligado, anônimo cai em free e leva 402 no gate abaixo — a regra de negócio fica intacta.
    plano: str = Depends(get_optional_plan),
    conn: Connection = Depends(get_conn),
) -> list[Oportunidade]:
    """Ranking das melhores oportunidades do recorte por VALOR RESIDUAL. Feature paga.

    Ordena por `residual_total` (quanto vale pagar pelo terreno) — critério transparente que
    o incorporador confere de cabeça. O IncorpoScore segue calculado e devolvido, mas não
    ordena: sem anúncio casado, 3 dos 4 eixos são quase só o preço/m² do bairro relido.
    Avalia (VGV+residual) até `cohort_max` lotes vagos do bairro e devolve os `limit`
    melhores. Custo O(cohort) em queries — caminho de escala: materializar geo.lote_score.
    Lote com alerta (construção/água/rio/APP/área protegida/gleba — `_ALERTA_SQL`) não entra: o topo
    do ranking é o que o corretor abre primeiro, e ali não pode ter casa, lagoa nem mata protegida.
    """
    if not limits_for(plano).vgv_detalhado:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            "ranking de oportunidades disponível nos planos pagos",
        )
    cand = conn.execute(
        text(
            f"""
            SELECT l.id
            FROM geo.lotes l
            JOIN geo.lote_zona lz ON lz.lote_id = l.id
            LEFT JOIN geo.lote_alerta la ON la.lote_id = l.id
            LEFT JOIN geo.lote_cobertura_dl dl ON dl.lote_id = l.id
            WHERE (:bairro = '' OR l.bairro ILIKE :bairro)
              AND l.tipo = 'TERRITORIAL'
              AND lz.area_projecao_max_m2 IS NOT NULL
              AND NOT {_ALERTA_SQL}
            ORDER BY lz.area_projecao_max_m2 DESC NULLS LAST
            LIMIT :cohort_max
            """
        ),
        {"bairro": bairro, "cohort_max": cohort_max, **_ALERTA_PARAMS},
    ).all()

    ops: list[tuple[float, Oportunidade]] = []
    for (lot_id,) in cand:
        ficha = _load_ficha(lot_id, conn)
        if ficha is None or ficha.score is None or ficha.vgv is None or ficha.residual is None:
            continue
        ops.append((
            residual_para_ranking(ficha.residual.residual_por_pavimento),
            Oportunidade(
                lot_id=ficha.id,
                logradouro=ficha.logradouro,
                bairro=ficha.bairro,
                area_m2=ficha.area_geom_m2,
                vgv_total=ficha.vgv.vgv_total,
                residual_total=ficha.residual.residual_total,
                terreno_pct_vgv=ficha.residual.terreno_pct_vgv,
                gap_pct=ficha.residual.gap_pct,
                cabe_no_bolso=ficha.residual.cabe_no_bolso,
                score=ficha.score,
            ),
        ))
    # Sorted on one floor basis for every lot: orla floors stay in the ficha, not in the order.
    ops.sort(key=lambda par: par[0], reverse=True)
    return [o for _, o in ops[:limit]]


@router.get("/lots/{lot_id}/pdf")
def get_lot_pdf(
    lot_id: int,
    plano: str = Depends(get_optional_plan),  # freemium: ver nota em list_oportunidades
    conn: Connection = Depends(get_conn),
) -> Response:
    """Ficha do lote em PDF (com VGV) — levável ao comitê. Feature paga. Premissas padrão."""
    return _pdf_resposta(lot_id, Premissas(), plano, conn)


@router.post("/lots/{lot_id}/pdf")
def post_lot_pdf(
    lot_id: int,
    corpo: PremissasIn,
    plano: str = Depends(get_optional_plan),
    conn: Connection = Depends(get_conn),
) -> Response:
    """Lot sheet PDF at the user's premises (body, not URL: see PremissasIn)."""
    return _pdf_resposta(lot_id, corpo.premissas(), plano, conn)


@router.post("/lots/{lot_id}/xlsx")
def post_lot_xlsx(
    lot_id: int,
    corpo: PremissasIn,
    plano: str = Depends(get_optional_plan),
    conn: Connection = Depends(get_conn),
) -> Response:
    """Lot sheet as Excel (.xlsx): the PDF's numbers and premises as real cells, plus the
    monthly cash flow. Premises in the body, like the PDF."""
    ficha = _ficha_exportavel(lot_id, corpo.premissas(), plano, conn, "Excel")
    return Response(
        content=build_ficha_xlsx(ficha),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="ficha-lote-{lot_id}.xlsx"'},
    )


def _ficha_exportavel(lot_id: int, premissas: Premissas, plano: str, conn: Connection, formato: str) -> LotFicha:
    """The lot sheet for an export, after the plan check (same rule for PDF and Excel)."""
    if limits_for(plano).pdf_mes == 0:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, f"ficha em {formato} disponível nos planos pagos")
    ficha = _load_ficha(lot_id, conn, premissas)
    if ficha is None:
        raise HTTPException(status_code=404, detail="lote não encontrado")
    return ficha


def _pdf_resposta(lot_id: int, premissas: Premissas, plano: str, conn: Connection) -> Response:
    ficha = _ficha_exportavel(lot_id, premissas, plano, conn, "PDF")
    pdf = build_ficha_pdf(ficha)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="ficha-lote-{lot_id}.pdf"'},
    )
