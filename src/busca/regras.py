"""Rule parser: criteria from the prompt without the LLM (no key, timeout, bad answer).

Covers the common asks: bairro names, area ranges, "perto da praia", a land budget in R$ and
"proprietário direto". Anything it does not understand is simply not a filter.
"""
from __future__ import annotations

import re
from collections.abc import Sequence

from src.busca.criterios import DIST_ORLA_PERTO_M, PESO_MAX, Criterios, Pesos, resumo
from src.busca.texto import normalizar

# Numbers as typed in Brazil: "1.000", "2000", "3,5".
_NUM = r"(\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?)"
_M2 = r"\s*(?:M2|METROS? QUADRADOS?|METROS?)\b"
_FAIXA_AREA = re.compile(_NUM + r"\s*(?:M2\s*)?(?:A|E|-|ATE)\s*" + _NUM + _M2)
_AREA_MIN = re.compile(r"(?:ACIMA DE|MAIS DE|MINIMO DE|NO MINIMO|A PARTIR DE|PELO MENOS)\s*" + _NUM + _M2)
_AREA_MAX = re.compile(r"(?:ATE|NO MAXIMO|ABAIXO DE|MENOS DE)\s*" + _NUM + _M2)
_DINHEIRO = re.compile(r"R\$\s*" + _NUM + r"\s*(MILHOES|MILHAO|MI|MIL|K)?\b")
_PRAIA = re.compile(r"\b(PRAIA|ORLA|BEIRA[- ]MAR|PERTO DO MAR|FRENTE MAR|VISTA MAR)\b")
_DIRETO = re.compile(r"PROPRIETARIO DIRETO|DIRETO (?:COM|DO) (?:O )?(?:DONO|PROPRIETARIO)")

_MULTIPLICADOR = {"MILHOES": 1e6, "MILHAO": 1e6, "MI": 1e6, "MIL": 1e3, "K": 1e3}


def _numero(txt: str) -> float:
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", txt):
        return float(txt.replace(".", ""))
    return float(txt.replace(",", "."))


def _bairros_no_texto(texto: str, bairros: Sequence[str]) -> list[str]:
    """Bairros named in the text, longest name first, so "Altiplano Cabo Branco" beats "Cabo Branco"."""
    achados: list[str] = []
    resto = f" {texto} "
    for nome in sorted(bairros, key=lambda b: len(normalizar(b)), reverse=True):
        alvo = normalizar(nome)
        if not alvo:
            continue
        padrao = re.compile(r"(?<![A-Z0-9])" + re.escape(alvo) + r"(?![A-Z0-9])")
        if padrao.search(resto):
            achados.append(nome)
            resto = padrao.sub(" ", resto)
    return achados


def criterios_por_regras(texto: str, bairros: Sequence[str]) -> Criterios:
    t = normalizar(texto)
    area_min = area_max = orcamento = dist_orla = None
    pesos = Pesos()

    if m := _FAIXA_AREA.search(t):
        area_min, area_max = _numero(m.group(1)), _numero(m.group(2))
    else:
        if m := _AREA_MIN.search(t):
            area_min = _numero(m.group(1))
        if m := _AREA_MAX.search(t):
            area_max = _numero(m.group(1))

    if "VGV" not in t and (m := _DINHEIRO.search(t)):
        orcamento = _numero(m.group(1)) * _MULTIPLICADOR.get(m.group(2) or "", 1.0)

    if _PRAIA.search(t):
        dist_orla = DIST_ORLA_PERTO_M
        pesos = pesos.model_copy(update={"mar": PESO_MAX})

    c = Criterios(
        bairros=_bairros_no_texto(t, bairros),
        area_min=area_min,
        area_max=area_max,
        dist_orla_max_m=dist_orla,
        orcamento_terreno=orcamento,
        so_direto=bool(_DIRETO.search(t)),
        pesos=pesos,
    ).saneado(bairros)
    return c.model_copy(update={"entendi": resumo(c)})
