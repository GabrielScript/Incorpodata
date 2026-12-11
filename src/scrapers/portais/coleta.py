"""Collect João Pessoa listings with a visible browser: OLX in full, ZAP and Imovelweb page 1.

    python -m src.scrapers.portais.coleta --tipo terrenos --carregar      # daily (Task Scheduler)
    python -m src.scrapers.portais.coleta --tipo apartamentos --carregar  # weekly → market.comps
    python -m src.scrapers.portais.coleta --tipo terrenos --max-paginas 1 # quick test, no DB
    python -m src.scrapers.portais.coleta --tipo terrenos --carregar-arquivo <snapshot.json>

Each run writes a JSON snapshot to <INCORPODATA_COLETAS_DIR>/<YYYY-MM-DD>/<tipo>.json
(default D:/IncorpoData/coletas) BEFORE touching the database, so a load can be redone.
Sources: OLX (every page, daily). VivaReal is not collected: on 2026-12-10 its land search returned
the same 381 listings with the same ids as ZAP's (same Grupo OLX inventory). ZAP is not
collected either: its Cloudflare answers the SECOND results page with a 403 "Attention
Required" even at a 25 s pace. Imovelweb behaves the same way (page 1 loads, page 2 answers
"Um momento…" 403, and so does its "Mais recentes" sort request; tests of 2026-12-10). We
respect those blocks: from ZAP and Imovelweb the daily run reads only the first results page
(`Busca.so_primeira`), and such a search never counts as complete, so it can't deactivate the
listings it simply did not reach. OLX ads carry `zapDetails`, so much of ZAP's stock reaches OLX.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from playwright.sync_api import Error as ErroNavegador

from src.scrapers.portais.navegador import Navegador, PortalBloqueado
from src.scrapers.portais.parse import (
    TIPO_TERRENO,
    parse_grupozap,
    parse_imovelweb,
    parse_olx,
)

DIR_COLETAS = Path(os.getenv("INCORPODATA_COLETAS_DIR", "D:/IncorpoData/coletas"))

Parser = Callable[[str], tuple[list[dict[str, Any]], "int | None"]]

# Price bands (R$) to get past the result-offset ceiling of the portals (~74 pages on ZAP,
# ~100 on OLX); the same bands the July seed used.
FAIXAS_PRECO: list[tuple[int, int]] = [
    (50_000, 150_000), (150_000, 200_000), (200_000, 250_000), (250_000, 300_000),
    (300_000, 350_000), (350_000, 400_000), (400_000, 450_000), (450_000, 500_000),
    (500_000, 600_000), (600_000, 700_000), (700_000, 800_000), (800_000, 900_000),
    (900_000, 1_000_000), (1_000_000, 1_200_000), (1_200_000, 1_500_000),
    (1_500_000, 2_000_000), (2_000_000, 3_000_000), (3_000_000, 5_000_000),
    (5_000_000, 50_000_000),
]


class AbrePagina(Protocol):
    """What `rodar_busca` needs from a browser: the rendered HTML of a URL (Navegador, or a
    fake in tests). Raises PortalBloqueado on a challenge page."""

    def abrir(self, url: str) -> str: ...


@dataclass(frozen=True)
class Busca:
    """One search (portal + filters), paged by `url(pagina)`."""
    fonte: str
    nome: str
    url: Callable[[int], str]
    parser: Parser
    por_pagina: int
    max_paginas: int
    so_primeira: bool = False  # the portal blocks page 2: read page 1 only, never "complete"
    # OLX's total counts ads its pages never show in full (pages carry < por_pagina organic ads),
    # so total / por_pagina undercounts pages: walk until the pages stop bringing anything new.
    confia_total: bool = True


@dataclass
class ResultadoBusca:
    nome: str
    paginas: int = 0
    total_portal: int | None = None
    completo: bool = False
    bloqueado: bool = False
    motivo: str = ""


@dataclass
class ResultadoPortal:
    fonte: str
    completo: bool = True
    buscas: list[ResultadoBusca] = field(default_factory=list)
    itens: list[dict[str, Any]] = field(default_factory=list)


def _olx(caminho: str, faixa: tuple[int, int] | None = None) -> Callable[[int], str]:
    base = f"https://www.olx.com.br/imoveis/{caminho}/estado-pb/paraiba/joao-pessoa"
    filtro = f"ps={faixa[0]}&pe={faixa[1]}&" if faixa else ""
    return lambda p: f"{base}?{filtro}o={p}"


def _zap(caminho: str) -> Callable[[int], str]:
    return lambda p: f"https://www.zapimoveis.com.br/venda/{caminho}/pb+joao-pessoa/?pagina={p}"


def _imovelweb(slug: str) -> Callable[[int], str]:
    return lambda p: f"https://www.imovelweb.com.br/{slug}{'' if p == 1 else f'-pagina-{p}'}.html"


def buscas(tipo: str) -> list[Busca]:
    """The searches of a run type ('terrenos' daily, 'apartamentos' weekly)."""
    if tipo == "terrenos":
        return [
            Busca("olx", "terrenos", _olx("terrenos"), parse_olx, 50, 100, confia_total=False),
            Busca("zap", "terrenos", _zap("terrenos-lotes-condominios"),
                  lambda h: parse_grupozap(h, "zap"), 30, 1, so_primeira=True),
            Busca("imovelweb", "terrenos", _imovelweb("terrenos-venda-joao-pessoa-pb"),
                  lambda h: parse_imovelweb(h, TIPO_TERRENO), 30, 1, so_primeira=True),
        ]
    if tipo == "apartamentos":
        return [
            Busca("olx", f"apartamentos-{lo}-{hi}", _olx("venda/apartamentos", (lo, hi)), parse_olx, 50, 100,
                  confia_total=False)
            for lo, hi in FAIXAS_PRECO
        ]
    raise ValueError(f"tipo desconhecido: {tipo}")


PAGINAS_SEM_NOVOS_MAX = 3  # OLX repeats its featured ads past the real last page


def rodar_busca(
    nav: AbrePagina, b: Busca, vistos: set[str], limite: int | None
) -> tuple[ResultadoBusca, list[dict[str, Any]]]:
    """Walk one search's pages, keeping what was read before any stop.

    Complete = an empty page, PAGINAS_SEM_NOVOS_MAX pages in a row with nothing new (OLX keeps
    serving the same featured ads past its real end), or — when `confia_total` — the last page
    the portal's total implies; always without a challenge or error in between. Hitting
    `max_paginas` while pages still bring new ads is NOT complete. A challenge sets
    `bloqueado`; the items read so far still count as seen.
    """
    res = ResultadoBusca(b.nome)
    novos: list[dict[str, Any]] = []
    ultima = b.max_paginas
    sem_novos = 0
    parou_sozinha = False  # the search ran out (empty page or nothing new), not a page cap
    releu = False  # an empty page is read twice before it counts as the end
    pagina = 1
    while pagina <= min(ultima, limite or ultima):
        try:
            html = nav.abrir(b.url(pagina))
        except PortalBloqueado as exc:
            res.bloqueado = True
            res.motivo = f"bloqueado na página {pagina}: {exc}"[:300]
            return res, novos
        except ErroNavegador as exc:  # network/timeout: this search is incomplete, keep going
            res.motivo = f"erro na página {pagina}: {type(exc).__name__}: {exc}"[:300]
            return res, novos
        regs, total = b.parser(html)
        if not regs and total != 0 and not releu:
            releu = True  # a slow render or an unrecognised challenge also parses to nothing
            continue
        releu = False
        res.paginas = pagina
        if total is not None and pagina == 1:
            res.total_portal = total
            if b.so_primeira:
                ultima = 1
            elif b.confia_total:
                ultima = min(b.max_paginas, max(1, math.ceil(total / b.por_pagina)))
        frescos = []
        for r in regs:  # also drops an id repeated within the same page (ZAP flight arrays)
            if r["id"] not in vistos:
                vistos.add(r["id"])
                frescos.append(r)
        novos.extend(frescos)
        print(f"  {b.fonte}/{b.nome} pág {pagina}/{ultima}: {len(regs)} lidos, {len(frescos)} novos", flush=True)
        if total == 0 or not regs:
            parou_sozinha = True
            break
        sem_novos = 0 if frescos else sem_novos + 1
        if sem_novos >= PAGINAS_SEM_NOVOS_MAX:
            parou_sozinha = True
            break
        pagina += 1
    if b.so_primeira:
        res.motivo = "só a 1ª página (o portal bloqueia a 2ª): não desativa nada"
        return res, novos
    if parou_sozinha:
        res.completo = True
    elif limite is not None and limite < ultima:
        res.motivo = f"limitado a {limite} página(s) (teste)"
    elif not b.confia_total:
        res.motivo = f"chegou ao teto de {b.max_paginas} páginas ainda achando anúncios novos"
    else:
        res.completo = True  # reached the last page the trusted total implies
    return res, novos


def coletar(tipo: str, visivel: bool = True, limite: int | None = None,
            portais: set[str] | None = None) -> dict[str, ResultadoPortal]:
    """Run every search of `tipo`; a challenge stops that portal only."""
    resultados: dict[str, ResultadoPortal] = {}
    bloqueados: set[str] = set()
    agora = datetime.now(UTC).isoformat(timespec="seconds")
    with Navegador(visivel=visivel) as nav:
        for b in buscas(tipo):
            if (portais and b.fonte not in portais) or b.fonte in bloqueados:
                continue
            rp = resultados.setdefault(b.fonte, ResultadoPortal(b.fonte))
            vistos = {r["id"] for r in rp.itens}
            rb, novos = rodar_busca(nav, b, vistos, limite)
            if rb.bloqueado:
                bloqueados.add(b.fonte)
                print(f"[BLOQUEADO] {b.fonte}: {rb.motivo}", flush=True)
            for r in novos:
                r["scraped_at"] = agora
            rp.itens.extend(novos)
            rp.buscas.append(rb)
            rp.completo = rp.completo and rb.completo
    return resultados


def salvar(tipo: str, resultados: dict[str, ResultadoPortal], inicio: datetime, parcial: bool = False) -> Path:
    """Snapshot JSON of the run (written before any DB load). A test or portal-subset run goes to its
    own time-stamped file, so it never replaces the day's full snapshot (the next day's baseline)."""
    pasta = DIR_COLETAS / inicio.astimezone().strftime("%Y-%m-%d")
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{tipo}.parcial-{inicio.astimezone():%H%M%S}.json" if parcial else f"{tipo}.json"
    caminho = pasta / nome
    doc = {
        "tipo": tipo,
        "inicio": inicio.isoformat(timespec="seconds"),
        "fim": datetime.now(UTC).isoformat(timespec="seconds"),
        "portais": {f: asdict(r) for f, r in resultados.items()},
    }
    caminho.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return caminho


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Coleta anúncios de JP com navegador visível")
    ap.add_argument("--tipo", choices=["terrenos", "apartamentos"], required=True)
    ap.add_argument("--carregar", action="store_true", help="grava no banco depois de salvar o snapshot")
    ap.add_argument("--carregar-arquivo", type=Path, help="só carrega um snapshot já salvo")
    ap.add_argument("--max-paginas", type=int, help="teste: no máximo N páginas por busca")
    ap.add_argument("--portais", type=str, help="ex.: zap,olx (padrão: todos)")
    args = ap.parse_args(argv)

    from src.scrapers.portais import carga  # DB deps only when loading

    if args.carregar_arquivo:
        print(carga.carregar_snapshot(args.carregar_arquivo))
        return 0

    inicio = datetime.now(UTC)
    portais = set(args.portais.split(",")) if args.portais else None
    resultados = coletar(args.tipo, limite=args.max_paginas, portais=portais)
    caminho = salvar(args.tipo, resultados, inicio, parcial=bool(args.max_paginas or portais))
    for f, r in resultados.items():
        print(f"{f}: {len(r.itens)} anúncios, completo={r.completo}", flush=True)
    print(f"snapshot: {caminho}", flush=True)
    if args.carregar:
        print(carga.carregar_snapshot(caminho), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
