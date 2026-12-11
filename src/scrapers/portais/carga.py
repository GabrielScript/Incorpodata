"""Load a collection snapshot into the database.

Land (daily) → market.anuncios with a "seen set":
  - every listing found in the run gets ultimo_visto = the run's start and ativo = true (new ones are
    inserted); reloading an older snapshot never moves ultimo_visto back nor revives a dropped listing;
  - a portal whose run was COMPLETE deactivates its land listings unseen for DIAS_CARENCIA days;
  - any listing unseen for DIAS_MAX_SEM_VER days goes inactive, whatever its source (a source
    nobody refreshes is stale by definition).
  Fail-closed: an incomplete portal (challenge, error, or far fewer listings than its last
  snapshot) deactivates nothing.
Apartments (weekly) → market.comps via src.scrapers.load_comps (upsert; history is kept, a
listing that leaves the portal is still a valid asking price for its date).
LGPD: no advertiser name, phone or WhatsApp is ever written.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.scrapers.portais.parse import TIPO_TERRENO

DIAS_CARENCIA = 3        # unseen this many days on a complete portal run → inactive
DIAS_MAX_SEM_VER = 30    # unseen this many days, any source → inactive
QUEDA_MAX = 0.5          # a run with < 50% of the last snapshot's count is treated as incomplete
TIPO_TERRENO_SQL = "(terreno|lote)"  # matches the land tipo labels already in market.anuncios


def portal_completo(completo_na_coleta: bool, n_hoje: int, n_anterior: int | None) -> bool:
    """May this portal's run deactivate listings? Only if it finished every search, returned at
    least one land listing and did not shrink to less than half of the baseline (a silent partial
    page load, or a category the parser stopped recognising). Counts are LAND listings."""
    encolheu = n_anterior is not None and n_hoje < QUEDA_MAX * n_anterior
    return completo_na_coleta and n_hoje > 0 and not encolheu


def _terrenos(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in itens if r.get("type") == TIPO_TERRENO and r.get("url")]


def linha_de_base(caminho: Path, fonte: str) -> int | None:
    """Land count of `fonte` in the latest earlier full snapshot where that portal was complete and
    returned land listings. An incomplete or empty day never becomes the baseline, so two broken
    days in a row cannot switch the shrink guard off. None = no such snapshot yet."""
    pasta_dia = caminho.parent
    dias = sorted((p for p in pasta_dia.parent.iterdir() if p.is_dir() and p.name < pasta_dia.name), reverse=True)
    for dia in dias:
        arq = dia / caminho.name
        if not arq.exists():
            continue
        rp = json.loads(arq.read_text(encoding="utf-8")).get("portais", {}).get(fonte)
        if rp and rp.get("completo") and (n := len(_terrenos(rp.get("itens", [])))):
            return n
    return None


def snapshot_anterior(caminho: Path) -> dict[str, Any] | None:
    """The latest snapshot of the same type in an earlier day folder, if any."""
    pasta_dia = caminho.parent
    anteriores = sorted(
        p / caminho.name for p in pasta_dia.parent.iterdir()
        if p.is_dir() and p.name < pasta_dia.name and (p / caminho.name).exists()
    )
    if not anteriores:
        return None
    return json.loads(anteriores[-1].read_text(encoding="utf-8"))


# preco_m2 is a GENERATED column in market.anuncios (preco / area_anunc_m2): never written here.
_UPSERT_ANUNCIO = text(
    """
    INSERT INTO market.anuncios
      (fonte, fonte_id, url, titulo, preco, area_anunc_m2, bairro_texto, logradouro_texto,
       lat, lon, geom, tipo, business, loc_aproximada, scraped_at,
       ativo, primeiro_visto, ultimo_visto)
    VALUES
      (:fonte, :fonte_id, :url, :titulo, :preco, :area, :bairro, :rua,
       :lat, :lon,
       CASE WHEN :lat IS NOT NULL AND :lon IS NOT NULL
            THEN ST_Transform(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), 31985) END,
       :tipo, 'SALE', :aprox, :scraped_at,
       true, :visto, :visto)
    ON CONFLICT (fonte, fonte_id) DO UPDATE SET
      url = EXCLUDED.url, titulo = EXCLUDED.titulo, preco = EXCLUDED.preco,
      area_anunc_m2 = EXCLUDED.area_anunc_m2, bairro_texto = EXCLUDED.bairro_texto,
      logradouro_texto = COALESCE(EXCLUDED.logradouro_texto, market.anuncios.logradouro_texto),
      lat  = COALESCE(EXCLUDED.lat,  market.anuncios.lat),
      lon  = COALESCE(EXCLUDED.lon,  market.anuncios.lon),
      geom = COALESCE(EXCLUDED.geom, market.anuncios.geom),
      tipo = EXCLUDED.tipo, loc_aproximada = EXCLUDED.loc_aproximada,
      scraped_at = EXCLUDED.scraped_at,
      -- a reloaded OLD snapshot must not revive or freshen a listing seen (or dropped) since
      ativo = CASE WHEN EXCLUDED.ultimo_visto >= market.anuncios.ultimo_visto THEN true
                   ELSE market.anuncios.ativo END,
      ultimo_visto = GREATEST(market.anuncios.ultimo_visto, EXCLUDED.ultimo_visto)
    """
)

_DESATIVA_PORTAL = text(
    f"""
    UPDATE market.anuncios SET ativo = false
    WHERE ativo AND fonte = :fonte AND tipo ~* '{TIPO_TERRENO_SQL}'
      AND ultimo_visto < CAST(:visto AS timestamptz) - make_interval(days => :dias)
    """
)
_DESATIVA_GERAL = text(
    """
    UPDATE market.anuncios SET ativo = false
    WHERE ativo AND ultimo_visto < now() - make_interval(days => :dias)
    """
)


@dataclass
class RelatorioCarga:
    tipo: str
    vistos: dict[str, int]
    novos: dict[str, int]
    completos: dict[str, bool]
    desativados_portal: dict[str, int]
    desativados_geral: int = 0
    ativos_terreno: int = 0

    def __str__(self) -> str:
        linhas = [f"carga de {self.tipo}:"]
        for f in sorted(self.vistos):
            linhas.append(
                f"  {f}: {self.vistos[f]} vistos ({self.novos.get(f, 0)} novos); "
                f"completo={self.completos.get(f)}; desativados {self.desativados_portal.get(f, 0)}"
            )
        linhas.append(f"  sem ver há {DIAS_MAX_SEM_VER}+ dias → inativos: {self.desativados_geral}")
        if self.ativos_terreno:
            linhas.append(f"  terrenos ativos agora: {self.ativos_terreno}")
        return "\n".join(linhas)


def _linha_anuncio(r: dict[str, Any], visto: datetime) -> dict[str, Any]:
    return {"visto": visto,
        "fonte": r["source"], "fonte_id": r["id"], "url": r.get("url") or "",
        "titulo": r.get("title"), "preco": r.get("price"), "area": r.get("area_min"),
        "bairro": r.get("neighborhood"), "rua": r.get("street"),
        "lat": r.get("lat"), "lon": r.get("lng"), "tipo": r.get("type"),
        "aprox": r.get("approx_location"), "scraped_at": r.get("scraped_at"),
    }


def carregar_terrenos(doc: dict[str, Any], base: dict[str, int | None], engine: Engine) -> RelatorioCarga:
    """`base`: per portal, the land count of the last complete snapshot (linha_de_base)."""
    rel = RelatorioCarga("terrenos", {}, {}, {}, {})
    visto = datetime.fromisoformat(doc["inicio"])  # the collection time, also when reloading a file
    with engine.begin() as conn:
        for fonte, rp in doc["portais"].items():
            terrenos = _terrenos(rp["itens"])
            rel.completos[fonte] = portal_completo(rp["completo"], len(terrenos), base.get(fonte))
            rel.vistos[fonte] = len(terrenos)
            if not terrenos:
                continue
            ids = [r["id"] for r in terrenos]
            ja = conn.execute(
                text("SELECT count(*) FROM market.anuncios WHERE fonte = :f AND fonte_id = ANY(:ids)"),
                {"f": fonte, "ids": ids},
            ).scalar_one()
            rel.novos[fonte] = len(ids) - ja
            conn.execute(_UPSERT_ANUNCIO, [_linha_anuncio(r, visto) for r in terrenos])
        for fonte, ok in rel.completos.items():
            if ok:
                rel.desativados_portal[fonte] = conn.execute(
                    _DESATIVA_PORTAL, {"fonte": fonte, "dias": DIAS_CARENCIA, "visto": visto}
                ).rowcount
        rel.desativados_geral = conn.execute(_DESATIVA_GERAL, {"dias": DIAS_MAX_SEM_VER}).rowcount
        rel.ativos_terreno = conn.execute(
            text(f"SELECT count(*) FROM market.anuncios WHERE ativo AND tipo ~* '{TIPO_TERRENO_SQL}'")
        ).scalar_one()
    return rel


def carregar_apartamentos(doc: dict[str, Any], engine: Engine) -> str:
    """Upsert the run's apartments into market.comps (official-bairro filter as in load_comps)."""
    from src.scrapers.comps import comp_from_record, filter_to_official
    from src.scrapers.load_comps import dedup, fetch_bairros_canon, upsert

    registros = [r for rp in doc["portais"].values() for r in rp["itens"] if r.get("type") == "Apartamento"]
    comps = dedup([c for c in (comp_from_record(r) for r in registros) if c])
    comps, rejeitados = filter_to_official(comps, fetch_bairros_canon())
    inicio = datetime.fromisoformat(doc["inicio"])
    with engine.connect() as conn:
        t0 = conn.execute(text("SELECT now()")).scalar_one()  # only rows THIS load touches get the date
    n = upsert(comps)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE market.comps SET scraped_at = :ts WHERE carregado_em >= :t0"),
            {"ts": inicio, "t0": t0},
        )
    return f"comps: {n} apartamentos gravados ({rejeitados} fora dos bairros oficiais)"


def carregar_snapshot(caminho: Path) -> str:
    from src.scrapers.portais.banco import engine_producao

    doc = json.loads(Path(caminho).read_text(encoding="utf-8"))
    engine = engine_producao()
    if doc["tipo"] == "terrenos":
        base = {f: linha_de_base(Path(caminho), f) for f in doc["portais"]}
        return str(carregar_terrenos(doc, base, engine))
    return carregar_apartamentos(doc, engine)
