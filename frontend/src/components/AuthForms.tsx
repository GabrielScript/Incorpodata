import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { entrar, registrar } from '../api/contas'
import type { TipoConta } from '../api/types'

const SENHA_MIN = 10

function Campo({
  rotulo,
  dica,
  children,
}: {
  rotulo: string
  dica?: ReactNode
  children: (id: string, dicaId: string | undefined) => ReactNode
}) {
  const id = useId()
  const dicaId = dica ? `${id}-dica` : undefined
  return (
    <div className="auth-campo">
      <label htmlFor={id}>{rotulo}</label>
      {children(id, dicaId)}
      {dica && (
        <p className="auth-dica" id={dicaId}>
          {dica}
        </p>
      )}
    </div>
  )
}

function Erro({ msg }: { msg: string | null }) {
  if (!msg) return null
  return (
    <p className="auth-erro" role="alert">
      {msg}
    </p>
  )
}

export function EntrarForm({ onEntrou }: { onEntrou: () => void }) {
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    if (enviando) return
    setEnviando(true)
    setErro(null)
    try {
      onEntrou()
      await entrar(email.trim(), senha)
    } catch (err) {
      setErro((err as Error).message)
      setSenha('')
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form className="auth-form" onSubmit={enviar}>
      <Campo rotulo="E-mail">
        {(id) => (
          <input id={id} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required maxLength={160} />
        )}
      </Campo>
      <Campo rotulo="Senha">
        {(id) => (
          <input id={id} type="password" autoComplete="current-password" value={senha} onChange={(e) => setSenha(e.target.value)} required maxLength={200} />
        )}
      </Campo>
      <Erro msg={erro} />
      <button className="btn auth-enviar" type="submit" disabled={enviando || !email.trim() || !senha}>
        {enviando ? 'Entrando…' : 'Entrar'}
      </button>
      <p className="auth-dica">Esqueceu a senha? Peça ao suporte do IncorpoData para redefinir.</p>
    </form>
  )
}

const TERMOS: Record<TipoConta, string> = {
  incorporadora:
    'O IncorpoData guarda os dados deste cadastro para liberar e manter a sua conta, não os vende e não os mostra a outras empresas. Cada empresa vê só as próprias buscas, landbank e premissas. A frase que você digita na busca é lida pelo DeepSeek (servidores fora do Brasil) sem nome, e-mail, CNPJ ou telefone, e não fica guardada. Os números são preliminares e não substituem projeto nem avaliação.',
  proprietario:
    'O IncorpoData guarda os dados deste cadastro para manter a sua conta e acompanhar os seus terrenos, não os vende e não cobra comissão. Um terreno só aparece para as incorporadoras depois de confirmarmos que você é o proprietário (ou o representa) e com o seu consentimento em cada oferta. Você pode retirar o terreno e pedir a exclusão dos dados quando quiser.',
}

/** Digits only: "12.345.678/0001-95" → "12345678000195". */
const soDigitos = (v: string) => v.replace(/\D/g, '')

