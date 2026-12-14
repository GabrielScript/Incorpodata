// Espelha os modelos da API (src/api/schemas.py).

export interface Viability {
  sigla?: string | null
  nome_zona?: string | null
  to_max_pct?: number | null
  tap_min_pct?: number | null
  area_projecao_max_m2?: number | null
  area_permeavel_min_m2?: number | null
  recuo_frontal_m?: number | null
  recuo_lateral?: string | null
  recuo_fundo?: string | null
  usos_obs?: string | null
}

export interface Restricao {
  faixa_orla?: string | null
  em_centro_historico: boolean
  em_barreira: boolean
  altura_livre?: boolean | null
  altura_label: string
  // Orla tangent line (TAC 09/12/2026): only for lots inside the 500 m strip.
  dist_orla_m?: number | null
  altura_max_m?: number | null
  pavimentos_max?: number | null
}

export interface Listing {
  anuncio_id: number
  fonte: string
  preco?: number | null
  area_anunc_m2?: number | null
  preco_m2?: number | null
}

export interface VGV {
  preco_m2_venda: number
  preco_m2_q1?: number | null
  preco_m2_q3?: number | null
  n_comps: number
  fonte_preco: string // 'raio' | 'bairro'
  eficiencia: number
  pavimentos: number
  pavimentos_fonte?: 'orla' | 'premissa'
  area_projecao_m2: number
  area_privativa_pavto_m2: number
  vgv_por_pavimento: number
  vgv_por_pavimento_min?: number | null
  vgv_por_pavimento_max?: number | null
  area_construida_m2: number
  area_privativa_total_m2: number
  vgv_total: number
  vgv_total_min?: number | null
  vgv_total_max?: number | null
  custo_terreno?: number | null
  custo_obra_m2?: number | null
  custo_obra?: number | null
  margem?: number | null
  margem_pct?: number | null
  premissas: string
}

export interface Residual {
  custo_obra_m2: number
  margem_alvo: number
  custos_indiretos_pct: number
  residual_por_pavimento: number
  residual_por_pavimento_min?: number | null
  residual_por_pavimento_max?: number | null
  residual_total: number
  residual_total_min?: number | null
  residual_total_max?: number | null
  terreno_pct_vgv?: number | null
  preco_pedido?: number | null
  gap_pct?: number | null
  cabe_no_bolso?: boolean | null
  custo_obra_total?: number | null
  custo_obra_pct_vgv?: number | null
  preco_equilibrio_m2?: number | null
  sensibilidade_custo_pct?: number | null
  residual_total_custo_menor?: number | null
  residual_total_custo_maior?: number | null
  cub_pb_r8n?: number | null
  cub_ref?: string | null
  cub_base_ref?: string | null
  cub_variacao_pct?: number | null
  cub_variacao_anual_pct?: number | null
  premissas: string
}

export interface MesFluxo {
  mes: number
  receita: number
  custos: number
  fluxo: number
  acumulado: number
}

/** Fluxo de caixa mensal (porte da planilha de viabilidade) e seus indicadores de retorno. */
export interface Fluxo {
  custo_terreno: number
  fonte_terreno: 'pedido' | 'residual'
  receita: number
  custos: number
  impostos: number
  lucro: number
  margem_bruta?: number | null
  margem_liquida?: number | null
  tir_mensal?: number | null
  tir_anual?: number | null
  tma_anual: number
  vpl: number
  exposicao_maxima: number
  mes_exposicao_maxima: number
  payback_mes?: number | null
  roi_exposicao?: number | null
  moic?: number | null
  mes_entrega: number
  mes_repasse: number
  vso_lancamento: number
  meses_vender_premissa: number
  vso_mercado: number
  vso_mercado_ref: string
  meses_vender_90_mercado?: number | null
  meses: MesFluxo[]
  premissas: string
}

/** Premissas que o usuário calibra na ficha; campo ausente = padrão do servidor. */
export interface PremissasFicha {
  custo_obra_m2?: number
  margem_alvo?: number
  eficiencia?: number
}

export interface Score {
  total: number
  rentabilidade: number
  aproveitamento: number
  localizacao: number
  confianca: number
  penalidade_altura: boolean
  nota_metodo: string
}

export interface LandbankItem {
  id: number
  lote_id: number
  estagio: string
  notas?: string | null
  logradouro?: string | null
  bairro?: string | null
  area_geom_m2?: number | null
}

/** Verified owner offer ("proprietário direto"): what the owner consented to share. */
export interface ProprietarioDireto {
  relacao: 'proprietario' | 'coproprietario' | 'herdeiro' | 'procurador'
  nome: string
  telefone?: string | null
  email?: string | null
  preco_pedido?: number | null
  area_m2?: number | null
  mensagem?: string | null
  desde: string
}

export interface LotFicha {
  id: number
  inscricao?: string | null
  setor?: string | null
  quadra?: string | null
  lote?: string | null
  logradouro?: string | null
  bairro?: string | null
  tipo?: string | null
  area_cad_m2?: number | null
  area_geom_m2?: number | null
  geometria_suspeita?: boolean
  geometria_aviso?: string | null
  /** Sinais de que o "vago" talvez não seja vago/edificável (construção, água, rio). */
  alertas?: string[]
  centroid?: [number, number] | null
  viability?: Viability | null
  restricao: Restricao
  listing?: Listing | null
  vgv?: VGV | null
  vgv_bloqueado?: boolean
  residual?: Residual | null
  residual_bloqueado?: boolean
  fluxo?: Fluxo | null
  fluxo_bloqueado?: boolean
  score?: Score | null
  score_bloqueado?: boolean
  proprietario_direto?: ProprietarioDireto | null
}

