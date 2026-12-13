import { useCallback, useEffect, useState } from 'react'
import App from '../App'
import { ACESSO_EXPIRADO, usarContaNoNavegador } from '../api/client'
import { minhaConta, SESSAO_MUDOU } from '../api/contas'
import type { Conta } from '../api/types'
import { CadastroPendente } from './CadastroPendente'
import { Onboarding } from './Onboarding'
import { PainelProprietario } from './PainelProprietario'

type Estado = { fase: 'checando' } | { fase: 'fora' } | { fase: 'erro' } | { fase: 'dentro'; conta: Conta }

/**
 * Who is using the app decides what they see: no session → onboarding with login and sign-up;
 * owner → their panel; incorporadora awaiting approval → the pending screen; approved
 * incorporadora → the app. Any 401 later (session expired, blocked, logged out) re-checks.
 * Nothing that reads lot data mounts before an approved session.
 */
export function SessionGate() {
  const [estado, setEstado] = useState<Estado>({ fase: 'checando' })

  const checa = useCallback(async () => {
    try {
      const conta = await minhaConta()
      usarContaNoNavegador(conta?.id ?? null)
      setEstado(conta ? { fase: 'dentro', conta } : { fase: 'fora' })
    } catch {
      setEstado({ fase: 'erro' })
    }
  }, [])

  useEffect(() => {
    void checa()
    const recheca = () => void checa()
    window.addEventListener(ACESSO_EXPIRADO, recheca)
    window.addEventListener(SESSAO_MUDOU, recheca)
    return () => {
      window.removeEventListener(ACESSO_EXPIRADO, recheca)
      window.removeEventListener(SESSAO_MUDOU, recheca)
    }
  }, [checa])

  if (estado.fase === 'checando') return <div className="gate" aria-busy="true" />
  if (estado.fase === 'erro') {
    return (
      <div className="gate">
        <div className="gate-card" role="alert">
          <p className="gate-erro">Não foi possível falar com o servidor. Tente de novo em instantes.</p>
          <button className="btn gate-btn" type="button" onClick={() => void checa()}>
            Tentar de novo
          </button>
        </div>
      </div>
    )
  }
  if (estado.fase === 'fora') return <Onboarding />
  const { conta } = estado
  if (conta.tipo === 'proprietario') return <PainelProprietario conta={conta} />
  if (conta.status !== 'ativo') return <CadastroPendente conta={conta} onVerificar={checa} />
  return <App conta={conta} key={conta.id ?? 0} />
}
