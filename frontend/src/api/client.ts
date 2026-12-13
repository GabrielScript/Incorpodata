import type { FeatureCollection } from 'geojson'
import type {
  ConjuntoFicha,
  LandbankItem,
  LotFicha,
  Oportunidade,
  PremissasFicha,
  StreetViewInfo,
  TipoFeedback,
  Vizinho,
} from './types'

export const BASE = '/api'

// Access (src/api/access.py, contas.py): one account per company. Login sets an HttpOnly
// session cookie that the browser sends on every /api call, map tiles and PDFs included.

/** Fired when the API answers 401 (session expired, account blocked, logged out elsewhere). */
export const ACESSO_EXPIRADO = 'incorpodata:acesso-expirado'

export function avisa401(res: Response): void {
  if (res.status === 401) window.dispatchEvent(new Event(ACESSO_EXPIRADO))
}

async function json<T>(url: string): Promise<T> {
  const res = await fetch(url)
  avisa401(res)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return (await res.json()) as T
}

/** Readable names of form fields, for validation messages (pydantic `loc`). */
const CAMPOS: Record<string, string> = {
  nome: 'nome', email: 'e-mail', senha: 'senha', telefone: 'telefone', empresa: 'empresa',
  cnpj: 'CNPJ', mensagem: 'mensagem', prompt: 'busca', area_min: 'área mínima',
  area_max: 'área máxima', orcamento_terreno: 'orçamento', endereco: 'endereço', bairro: 'bairro',
  inscricao: 'inscrição do IPTU', area_m2: 'área', preco_pedido: 'preço pedido',
}

/** Pydantic's English messages, in the person's terms (the API validates in English). */
function traduzValidacao(msg: string): string {
  const n = (re: RegExp) => msg.match(re)?.[1]
  const min = n(/at least (\d+) characters?/)
  if (min) return `use pelo menos ${min} caracteres`
  const max = n(/at most (\d+) characters?/)
  if (max) return `use no máximo ${max} caracteres`
  if (/greater than/.test(msg)) return 'o valor precisa ser maior'
  if (/less than/.test(msg)) return 'o valor precisa ser menor'
  if (/valid number|valid integer/.test(msg)) return 'use só números'
  if (/Field required/.test(msg)) return 'preencha este campo'
  return msg
}

/** The API's error as a sentence: its `detail` string, or the first validation problem. */
export async function erroDaApi(res: Response): Promise<Error> {
  let detail = `${res.status} ${res.statusText}`
  try {
    const j = (await res.json()) as { detail?: unknown }
    if (typeof j?.detail === 'string') detail = j.detail
    else if (Array.isArray(j?.detail) && j.detail.length > 0) {
      const e = j.detail[0] as { msg?: string; loc?: unknown[] }
      const chave = Array.isArray(e.loc) ? String(e.loc[e.loc.length - 1]) : ''
      const msg = traduzValidacao((e.msg ?? '').replace(/^Value error, /, ''))
      detail = CAMPOS[chave] ? `Confira o campo ${CAMPOS[chave]}: ${msg}.` : msg || detail
    }
  } catch {
    /* non-JSON body */
  }
  return new Error(detail)
}

/** Request that turns API errors into readable messages (402 plan gate, 422, 429…). */
export async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  avisa401(res)
  if (res.status === 204) return undefined as T
  if (!res.ok) throw await erroDaApi(res)
  return (await res.json()) as T
}

export const postJson = (corpo: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(corpo),
})

// ───────── per-account browser storage ─────────
// Landbank and premises stay in this browser (never on the server), now under the logged-in
// account: two companies sharing a computer never see each other's pipeline. The first account
// to log in on a browser inherits what was saved before accounts existed (2026-12-12).
let contaNoNavegador: number | null = null

export function usarContaNoNavegador(id: number | null): void {
  contaNoNavegador = id
  if (id == null) return
  for (const base of [LANDBANK_KEY, PREMISSAS_KEY]) {
    try {
      const legado = localStorage.getItem(base)
      if (legado != null && localStorage.getItem(chaveDaConta(base)) == null) {
        localStorage.setItem(chaveDaConta(base), legado)
        localStorage.removeItem(base)
      }
    } catch {
      /* storage blocked: nothing to move */
    }
  }
}

export const chaveDaConta = (base: string): string =>
  contaNoNavegador == null ? base : `${base}:${contaNoNavegador}`

