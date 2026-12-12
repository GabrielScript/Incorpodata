import { BASE, erroDaApi, postJson, req } from './client'
import type { Conta, PainelProprietario, TipoConta } from './types'

/** Version of the terms accepted at sign-up; must match TERMOS_VERSAO in src/api/contas.py. */
export const TERMOS_VERSAO = 'v1-2026-12-12'

/** Fired after login, sign-up or logout, so the session gate re-reads who is logged in. */
export const SESSAO_MUDOU = 'incorpodata:sessao'

const avisaSessao = () => window.dispatchEvent(new Event(SESSAO_MUDOU))

/** The logged-in account, or null without a session. Other failures throw (server down). */
export async function minhaConta(): Promise<Conta | null> {
  const res = await fetch(`${BASE}/contas/eu`)
  if (res.status === 401) return null
  if (!res.ok) throw await erroDaApi(res)
  return (await res.json()) as Conta
}

export interface DadosCadastro {
  tipo: TipoConta
  nome: string
  email: string
  senha: string
  telefone: string
  empresa?: string
  cnpj?: string
  aceite_termos: boolean
  site?: string // honeypot: stays empty
}

async function enviaConta(url: string, corpo: unknown): Promise<void> {
  const res = await fetch(url, postJson(corpo))
  if (!res.ok) throw await erroDaApi(res)
  avisaSessao()
}

export const registrar = (d: DadosCadastro) =>
  enviaConta(`${BASE}/contas/registro`, { ...d, termos_versao: TERMOS_VERSAO })

export const entrar = (email: string, senha: string) =>
  enviaConta(`${BASE}/contas/entrar`, { email, senha })

export async function sair(): Promise<void> {
  try {
    await fetch(`${BASE}/contas/sair`, { method: 'POST' })
  } finally {
    avisaSessao()
  }
}

export const painelProprietario = () => req<PainelProprietario>(`${BASE}/painel-proprietario`)
