// pt-BR number formats shared by the search screens (mirrors src/busca/texto.py).
const nf0 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 })
const nf1 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** R$ 3,5 mi · R$ 850 mil · R$ 900 */
export function reaisCurto(v: number | null | undefined): string {
  if (v == null) return '—'
  const a = Math.abs(v)
  if (a >= 1e6) return `R$ ${nf1.format(v / 1e6)} mi`
  if (a >= 1e3) return `R$ ${nf0.format(v / 1e3)} mil`
  return `R$ ${nf0.format(v)}`
}

export const m2 = (v: number | null | undefined) => (v == null ? '—' : `${nf0.format(v)} m²`)

/** 350 m · 1,2 km */
export function metros(v: number | null | undefined): string {
  if (v == null) return '—'
  return v >= 1000 ? `${nf1.format(v / 1000)} km` : `${nf0.format(v)} m`
}

export const pct = (v: number | null | undefined) => (v == null ? '—' : `${nf0.format(v * 100)}%`)

/** pt-BR number: "2.500.000,00" → 2500000; with a unit, "2.5" and "2,5" are both 2.5. */
function numeroBR(s: string, comUnidade: boolean): number {
  if (s.includes(',')) return Number(s.replace(/\./g, '').replace(',', '.'))
  if (comUnidade && /^\d+\.\d{1,2}$/.test(s)) return Number(s)
  return Number(s.replace(/\./g, ''))
}

/** "2.500.000", "2.500.000,00", "2,5 mi", "3 milhões", "800 mil" → number; empty or invalid →
 *  undefined. Longer units come first in the pattern, so "mil" is never read as "mi". */
export function lerReais(v: string): number | undefined {
  const t = v.trim().toLowerCase().replace(/^r\$\s*/, '')
  if (!t) return undefined
  const m = t.match(/([\d.,]+)\s*(milh\S*|mil|mi|k)?(?![a-zà-ú])/)
  if (!m) return undefined
  const unidade = m[2]
  const mult = unidade == null ? 1 : unidade === 'mil' || unidade === 'k' ? 1e3 : 1e6
  const n = numeroBR(m[1], unidade != null)
  return Number.isFinite(n) && n > 0 ? n * mult : undefined
}

export function lerNumero(v: string): number | undefined {
  const n = Number(v.replace(/\./g, '').replace(',', '.'))
  return v.trim() && Number.isFinite(n) && n >= 0 ? n : undefined
}

// Display names from the cadastre, which stores them in capitals and with the article inverted
// ("COQUEIROS, DOS"). Display only: the lot sheet and the exports keep the raw value.
const PARTICULAS = new Set(['a', 'as', 'o', 'os', 'da', 'das', 'de', 'do', 'dos', 'e', 'em'])
const ROMANO = /^(?=[ivxlc]+$)c{0,3}(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$/

function palavra(p: string, primeira: boolean): string {
  const min = p.toLocaleLowerCase('pt-BR')
  if (/\d/.test(p) || (min.length > 1 && ROMANO.test(min))) return p.toLocaleUpperCase('pt-BR')
  if (!primeira && PARTICULAS.has(min)) return min
  return min.replace(/(^|[-'’])(\p{L})/gu, (_, sep: string, l: string) => sep + l.toLocaleUpperCase('pt-BR'))
}

/** "PORTAL DO SOL" -> "Portal do Sol"; numbers and roman numerals stay as written. */
export function nomeProprio(s: string): string {
  return s
    .trim()
    .split(/\s+/)
    .map((p, i) => palavra(p, i === 0))
    .join(' ')
}

/** "COQUEIROS, DOS" -> "Dos Coqueiros"; "JOAO CIRILO DA SILVA" -> "Joao Cirilo da Silva". */
export function nomeRua(s: string): string {
  const invertido = s.match(/^(.+?),\s*(DA|DAS|DE|DO|DOS|A|AS|O|OS)\s*$/i)
  return nomeProprio(invertido ? `${invertido[2]} ${invertido[1]}` : s)
}