import { useState } from 'react'
import { painelProprietario, sair } from '../api/contas'
import type { Conta, FichaTecnica, OfertaPainel } from '../api/types'
import { useAsync } from '../hooks/useApi'
import { Icone } from './Icone'
import { ProprietarioPage } from './ProprietarioPage'
import { Marca } from './PlantaIso'

const nf0 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 })
const data = (iso: string) => new Date(iso).toLocaleDateString('pt-BR')

/**
 * Owner's own area: their offers and where each one is, the free technical sheet of every
 * verified lot (what the zoning allows, no price) and the verified badge. No lot data beyond
 * their own, and nothing about what the land is worth to a developer (DECISOES 29).
 */
export function PainelProprietario({ conta }: { conta: Conta }) {
  const [versao, setVersao] = useState(0)
  const [cadastrando, setCadastrando] = useState(false)
  const painel = useAsync(() => painelProprietario(), [versao])
  const ofertas = painel.data?.ofertas ?? []
  const primeiroNome = (conta.nome ?? '').split(' ')[0]
  const mostraForm = cadastrando || (painel.data != null && ofertas.length === 0)

  return (
    <div className="dono">
      <header className="topbar">
        <span className="topbar-marca">
          <Marca />
        </span>
        <span className="topbar-conta">
          <span>{conta.nome}</span>
          <button type="button" className="topbar-sair" onClick={() => void sair()}>
            <Icone nome="sair" tamanho={16} />
            Sair
          </button>
        </span>
      </header>
      <main className="dono-main">
        <h1>{primeiroNome ? `Olá, ${primeiroNome}` : 'Seus terrenos'}</h1>
        <p className="dono-lead">
          Cadastre o seu terreno e acompanhe a verificação aqui. Depois de confirmarmos que ele é seu,
          ele aparece para as incorporadoras com o selo de proprietário verificado, e você recebe a
          ficha técnica do que a lei deixa construir nele. Sem comissão, sem intermediário.
        </p>

        {painel.loading && !painel.data && <p className="state">Carregando os seus terrenos…</p>}
        {painel.error && (
          <p className="state error" role="alert">
            Não foi possível carregar: {painel.error.message}
          </p>
        )}

        {ofertas.length > 0 && (
          <section aria-labelledby="dono-ofertas">
            <div className="dono-cab">
              <h2 id="dono-ofertas">Seus terrenos</h2>
              {!cadastrando && (
                <button className="btn" type="button" onClick={() => setCadastrando(true)}>
                  Cadastrar outro terreno
                </button>
              )}
            </div>
            <ul className="dono-lista">
              {ofertas.map((o) => (
                <OfertaItem key={o.id} oferta={o} />
              ))}
            </ul>
          </section>
        )}

        {mostraForm && (
          <ProprietarioPage
            embutido
            inicial={{ nome: conta.nome, email: painel.data?.email, telefone: painel.data?.telefone }}
            onEnviado={() => {
              setVersao((v) => v + 1)
              setCadastrando(false)
            }}
          />
        )}
      </main>
    </div>
  )
}

const STATUS: Record<OfertaPainel['status'], { rotulo: string; classe: string; texto: string }> = {
  pendente: {
    rotulo: 'Em verificação',
    classe: 'st-pendente',
    texto: 'Vamos confirmar que você é o proprietário (ou o representa). Entramos em contato pelo telefone ou e-mail.',
  },
  verificado: {
    rotulo: 'Visível para incorporadoras',
    classe: 'st-ok',
    texto: 'O terreno aparece nas buscas com o selo de proprietário direto verificado.',
  },
  recusado: {
    rotulo: 'Não aprovado',
    classe: 'st-nao',
    texto: 'Não conseguimos confirmar a propriedade. Fale com o suporte do IncorpoData.',
  },
  retirado: { rotulo: 'Retirado', classe: 'st-nao', texto: 'O terreno saiu do IncorpoData.' },
}

function OfertaItem({ oferta: o }: { oferta: OfertaPainel }) {
  const st = STATUS[o.status]
  const retirada = o.pedido === 'retirar'
  return (
    <li className="dono-oferta">
      <div className="dono-oferta-top">
        <div>
          <strong>{o.endereco}</strong>
          <span className="dono-oferta-sub">
            {o.bairro ? `${o.bairro} · ` : ''}
            {retirada ? 'pedido de retirada' : 'enviado'} em {data(o.criado_em)}
          </span>
        </div>
        <span className={`dono-status ${st.classe}`}>
          {o.status === 'verificado' && !retirada && <Icone nome="selo" tamanho={16} />}
          {retirada && o.status === 'pendente' ? 'Retirada em análise' : st.rotulo}
        </span>
      </div>
      {!retirada && <p className="dono-oferta-texto">{st.texto}</p>}
      {o.ficha_tecnica && <FichaTecnicaBloco f={o.ficha_tecnica} />}
    </li>
  )
}

function FichaTecnicaBloco({ f }: { f: FichaTecnica }) {
  const linhas: [string, string | null][] = [
    ['Zona', f.sigla ? `${f.sigla}${f.nome_zona ? ` · ${f.nome_zona}` : ''}` : null],
    ['Área do lote', f.area_m2 != null ? `${nf0.format(f.area_m2)} m²` : null],
    [
      'Projeção máxima no térreo',
      f.area_projecao_max_m2 != null
        ? `${nf0.format(f.area_projecao_max_m2)} m²${f.to_max_pct != null ? ` (${nf0.format(f.to_max_pct)}% do lote)` : ''}`
        : null,
    ],
    ['Área permeável mínima', f.area_permeavel_min_m2 != null ? `${nf0.format(f.area_permeavel_min_m2)} m²` : null],
    ['Recuo frontal', f.recuo_frontal_m != null ? `${f.recuo_frontal_m} m` : null],
    ['Recuos laterais', f.recuo_lateral ?? null],
    ['Recuo de fundo', f.recuo_fundo ?? null],
    ['Altura', f.altura],
    ['Pavimentos (orla)', f.pavimentos_max != null ? `até ${f.pavimentos_max}` : null],
    ['Usos', f.usos ?? null],
  ]
  return (
    <details className="dono-ficha">
      <summary>Ficha técnica do terreno</summary>
      <p className="dono-ficha-nota">
        O que a lei de uso do solo de João Pessoa (LUOS) deixa construir neste lote. Preliminar:
        confirme com um arquiteto antes de negociar.
      </p>
      <dl>
        {linhas
          .filter(([, v]) => v)
          .map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
      </dl>
      {f.alertas.length > 0 && (
        <ul className="dono-alertas">
          {f.alertas.map((a) => (
            <li key={a}>
              <Icone nome="alerta" tamanho={16} />
              {a}
            </li>
          ))}
        </ul>
      )}
    </details>
  )
}
