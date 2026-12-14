"""DeepSeek turns the developer's prompt into search criteria (JSON). It never ranks lots.

Only the prompt text is sent, after masking e-mails, CPF/CNPJ and phone numbers; no company,
user or IP goes with it, and the prompt is never logged. The system prompt is identical for every
call of a process (rules, JSON example, bairro list), so DeepSeek's prefix cache hits
(deepseek-cache-economy skill). Any failure (no key, timeout, HTTP error, blank or invalid JSON)
falls back to the rule parser, and the caller is told which one ran.
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Callable, Sequence
from functools import lru_cache

import requests
from pydantic import ValidationError

from src.busca.criterios import Criterios, resumo
from src.busca.regras import criterios_por_regras

log = logging.getLogger("incorpodata.busca")

URL = "https://api.deepseek.com/chat/completions"
# The API refuses "deepseek-v4.1-flash-1017"; on 2026-12-12 the account lists deepseek-flash and
# deepseek-v4-pro (DECISOES 29).
MODELO_PADRAO = "deepseek-flash"
TIMEOUT_S = 10.0
MAX_TOKENS = 600
TENTATIVAS = 2  # JSON mode may return blank content; one retry, then rules

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{11}\b")
# Brazilian phone numbers start with 2-9 (a 9 in front for mobiles). Two 4-digit numbers followed
# by an area or money unit ("1000-2000 m2", "3000-4000 mil") are a range, not a phone.
_TELEFONE = re.compile(
    r"(?:\(?\b\d{2}\)?[\s.-]?)?\b9?[2-9]\d{3}[\s.-]\d{4}\b"
    r"(?!\s*(?:m2|m²|m\b|metros|mil\b|mi\b|milh))",
    re.IGNORECASE,
)

Post = Callable[..., requests.Response]


def mascarar(texto: str) -> str:
    """The prompt without e-mails, CPF/CNPJ and phone numbers (they are never search criteria)."""
    texto = _EMAIL.sub("[email]", texto)
    texto = _CNPJ.sub("[documento]", texto)
    texto = _CPF.sub("[documento]", texto)
    return _TELEFONE.sub("[telefone]", texto)


_REGRAS = """You turn a Brazilian real-estate developer's request for land in João Pessoa (PB) into
search criteria. Answer with one json object and nothing else, using only these keys:

- "bairros": list of bairro names, copied exactly from the BAIRROS list below; [] when none is named.
  Map informal names to the list ("Altiplano" -> "Altiplano Cabo Branco" if that is in the list).
- "area_min", "area_max": lot area in m2, numbers or null.
- "dist_orla_max_m": maximum distance to the seafront in metres, or null. "perto da praia",
  "beira-mar" or "orla" without a number means 1000.
- "pavimentos_min": minimum number of floors the developer wants to build, or null.
- "vgv_min", "vgv_max": total sales value of the project in R$, or null.
- "orcamento_terreno": how much the developer can pay for the land in R$, or null.
- "so_direto": true only if they want land offered directly by the owner.
- "pesos": weights 0-3 for "rentabilidade" (margin / what the land is worth to a developer),
  "aproveitamento" (how much can be built), "localizacao" (sale price per m2 of the area),
  "confianca" (amount of market data) and "mar" (closeness to the sea). Defaults:
  rentabilidade 3, aproveitamento 2, localizacao 2, confianca 1, mar 0. Raise a weight only when
  the request stresses it; "perto da praia" sets mar to 3.
- "entendi": one short sentence in Brazilian Portuguese saying what you understood, without
  inventing prices, numbers or lots.

Never invent criteria the request does not state. Unknown or vague parts become null.
Money: "3 mi", "3 milhões" -> 3000000; "800 mil" -> 800000. Area: "1.000" means one thousand.

EXAMPLE INPUT: terreno de 1.000 a 2.000 m² no Bessa, perto da praia, até R$ 3 mi
EXAMPLE JSON OUTPUT:
{"bairros": ["Bessa"], "area_min": 1000, "area_max": 2000, "dist_orla_max_m": 1000,
 "pavimentos_min": null, "vgv_min": null, "vgv_max": null, "orcamento_terreno": 3000000,
 "so_direto": false, "pesos": {"rentabilidade": 3, "aproveitamento": 2, "localizacao": 2,
 "confianca": 1, "mar": 3}, "entendi": "Terrenos de 1.000 a 2.000 m² no Bessa, até 1 km da praia, para pagar até R$ 3 mi."}

BAIRROS: """


@lru_cache(maxsize=4)
def _system_prompt(bairros: tuple[str, ...]) -> str:
    return _REGRAS + "; ".join(bairros)


def system_prompt(bairros: Sequence[str]) -> str:
    """Constant per bairro list (sorted), so every request shares the cached prefix."""
    return _system_prompt(tuple(sorted(bairros)))


def _conteudo(resp: requests.Response) -> str | None:
    """The reply text, or None when the body is not the expected shape (any shape: the reply comes
    from a third party, so a malformed one must reach the rule fallback, not a 500)."""
    try:
        conteudo = resp.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    if conteudo is None:
        return ""
    return conteudo if isinstance(conteudo, str) else None


def _pedir(texto: str, bairros: Sequence[str], chave: str, post: Post) -> Criterios | None:
    corpo = {
        "model": os.getenv("DEEPSEEK_MODEL", "").strip() or MODELO_PADRAO,
        "messages": [
            {"role": "system", "content": system_prompt(bairros)},
            {"role": "user", "content": mascarar(texto)},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
    }
    for _ in range(TENTATIVAS):
        resp = post(URL, headers={"Authorization": f"Bearer {chave}"}, json=corpo, timeout=TIMEOUT_S)
        if not resp.ok:
            log.warning("deepseek respondeu HTTP %s", resp.status_code)
            return None
        conteudo = _conteudo(resp)
        if conteudo is None:
            return None
        if not conteudo.strip():
            continue
        dados = json.loads(conteudo)
        if not isinstance(dados, dict):
            return None
        return Criterios.model_validate(dados)
    return None


def interpretar(
    texto: str, bairros: Sequence[str], *, post: Post = requests.post
) -> tuple[Criterios, str]:
    """Criteria for the prompt and which interpreter produced them ("deepseek" or "regras")."""
    chave = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if chave:
        try:
            criterios = _pedir(texto, bairros, chave, post)
        except (requests.RequestException, ValueError, ValidationError) as exc:
            # ValueError covers json.JSONDecodeError. The prompt itself is never logged.
            log.warning("deepseek falhou (%s); usando regras", type(exc).__name__)
            criterios = None
        if criterios is not None:
            c = criterios.saneado(bairros)
            return (c if c.entendi else c.model_copy(update={"entendi": resumo(c)})), "deepseek"
    return criterios_por_regras(texto, bairros), "regras"
