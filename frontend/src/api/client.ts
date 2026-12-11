import type { FeatureCollection } from 'geojson'
import type { LandbankItem, LotFicha, Oportunidade, PremissasFicha } from './types'

const BASE = '/api'

// Acesso por senha única (src/api/access.py): a senha certa grava um cookie HttpOnly de 30
// dias e o navegador o manda sozinho em toda chamada /api — inclusive tiles do mapa e PDF.
// Sem contas: a API de auth (/api/auth) e o landbank por conta (/api/landbank) seguem no
// backend, sem uso pelo frontend.

/** Disparado quando a API responde 401 (cookie expirou ou a senha foi trocada). */
export const ACESSO_EXPIRADO = 'incorpodata:acesso-expirado'

function avisa401(res: Response): void {
  if (res.status === 401) window.dispatchEvent(new Event(ACESSO_EXPIRADO))
}

async function json<T>(url: string): Promise<T> {
  const res = await fetch(url)
  avisa401(res)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return (await res.json()) as T
}

/** Request que extrai `detail` do erro da API quando houver (ex.: 402 do gate de planos). */
async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  avisa401(res)
  if (res.status === 204) return undefined as T
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const j = (await res.json()) as { detail?: string }
      if (j?.detail) detail = j.detail
    } catch {
      /* corpo não-JSON */
    }
    throw new Error(detail)
  }
  return (await res.json()) as T
}

// ───────── acesso (senha única) ─────────
export const acessoLiberado = async (): Promise<boolean> => {
  const res = await fetch(`${BASE}/acesso`)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return ((await res.json()) as { liberado: boolean }).liberado
}

/** Envia a senha. Rejeita com a mensagem da API (senha incorreta, muitas tentativas). */
export async function entrarComSenha(senha: string): Promise<void> {
  const res = await fetch(`${BASE}/acesso`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ senha }),
  })
  if (res.ok) return
  let detail = `${res.status} ${res.statusText}`
  try {
    const j = (await res.json()) as { detail?: unknown }
    if (typeof j?.detail === 'string') detail = j.detail
  } catch {
    /* corpo não-JSON */
  }
  throw new Error(detail)
}

// ───────── owner offers (public form at /proprietario) ─────────
/** Version of the consent notice on the owner form; must match CONSENTIMENTO_VERSAO in
 *  src/api/proprietarios.py (bump both when the notice text changes). */
export const CONSENTIMENTO_VERSAO = 'v1-2026-12-11'

export interface OfertaProprietario {
  pedido: 'ofertar' | 'retirar'
  relacao: 'proprietario' | 'coproprietario' | 'herdeiro' | 'procurador'
  nome: string
  telefone?: string
  email?: string
  endereco: string
  bairro?: string
  inscricao?: string
  area_m2?: number
  preco_pedido?: number
  mensagem?: string
  consentimento: boolean
  consentimento_versao: string
  site?: string // honeypot: stays empty
}

/** Sends the owner form. Rejects with a message in Portuguese (validation or too many sends). */
export async function enviarOferta(o: OfertaProprietario): Promise<{ lote_encontrado: boolean }> {
  const res = await fetch(`${BASE}/proprietarios/ofertas`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(o),
  })
  if (res.ok) return (await res.json()) as { lote_encontrado: boolean }
  let detail = 'Não foi possível enviar agora. Tente de novo em instantes.'
  try {
    const j = (await res.json()) as { detail?: unknown }
    if (typeof j?.detail === 'string') detail = j.detail
    else if (Array.isArray(j?.detail) && j.detail.length > 0) {
      const e = j.detail[0] as { msg?: string; loc?: unknown[] }
      const campo = Array.isArray(e.loc) ? String(e.loc[e.loc.length - 1]) : ''
      const msg = (e.msg ?? '').replace(/^Value error, /, '')
      detail = campo && campo !== 'body' ? `Confira o campo "${campo}": ${msg}` : msg || detail
    }
  } catch {
    /* corpo não-JSON */
  }
  throw new Error(detail)
}

