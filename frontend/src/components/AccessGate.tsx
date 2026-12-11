import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ACESSO_EXPIRADO, acessoLiberado, entrarComSenha } from '../api/client'

type Estado = 'checando' | 'bloqueado' | 'liberado' | 'indisponivel'

/**
 * Trava do app inteiro: pergunta à API se este navegador já tem o cookie de acesso; se não,
 * mostra a tela de senha. Qualquer 401 depois (cookie expirou, senha trocada, "Sair") volta
 * para a tela. Os filhos só montam liberados — nenhuma chamada de dados sai antes da senha.
 */
export function AccessGate({ children }: { children: ReactNode }) {
  const [estado, setEstado] = useState<Estado>('checando')

  useEffect(() => {
    let cancelado = false
    acessoLiberado()
      .then((ok) => {
        if (!cancelado) setEstado(ok ? 'liberado' : 'bloqueado')
      })
      .catch(() => {
        if (!cancelado) setEstado('indisponivel')
      })
    const bloqueia = () => setEstado('bloqueado')
    window.addEventListener(ACESSO_EXPIRADO, bloqueia)
    return () => {
      cancelado = true
      window.removeEventListener(ACESSO_EXPIRADO, bloqueia)
    }
  }, [])

  if (estado === 'liberado') return <>{children}</>
  if (estado === 'checando') return <div className="gate" aria-busy="true" />
  return (
    <SenhaForm
      indisponivel={estado === 'indisponivel'}
      onLiberado={() => setEstado('liberado')}
    />
  )
}

function SenhaForm({
  indisponivel,
  onLiberado,
}: {
  indisponivel: boolean
  onLiberado: () => void
}) {
  const [senha, setSenha] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(
    indisponivel ? 'Não foi possível falar com o servidor. Tente de novo em instantes.' : null,
  )
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  const enviar = async (e: FormEvent) => {
    e.preventDefault()
    if (!senha.trim() || enviando) return
    setEnviando(true)
    setErro(null)
    try {
      await entrarComSenha(senha)
      onLiberado()
    } catch (err) {
      setErro(err instanceof Error ? err.message : 'Não foi possível entrar.')
      setSenha('')
      inputRef.current?.focus()
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="gate">
      <form className="gate-card" onSubmit={enviar} aria-labelledby="gate-titulo">
        <h1 className="brand" id="gate-titulo">
          <span className="brand-incorpo">Incorpo</span>
          <span>Data</span>
          <small>Viabilidade de terrenos</small>
        </h1>
        {/* Password managers pair the password with a username; one shared password → fixed name. */}
        <input
          type="text"
          name="username"
          autoComplete="username"
          value="IncorpoData"
          readOnly
          hidden
          aria-hidden="true"
        />
        <label className="field">
          <span className="field-k">Senha de acesso</span>
          <input
            ref={inputRef}
            className="gate-input"
            type="password"
            name="password"
            autoComplete="current-password"
            value={senha}
            onChange={(e) => setSenha(e.target.value)}
            aria-invalid={erro != null}
            aria-describedby={erro ? 'gate-erro' : undefined}
            maxLength={200}
            required
          />
        </label>
        {erro && (
          <p className="gate-erro" id="gate-erro" role="alert">
            {erro}
          </p>
        )}
        <button className="btn gate-btn" type="submit" disabled={enviando || !senha.trim()}>
          {enviando ? 'Entrando…' : 'Entrar'}
        </button>
        <a className="gate-prop" href="/proprietario">
          Tem um terreno para vender? Cadastre aqui
        </a>
      </form>
    </div>
  )
}
