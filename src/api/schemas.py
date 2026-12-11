"""Modelos de request/response da API (Pydantic v2)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


# ───────── viabilidade / ficha ─────────
class Viability(BaseModel):
    sigla: str | None = None
    nome_zona: str | None = None
    to_max_pct: float | None = None
    tap_min_pct: float | None = None
    area_projecao_max_m2: float | None = None
    area_permeavel_min_m2: float | None = None
    recuo_frontal_m: float | None = None
    recuo_lateral: str | None = None
    recuo_fundo: str | None = None
    usos_obs: str | None = None


class Restricao(BaseModel):
    faixa_orla: str | None = None
    em_centro_historico: bool = False
    em_barreira: bool = False
    altura_livre: bool | None = None
    altura_label: str
    # Orla tangent line (TAC 09/12/2026): only for lots inside the 500 m strip.
    dist_orla_m: float | None = None      # from the lot's point nearest the sea to the strip start
    altura_max_m: float | None = None     # tangent-line height at that point
    pavimentos_max: int | None = None     # floors under it (last one if > half its pé-direito)


class Listing(BaseModel):
    anuncio_id: int
    fonte: str
    preco: float | None = None
    area_anunc_m2: float | None = None
    preco_m2: float | None = None
    # url NÃO exposta aqui (LGPD): revelar contato sob demanda em endpoint próprio.


class VGV(BaseModel):
    """Estudo de massa rápido: envelope LUOS × R$/m² de venda (comps no raio do lote)."""
    preco_m2_venda: float          # mediana dos comps de Apartamento (raio ou bairro)
    preco_m2_q1: float | None = None   # 1º quartil → piso da faixa
    preco_m2_q3: float | None = None   # 3º quartil → teto da faixa
    n_comps: int                   # tamanho da amostra (robustez da mediana)
    fonte_preco: str = "bairro"    # 'raio' (micro-localização) | 'bairro' (fallback)
    eficiencia: float              # premissa: área privativa ÷ construída
    pavimentos: int                # orla: max by the tangent line; elsewhere the premise
    pavimentos_fonte: str = "premissa"  # 'orla' (TAC 09/12/2026) | 'premissa'
    area_projecao_m2: float        # TO_máx × área do lote (footprint)
    area_privativa_pavto_m2: float
    vgv_por_pavimento: float       # headline sólido (independe de altura)
    vgv_por_pavimento_min: float | None = None   # faixa Q1–Q3 (contra falsa precisão)
    vgv_por_pavimento_max: float | None = None
    area_construida_m2: float
    area_privativa_total_m2: float
    vgv_total: float               # sob a premissa de pavimentos
    vgv_total_min: float | None = None
    vgv_total_max: float | None = None
    custo_terreno: float | None = None
    custo_obra_m2: float | None = None
    custo_obra: float | None = None
    margem: float | None = None
    margem_pct: float | None = None
    premissas: str


class Residual(BaseModel):
    """Valor residual do terreno (involutivo): o máximo a pagar p/ a margem-alvo."""
    custo_obra_m2: float           # premissa (calibrar ao CUB-PB) — a mais sensível
    margem_alvo: float             # lucro mínimo sobre VGV exigido do negócio
    custos_indiretos_pct: float    # impostos + comercialização + indiretos (% do VGV)
    residual_por_pavimento: float  # headline robusto (independe da premissa de altura)
    residual_por_pavimento_min: float | None = None  # faixa Q1–Q3 (pode cruzar o zero)
    residual_por_pavimento_max: float | None = None
    residual_total: float          # sob a premissa de pavimentos
    residual_total_min: float | None = None
    residual_total_max: float | None = None
    terreno_pct_vgv: float | None = None  # residual ÷ VGV (régua de bolso 15–20%)
    preco_pedido: float | None = None     # do anúncio casado, quando existe
    gap_pct: float | None = None          # (residual − pedido) ÷ residual: barganha
    cabe_no_bolso: bool | None = None
    # Cost side: construction cost over VGV (reference 40–55%) and the break-even sale price.
    custo_obra_total: float | None = None
    custo_obra_pct_vgv: float | None = None
    preco_equilibrio_m2: float | None = None   # R$/m² privativo where the residual hits zero
    # Cost sensitivity (stand-in for a budget standard deviation, which needs finished jobs).
    sensibilidade_custo_pct: float | None = None
    residual_total_custo_menor: float | None = None  # cost −10%
    residual_total_custo_maior: float | None = None  # cost +10%
    cub_pb_r8n: float | None = None
    cub_ref: str | None = None
    cub_base_ref: str | None = None
    cub_variacao_pct: float | None = None        # over the window (fraction)
    cub_variacao_anual_pct: float | None = None  # same, annualized (fraction)
    premissas: str


class MesFluxoOut(BaseModel):
    mes: int
    receita: float
    custos: float
    fluxo: float
    acumulado: float


class Fluxo(BaseModel):
    """Monthly cash flow (workbook port) and its return metrics. Preliminary, premise-driven."""
    custo_terreno: float
    fonte_terreno: str              # 'pedido' (matched listing) | 'residual' (max to pay)
    receita: float
    custos: float
    impostos: float
    lucro: float
    margem_bruta: float | None = None
    margem_liquida: float | None = None
    tir_mensal: float | None = None
    tir_anual: float | None = None
    tma_anual: float
    vpl: float                      # at the hurdle rate
    exposicao_maxima: float         # equity at the worst month (no production loan)
    mes_exposicao_maxima: int
    payback_mes: int | None = None
    roi_exposicao: float | None = None  # profit ÷ peak exposure
    moic: float | None = None
    mes_entrega: int
    mes_repasse: int
    vso_lancamento: float           # premise: share sold at launch
    meses_vender_premissa: int      # premise: months after launch to sell the rest
    vso_mercado: float              # JP monthly VSO (sales ÷ stock), Índice Creci 360°
    vso_mercado_ref: str
    meses_vender_90_mercado: float | None = None  # months to sell 90% at the market VSO
    meses: list[MesFluxoOut]
    premissas: str


class Score(BaseModel):
    """IncorpoScore 0–100 + decomposição (eixos 0–10). Relativo às premissas, preliminar."""
    total: float
    rentabilidade: float
    aproveitamento: float
    localizacao: float
    confianca: float
    penalidade_altura: bool = False
    nota_metodo: str


class ProprietarioDireto(BaseModel):
    """Verified offer shown in the ficha: only what the owner consented to share."""

    relacao: str
    nome: str
    telefone: str | None = None
    email: str | None = None
    preco_pedido: float | None = None
    area_m2: float | None = None
    mensagem: str | None = None
    desde: datetime


class LotFicha(BaseModel):
    id: int
    inscricao: str | None = None
    setor: str | None = None
    quadra: str | None = None
    lote: str | None = None
    logradouro: str | None = None
    bairro: str | None = None
    tipo: str | None = None
    area_cad_m2: float | None = None
    area_geom_m2: float | None = None
    # Guarda de plausibilidade: área grande demais p/ lote urbano (gleba/ZEPA). VGV suprimido.
    geometria_suspeita: bool = False
    geometria_aviso: str | None = None
    # Sinais de que o "vago" talvez não seja vago/edificável (construção, água, rio). Vazio = nada.
    alertas: list[str] = []
    centroid: list[float] | None = None  # [lng, lat] WGS84, p/ centralizar o mapa
    viability: Viability | None = None
    restricao: Restricao
    listing: Listing | None = None
    vgv: VGV | None = None
    # Tier free: VGV existe mas é suprimido como teaser → front mostra card "assine p/ ver".
    vgv_bloqueado: bool = False
    residual: Residual | None = None
    # Tier free: residual (decisão "quanto pagar") suprimido como teaser, igual ao VGV.
    residual_bloqueado: bool = False
    fluxo: Fluxo | None = None
    fluxo_bloqueado: bool = False
    score: Score | None = None
    score_bloqueado: bool = False
    # Verified owner offer ("proprietário direto"), set by GET /lots/{id} only.
    proprietario_direto: ProprietarioDireto | None = None


class Oportunidade(BaseModel):
    """Linha do ranking de oportunidades (/api/oportunidades) — ficha-lite ordenável."""
    lot_id: int
    logradouro: str | None = None
    bairro: str | None = None
    area_m2: float | None = None
    vgv_total: float
    residual_total: float
    terreno_pct_vgv: float | None = None
    gap_pct: float | None = None
    cabe_no_bolso: bool | None = None
    score: Score


# ───────── auth ─────────
class RegisterIn(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=8, max_length=128)
    nome: str | None = Field(default=None, max_length=120)
    invite_code: str | None = Field(default=None, max_length=200)  # registro por convite


class UserOut(BaseModel):
    id: int
    email: EmailStr
    nome: str | None = None
    plano: str = "free"  # tier de assinatura → front mostra/esconde features pagas


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ───────── landbank ─────────
class LandbankIn(BaseModel):
    lote_id: int


class LandbankPatch(BaseModel):
    estagio: str | None = None
    notas: str | None = Field(default=None, max_length=4000)


class LandbankItem(BaseModel):
    id: int
    lote_id: int
    estagio: str
    notas: str | None = None
    logradouro: str | None = None
    bairro: str | None = None
    area_geom_m2: float | None = None
