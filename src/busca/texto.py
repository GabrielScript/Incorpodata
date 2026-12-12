"""Text normalisation shared by the search, the score table and the rule parser."""
from __future__ import annotations

import re
import unicodedata

_NAO_ALFANUM = re.compile(r"[^A-Z0-9]")
_ESPACOS = re.compile(r"\s+")


def normalizar(texto: str | None) -> str:
    """Upper case without accents, single spaces (NFKD also turns "m²" into "M2")."""
    if not texto:
        return ""
    sem_acento = "".join(
        ch for ch in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(ch)
    )
    return _ESPACOS.sub(" ", sem_acento.upper()).strip()


def _milhar(v: float, casas: int = 0) -> str:
    """pt-BR number: 1.234.567 or 3,5."""
    s = f"{v:,.{casas}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def reais(v: float) -> str:
    """R$ 3,5 mi for millions, R$ 850.000 below that."""
    if abs(v) >= 1_000_000:
        return f"R$ {_milhar(v / 1_000_000, 1)} mi"
    return f"R$ {_milhar(v)}"


def m2(v: float) -> str:
    return f"{_milhar(v)} m²"


def metros(v: float) -> str:
    return f"{_milhar(v / 1000, 1)} km" if v >= 1000 else f"{_milhar(v)} m"


def chave_bairro(nome: str | None) -> str:
    """Matching key of a bairro name: upper, no accents, only A-Z0-9 ("Jardim Oceânia" → "JARDIMOCEANIA")."""
    return _NAO_ALFANUM.sub("", normalizar(nome))
