import { useState } from 'react'
import { sair } from '../api/contas'
import type { Conta } from '../api/types'
import { Marca } from './PlantaIso'

/** Incorporadora signed up, waiting for Gabriel to check the CNPJ and approve the account. */
export function CadastroPendente({ conta, onVerificar }: { conta: Conta; onVerificar: () => Promise<void> }) {
  const [checando, setChecando] = useState(false)
  const [ainda, setAinda] = useState(false)
  const bloqueada = conta.status === 'bloqueado'

  async function verificar() {
    setChecando(true)
    await onVerificar()
    setChecando(false)
    setAinda(true)
  }

  return (
    <div className="gate">
      <main className="gate-card pendente">
        <p className="onb-marca">
          <Marca tamanho={28} />
        </p>
        <h1>{bloqueada ? 'Conta suspensa' : 'Cadastro recebido'}</h1>
        {bloqueada ? (
          <p>Esta conta está suspensa. Fale com o suporte do IncorpoData para entender o motivo.</p>
        ) : (
          <>
            <p>
              Vamos conferir o CNPJ{conta.empresa ? ` da ${conta.empresa}` : ''} e liberar o acesso.
              Avisamos pelo telefone ou e-mail do cadastro.
            </p>
            <p className="pendente-por-que">
              Conferimos cada empresa para que só incorporadoras e construtoras vejam os terrenos e
              para que os dados de cada uma fiquem só com ela.
            </p>
            <button className="btn" type="button" onClick={() => void verificar()} disabled={checando}>
              {checando ? 'Verificando…' : 'Já foi liberado? Verificar agora'}
            </button>
            {ainda && (
              <p className="pendente-ainda" role="status">
                Ainda em análise.
              </p>
            )}
          </>
        )}
        <button className="auth-link pendente-sair" type="button" onClick={() => void sair()}>
          Sair
        </button>
      </main>
    </div>
  )
}