export function CadastroForm({
  tipo,
  onTrocarTipo,
  onCriou,
}: {
  tipo: TipoConta
  onTrocarTipo: () => void
  onCriou: () => void
}) {
  const incorporadora = tipo === 'incorporadora'
  const [nome, setNome] = useState('')
  const [empresa, setEmpresa] = useState('')
  const [cnpj, setCnpj] = useState('')
  const [telefone, setTelefone] = useState('')
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [aceite, setAceite] = useState(false)
  const [site, setSite] = useState('') // honeypot
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const termosId = useId()

  function problema(): string | null {
    if (nome.trim().length < 3) return 'Informe o seu nome completo.'
    if (incorporadora && empresa.trim().length < 2) return 'Informe o nome da empresa.'
    if (incorporadora && soDigitos(cnpj).length !== 14) return 'O CNPJ tem 14 números.'
    if (soDigitos(telefone).length < 10) return 'Informe um telefone com DDD.'
    if (senha.length < SENHA_MIN) return `A senha precisa de pelo menos ${SENHA_MIN} caracteres.`
    if (!aceite) return 'Para criar a conta, aceite os termos e o aviso de privacidade.'
    return null
  }

  async function enviar(e: FormEvent) {
    e.preventDefault()
    if (enviando) return
    const p = problema()
    if (p) {
      setErro(p)
      return
    }
    setEnviando(true)
    setErro(null)
    try {
      onCriou()
      await registrar({
        tipo,
        nome: nome.trim(),
        email: email.trim(),
        senha,
        telefone: telefone.trim(),
        empresa: incorporadora ? empresa.trim() : undefined,
        cnpj: incorporadora ? soDigitos(cnpj) : undefined,
        aceite_termos: aceite,
        site: site || undefined,
      })
    } catch (err) {
      setErro((err as Error).message)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form className="auth-form" onSubmit={enviar} noValidate>
      <p className="auth-quem">
        {incorporadora ? 'Conta de incorporadora ou construtora' : 'Conta de proprietário de terreno'}
        <button type="button" className="auth-link" onClick={onTrocarTipo}>
          trocar
        </button>
      </p>
      <Campo rotulo="Seu nome">
        {(id) => <input id={id} autoComplete="name" value={nome} onChange={(e) => setNome(e.target.value)} maxLength={120} />}
      </Campo>
      {incorporadora && (
        <div className="auth-2">
          <Campo rotulo="Empresa">
            {(id) => (
              <input id={id} autoComplete="organization" value={empresa} onChange={(e) => setEmpresa(e.target.value)} maxLength={160} />
            )}
          </Campo>
          <Campo rotulo="CNPJ">
            {(id) => (
              <input id={id} inputMode="numeric" value={cnpj} onChange={(e) => setCnpj(e.target.value)} placeholder="00.000.000/0000-00" maxLength={20} />
            )}
          </Campo>
        </div>
      )}
      <div className="auth-2">
        <Campo rotulo="Telefone / WhatsApp">
          {(id) => (
            <input id={id} type="tel" inputMode="tel" autoComplete="tel" value={telefone} onChange={(e) => setTelefone(e.target.value)} placeholder="(83) 9 9999-9999" maxLength={30} />
          )}
        </Campo>
        <Campo rotulo="E-mail">
          {(id) => (
            <input id={id} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} maxLength={160} />
          )}
        </Campo>
      </div>
      <Campo rotulo="Senha" dica={`Pelo menos ${SENHA_MIN} caracteres. Uma frase curta funciona bem.`}>
        {(id, dicaId) => (
          <input id={id} type="password" autoComplete="new-password" value={senha} onChange={(e) => setSenha(e.target.value)} aria-describedby={dicaId} maxLength={200} />
        )}
      </Campo>

      {/* Honeypot: hidden from people and screen readers; bots fill it. */}
      <div className="prop-hp" aria-hidden="true">
        <label htmlFor={`${termosId}-site`}>Site</label>
        <input id={`${termosId}-site`} tabIndex={-1} autoComplete="off" value={site} onChange={(e) => setSite(e.target.value)} />
      </div>

      <details className="auth-termos">
        <summary>Termos de uso e aviso de privacidade (12/12/2026)</summary>
        <p id={termosId}>{TERMOS[tipo]}</p>
      </details>
      <label className="auth-check">
        <input type="checkbox" checked={aceite} onChange={(e) => setAceite(e.target.checked)} aria-describedby={termosId} />
        <span>Li e aceito os termos e o aviso de privacidade.</span>
      </label>
      <Erro msg={erro} />
      <button className="btn auth-enviar" type="submit" disabled={enviando}>
        {enviando ? 'Criando a conta…' : 'Criar conta'}
      </button>
      {incorporadora && (
        <p className="auth-dica">
          Para proteger os dados de cada empresa, conferimos o CNPJ antes de liberar o acesso.
        </p>
      )}
    </form>
  )
}
