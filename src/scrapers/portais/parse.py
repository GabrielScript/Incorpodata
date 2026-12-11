"""Pure parsers for the listing pages of ZAP, VivaReal, OLX and Imovelweb (no network, no DB).

Each parser turns the HTML of ONE search-results page (as a real browser renders it) into
records in the seed schema that `src.scrapers.comps.comp_from_record` and the land loader read:
    id, source, type, business, title, url, price, area_min, area_max, neighborhood, street,
    lat, lng, approx_location, bedrooms, parking, external_id, scraped_at
LGPD: advertiser names, phones and WhatsApp numbers are NEVER copied out of the page.

ZAP/VivaReal (Grupo OLX) and OLX are Next.js apps: the data rides in the `self.__next_f.push`
"flight" chunks. Imovelweb renders plain cards (`data-qa="posting PROPERTY"`). The flight
helpers come from the Locus scraper (2026-06), adapted to the December/2026 page format
(`prices.sale.value` instead of `prices.mainValue`).
"""
from __future__ import annotations

import html as html_lib
import json
import re
import unicodedata
from typing import Any

CIDADE = "joao pessoa"
TIPO_TERRENO = "Lote/Terreno"

_PUSH_RE = re.compile(r"self\.__next_f\.push\(")


# ───────── flight payload (Next.js app router) ─────────
def scan_balanced(text: str, start: int, open_ch: str, close_ch: str) -> int | None:
    """Given text[start] == open_ch, return the index just past its matching close_ch.

    Respects JSON strings (quotes and escapes), so brackets inside descriptions don't count.
    """
    if start >= len(text) or text[start] != open_ch:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return i + 1
    return None


def rebuild_flight(html: str) -> str:
    """Concatenate the decoded strings of every `self.__next_f.push([n, "..."])` chunk."""
    chunks: list[str] = []
    for m in _PUSH_RE.finditer(html):
        start = m.end()
        end = scan_balanced(html, start, "[", "]")
        if end is None:
            continue
        try:
            decoded = json.loads(html[start:end])
        except json.JSONDecodeError:
            continue
        if isinstance(decoded, list) and len(decoded) >= 2 and isinstance(decoded[1], str):
            chunks.append(decoded[1])
    return "".join(chunks)


def _json_arrays(flight: str, key: str) -> list[list[Any]]:
    """Every JSON array found right after `"key":` in the flight text."""
    out: list[list[Any]] = []
    for m in re.finditer(rf'"{re.escape(key)}"\s*:\s*\[', flight):
        bracket = flight.index("[", m.start())
        end = scan_balanced(flight, bracket, "[", "]")
        if end is None:
            continue
        try:
            arr = json.loads(flight[bracket:end])
        except json.JSONDecodeError:
            continue
        if isinstance(arr, list):
            out.append(arr)
    return out


# ───────── small cleaners ─────────
def _ascii(s: object) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)
    ).lower().strip()


def _d(v: object) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _undef(v: object) -> Any:
    return None if v in ("$undefined", "$null", "") else v


def _minmax(arr: object) -> tuple[float | None, float | None]:
    vals = [v for v in (arr or []) if isinstance(v, (int, float))] if isinstance(arr, list) else []
    return (min(vals), max(vals)) if vals else (None, None)


def _dinheiro(s: object) -> int | None:
    """'R$ 4.500.000' → 4500000 (cents ignored); None if no digits."""
    if isinstance(s, (int, float)):
        return int(s) if s > 0 else None
    if not isinstance(s, str):
        return None
    digits = re.sub(r"[^\d]", "", s.split(",")[0])
    return int(digits) if digits else None


def _area(s: object) -> float | None:
    """'1310 m² tot.' / '15500000m²' / '1.310 m²' → float m²."""
    if isinstance(s, (int, float)):
        return float(s) if s > 0 else None
    m = re.search(r"\d[\d.]*(?:,\d+)?", str(s or ""))
    if not m:
        return None
    v = float(m.group(0).replace(".", "").replace(",", "."))
    return v if v > 0 else None


def _registro(fonte: str, **campos: Any) -> dict[str, Any]:
    base = {
        "id": None, "source": fonte, "type": None, "business": "SALE", "title": None,
        "url": None, "price": None, "area_min": None, "area_max": None,
        "neighborhood": None, "street": None, "lat": None, "lng": None,
        "approx_location": None, "bedrooms": None, "parking": None, "external_id": None,
    }
    base.update(campos)
    return base


