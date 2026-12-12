import { BASE, postJson, req } from './client'
import type { FiltrosBusca, ResultadoBusca } from './types'

/** Neighbourhoods the ranking knows (for the filter picker). */
export const bairrosBusca = () => req<string[]>(`${BASE}/busca/bairros`)

/** Prompt and/or filters → top lots, best first. Filters win over the prompt. */
export const buscar = (prompt: string, filtros?: FiltrosBusca, limite = 10) =>
  req<ResultadoBusca>(
    `${BASE}/busca`,
    postJson({ prompt: prompt.trim() || undefined, filtros: filtros && Object.keys(filtros).length ? filtros : undefined, limite }),
  )
