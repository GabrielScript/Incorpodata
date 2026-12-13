import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { CONSENTIMENTO_VERSAO, enviarOferta, type OfertaProprietario } from '../api/client'
import { Marca as MarcaIncorpo } from './PlantaIso'

/**
 * Public page (/proprietario, outside the access password): a land owner offers the lot directly
 * to the incorporadoras that use IncorpoData, with explicit consent (LGPD art. 7, I). The offer
 * shows in the app only after IncorpoData checks the person is the owner. The notice text below
 * is versioned: change it → bump CONSENTIMENTO_VERSAO here (client.ts) and in the API.
 */

type Relacao = OfertaProprietario['relacao']
type Estado = 'editando' | 'enviando' | 'enviado'

const RELACOES: [Relacao, string][] = [
  ['proprietario', 'Sou o proprietário'],
  ['coproprietario', 'Sou um dos proprietários'],
  ['herdeiro', 'Sou herdeiro (inventário)'],
  ['procurador', 'Represento o proprietário (procuração)'],
]

/** "R$ 1.250.000" or "1250000" → 1250000; empty or invalid → undefined. */
function numero(v: string): number | undefined {
  const limpo = v.replace(/[^\d,]/g, '').replace(',', '.')
  if (!limpo) return undefined
  const n = Number(limpo)
  return Number.isFinite(n) && n > 0 ? n : undefined
}

interface Props {
  /** Inside the owner panel: no page frame or brand, contact prefilled from the account. */
  embutido?: boolean
  inicial?: { nome?: string | null; telefone?: string | null; email?: string | null }
  onEnviado?: () => void
}