# ───────── ZAP / VivaReal ─────────
_GRUPOZAP_TIPO = {
    "ALLOTMENT_LAND": TIPO_TERRENO,
    "RESIDENTIAL_ALLOTMENT_LAND": TIPO_TERRENO,
    "COMMERCIAL_ALLOTMENT_LAND": TIPO_TERRENO,
}


def _tipo_grupozap(it: dict[str, Any]) -> str | None:
    extra = _d(it.get("unitTypeExtra")).get("unitType")
    for ut in (extra, it.get("unitType")):
        if ut in _GRUPOZAP_TIPO:
            return _GRUPOZAP_TIPO[ut]
    titulo = it.get("title") or ""
    # "Apartamento para comprar com 80 m²" → "Apartamento" (same rule as the July seed)
    return re.split(r"\s+para\s+", titulo, maxsplit=1)[0].strip() or None


def normalizar_grupozap(it: dict[str, Any], fonte: str) -> dict[str, Any] | None:
    """One ZAP/VivaReal listing → seed record; None without price, id or outside João Pessoa."""
    if not isinstance(it, dict) or not it.get("id"):
        return None
    prices = _d(it.get("prices"))
    venda = _d(prices.get("sale"))
    preco = venda.get("value") if isinstance(venda.get("value"), (int, float)) else prices.get("mainValue")
    if not isinstance(preco, (int, float)) or preco <= 0:
        return None
    addr = _d(it.get("address"))
    if _ascii(addr.get("city")) != CIDADE:
        return None
    coords = _d(addr.get("coordinates"))
    am = _d(it.get("amenities"))
    area_min, area_max = _minmax(am.get("usableAreas"))
    if area_min is None:
        area_min, area_max = _minmax(am.get("totalAreas"))
    quartos, _ = _minmax(am.get("bedrooms"))
    vagas, _ = _minmax(am.get("parkingSpaces"))
    return _registro(
        fonte,
        id=str(it["id"]),
        external_id=it.get("externalId"),
        type=_tipo_grupozap(it),
        business=it.get("business") or "SALE",
        title=it.get("title"),
        url=it.get("href"),
        price=int(preco),
        area_min=area_min,
        area_max=area_max,
        neighborhood=_undef(addr.get("neighborhood")),
        street=_undef(addr.get("street")),
        lat=coords.get("latitude"),
        lng=coords.get("longitude"),
        approx_location=addr.get("isApproximateLocation"),
        bedrooms=quartos,
        parking=vagas,
    )


def parse_grupozap(html: str, fonte: str) -> tuple[list[dict[str, Any]], int | None]:
    """(records, total the portal reports for the search) from a ZAP/VivaReal results page."""
    flight = rebuild_flight(html)
    itens: list[dict[str, Any]] = []
    for arr in _json_arrays(flight, "listings"):
        if arr and isinstance(arr[0], dict) and "address" in arr[0]:
            itens.extend(arr)
    registros = [r for r in (normalizar_grupozap(it, fonte) for it in itens) if r]
    m = re.search(r'"uriPagination"\s*:\s*\{[^}]*?"total"\s*:\s*(\d+)', flight)
    return registros, (int(m.group(1)) if m else None)


# ───────── OLX ─────────
_OLX_TIPO = {"Apartamentos": "Apartamento", "Casas": "Casa", "Terrenos": TIPO_TERRENO}


def normalizar_olx(ad: dict[str, Any]) -> dict[str, Any] | None:
    """One OLX ad → seed record; None without price/id or outside João Pessoa."""
    if not isinstance(ad, dict) or not ad.get("listId"):
        return None
    preco = _dinheiro(ad.get("priceValue") or ad.get("price"))
    if not preco:
        return None
    loc = _d(ad.get("locationDetails"))
    if _ascii(loc.get("municipality")) != CIDADE:
        return None
    props = {p.get("name"): p.get("value") for p in ad.get("properties") or [] if isinstance(p, dict)}
    real_estate = props.get("real_estate_type")
    categoria = props.get("category") or ad.get("category") or ""
    if categoria.startswith("Terrenos"):
        tipo = TIPO_TERRENO if real_estate == "Terrenos" else real_estate  # Fazendas/Sítios stay apart
    elif categoria.startswith("Apartamentos"):
        tipo = "Apartamento"
    else:
        tipo = _OLX_TIPO.get(categoria, categoria or None)
    area = _area(props.get("size"))
    quartos = _area(props.get("rooms"))
    vagas = _area(props.get("garage_spaces"))
    return _registro(
        "olx",
        id=str(ad["listId"]),
        external_id=ad.get("listId"),
        type=tipo,
        title=ad.get("subject"),
        url=ad.get("url"),
        price=preco,
        area_min=area,
        area_max=area,
        neighborhood=loc.get("neighbourhood"),
        bedrooms=int(quartos) if quartos else None,
        parking=int(vagas) if vagas else None,
    )


