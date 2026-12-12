"""Street View preview of a lot (Google Street View Static API), DECISOES 34.

Two routes, both behind the account gate:

- `GET /api/lots/{id}/streetview`: the Street View Metadata call (free, no usage cap) finds the
  nearest outdoor panorama within `RAIO_M` of the lot, and the camera heading that faces the lot.
- `GET /api/streetview/imagem?pano=&heading=`: the image itself, fetched server-side so the API
  key never reaches the browser. Billed by Google (Static Street View SKU, 10,000 free a month on
  2026-12-12, then US$ 7 per 1,000).

Google Maps Platform terms (Street View Static API policies, 2026-12-09): content may not be stored
or cached by us, except the panorama id. So nothing is kept on the server; the browser may keep an
image privately for as long as Google's own Cache-Control allows. The image shows Google's mark and
the screen adds the "Google Maps" attribution.

Cost brake: `STREETVIEW_LIMITE_DIA` images per instance per day (default 300); past it the sheet
keeps only the "Ver na rua" link. Set a daily quota in the Cloud console as the hard cap.
No `GOOGLE_MAPS_API_KEY` → the feature is off and nothing calls Google.
"""
from __future__ import annotations

import logging
import math
import os
import re
import threading
from collections.abc import Callable
from datetime import UTC, datetime

import requests
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api.db import get_conn

log = logging.getLogger("incorpodata.streetview")

router = APIRouter(prefix="/api", tags=["streetview"])

URL_METADATA = "https://maps.googleapis.com/maps/api/streetview/metadata"
URL_IMAGEM = "https://maps.googleapis.com/maps/api/streetview"
RAIO_M = 60            # nearest panorama within this distance of the lot's point
TAMANHO = "640x360"    # largest width Google serves (640), 16:9
FOV = 80
PITCH = 5
TIMEOUT_S = 6.0
SEM_DIRECAO_M = 3.0    # panorama on the lot's point: let Google pick the view
LIMITE_PADRAO = 300
PANO_RE = r"^[A-Za-z0-9_-]{10,120}$"
_MAX_AGE = re.compile(r"max-age=(\d+)")

Get = Callable[..., requests.Response]
_get: Get = requests.get


def _chave() -> str:
    return os.getenv("GOOGLE_MAPS_API_KEY", "").strip()