export async function sairDoAcesso(): Promise<void> {
  await fetch(`${BASE}/acesso`, { method: 'DELETE' })
  window.dispatchEvent(new Event(ACESSO_EXPIRADO))
}

export type LotSort =
  | 'none'
  | 'area_desc'
  | 'area_asc'
  | 'proj_desc'
  | 'proj_asc'
  | 'preco_asc'
  | 'preco_desc'
  | 'preco_m2_asc'
  | 'preco_m2_desc'

export interface LotFilters {
  bairro: string // '' = todos os bairros
  areaMin: string // texto do input; vazio = sem limite
  areaMax: string
  // Hide vacant lots with an alert (building, water, paved yard/parking, APP, protected area,
  // gleba). On by default: the map shows the lots that hold up as vacant and buildable.
  semAlerta: boolean
  // Only lots whose owner offered them directly (verified offer, src/api/proprietarios.py).
  soDireto: boolean
  sort: LotSort
}

// Rótulos legíveis da ordenação (cabeçalho da lista mostra qual está ativa).
export const SORT_LABELS: Record<LotSort, string> = {
  none: 'ordem padrão',
  area_desc: 'maior área',
  area_asc: 'menor área',
  proj_desc: 'maior projeção no térreo',
  proj_asc: 'menor projeção no térreo',
  preco_asc: 'menor preço',
  preco_desc: 'maior preço',
  preco_m2_asc: 'menor R$/m²',
  preco_m2_desc: 'maior R$/m²',
}

export const listBairros = () => json<string[]>(`${BASE}/bairros`)

/** GeoJSON dos lotes + `truncado`: o recorte passou do teto da API e veio cortado. */
export type LotCollection = FeatureCollection & { truncado?: boolean }

/** Recorte dos filtros (sem a ordenação): o que a lista e os tiles do mapa têm em comum.
 *  Sempre só terrenos vagos — o app é de terrenos; o toggle "Só vagos" saiu em 09/2026. */
function recorteParams(f: Omit<LotFilters, 'sort'>): URLSearchParams {
  const p = new URLSearchParams({
    bairro: f.bairro,
    only_vacant: 'true',
  })
  if (f.areaMin.trim()) p.set('area_min', f.areaMin.trim())
  if (f.areaMax.trim()) p.set('area_max', f.areaMax.trim())
  if (f.semAlerta) p.set('sem_alerta', 'true')
  if (f.soDireto) p.set('so_direto', 'true')
  return p
}

export function listLots(f: LotFilters): Promise<LotCollection> {
  const p = recorteParams(f)
  p.set('sort', f.sort)
  return json<LotCollection>(`${BASE}/lots?${p.toString()}`)
}

/** URL-modelo dos tiles vetoriais (MVT) dos lotes no recorte dos filtros. Absoluta: o worker do
 *  MapLibre não resolve URL relativa. Sem `sort`: reordenar a lista não invalida o cache. */
export const lotTilesUrl = (f: Omit<LotFilters, 'sort'>) =>
  `${window.location.origin}${BASE}/tiles/lotes/{z}/{x}/{y}.pbf?${recorteParams(f).toString()}`

/** Query string das premissas da ficha (só as que o usuário mudou). */
export function premissasQuery(p?: PremissasFicha): string {
  const q = new URLSearchParams()
  if (p?.custo_obra_m2 != null) q.set('custo_obra_m2', String(p.custo_obra_m2))
  if (p?.margem_alvo != null) q.set('margem_alvo', String(p.margem_alvo))
  if (p?.eficiencia != null) q.set('eficiencia', String(p.eficiencia))
  const s = q.toString()
  return s ? `?${s}` : ''
}

export const getLot = (id: number, p?: PremissasFicha) =>
  json<LotFicha>(`${BASE}/lots/${id}${premissasQuery(p)}`)

// Ranking de oportunidades por valor residual (público enquanto o gate de planos está off).
export const listOportunidades = (bairro: string, limit = 20) =>
  req<Oportunidade[]>(`${BASE}/oportunidades?bairro=${encodeURIComponent(bairro)}&limit=${limit}`)