/** Saves a downloaded file (Excel, PDF fallback) under the given name. */
export function baixarArquivo(blob: Blob, nome: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nome
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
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
  if (res.status >= 500) throw new Error('Não foi possível enviar agora. Tente de novo em instantes.')
  throw await erroDaApi(res)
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

/** Premissas da ficha num POST (só as que o usuário mudou; as outras ficam no padrão do
 *  servidor). No corpo, nunca na URL: o log de requisições do Cloud Run guarda a URL inteira, e
 *  custo e margem de cada incorporadora são dados do negócio dela. */
function postPremissas(p?: PremissasFicha): RequestInit {
  return postJson({
    custo_obra_m2: p?.custo_obra_m2 ?? undefined,
    margem_alvo: p?.margem_alvo ?? undefined,
    eficiencia: p?.eficiencia ?? undefined,
  })
}

/** Where the user's premises are kept (per account, see usarContaNoNavegador). */
export const PREMISSAS_KEY = 'incorpodata:premissas'

export function lerPremissas(): PremissasFicha {
  try {
    const raw = localStorage.getItem(chaveDaConta(PREMISSAS_KEY))
    return raw ? (JSON.parse(raw) as PremissasFicha) : {}
  } catch {
    return {}
  }
}

export function gravarPremissas(p: PremissasFicha): void {
  try {
    localStorage.setItem(chaveDaConta(PREMISSAS_KEY), JSON.stringify(p))
  } catch {
    /* storage blocked: premises last for this visit only */
  }
}

export const getLot = (id: number, p?: PremissasFicha) =>
  req<LotFicha>(`${BASE}/lots/${id}/ficha`, postPremissas(p))

/** Lots touching this one: candidates to join into one site. */
export const getVizinhos = (id: number) => json<Vizinho[]>(`${BASE}/lots/${id}/vizinhos`)

/** Nearest street photo of the lot (free metadata check); the image itself comes from
 * `${BASE}/streetview/imagem`, fetched by the server with its key. */
export const getStreetView = (id: number) => json<StreetViewInfo>(`${BASE}/lots/${id}/streetview`)

/** Viability of 2–4 adjacent lots as one site, with each owner's share. Premises go in the body. */
export const getConjunto = (ids: number[], p?: PremissasFicha) =>
  req<ConjuntoFicha>(
    `${BASE}/lots/conjunto`,
    postJson({
      ids,
      custo_obra_m2: p?.custo_obra_m2 ?? undefined,
      margem_alvo: p?.margem_alvo ?? undefined,
      eficiencia: p?.eficiencia ?? undefined,
    }),
  )

// Ranking de oportunidades por valor residual (público enquanto o gate de planos está off).
export const listOportunidades = (bairro: string, limit = 20) =>
  req<Oportunidade[]>(`${BASE}/oportunidades?bairro=${encodeURIComponent(bairro)}&limit=${limit}`)

/** PDF da ficha com as premissas do usuário (POST, ver postPremissas), aberto numa aba nova.
 *  A aba abre já no clique: depois do `await` o navegador bloquearia o pop-up. Navegador sem
 *  visualizador de PDF (ou aba bloqueada): o PDF é baixado, sem deixar aba vazia para trás. */
export async function abrirPdf(id: number, p?: PremissasFicha): Promise<void> {
  const aba = navigator.pdfViewerEnabled === false ? null : window.open('', '_blank')
  if (aba) {
    aba.document.title = 'IncorpoData — PDF'
    aba.document.body.textContent = 'Gerando o PDF da ficha…'
  }
  try {
    const res = await fetch(`${BASE}/lots/${id}/pdf`, postPremissas(p))
    avisa401(res)
    if (!res.ok) throw await erroDaApi(res)
    const blob = await res.blob()
    if (aba) {
      const url = URL.createObjectURL(blob)
      aba.location.href = url
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
    } else {
      baixarArquivo(blob, `ficha-lote-${id}.pdf`)
    }
  } catch (err) {
    aba?.close()
    throw err
  }
}

/** Lot sheet as Excel (.xlsx) at the user's premises: same numbers as the PDF, as real cells. */
export async function baixarFichaXlsx(id: number, p?: PremissasFicha): Promise<void> {
  const res = await fetch(`${BASE}/lots/${id}/xlsx`, postPremissas(p))
  avisa401(res)
  if (!res.ok) throw await erroDaApi(res)
  baixarArquivo(await res.blob(), `ficha-lote-${id}.xlsx`)
}

/** The landbank as Excel: the browser sends its list, the API adds each lot's numbers. */
export async function baixarLandbankXlsx(): Promise<void> {
  const itens = lbRead().map((i) => ({ lote_id: i.lote_id, estagio: i.estagio, notas: i.notas ?? undefined }))
  if (itens.length === 0) throw new Error('o landbank está vazio')
  const res = await fetch(`${BASE}/landbank/xlsx`, postJson({ itens }))
  avisa401(res)
  if (!res.ok) throw await erroDaApi(res)
  baixarArquivo(await res.blob(), 'landbank-incorpodata.xlsx')
}

/** Feedback tab. `pagina` is the view the person came from (context only). */
export const enviarFeedback = (tipo: TipoFeedback, mensagem: string, pagina?: string) =>
  req<{ id: number }>(`${BASE}/feedback`, postJson({ tipo, mensagem, pagina }))

// ───────── landbank (pipeline de lotes salvos, no navegador de cada um) ─────────
// Each account has its own list in this browser's localStorage (chaveDaConta): nobody sees
// anyone else's list. It does not sync across devices and goes away if the browser clears the
// site's data. Async to keep the old API-backed signature, so LandbankBoard did not change.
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

export const LANDBANK_KEY = 'incorpodata_landbank'
/** Fired on every landbank change, so the map repaints saved lots without a reload. */
export const LANDBANK_MUDOU = 'incorpodata:landbank'

function lbRead(): LandbankItem[] {
  try {
    const raw = localStorage.getItem(chaveDaConta(LANDBANK_KEY))
    const v: unknown = raw ? JSON.parse(raw) : []
    return Array.isArray(v) ? (v as LandbankItem[]) : []
  } catch {
    return [] // storage bloqueado (modo anônimo/política) ou JSON corrompido → lista vazia
  }
}

function lbWrite(items: LandbankItem[]): void {
  try {
    localStorage.setItem(chaveDaConta(LANDBANK_KEY), JSON.stringify(items))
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