export interface Oportunidade {
  lot_id: number
  logradouro?: string | null
  bairro?: string | null
  area_m2?: number | null
  vgv_total: number
  residual_total: number
  terreno_pct_vgv?: number | null
  gap_pct?: number | null
  cabe_no_bolso?: boolean | null
  score: Score
}

// Propriedades de cada feature no GeoJSON de /api/lots
export interface LotProperties {
  id: number
  logradouro?: string | null
  bairro?: string | null
  tipo?: string | null
  area_m2?: number | null
  area_projecao_max_m2?: number | null
  sigla?: string | null
  /** Vago com sinal de construção, água, rio ou gleba — detalhe na ficha. */
  alerta?: boolean
  /** The owner offered this lot directly (verified offer). */
  direto?: boolean
  a_venda: boolean
  preco?: number | null
  preco_m2?: number | null
}

// ───────── accounts (src/api/contas.py) ─────────
export type TipoConta = 'incorporadora' | 'proprietario'

export interface Conta {
  id: number | null
  tipo: TipoConta
  status: 'ativo' | 'pendente' | 'bloqueado'
  nome?: string | null
  empresa?: string | null
}

// ───────── prompt search (src/api/busca.py, src/busca/) ─────────
export interface Pesos {
  rentabilidade: number
  aproveitamento: number
  localizacao: number
  confianca: number
  mar: number
}

export interface Criterios {
  bairros: string[]
  area_min?: number | null
  area_max?: number | null
  dist_orla_max_m?: number | null
  pavimentos_min?: number | null
  vgv_min?: number | null
  vgv_max?: number | null
  orcamento_terreno?: number | null
  so_direto: boolean
  pesos: Pesos
  entendi: string
}

/** Manual filters next to the prompt; they win over what the prompt says. */
export interface FiltrosBusca {
  bairros?: string[]
  area_min?: number
  area_max?: number
  perto_da_praia?: boolean
  orcamento_terreno?: number
  so_direto?: boolean
  pavimentos_min?: number
  vgv_min?: number
  vgv_max?: number
  /** Development indicators at the default premises. Ratios are fractions (0.25 = 25%). */
  custo_obra_max?: number
  custo_vgv_max?: number
  terreno_pct_vgv_max?: number
  roi_min?: number
  tir_anual_min?: number
  vpl_min?: number
  payback_max_meses?: number
}

export interface LoteRanqueado {
  posicao: number
  lote_id: number
  logradouro?: string | null
  bairro?: string | null
  area_m2?: number | null
  sigla?: string | null
  area_projecao_m2?: number | null
  vgv_total: number
  residual_total: number
  terreno_pct_vgv?: number | null
  dist_orla_m?: number | null
  pavimentos_max?: number | null
  /** Indicators at the default premises; null when the lot closes no cash flow. */
  custo_obra_total?: number | null
  custo_obra_pct_vgv?: number | null
  roi_exposicao?: number | null
  tir_anual?: number | null
  vpl?: number | null
  payback_mes?: number | null
  /** 0–100: weighted mean of the axes for this search. */
  nota: number
  eixos: Pesos
  direto: boolean
  /** [lng, lat] */
  centroid?: [number, number] | null
  motivos: string[]
  atencao: string[]
}

export interface ResultadoBusca {
  entendi: string
  fonte: 'deepseek' | 'regras' | 'filtros'
  criterios: Criterios
  total: number
  resultados: LoteRanqueado[]
  premissas: string
}

// ───────── owner panel (src/api/painel_proprietario.py) ─────────
export interface FichaTecnica {
  logradouro?: string | null
  bairro?: string | null
  area_m2?: number | null
  sigla?: string | null
  nome_zona?: string | null
  to_max_pct?: number | null
  area_projecao_max_m2?: number | null
  area_permeavel_min_m2?: number | null
  recuo_frontal_m?: number | null
  recuo_lateral?: string | null
  recuo_fundo?: string | null
  usos?: string | null
  altura: string
  pavimentos_max?: number | null
  alertas: string[]
}

export interface OfertaPainel {
  id: number
  criado_em: string
  pedido: 'ofertar' | 'retirar'
  status: 'pendente' | 'verificado' | 'recusado' | 'retirado'
  endereco: string
  bairro?: string | null
  lote_id?: number | null
  ficha_tecnica?: FichaTecnica | null
}

export interface PainelProprietario {
  nome?: string | null
  email?: string | null
  telefone?: string | null
  ofertas: OfertaPainel[]
}

// ───────── feedback (src/api/feedback.py) ─────────
export type TipoFeedback = 'sugestao' | 'problema' | 'elogio' | 'outro'

/** A lot touching the open one (GET /api/lots/{id}/vizinhos). */
export interface Vizinho {
  id: number
  logradouro: string | null
  bairro: string | null
  area_m2: number | null
  sigla: string | null
  vago: boolean
  mesma_zona: boolean
}

/** One lot inside a joined site, with its owner's share of the joined "quanto pagar". */
export interface LoteDoConjunto {
  id: number
  inscricao: string | null
  logradouro: string | null
  bairro: string | null
  area_m2: number | null
  sigla: string | null
  direto: boolean
  residual_sozinho: number | null
  parte_area_pct: number
  parte_residual: number | null
}

/** 2–4 adjacent lots studied as one site (POST /api/lots/conjunto). */
export interface ConjuntoFicha {
  ficha: LotFicha
  lotes: LoteDoConjunto[]
  residual_separados: number | null
  ganho_residual: number | null
  nota: string
}

/** Street View preview of a lot (GET /api/lots/{id}/streetview). */
export interface StreetViewInfo {
  disponivel: boolean
  motivo: 'desligado' | 'sem_foto' | 'limite' | 'erro' | null
  pano: string | null
  heading: number | null
  data: string | null // "YYYY-MM" of the photo
  distancia_m: number | null
}