export function ProprietarioPage({ embutido = false, inicial, onEnviado }: Props = {}) {
  const id = useId()
  const [retirar, setRetirar] = useState(false)
  const [relacao, setRelacao] = useState<Relacao>('proprietario')
  const [nome, setNome] = useState(inicial?.nome ?? '')
  const [telefone, setTelefone] = useState(inicial?.telefone ?? '')
  const [email, setEmail] = useState(inicial?.email ?? '')
  const [endereco, setEndereco] = useState('')
  const [bairro, setBairro] = useState('')
  const [inscricao, setInscricao] = useState('')
  const [area, setArea] = useState('')
  const [preco, setPreco] = useState('')
  const [mensagem, setMensagem] = useState('')
  const [site, setSite] = useState('') // honeypot
  const [aceite, setAceite] = useState(false)
  const [estado, setEstado] = useState<Estado>('editando')
  const [erro, setErro] = useState<string | null>(null)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setErro(null)
    if (endereco.trim().length < 5) {
      setErro('Informe o endereço do terreno (rua e número ou um ponto de referência).')
      return
    }
    if (!telefone.trim() && !email.trim()) {
      setErro('Informe um telefone ou um e-mail para contato.')
      return
    }
    if (!aceite) {
      setErro('Para enviar, aceite o aviso de privacidade.')
      return
    }
    setEstado('enviando')
    try {
      await enviarOferta({
        pedido: retirar ? 'retirar' : 'ofertar',
        relacao,
        nome,
        telefone: telefone.trim() || undefined,
        email: email.trim() || undefined,
        endereco,
        bairro: bairro.trim() || undefined,
        inscricao: inscricao.trim() || undefined,
        area_m2: retirar ? undefined : numero(area),
        preco_pedido: retirar ? undefined : numero(preco),
        mensagem: retirar ? undefined : mensagem.trim() || undefined,
        consentimento: aceite,
        consentimento_versao: CONSENTIMENTO_VERSAO,
        site: site || undefined,
      })
      setEstado('enviado')
      onEnviado?.()
    } catch (err) {
      setErro((err as Error).message)
      setEstado('editando')
    }
  }

  if (estado === 'enviado') {
    return (
      <Moldura embutido={embutido} vivo>
          <h1>{retirar ? 'Pedido de retirada recebido' : 'Terreno recebido. Obrigado!'}</h1>
          <p>
            {retirar
              ? 'Vamos tirar o seu terreno do IncorpoData e apagar os seus dados. Se precisarmos confirmar algo, falamos pelo contato que você deixou.'
              : 'Antes de mostrar o terreno às incorporadoras, vamos confirmar que você é o proprietário (ou o representa). Entramos em contato pelo telefone ou e-mail informado.'}
          </p>
      </Moldura>
    )
  }

  return (
    <Moldura embutido={embutido}>
        <h1>{embutido ? 'Cadastrar um terreno' : 'Tem um terreno em João Pessoa?'}</h1>
        {!embutido && (
          <p className="prop-lead">
            Cadastre aqui e o seu terreno aparece, com o seu contato, para as incorporadoras e
            construtoras que usam o IncorpoData para escolher onde construir. Sem corretor no meio e
            sem comissão: a negociação é direta entre você e a incorporadora.
          </p>
        )}

        <div className="prop-modo" role="group" aria-label="O que você quer fazer">
          <button type="button" className={retirar ? '' : 'on'} aria-pressed={!retirar} onClick={() => setRetirar(false)}>
            Oferecer meu terreno
          </button>
          <button type="button" className={retirar ? 'on' : ''} aria-pressed={retirar} onClick={() => setRetirar(true)}>
            Retirar meu terreno
          </button>
        </div>

        <form onSubmit={enviar} noValidate>
          <label className="prop-field" htmlFor={`${id}-rel`}>
            <span>Sua relação com o terreno</span>
            <select id={`${id}-rel`} value={relacao} onChange={(e) => setRelacao(e.target.value as Relacao)}>
              {RELACOES.map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </select>
          </label>

          <label className="prop-field" htmlFor={`${id}-nome`}>
            <span>
              Nome completo <span aria-hidden="true">*</span>
            </span>
            <input id={`${id}-nome`} value={nome} onChange={(e) => setNome(e.target.value)} required aria-required="true" autoComplete="name" maxLength={120} />
          </label>

          <div className="prop-2">
            <label className="prop-field" htmlFor={`${id}-tel`}>
              <span>Telefone / WhatsApp</span>
              <input id={`${id}-tel`} type="tel" inputMode="tel" value={telefone} onChange={(e) => setTelefone(e.target.value)} autoComplete="tel" placeholder="(83) 9 9999-9999" maxLength={30} />
            </label>
            <label className="prop-field" htmlFor={`${id}-email`}>
              <span>E-mail</span>
              <input id={`${id}-email`} type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" maxLength={120} />
            </label>
          </div>
          <p className="prop-hint">Telefone ou e-mail: pelo menos um.</p>

          <label className="prop-field" htmlFor={`${id}-end`}>
            <span>
              Endereço do terreno <span aria-hidden="true">*</span>
            </span>
            <input id={`${id}-end`} value={endereco} onChange={(e) => setEndereco(e.target.value)} required aria-required="true" placeholder="Rua, número ou ponto de referência" maxLength={200} />
          </label>

          <div className="prop-2">
            <label className="prop-field" htmlFor={`${id}-bairro`}>
              <span>Bairro</span>
              <input id={`${id}-bairro`} value={bairro} onChange={(e) => setBairro(e.target.value)} maxLength={80} />
            </label>
            <label className="prop-field" htmlFor={`${id}-insc`}>
              <span>Inscrição do IPTU</span>
              <input id={`${id}-insc`} value={inscricao} onChange={(e) => setInscricao(e.target.value)} inputMode="numeric" placeholder="está no carnê do IPTU" maxLength={40} aria-describedby={`${id}-insc-h`} />
            </label>
          </div>
          <p className="prop-hint" id={`${id}-insc-h`}>
            Com a inscrição do IPTU achamos o terreno exato no mapa da prefeitura.
          </p>

          {!retirar && (
            <>
              <div className="prop-2">
                <label className="prop-field" htmlFor={`${id}-area`}>
                  <span>Área (m²)</span>
                  <input id={`${id}-area`} inputMode="decimal" value={area} onChange={(e) => setArea(e.target.value)} placeholder="opcional" maxLength={15} />
                </label>
                <label className="prop-field" htmlFor={`${id}-preco`}>
                  <span>Preço pedido (R$)</span>
                  <input id={`${id}-preco`} inputMode="decimal" value={preco} onChange={(e) => setPreco(e.target.value)} placeholder="opcional" maxLength={20} />
                </label>
              </div>
              <label className="prop-field" htmlFor={`${id}-msg`}>
                <span>Algo mais que a incorporadora deva saber?</span>
                <textarea id={`${id}-msg`} value={mensagem} onChange={(e) => setMensagem(e.target.value)} rows={3} maxLength={1000} placeholder="Ex.: aceito permuta por unidades; terreno murado; documentação em dia" />
              </label>
            </>
          )}

          {/* Honeypot: hidden from people and screen readers; bots fill it. */}
          <div className="prop-hp" aria-hidden="true">
            <label htmlFor={`${id}-site`}>Site</label>
            <input id={`${id}-site`} tabIndex={-1} autoComplete="off" value={site} onChange={(e) => setSite(e.target.value)} />
          </div>

          <div className="prop-aviso" id={`${id}-aviso`}>
            <strong>Aviso de privacidade</strong> (versão de 11/12/2026). Ao enviar, você autoriza o
            IncorpoData a guardar os dados deste formulário e, depois de confirmar que você é o
            proprietário ou o representa, a mostrar o terreno, o preço pedido e o seu contato às
            incorporadoras e construtoras que usam o IncorpoData, só para negociar este terreno. O
            IncorpoData não vende os seus dados, não cobra comissão e não intermedeia o negócio.
            Para confirmar a propriedade, podemos pedir o carnê do IPTU ou a certidão do imóvel.
            Você pode retirar o terreno quando quiser, por este mesmo formulário; retirado ou
            recusado, os dados são apagados em até 30 dias. Base legal: o seu consentimento (LGPD,
            art. 7º, I).
          </div>
          <label className="prop-check">
            <input type="checkbox" checked={aceite} onChange={(e) => setAceite(e.target.checked)} aria-describedby={`${id}-aviso`} />
            <span>Li e aceito o aviso de privacidade.</span>
          </label>

          {erro && (
            <div className="prop-erro" role="alert">
              {erro}
            </div>
          )}

          <button className="btn prop-enviar" type="submit" disabled={estado === 'enviando'}>
            {estado === 'enviando' ? 'Enviando…' : retirar ? 'Pedir a retirada' : 'Enviar meu terreno'}
          </button>
        </form>
    </Moldura>
  )
}

/** Public page: full-page card with the brand. Embedded: a plain section inside the panel. */
function Moldura({ embutido, vivo, children }: { embutido: boolean; vivo?: boolean; children: ReactNode }) {
  if (embutido) {
    return (
      <section className="prop-card prop-embutido" aria-live={vivo ? 'polite' : undefined}>
        {children}
      </section>
    )
  }
  return (
    <div className="prop-page">
      <main className="prop-card" aria-live={vivo ? 'polite' : undefined}>
        <Marca />
        {children}
      </main>
    </div>
  )
}

function Marca() {
  return (
    <a className="prop-marca" href="/proprietario">
      <MarcaIncorpo />
    </a>
  )
}