def parse_olx(html: str) -> tuple[list[dict[str, Any]], int | None]:
    """(records, total the portal reports) from an OLX results page."""
    flight = rebuild_flight(html)
    vistos: set[str] = set()
    registros: list[dict[str, Any]] = []
    for arr in _json_arrays(flight, "ads"):
        for ad in arr:
            r = normalizar_olx(ad)
            if r and r["id"] not in vistos:
                vistos.add(r["id"])
                registros.append(r)
    m = re.search(r'"totalOfAds"\s*:\s*(\d+)', flight)
    return registros, (int(m.group(1)) if m else None)


# ───────── Imovelweb ─────────
_IW_CARD = re.compile(r'data-qa="posting PROPERTY"\s+data-id="(\d+)"[^>]*?data-to-posting="([^"]+)"')
_IW_PRECO = re.compile(r'data-qa="POSTING_CARD_PRICE"[^>]*>([^<]+)<')
_IW_FEATURES = re.compile(r'data-qa="POSTING_CARD_FEATURES"[^>]*>(.*?)</h3>', re.DOTALL)
_IW_RUA = re.compile(r'location-address[^"]*"[^>]*>([^<]*)<')
_IW_LOCAL = re.compile(r'data-qa="POSTING_CARD_LOCATION"[^>]*>([^<]+)<')
_IW_TOTAL = re.compile(r'"offerCount"\s*:\s*"?(\d+)')
_TAG = re.compile(r"<[^>]+>")


def parse_imovelweb(html: str, tipo: str) -> tuple[list[dict[str, Any]], int | None]:
    """(records, total the portal reports) from an Imovelweb results page of ONE property type."""
    cards = list(_IW_CARD.finditer(html))
    registros: list[dict[str, Any]] = []
    for i, m in enumerate(cards):
        trecho = html[m.end(): cards[i + 1].start() if i + 1 < len(cards) else len(html)]
        preco = _IW_PRECO.search(trecho)
        valor = _dinheiro(preco.group(1)) if preco else None
        if not valor:
            continue  # "Consulte o preço" and rentals without a sale price
        local = _IW_LOCAL.search(trecho)
        partes = [p.strip() for p in html_lib.unescape(local.group(1)).split(",")] if local else []
        if len(partes) < 2 or _ascii(partes[-1]) != CIDADE:
            continue
        feats = _IW_FEATURES.search(trecho)
        textos = html_lib.unescape(_TAG.sub("|", feats.group(1))) if feats else ""
        area_m = re.search(r"(\d[\d.]*)\s*m²\s*(?:tot|útil|ú)", textos) or re.search(r"(\d[\d.]*)\s*m²", textos)
        quartos_m = re.search(r"(\d+)\s*quarto", textos)
        rua = _IW_RUA.search(trecho)
        area = _area(area_m.group(1)) if area_m else None
        url = html_lib.unescape(m.group(2)).split("?")[0]
        registros.append(_registro(
            "imovelweb",
            id=m.group(1),
            external_id=m.group(1),
            type=tipo,
            url=f"https://www.imovelweb.com.br{url}" if url.startswith("/") else url,
            price=valor,
            area_min=area,
            area_max=area,
            neighborhood=", ".join(partes[:-1]),
            street=html_lib.unescape(rua.group(1)).strip() if rua and rua.group(1).strip() else None,
            bedrooms=int(quartos_m.group(1)) if quartos_m else None,
        ))
    t = _IW_TOTAL.search(html)
    return registros, (int(t.group(1)) if t else None)


# ───────── bot challenge ─────────
_DESAFIO_TITULO = re.compile(r"(?i)attention required|just a moment|um momento|access denied|captcha")


def pagina_bloqueada(titulo: str, status: int | None) -> bool:
    """True when the portal answered with a bot challenge instead of results."""
    return (status is not None and status in (403, 429)) or bool(_DESAFIO_TITULO.search(titulo or ""))
