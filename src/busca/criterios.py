"""Search criteria: the only thing the LLM produces. Every field is validated and clamped here,
so nothing the model invents reaches the SQL as anything but a bounded number or a known bairro."""
from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.busca.texto import chave_bairro, m2, metros, reais

PESO_MAX = 3
# "Perto da praia" without a distance: within 1 km of the orla line.
DIST_ORLA_PERTO_M = 1000.0
ENTENDI_MAX = 300

# Upper bounds: anything beyond is noise, not a criterion.
_AREA_MAX_M2 = 5_000_000.0
_DIST_ORLA_MAX_M = 20_000.0
_DINHEIRO_MAX = 100_000_000_000.0
_PAVIMENTOS_MAX = 60


class Pesos(BaseModel):
    """Weight (0–3) of each ranking axis. All zero means "no preference": defaults apply."""

    model_config = ConfigDict(extra="ignore")

    rentabilidade: int = 3
    aproveitamento: int = 2
    localizacao: int = 2
    confianca: int = 1
    mar: int = 0

    @field_validator("*", mode="before")
    @classmethod
    def _corta(cls, v: object) -> int:
        try:
            n = int(round(float(v)))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return 0
        return max(0, min(PESO_MAX, n))

    def vazios(self) -> bool:
        return not any(self.model_dump().values())


def _positivo(v: float | None, teto: float) -> float | None:
    if v is None or v <= 0:
        return None
    return min(float(v), teto)


class Criterios(BaseModel):
    """What the developer asked for, as filters and weights."""

    model_config = ConfigDict(extra="ignore")

    bairros: list[str] = Field(default_factory=list)
    area_min: float | None = None
    area_max: float | None = None
    dist_orla_max_m: float | None = None
    pavimentos_min: int | None = None
    vgv_min: float | None = None
    vgv_max: float | None = None
    orcamento_terreno: float | None = None
    so_direto: bool = False
    pesos: Pesos = Field(default_factory=Pesos)
    entendi: str = ""

    def saneado(self, bairros_validos: Sequence[str]) -> Criterios:
        """Copy with unknown bairros dropped (matched without accents), ranges ordered and clamped."""
        por_chave = {chave_bairro(b): b for b in bairros_validos}
        bairros: list[str] = []
        for b in self.bairros:
            nome = por_chave.get(chave_bairro(b))
            if nome is not None and nome not in bairros:
                bairros.append(nome)

        area_min = _positivo(self.area_min, _AREA_MAX_M2)
        area_max = _positivo(self.area_max, _AREA_MAX_M2)
        if area_min is not None and area_max is not None and area_min > area_max:
            area_min, area_max = area_max, area_min
        vgv_min = _positivo(self.vgv_min, _DINHEIRO_MAX)
        vgv_max = _positivo(self.vgv_max, _DINHEIRO_MAX)
        if vgv_min is not None and vgv_max is not None and vgv_min > vgv_max:
            vgv_min, vgv_max = vgv_max, vgv_min
        pav = self.pavimentos_min
        pav = None if pav is None or pav <= 0 else min(pav, _PAVIMENTOS_MAX)

        return Criterios(
            bairros=bairros,
            area_min=area_min,
            area_max=area_max,
            dist_orla_max_m=_positivo(self.dist_orla_max_m, _DIST_ORLA_MAX_M),
            pavimentos_min=pav,
            vgv_min=vgv_min,
            vgv_max=vgv_max,
            orcamento_terreno=_positivo(self.orcamento_terreno, _DINHEIRO_MAX),
            so_direto=self.so_direto,
            pesos=Pesos() if self.pesos.vazios() else self.pesos,
            entendi=" ".join(self.entendi.split())[:ENTENDI_MAX],
        )


class CriteriosManuais(BaseModel):
    """Filters the developer set by hand on the search screen. They win over the LLM."""

    model_config = ConfigDict(extra="forbid")

    bairros: list[str] | None = Field(None, max_length=20)
    area_min: float | None = Field(None, ge=0)
    area_max: float | None = Field(None, ge=0)
    perto_da_praia: bool | None = None
    orcamento_terreno: float | None = Field(None, ge=0)
    so_direto: bool | None = None

    def vazio(self) -> bool:
        return all(v in (None, [], False) for v in self.model_dump().values())


def mesclar(base: Criterios, manual: CriteriosManuais | None) -> Criterios:
    """`base` (from the prompt) with every filter the developer set by hand on top."""
    if manual is None:
        return base
    dados = base.model_dump()
    if manual.bairros:
        dados["bairros"] = manual.bairros
    for campo in ("area_min", "area_max", "orcamento_terreno"):
        valor = getattr(manual, campo)
        if valor is not None:
            dados[campo] = valor
    if manual.so_direto is not None:
        dados["so_direto"] = manual.so_direto
    if manual.perto_da_praia:
        dados["dist_orla_max_m"] = dados["dist_orla_max_m"] or DIST_ORLA_PERTO_M
        dados["pesos"]["mar"] = PESO_MAX
    elif manual.perto_da_praia is False:
        dados["dist_orla_max_m"] = None
        dados["pesos"]["mar"] = 0
    return Criterios.model_validate(dados)


def resumo(c: Criterios) -> str:
    """Plain pt-BR summary of the criteria, used when the LLM gave none (or did not run)."""
    partes: list[str] = []
    if c.bairros:
        partes.append(", ".join(c.bairros))
    else:
        partes.append("toda João Pessoa")
    if c.area_min is not None and c.area_max is not None:
        partes.append(f"de {m2(c.area_min)} a {m2(c.area_max)}")
    elif c.area_min is not None:
        partes.append(f"a partir de {m2(c.area_min)}")
    elif c.area_max is not None:
        partes.append(f"até {m2(c.area_max)}")
    if c.dist_orla_max_m is not None:
        partes.append(f"até {metros(c.dist_orla_max_m)} da orla")
    if c.orcamento_terreno is not None:
        partes.append(f"terreno perto de {reais(c.orcamento_terreno)}")
    if c.pavimentos_min is not None:
        partes.append(f"pelo menos {c.pavimentos_min} pavimentos")
    if c.so_direto:
        partes.append("só proprietário direto")
    return "Terrenos vagos em " + "; ".join(partes) + "."
