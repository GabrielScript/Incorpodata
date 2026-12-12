import { useId, useState, type FormEvent } from 'react'
import { enviarFeedback } from '../api/client'
import type { TipoFeedback } from '../api/types'

const TIPOS: [TipoFeedback, string][] = [
  ['sugestao', 'Sugestão'],
  ['problema', 'Problema'],
  ['elogio', 'Elogio'],
  ['outro', 'Outro'],
]

const MAX = 2000

/** Feedback tab: a short message straight to the IncorpoData team (read by Gabriel, support). */
export function FeedbackView({ pagina }: { pagina: string }) {
  const id = useId()
  const [tipo, setTipo] = useState<TipoFeedback>('sugestao')
  const [mensagem, setMensagem] = useState('')
  const [estado, setEstado] = useState<'editando' | 'enviando' | 'enviado'>('editando')
  const [erro, setErro] = useState<string | null>(null)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    if (!mensagem.trim()) {
      setErro('Escreva a sua mensagem.')
      return
    }
    setEstado('enviando')
    setErro(null)
    try {
      await enviarFeedback(tipo, mensagem.trim(), pagina)
      setEstado('enviado')
    } catch (err) {
      setErro((err as Error).message)
      setEstado('editando')
    }
  }

  return (
    <main className="pagina-leitura" id="conteudo">
      <h1>Feedback</h1>
      {estado === 'enviado' ? (
        <div className="feedback-ok" role="status">
          <p>Recebido. Obrigado! Lemos cada mensagem e respondemos pelo contato da sua conta quando precisar.</p>
          <button
            type="button"
            className="btn ghost"
            onClick={() => {
              setMensagem('')
              setEstado('editando')
            }}
          >
            Escrever outra
          </button>
        </div>
      ) : (
        <form className="feedback-form" onSubmit={enviar}>
          <p className="pagina-lead">
            O que falta, o que atrapalha, o que deu certo. Vai direto para quem faz o IncorpoData.
          </p>
          <fieldset className="feedback-tipos">
            <legend>Sobre o quê?</legend>
            {TIPOS.map(([v, rotulo]) => (
              <label key={v} className={tipo === v ? 'on' : ''}>
                <input type="radio" name={`${id}-tipo`} value={v} checked={tipo === v} onChange={() => setTipo(v)} />
                {rotulo}
              </label>
            ))}
          </fieldset>
          <label className="auth-campo" htmlFor={`${id}-msg`}>
            <span>Mensagem</span>
            <textarea
              id={`${id}-msg`}
              rows={7}
              value={mensagem}
              onChange={(e) => setMensagem(e.target.value)}
              maxLength={MAX}
              aria-describedby={`${id}-conta`}
              placeholder={tipo === 'problema' ? 'O que você fez, o que esperava e o que aconteceu.' : ''}
            />
          </label>
          <p className="auth-dica" id={`${id}-conta`}>
            {mensagem.length.toLocaleString('pt-BR')} de {MAX.toLocaleString('pt-BR')} caracteres
          </p>
          {erro && (
            <p className="auth-erro" role="alert">
              {erro}
            </p>
          )}
          <button className="btn" type="submit" disabled={estado === 'enviando'}>
            {estado === 'enviando' ? 'Enviando…' : 'Enviar'}
          </button>
        </form>
      )}
    </main>
  )
}