# ───────── geometry ─────────
def rumo(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Initial bearing from point 1 to point 2, degrees clockwise from north (0–360)."""
    f1, f2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lng2 - lng1)
    y = math.sin(dl) * math.cos(f2)
    x = math.cos(f1) * math.sin(f2) - math.sin(f1) * math.cos(f2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def distancia_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres (haversine)."""
    f1, f2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((f2 - f1) / 2) ** 2
         + math.cos(f1) * math.cos(f2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2)
    return 2 * 6_371_000 * math.asin(math.sqrt(a))


# ───────── daily cost brake ─────────
class LimiteDiario:
    """Images allowed per UTC day in this instance (Cloud Run may run several)."""

    def __init__(self, maximo: int) -> None:
        self.maximo = maximo
        self._dia = ""
        self._usados = 0
        self._lock = threading.Lock()

    def _vira(self, hoje: str) -> None:
        if hoje != self._dia:
            self._dia, self._usados = hoje, 0

    @staticmethod
    def _hoje() -> str:
        return datetime.now(UTC).date().isoformat()

    def esgotado(self, hoje: str | None = None) -> bool:
        with self._lock:
            self._vira(hoje or self._hoje())
            return self._usados >= self.maximo

    def consome(self, hoje: str | None = None) -> bool:
        """Takes one image from today's allowance; False when none is left."""
        with self._lock:
            self._vira(hoje or self._hoje())
            if self._usados >= self.maximo:
                return False
            self._usados += 1
            return True


def _limite_do_env() -> int:
    try:
        return max(0, int(os.getenv("STREETVIEW_LIMITE_DIA", LIMITE_PADRAO)))
    except ValueError:
        return LIMITE_PADRAO


limite = LimiteDiario(_limite_do_env())


# ───────── metadata ─────────
class StreetViewInfo(BaseModel):
    disponivel: bool
    motivo: str | None = None        # desligado | sem_foto | limite | erro (None when available)
    pano: str | None = None          # panorama id (the only Street View datum we may keep)
    heading: float | None = None     # camera direction that faces the lot; None = Google's default
    data: str | None = None          # "YYYY-MM" of the photo
    distancia_m: float | None = None  # panorama → lot point


def ponto_do_lote(conn: Connection, lot_id: int) -> tuple[float, float] | None:
    """(lat, lng) WGS84 of a point inside the lot, or None when the lot does not exist."""
    row = conn.execute(
        text(
            """
            SELECT ST_Y(p) AS lat, ST_X(p) AS lng
            FROM (SELECT ST_Transform(ST_PointOnSurface(geom), 4326) AS p
                  FROM geo.lotes WHERE id = :id) t
            """
        ),
        {"id": lot_id},
    ).first()
    return (float(row[0]), float(row[1])) if row is not None else None


def _consulta_metadata(lat: float, lng: float, chave: str) -> StreetViewInfo:
    params = {"location": f"{lat},{lng}", "radius": RAIO_M, "source": "outdoor", "key": chave}
    try:
        resp = _get(URL_METADATA, params=params, timeout=TIMEOUT_S)
        dados = resp.json() if resp.ok else {}
    except (requests.RequestException, ValueError) as exc:
        # Only the exception type: its message may carry the request URL, and so the key.
        log.warning("street view metadata falhou (%s)", type(exc).__name__)
        return StreetViewInfo(disponivel=False, motivo="erro")
    status = dados.get("status")
    if status in {"ZERO_RESULTS", "NOT_FOUND"}:
        return StreetViewInfo(disponivel=False, motivo="sem_foto")
    loc = dados.get("location") or {}
    if status != "OK" or not dados.get("pano_id") or "lat" not in loc or "lng" not in loc:
        log.warning("street view metadata: HTTP %s, status %s", resp.status_code, status)
        return StreetViewInfo(disponivel=False, motivo="erro")
    plat, plng = float(loc["lat"]), float(loc["lng"])
    dist = distancia_m(plat, plng, lat, lng)
    return StreetViewInfo(
        disponivel=True,
        pano=dados["pano_id"],
        heading=None if dist < SEM_DIRECAO_M else round(rumo(plat, plng, lat, lng), 1),
        data=dados.get("date"),
        distancia_m=round(dist, 1),
    )


@router.get("/lots/{lot_id}/streetview", response_model=StreetViewInfo)
def get_streetview(lot_id: int = Path(..., ge=1), conn: Connection = Depends(get_conn)) -> StreetViewInfo:
    """Nearest street photo of the lot (free metadata call) and the heading that faces it."""
    chave = _chave()
    if not chave:
        return StreetViewInfo(disponivel=False, motivo="desligado")
    ponto = ponto_do_lote(conn, lot_id)
    if ponto is None:
        raise HTTPException(status_code=404, detail="lote não encontrado")
    if limite.esgotado():
        return StreetViewInfo(disponivel=False, motivo="limite")
    return _consulta_metadata(*ponto, chave)


# ───────── image proxy ─────────
def _cache_do_navegador(cache_google: str | None) -> str:
    """The browser may keep the image privately for as long as Google allows; we never store it."""
    m = _MAX_AGE.search(cache_google or "")
    return f"private, max-age={m.group(1)}" if m else "private, no-store"


@router.get("/streetview/imagem", response_class=Response)
def get_imagem(
    pano: str = Query(..., pattern=PANO_RE),
    heading: float | None = Query(None, ge=0, le=360),
) -> Response:
    """Street View image of one panorama, fetched with the server's key (billed by Google)."""
    chave = _chave()
    if not chave:
        raise HTTPException(status_code=404, detail="street view desligado")
    if not limite.consome():
        raise HTTPException(status_code=429, detail="limite diário de fotos de rua atingido")
    params: dict[str, object] = {
        "pano": pano, "size": TAMANHO, "fov": FOV, "pitch": PITCH,
        "return_error_code": "true", "key": chave,
    }
    if heading is not None:
        params["heading"] = heading
    try:
        resp = _get(URL_IMAGEM, params=params, timeout=TIMEOUT_S)
    except requests.RequestException as exc:
        log.warning("street view imagem falhou (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="foto de rua indisponível") from None
    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="sem foto de rua para este ponto")
    if not resp.ok:
        log.warning("street view imagem: HTTP %s", resp.status_code)
        raise HTTPException(status_code=502, detail="foto de rua indisponível")
    tipo = resp.headers.get("Content-Type", "image/jpeg")
    return Response(
        content=resp.content,
        media_type=tipo if tipo.startswith("image/") else "image/jpeg",
        headers={"Cache-Control": _cache_do_navegador(resp.headers.get("Cache-Control"))},
    )
