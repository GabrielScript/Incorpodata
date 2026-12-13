"""Lógica pura da ficha de viabilidade (sem DB) — o moat, por isso testada.

Em João Pessoa a altura/nº de pavimentos é ESPACIAL (linha tangente na faixa de 500m da
orla + IPHAEP + barreira do Cabo Branco), não vem da zona. Aqui traduzimos as flags por lote
(geo.lote_restricao) num rótulo legível. Ordem = mais restritivo primeiro.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

# Premissas do estudo de massa (o incorporador ajusta; aqui são defaults transparentes).
EFICIENCIA_PADRAO = 0.80          # área privativa ÷ área construída (desconta circulação/comum)
PAVIMENTOS_PREMISSA_PADRAO = 4    # altura em JP é ESPACIAL; sem a camada carregada, premissa baixa

# Premissas do involutivo (valor residual = "quanto pagar"). O incorporador ajusta; defaults
# transparentes p/ ranquear lotes em massa. Custos abaixo são % do VGV (receita).
MARGEM_ALVO_PADRAO = 0.20          # lucro mínimo sobre VGV que o terreno precisa deixar
# Taxes: RET on an incorporação with patrimônio de afetação stays 4% of receipts in 2027 (checked
# 10/12/2026): IRPJ/CSLL 1.92% (Lei 10.931/2004, art. 4º) + IBS/CBS 2.08% (LC 214/2025, art. 485, I,
# as worded by LC 227/2026; RET option must be in effect before 01/01/2029). +2% buffer for extras.
IMPOSTOS_PCT_PADRAO = 0.06
COMERCIALIZACAO_PCT_PADRAO = 0.05  # corretagem + marketing
INDIRETOS_PCT_PADRAO = 0.05        # projetos, legalização, incorporação, admin de obra
# Construction cost used to rank lots that have no cost of their own. Base: CUB-PB R-8 Normal
# standard, official Sinduscon-JP table (NBR 12.721:2006), November/2026, read from CBIC's
# cub.org.br report issued 12/12/2026: R$ 1,729.07/m² (Oct/2026 R$ 1,727.12; May/2026 R$ 1,692.01).
# The table's own note says the CUB EXCLUDES foundations, elevators, installations (A/C...),
# design fees and the builder's and developer's pay. A ~1.6x uplift (builder BDI + elevator +
# foundations + design) gives ≈ R$ 2,770/m². This is the residual's MOST sensitive assumption,
# so the lot sheet always shows it and the developer calibrates it to their own cost book.
# Sanity: land/VGV ~15-20% on an average lot. Update CUB_PB_R8N each month: cub.org.br (PB,
# Sinduscon-João Pessoa) publishes it before sindusconjp.com.br.
CUB_PB_R8N = 1729.07
UPLIFT_SOBRE_CUB = 1.6
CUSTO_OBRA_M2_PADRAO = round(CUB_PB_R8N * UPLIFT_SOBRE_CUB, -1)  # R$/m² built area (mid-standard high-rise JP)

# Cost drift: the only public proxy for "budget variance" (a real budget standard deviation needs
# the builder's own finished-job budgets). CUB-PB R-8 Normal, Sinduscon-JP: May/2026 → Nov/2026.
CUB_PB_R8N_BASE = 1692.01
CUB_PB_R8N_BASE_REF = "mai/2026"
CUB_PB_R8N_REF = "nov/2026"
CUB_PB_MESES = 6
# Cost sensitivity band shown on the lot sheet (±10% on the construction cost per m²).
SENSIBILIDADE_CUSTO_PCT = 0.10

# Bounds for the premises the user can change on the lot sheet (the API validates with these).
CUSTO_OBRA_M2_MIN, CUSTO_OBRA_M2_MAX = 500.0, 20000.0
MARGEM_ALVO_MIN, MARGEM_ALVO_MAX = 0.0, 0.60
EFICIENCIA_MIN, EFICIENCIA_MAX = 0.30, 1.0


def variacao_cub(
    cub_atual: float = CUB_PB_R8N, cub_base: float = CUB_PB_R8N_BASE, meses: int = CUB_PB_MESES
) -> tuple[float, float]:
    """CUB change over the window and the same change annualized (compound), both as fractions."""
    periodo = cub_atual / cub_base - 1.0
    anual = (1.0 + periodo) ** (12.0 / meses) - 1.0
    return periodo, anual


@dataclass(frozen=True)
class Premissas:
    """The three study premises the developer can calibrate on the lot sheet."""
    custo_obra_m2: float = CUSTO_OBRA_M2_PADRAO
    margem_alvo: float = MARGEM_ALVO_PADRAO
    eficiencia: float = EFICIENCIA_PADRAO

    def __post_init__(self) -> None:
        if not CUSTO_OBRA_M2_MIN <= self.custo_obra_m2 <= CUSTO_OBRA_M2_MAX:
            raise ValueError(f"custo_obra_m2 fora de [{CUSTO_OBRA_M2_MIN}, {CUSTO_OBRA_M2_MAX}]")
        if not MARGEM_ALVO_MIN <= self.margem_alvo <= MARGEM_ALVO_MAX:
            raise ValueError(f"margem_alvo fora de [{MARGEM_ALVO_MIN}, {MARGEM_ALVO_MAX}]")
        if not EFICIENCIA_MIN <= self.eficiencia <= EFICIENCIA_MAX:
            raise ValueError(f"eficiencia fora de [{EFICIENCIA_MIN}, {EFICIENCIA_MAX}]")

    @property
    def padrao(self) -> bool:
        return self == Premissas()

# Guarda de plausibilidade: acima disto o "lote" é gleba/ZEPA/área institucional, não lote
# urbano edificável. Distribuição real de João Pessoa (186 mil lotes): mediana ~223 m², p99
# ~5.000 m², max 5,14 milhões m². 30.000 m² isola a cauda (~0,17% dos lotes) sem pegar lote
# grande legítimo. VGV nesses é suprimido — área × TO% × R$/m² numa gleba de hectares cospe
# bilhões sem sentido de incorporação. Conferido no Neon em 21/09/2026: dos 322 acima do limiar,
# nenhum polígono contém outros lotes (não é quadra desenhada como lote) e ~40% dos vagos são
# ZEPA — é gleba real, não erro de cadastro; por isso o aviso não manda "conferir geometria".
AREA_LOTE_SUSPEITA_M2 = 30000.0


def geometria_suspeita(area_geom_m2: float | None) -> bool:
    """True se a área do lote é grande demais p/ ser lote urbano edificável (gleba/ZEPA)."""
    return area_geom_m2 is not None and area_geom_m2 > AREA_LOTE_SUSPEITA_M2


def aviso_area_grande(area_geom_m2: float | None, sigla: str | None) -> str | None:
    """Por que o VGV foi suprimido, em linguagem de incorporador; None se a guarda não dispara.

    ZEPA segue a LUOS (config/luos_parametros.csv): ZEPA-1 = uso conforme plano de manejo,
    sem TO; ZEPA-2/3 = TO 40% com licenciamento ambiental. Fora de ZEPA é gleba: precisa de
    parcelamento (Lei 6.766/79) antes de incorporar. O % de doação de áreas públicas vem da lei
    municipal desde a Lei 9.785/99 — por isso não citamos número.
    """
    if area_geom_m2 is None or not geometria_suspeita(area_geom_m2):
        return None
    ha = f"{area_geom_m2 / 10_000:.1f}".replace(".", ",")
    zona = re.sub(r"[^A-Z0-9]", "", (sigla or "").upper())
    if zona.startswith("ZEPA"):
        regra = (
            "uso conforme plano de manejo"
            if zona == "ZEPA1"
            else "ocupação sujeita a licenciamento ambiental"
        )
        return (
            f"Zona Especial de Proteção Ambiental ({zona}), {ha} ha — {regra}. "
            "VGV de prédio único não se aplica."
        )
    return (
        f"Gleba de {ha} ha — precisa de parcelamento do solo (Lei 6.766/79 e lei municipal) "
        "antes de incorporar, e parte da área vira vias e áreas públicas. "
        "VGV de prédio único não se aplica."
    )


# Alertas de "vago que talvez não seja vago/edificável" (geo.lote_alerta, calculado por
# src/ingest/alertas_lotes.py contra camadas do próprio Filipeia). Auditoria de 28/09/2026:
# 2.279 dos 23.682 vagos têm >25% da área sob edificação mapeada (o IPTU diz TERRITORIAL);
# 41 têm >25% dentro de rio/lagoa (loteamento no papel sobre água). Abaixo de 25% é, na maior
# parte, desalinhamento de desenho com o vizinho — não alerta.
ALERTA_EDIFICADO_PCT = 25.0
ALERTA_AGUA_PCT = 25.0
# Preservation strip (APP, Código Florestal, Lei 12.651/2012 art. 4º): the mapped water plus at
# least 30 m around rivers and lakes, measured by alertas_lotes (the GeoServer's own APP layer is
# broken since 12/2026). Wide rivers (Paraíba, Sanhauá) have wider strips, so this is a floor.
# Audit of 10/12/2026: 501 vacant lots above 25%, 318 of them with no other water/river alert.
ALERTA_APP_PCT = 25.0
# Protected area: integral-protection conservation unit (SNUC, Lei 9.985/2000 art. 8: e.g. RVS Mata
# do Buraquinho, Parque Estadual das Trilhas) or municipal park, measured by alertas_lotes. Audit of
# 10/12/2026: 146 vacant lots with no other alert lay almost wholly inside one (a paper subdivision
# inside Mata do Buraquinho, lots on the old Aeroclube runway in Parque da Cidade...).
ALERTA_PROTEGIDA_PCT = 25.0
# Land cover seen by the DL model on the 2021 orthophoto (geo.lote_cobertura_dl, loaded by
# src/ingest/cobertura_dl.py; big vacant lots only, >= 1,000 m² buildable or with Sentinel-2
# vegetation loss). It sees what the city's building layer misses: paved yards, parking lots,
# sheds. "Construído" = building + pavement. Audit of 11/12/2026 on the prod copy: 247 vacant lots
# above 25% built-up (74 with no other alert) and 3 above 25% water (2 with no other alert).
ALERTA_DL_CONSTRUIDO_PCT = 25.0
ALERTA_DL_AGUA_PCT = 25.0
DL_FOTO_ANO = 2021


def tem_alerta_dl(dl_construido_pct: float | None, dl_agua_pct: float | None) -> bool:
    """True when the DL model sees the lot mostly built-up/paved or under water in 2021."""
    return (dl_construido_pct or 0.0) > ALERTA_DL_CONSTRUIDO_PCT or (
        dl_agua_pct or 0.0
    ) > ALERTA_DL_AGUA_PCT


def avisos_alerta_dl(
    dl_edificacao_pct: float | None,
    dl_pavimento_pct: float | None,
    dl_agua_pct: float | None,
    ja_tem_edificado: bool = False,
    ja_tem_agua: bool = False,
) -> list[str]:
    """Lot-sheet notices from the DL land cover. Skips what a city-layer notice already says."""
    avisos: list[str] = []
    edif = dl_edificacao_pct or 0.0
    pav = dl_pavimento_pct or 0.0
    if edif + pav > ALERTA_DL_CONSTRUIDO_PCT:
        if pav >= edif:
            avisos.append(
                f"Pátio ou estacionamento: {pav:.0f}% do lote aparece pavimentado"
                + (f" e {edif:.0f}% construído" if edif >= 5 else "")
                + f" na foto aérea de {DL_FOTO_ANO} (modelo de cobertura do solo), embora o "
                "cadastro diga vago. Confira no satélite antes de seguir."
            )
        elif not ja_tem_edificado:
            avisos.append(
                f"Possível construção: {edif + pav:.0f}% do lote aparece construído ou pavimentado "
                f"na foto aérea de {DL_FOTO_ANO} (modelo de cobertura do solo), embora o cadastro "
                "diga vago. Confira no satélite ou no Street View antes de seguir."
            )
    if (dl_agua_pct or 0.0) > ALERTA_DL_AGUA_PCT and not ja_tem_agua:
        avisos.append(
            f"{dl_agua_pct:.0f}% do lote aparece como água (lagoa, açude ou alagado) na foto aérea "
            f"de {DL_FOTO_ANO} (modelo de cobertura do solo): essa parte não é edificável."
        )
    return avisos


def tem_alerta(
    pct_edificado: float | None,
    pct_agua: float | None,
    corta_rio: bool | None,
    pct_app: float | None = None,
    pct_protegida: float | None = None,
) -> bool:
    """True se o lote vago tem sinal de construção, de água, de rio, de faixa de preservação ou
    de área protegida (unidade de conservação de proteção integral ou parque municipal)."""
    return (
        (pct_edificado or 0.0) > ALERTA_EDIFICADO_PCT
        or (pct_agua or 0.0) > ALERTA_AGUA_PCT
        or bool(corta_rio)
        or (pct_app or 0.0) > ALERTA_APP_PCT
        or (pct_protegida or 0.0) > ALERTA_PROTEGIDA_PCT
    )


def _milhar(valor: float) -> str:
    return f"{valor:,.0f}".replace(",", ".")


def avisos_alerta(
    pct_edificado: float | None,
    n_edificacoes: int | None,
    pct_agua: float | None,
    corta_rio: bool | None,
    pct_app: float | None = None,
    area_m2: float | None = None,
    pct_protegida: float | None = None,
    protegida_nome: str | None = None,
) -> list[str]:
    """Avisos da ficha, em linguagem de incorporador. Vazio se nada dispara."""
    avisos: list[str] = []
    if (pct_protegida or 0.0) > ALERTA_PROTEGIDA_PCT:
        onde = protegida_nome or "uma área protegida"
        fora = (
            f" Fora dela sobram ~{_milhar(area_m2 * (1 - pct_protegida / 100))} m² de {_milhar(area_m2)} m²."
            if area_m2 and pct_protegida < 100 else ""
        )
        avisos.append(
            f"{pct_protegida:.0f}% do lote fica dentro de {onde} (unidade de conservação de proteção "
            "integral ou parque municipal, no mapa da prefeitura). Nessas áreas a construção em regra "
            "não é permitida ou depende do plano de manejo: confirme com o órgão gestor e com a "
            f"matrícula antes de seguir.{fora}"
        )
    if (pct_edificado or 0.0) > ALERTA_EDIFICADO_PCT:
        n = n_edificacoes or 0
        qtd = f" ({n} edificaç{'ão' if n == 1 else 'ões'})" if n else ""
        avisos.append(
            f"Possível construção: {pct_edificado:.0f}% da área aparece coberta por edificações "
            f"no mapeamento da prefeitura{qtd}, embora o cadastro diga vago. "
            "Confira no satélite ou no Street View antes de seguir."
        )
    if (pct_agua or 0.0) > ALERTA_AGUA_PCT:
        avisos.append(
            f"{pct_agua:.0f}% do lote fica dentro de rio, lagoa ou área alagada mapeada pela "
            "prefeitura — essa parte não é edificável (APP)."
        )
    em_app = (pct_app or 0.0) > ALERTA_APP_PCT
    if em_app:
        util = (
            f" Área útil estimada: ~{_milhar(area_m2 * (1 - pct_app / 100))} m² de {_milhar(area_m2)} m²."
            if area_m2 else ""
        )
        avisos.append(
            f"{pct_app:.0f}% do lote fica na faixa de preservação permanente (APP), somando a água "
            "mapeada e a faixa mínima de 30 m em volta de rios e lagoas (Código Florestal)."
            f"{util} Rio largo tem faixa maior: confirme com o levantamento."
        )
    if corta_rio and not em_app:  # the APP notice already measures what the river takes
        avisos.append(
            "Um curso d'água atravessa o lote: a faixa de APP ao longo dele reduz a área útil."
        )
    return avisos


# Orla height rule in force since the MPPB × Prefeitura TAC of 09/12/2026: Decreto 9.718/2021,
# art. 54 §2º + LC 164/2024 art. 176 §2º. The height starts at 12.90 m at the start of the 500 m
# strip and rises in a straight line (the "linha tangente") to at most 35.00 m at its end; the
# last floor counts when the line passes more than half of its pé-direito. It replaces the 9
# fixed-height bands of LUOS art. 62, struck down by the TJPB (ADI 0815914-43.2024.8.15.0000).
# The strip's official start mark comes from each project's georeferenced survey (TAC §3); we
# measure from the sea edge of the Filipeia strip layer, so the height is an estimate.
ORLA_ALTURA_INICIO_M = 12.90
ORLA_ALTURA_FIM_M = 35.00
ORLA_FAIXA_M = 500.0
PE_DIREITO_M = 3.0  # floor-to-floor height assumed to turn metres into floors


def altura_max_orla_m(dist_inicio_faixa_m: float) -> float:
    """Max height (m) on the tangent line at a distance from the start of the 500 m strip."""
    d = min(max(dist_inicio_faixa_m, 0.0), ORLA_FAIXA_M)
    return ORLA_ALTURA_INICIO_M + (ORLA_ALTURA_FIM_M - ORLA_ALTURA_INICIO_M) * d / ORLA_FAIXA_M


def pavimentos_max(altura_m: float, pe_direito_m: float = PE_DIREITO_M) -> int:
    """Floors under a height cap; the last one counts if the cap passes MORE than half of it.

    Floor k spans [(k−1)·pd, k·pd] and is allowed iff altura > (k−1)·pd + pd/2,
    i.e. k < altura/pd + 1/2 → the largest such integer.
    """
    return max(math.ceil(altura_m / pe_direito_m + 0.5) - 1, 0)


def pavimentos_do_lote(pavimentos_max_orla: int | None) -> tuple[int, str]:
    """Floors used in the VGV and where they come from: ("orla" | "premissa").

    Inside the orla strip the tangent line gives the legal maximum, so the VGV uses it
    (Gabriel's call, 10/12/2026). Elsewhere height is not modelled per lot yet → the premise.
    """
    if pavimentos_max_orla is not None and pavimentos_max_orla >= 1:
        return pavimentos_max_orla, "orla"
    return PAVIMENTOS_PREMISSA_PADRAO, "premissa"


def residual_para_ranking(residual_por_pavimento: float) -> float:
    """Residual on the SAME floor basis for every lot (the premise), used only to sort the ranking.

    The ficha's residual uses the orla tangent line's maximum (up to 12 floors) inside the strip and
    the 4-floor premise elsewhere, including 'altura livre' lots whose height is not capped at all.
    Sorting on that put orla lots on top because of the height model, not the land (review
    2026-12-11). The residual is linear in floors (residual_total = residual_por_pavimento x floors),
    so this is the residual every lot would have under the premise.
    """
    return residual_por_pavimento * PAVIMENTOS_PREMISSA_PADRAO


def _m(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")


def altura_label(
    faixa_orla: str | None,
    em_centro_historico: bool,
    em_barreira: bool,
    altura_livre: bool | None,
    dist_orla_m: float | None = None,
) -> str:
    """Rótulo humano da restrição de altura do lote.

    `faixa_orla` only says the lot is inside the 500 m strip; the 9-band label it carries is
    the struck-down LUOS art. 62 rule, so it is not shown. `dist_orla_m` = distance from the
    lot's point nearest the sea to the start of the strip (the most restrictive point).
    """
    if em_centro_historico:
        return "Restrito — IPHAEP (centro histórico)"
    if em_barreira:
        return "Restrito — barreira do Cabo Branco"
    if faixa_orla:
        if dist_orla_m is None:
            return (
                "Orla — linha tangente de 12,90 m (início da faixa de 500 m) a 35 m "
                "(fim), TAC de 09/12/2026"
            )
        h = altura_max_orla_m(dist_orla_m)
        return (
            f"Orla — até {_m(h)} m (~{pavimentos_max(h)} pavimentos) pela linha tangente "
            "no ponto do lote mais perto do mar (TAC de 09/12/2026; estimativa)"
        )
    if altura_livre:
        return "Livre — limitada pelos recuos"
    return "A confirmar"


@dataclass(frozen=True)
class VGVEstimate:
    """Estudo de massa rápido por lote: envelope LUOS × R$/m² de venda do bairro.

    Headline sólido = `vgv_por_pavimento` (não depende de altura). O `vgv_total` usa a
    premissa `pavimentos` (altura em JP é espacial e ainda não modelada por lote).
    """
    preco_m2_venda: float
    eficiencia: float
    pavimentos: int
    area_projecao_m2: float
    area_privativa_pavto_m2: float
    vgv_por_pavimento: float
    area_construida_m2: float
    area_privativa_total_m2: float
    vgv_total: float
    # Faixa (Q1–Q3 do preço): combate a falsa precisão da mediana. None quando sem quartis.
    vgv_por_pavimento_min: float | None
    vgv_por_pavimento_max: float | None
    vgv_total_min: float | None
    vgv_total_max: float | None
    custo_terreno: float | None
    custo_obra_m2: float | None
    custo_obra: float | None
    margem: float | None
    margem_pct: float | None


def estimar_vgv(
    area_projecao_max_m2: float | None,
    preco_m2_venda: float | None,
    pavimentos: int = PAVIMENTOS_PREMISSA_PADRAO,
    eficiencia: float = EFICIENCIA_PADRAO,
    custo_obra_m2: float | None = None,
    custo_terreno: float | None = None,
    preco_m2_q1: float | None = None,
    preco_m2_q3: float | None = None,
) -> VGVEstimate | None:
    """VGV potencial do lote. None se faltar projeção/preço ou premissa inválida.

    VGV/pavto = projeção_térreo × eficiência × R$/m². Total = VGV/pavto × pavimentos.
    Com Q1/Q3 do preço sai uma FAIXA (min/max) — honestidade contra a falsa precisão de
    um único número. Margem só sai com custo de obra (dominante); terreno entra se informado.
    """
    if not area_projecao_max_m2 or area_projecao_max_m2 <= 0:
        return None
    if not preco_m2_venda or preco_m2_venda <= 0:
        return None
    if pavimentos < 1:
        return None

    area_privativa_pavto = area_projecao_max_m2 * eficiencia
    vgv_por_pavimento = area_privativa_pavto * preco_m2_venda
    area_construida = area_projecao_max_m2 * pavimentos
    area_privativa_total = area_privativa_pavto * pavimentos
    vgv_total = vgv_por_pavimento * pavimentos

    vgv_pp_min = area_privativa_pavto * preco_m2_q1 if preco_m2_q1 else None
    vgv_pp_max = area_privativa_pavto * preco_m2_q3 if preco_m2_q3 else None
    vgv_total_min = vgv_pp_min * pavimentos if vgv_pp_min is not None else None
    vgv_total_max = vgv_pp_max * pavimentos if vgv_pp_max is not None else None

    custo_obra = area_construida * custo_obra_m2 if custo_obra_m2 else None
    margem = margem_pct = None
    if custo_obra is not None:
        margem = vgv_total - custo_obra - (custo_terreno or 0)
        margem_pct = margem / vgv_total if vgv_total else None

    return VGVEstimate(
        preco_m2_venda=preco_m2_venda,
        eficiencia=eficiencia,
        pavimentos=pavimentos,
        area_projecao_m2=area_projecao_max_m2,
        area_privativa_pavto_m2=area_privativa_pavto,
        vgv_por_pavimento=vgv_por_pavimento,
        area_construida_m2=area_construida,
        area_privativa_total_m2=area_privativa_total,
        vgv_total=vgv_total,
        vgv_por_pavimento_min=vgv_pp_min,
        vgv_por_pavimento_max=vgv_pp_max,
        vgv_total_min=vgv_total_min,
        vgv_total_max=vgv_total_max,
        custo_terreno=custo_terreno,
        custo_obra_m2=custo_obra_m2,
        custo_obra=custo_obra,
        margem=margem,
        margem_pct=margem_pct,
    )


# ───────── valor residual (involutivo): "quanto pagar" pelo terreno ─────────
# O terreno vale o RESÍDUO do VGV depois de obra, impostos, comercialização, indiretos e a
# margem-alvo. É o inverso do VGV e o número que decide a originação (Job 3 do spec).
@dataclass(frozen=True)
class ResidualEstimate:
    """Máximo a pagar pelo terreno p/ atingir a margem-alvo. Espelha a faixa Q1–Q3 do VGV."""
    custo_obra_m2: float
    margem_alvo: float
    custos_indiretos_pct: float        # soma impostos + comercialização + indiretos (% do VGV)
    # Por pavimento = headline robusto (independe da premissa de altura, espacial em JP).
    residual_por_pavimento: float
    residual_por_pavimento_min: float | None
    residual_por_pavimento_max: float | None
    # Total = sob a premissa de pavimentos.
    residual_total: float
    residual_total_min: float | None
    residual_total_max: float | None
    terreno_pct_vgv: float | None      # residual_total ÷ vgv_total (régua de bolso 15–20%)
    # Barganha (só com anúncio casado): gap entre o que cabe pagar e o preço pedido.
    preco_pedido: float | None
    gap_pct: float | None              # (residual − pedido) ÷ residual ; >0 cabe, <0 caro
    cabe_no_bolso: bool | None
    # Cost-side readings (spreadsheet "custo de obra / VGV", reference 40–55%).
    custo_obra_total: float = 0.0
    custo_obra_pct_vgv: float | None = None
    # Sale price per private m² at which the residual is zero: below it, no land price works.
    preco_equilibrio_m2: float | None = None
    # Residual with the construction cost per m² moved down / up by `sensibilidade_custo_pct`.
    sensibilidade_custo_pct: float = SENSIBILIDADE_CUSTO_PCT
    residual_total_custo_menor: float | None = None
    residual_total_custo_maior: float | None = None


def preco_equilibrio_m2(custo_obra_m2: float, eficiencia: float, fator: float) -> float | None:
    """Sale R$/m² (private) where VGV × fator equals the construction cost: residual = 0.

    Per built m²: preço × eficiência × fator = custo_obra_m2. None when costs plus target
    margin eat the whole VGV (fator ≤ 0): then no price makes the lot work.
    """
    if fator <= 0 or eficiencia <= 0:
        return None
    return custo_obra_m2 / (eficiencia * fator)


def estimar_residual(
    vgv: VGVEstimate,
    custo_obra_m2: float = CUSTO_OBRA_M2_PADRAO,
    margem_alvo: float = MARGEM_ALVO_PADRAO,
    impostos_pct: float = IMPOSTOS_PCT_PADRAO,
    comercializacao_pct: float = COMERCIALIZACAO_PCT_PADRAO,
    indiretos_pct: float = INDIRETOS_PCT_PADRAO,
    preco_pedido: float | None = None,
) -> ResidualEstimate:
    """Valor residual do terreno a partir de um VGV já estimado (método involutivo).

    residual = VGV × (1 − custos% − margem) − área_construída × custo_obra_m2.
    O custo de obra é FIXO (não depende do preço de venda), então a faixa Q1–Q3 do VGV se
    propaga direto — e pode cruzar o zero (lote inviável no piso da faixa). `gap_pct` só sai
    com preço pedido E residual positivo (barganha sem residual positivo não tem sentido).
    """
    custos_pct = impostos_pct + comercializacao_pct + indiretos_pct
    fator = 1.0 - custos_pct - margem_alvo
    obra_pp = vgv.area_projecao_m2 * custo_obra_m2

    res_pp = vgv.vgv_por_pavimento * fator - obra_pp
    res_total = res_pp * vgv.pavimentos

    res_pp_min = (
        vgv.vgv_por_pavimento_min * fator - obra_pp
        if vgv.vgv_por_pavimento_min is not None else None
    )
    res_pp_max = (
        vgv.vgv_por_pavimento_max * fator - obra_pp
        if vgv.vgv_por_pavimento_max is not None else None
    )
    res_total_min = res_pp_min * vgv.pavimentos if res_pp_min is not None else None
    res_total_max = res_pp_max * vgv.pavimentos if res_pp_max is not None else None

    terreno_pct = res_total / vgv.vgv_total if vgv.vgv_total else None

    gap_pct = cabe = None
    if preco_pedido is not None and res_total > 0:
        gap_pct = (res_total - preco_pedido) / res_total
        cabe = gap_pct >= 0

    obra_total = obra_pp * vgv.pavimentos
    obra_pct = obra_total / vgv.vgv_total if vgv.vgv_total else None
    # The cost is linear in the residual: moving it ±s shifts the residual by ∓s × obra.
    s = SENSIBILIDADE_CUSTO_PCT
    res_custo_menor = res_total + s * obra_total
    res_custo_maior = res_total - s * obra_total

    return ResidualEstimate(
        custo_obra_m2=custo_obra_m2,
        margem_alvo=margem_alvo,
        custos_indiretos_pct=custos_pct,
        residual_por_pavimento=res_pp,
        residual_por_pavimento_min=res_pp_min,
        residual_por_pavimento_max=res_pp_max,
        residual_total=res_total,
        residual_total_min=res_total_min,
        residual_total_max=res_total_max,
        terreno_pct_vgv=terreno_pct,
        preco_pedido=preco_pedido,
        gap_pct=gap_pct,
        cabe_no_bolso=cabe,
        custo_obra_total=obra_total,
        custo_obra_pct_vgv=obra_pct,
        preco_equilibrio_m2=preco_equilibrio_m2(custo_obra_m2, vgv.eficiencia, fator),
        sensibilidade_custo_pct=s,
        residual_total_custo_menor=res_custo_menor,
        residual_total_custo_maior=res_custo_maior,
    )


# ───────── preço de referência: comps no RAIO do lote, com fallback p/ o bairro ─────────
# Mediana do bairro inteiro mascara variância intra-bairro (frente-mar × fundo). Preferimos
# a estatística dos comps perto do lote; só caímos no bairro quando o raio tem poucos comps.
N_MIN_RAIO = 5  # mínimo de comps no raio p/ confiar nele em vez do bairro


@dataclass(frozen=True)
class PrecoStats:
    """Estatística de R$/m² de uma amostra de comps (raio do lote OU bairro)."""
    preco_m2: float          # mediana
    q1: float | None
    q3: float | None
    n: int


@dataclass(frozen=True)
class PrecoRef:
    """Preço de referência escolhido + de onde veio (transparência na ficha)."""
    preco_m2: float
    q1: float | None
    q3: float | None
    n: int
    fonte: str               # 'raio' | 'bairro'


def escolher_preco_ref(
    raio: PrecoStats | None,
    bairro: PrecoStats | None,
    n_min: int = N_MIN_RAIO,
) -> PrecoRef | None:
    """Usa o raio quando tem comps suficientes (n ≥ n_min); senão cai no bairro. None se nada."""
    if raio is not None and raio.n >= n_min:
        return PrecoRef(raio.preco_m2, raio.q1, raio.q3, raio.n, "raio")
    if bairro is not None and bairro.n > 0:
        return PrecoRef(bairro.preco_m2, bairro.q1, bairro.q3, bairro.n, "bairro")
    return None


# ───────── IncorpoScore: ranking 0–100 das melhores oportunidades ─────────
# Nota composta de 4 eixos, cada um normalizado 0–1 por função de transferência com âncoras
# EXPLÍCITAS (não percentil) — assim a nota de um lote é estável e calculável sozinha, sem
# depender da coorte. As âncoras seguem o playbook do AREA_LOTE_SUSPEITA_M2: A CALIBRAR com a
# distribuição real de JP (1 query de quantis). Transparência: a ficha mostra a decomposição.
SCORE_W_RENTABILIDADE = 0.35
SCORE_W_APROVEITAMENTO = 0.25
SCORE_W_LOCALIZACAO = 0.25
SCORE_W_CONFIANCA = 0.15

# Âncoras CALIBRADAS contra a distribuição real (Neon, 2026-06-28): 23.329 lotes rankeáveis
# (TERRITORIAL, com zona, área<30k), 77% com preço de bairro. Percentis no servidor.
# aprov_ratio real (proj×0,8×preço_bairro÷área): P10≈1.364 · P50≈1.612 · P90≈3.568 · P95≈4.639.
# Faixa P10→P95 espalha o miolo e só o decil-topo (frente-mar denso) satura.
APROV_VGV_M2_LOW = 1350.0      # VGV/pavto por m² de terreno → nota 0  (≈P10 do estoque real)
APROV_VGV_M2_HIGH = 4600.0     # → nota 1                              (≈P95; antes 4000 já saturava)
# preço/m² por lote (mediana do bairro do lote): P10≈3.100 · P50≈3.516 · P90≈8.920 · P95≈9.504.
# LOW=4000 (valor antigo) ficava ACIMA da mediana → metade dos lotes pontuava 0; corrigido p/ P10.
LOC_PRECO_M2_LOW = 3100.0      # R$/m² de venda do bairro → nota 0      (≈P10 do estoque real)
LOC_PRECO_M2_HIGH = 11000.0    # → nota 1 (acima do P95 de lote; só frente-mar premium satura)
SCORE_GAP_FULL = 0.40          # gap de barganha (±) que satura a rentabilidade
# terreno/VGV (involutivo) chega a ~43% nos lotes viáveis; 15-20% é o NORMAL (benchmark do spec),
# não o teto. Saturar em 0,20 empatava todo o quartil viável → teto em 0,40 reabre a discriminação.
SCORE_TERRENO_PCT_FULL = 0.40  # terreno/VGV que satura a rentabilidade estrutural (sem anúncio)
CONF_N_MIN = 5                 # n de comps → nota 0,3
CONF_N_FULL = 30               # n de comps → nota 1,0
CONF_IQR_FULL = 0.60           # IQR relativo (q3−q1)/mediana que zera a confiança
SCORE_PENALIDADE_ALTURA = 0.70  # multiplicador p/ altura restrita (IPHAEP/barreira)


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


@dataclass(frozen=True)
class ScoreBreakdown:
    """IncorpoScore 0–100 + decomposição (cada eixo 0–10) p/ transparência na ficha."""
    total: float
    rentabilidade: float
    aproveitamento: float
    localizacao: float
    confianca: float
    penalidade_altura: bool


def incorpo_score(
    vgv_por_pavimento: float,
    area_lote_m2: float,
    preco_m2: float,
    n_comps: int,
    terreno_pct_vgv: float | None,
    gap_pct: float | None,
    q1: float | None = None,
    q3: float | None = None,
    em_centro_historico: bool = False,
    em_barreira: bool = False,
) -> ScoreBreakdown:
    """Nota de atratividade do lote. Pressupõe lote ranqueável (VGV/zona; suspeita já filtrada).

    Rentabilidade: gap de barganha (com anúncio) ou terreno/VGV (sem). Aproveitamento: VGV/pavto
    por m² de terreno. Localização: nível de preço (tendência de valorização entra na fase C).
    Confiança: n de comps + aperto do IQR. Altura restrita (IPHAEP/barreira) penaliza o total
    (produto vertical limitado). Eixos em 0–10; total em 0–100.
    """
    if gap_pct is not None:
        rent01 = _clamp01(0.5 + gap_pct / SCORE_GAP_FULL)
    elif terreno_pct_vgv is not None:
        rent01 = _clamp01(terreno_pct_vgv / SCORE_TERRENO_PCT_FULL)
    else:
        rent01 = 0.0

    aprov_ratio = vgv_por_pavimento / area_lote_m2 if area_lote_m2 else 0.0
    aprov01 = _clamp01((aprov_ratio - APROV_VGV_M2_LOW) / (APROV_VGV_M2_HIGH - APROV_VGV_M2_LOW))

    loc01 = _clamp01((preco_m2 - LOC_PRECO_M2_LOW) / (LOC_PRECO_M2_HIGH - LOC_PRECO_M2_LOW))

    n01 = _clamp01(0.3 + (n_comps - CONF_N_MIN) / (CONF_N_FULL - CONF_N_MIN) * 0.7)
    if q1 is not None and q3 is not None and preco_m2:
        iqr01 = _clamp01(1.0 - ((q3 - q1) / preco_m2) / CONF_IQR_FULL)
    else:
        iqr01 = 0.5  # sem quartis → dispersão neutra
    conf01 = (n01 + iqr01) / 2.0

    base = (
        SCORE_W_RENTABILIDADE * rent01
        + SCORE_W_APROVEITAMENTO * aprov01
        + SCORE_W_LOCALIZACAO * loc01
        + SCORE_W_CONFIANCA * conf01
    )
    pen_altura = em_centro_historico or em_barreira
    total = 100.0 * base * (SCORE_PENALIDADE_ALTURA if pen_altura else 1.0)

    return ScoreBreakdown(
        total=total,
        rentabilidade=rent01 * 10.0,
        aproveitamento=aprov01 * 10.0,
        localizacao=loc01 * 10.0,
        confianca=conf01 * 10.0,
        penalidade_altura=pen_altura,
    )