// PDF da ficha (rota pública; abre direto no navegador).
export const lotPdfUrl = (id: number, p?: PremissasFicha) => `${BASE}/lots/${id}/pdf${premissasQuery(p)}`

// ───────── landbank (pipeline de lotes salvos, no navegador de cada um) ─────────
// Sem login, cada pessoa tem a própria lista no localStorage deste navegador: ninguém vê a
// lista de ninguém (construtoras concorrentes usam o mesmo link). Não sincroniza entre
// aparelhos e some se o navegador limpar os dados do site. Async p/ manter a assinatura da
// versão por API — o LandbankBoard não muda.
export const ESTAGIOS = [
  'triagem',
  'analise',
  'opcao',
  'due_diligence',
  'adquirido',
  'descartado',
] as const
export type Estagio = (typeof ESTAGIOS)[number]

export const ESTAGIO_LABELS: Record<Estagio, string> = {
  triagem: 'Triagem',
  analise: 'Análise',
  opcao: 'Opção',
  due_diligence: 'Due diligence',
  adquirido: 'Adquirido',
  descartado: 'Descartado',
}

const LANDBANK_KEY = 'incorpodata_landbank'
/** Fired on every landbank change, so the map repaints saved lots without a reload. */
export const LANDBANK_MUDOU = 'incorpodata:landbank'

function lbRead(): LandbankItem[] {
  try {
    const raw = localStorage.getItem(LANDBANK_KEY)
    const v: unknown = raw ? JSON.parse(raw) : []
    return Array.isArray(v) ? (v as LandbankItem[]) : []
  } catch {
    return [] // storage bloqueado (modo anônimo/política) ou JSON corrompido → lista vazia
  }
}

function lbWrite(items: LandbankItem[]): void {
  try {
    localStorage.setItem(LANDBANK_KEY, JSON.stringify(items))
  } catch {
    throw new Error('o navegador não deixou salvar (modo anônimo ou armazenamento cheio)')
  }
  window.dispatchEvent(new Event(LANDBANK_MUDOU))
}

/** Ids of the saved lots (sync: the map paints them as soon as the page opens). */
export const savedLotIds = (): number[] => lbRead().map((i) => i.lote_id)

export const listLandbank = async (): Promise<LandbankItem[]> => lbRead()

/** Salva o lote com logradouro/bairro/área da ficha (o board não re-consulta a API). */
export async function addLandbank(
  lot: Pick<LotFicha, 'id' | 'logradouro' | 'bairro' | 'area_geom_m2'>,
): Promise<LandbankItem> {
  const items = lbRead()
  const ja = items.find((i) => i.lote_id === lot.id)
  if (ja) return ja // idempotente, como a API era: lote já salvo não duplica
  const item: LandbankItem = {
    id: items.reduce((m, i) => Math.max(m, i.id), 0) + 1,
    lote_id: lot.id,
    estagio: 'triagem',
    notas: null,
    logradouro: lot.logradouro ?? null,
    bairro: lot.bairro ?? null,
    area_geom_m2: lot.area_geom_m2 ?? null,
  }
  lbWrite([...items, item])
  return item
}

export async function patchLandbank(
  id: number,
  body: { estagio?: Estagio; notas?: string },
): Promise<LandbankItem> {
  const items = lbRead()
  const i = items.findIndex((x) => x.id === id)
  if (i < 0) throw new Error('este lote não está mais no landbank')
  items[i] = { ...items[i], ...body }
  lbWrite(items)
  return items[i]
}

export async function removeLandbank(id: number): Promise<void> {
  lbWrite(lbRead().filter((x) => x.id !== id))
}

/** The landbank entry of a lot, if saved (the ficha uses it to unsave in place). */
export const landbankDoLote = (loteId: number): LandbankItem | undefined =>
  lbRead().find((i) => i.lote_id === loteId)

/** Unsave a lot from its ficha (same effect as removing it on the Landbank board). */
export async function removeLandbankLote(loteId: number): Promise<void> {
  lbWrite(lbRead().filter((x) => x.lote_id !== loteId))
}
