import { useEffect, useRef, useState } from 'react'
import { addLandbank } from '../api/client'
import type { Criterios, LoteRanqueado, ResultadoBusca } from '../api/types'
import { m2, metros, nomeProprio, nomeRua, pct, reaisCurto } from '../formato'
import { Icone } from './Icone'
import { MiniMapa } from './MiniMapa'

interface Props {
  resultado: ResultadoBusca
  indice: number
  onIndice: (i: number) => void
  atualizando: boolean
  salvos: number[]
  onAbrirFicha: (id: number) => void
}

/** Is the keyboard focus in a text field? Then the arrow keys belong to it, not to the deck. */
const digitando = () => {
  const el = document.activeElement
  return el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement
}

/**
 * The ranked lots one at a time, best first: the position rail on top, then one card with the
 * lot from above, the numbers that decide, why it ranked here and what needs a look. ← and →
 * move through the ten; "Ver em lista" shows them all at once.
 */
export function ResultadoDeck({ resultado, indice, onIndice, atualizando, salvos, onAbrirFicha }: Props) {
  const lotes = resultado.resultados
  const [lista, setLista] = useState(false)
  const [direcao, setDirecao] = useState<'frente' | 'tras'>('frente')
  const titulo = useRef<HTMLHeadingElement>(null)
  const indiceAnterior = useRef(indice)
  const raiz = useRef<HTMLDivElement>(null)

  const vai = (i: number) => {
    if (i < 0 || i >= lotes.length || i === indice) return
    setDirecao(i > indice ? 'frente' : 'tras')
    onIndice(i)
  }

  useEffect(() => {
    const tecla = (e: globalThis.KeyboardEvent) => {
      if (lista || digitando() || e.altKey || e.ctrlKey || e.metaKey) return
      if (document.querySelector('.drawer')) return // the lot sheet is open over the deck
      if (!raiz.current?.offsetParent) return // the search tab is hidden (another tab is open)
      if (e.key === 'ArrowRight') vai(indice + 1)
      else if (e.key === 'ArrowLeft') vai(indice - 1)
    }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  })

  // Moving between cards moves the focus to the new card's title (screen readers hear it).
  // Compare with the last index seen, not a "first run" flag: StrictMode runs effects twice.
  useEffect(() => {
    if (indiceAnterior.current === indice) return
    indiceAnterior.current = indice
    titulo.current?.focus({ preventScroll: true })
  }, [indice])

  if (lotes.length === 0) return <SemResultado criterios={resultado.criterios} />

  const lote = lotes[Math.min(indice, lotes.length - 1)]

  return (
    <div className={atualizando ? 'deck atualizando' : 'deck'} aria-busy={atualizando} ref={raiz}>
      <div className="deck-nav">
        <p className="deck-conta">
          Terreno <strong>{lote.posicao}</strong> de {lotes.length}
          {resultado.total > lotes.length && (
            <span className="deck-total"> · {resultado.total.toLocaleString('pt-BR')} combinam com a busca</span>
          )}
        </p>
        {!lista && (
          <ol className="deck-regua" aria-label="Posição no ranking">
            {lotes.map((l, i) => (
              <li key={l.lote_id}>
                <button
                  type="button"
                  className={i === indice ? 'on' : i < indice ? 'visto' : ''}
                  aria-current={i === indice ? 'true' : undefined}
                  aria-label={`${l.posicao}º: ${l.logradouro ? nomeRua(l.logradouro) : `lote ${l.lote_id}`}`}
                  onClick={() => vai(i)}
                />
              </li>
            ))}
          </ol>
        )}
        <div className="deck-botoes">
          <button type="button" className="btn ghost" onClick={() => setLista((v) => !v)} aria-pressed={lista}>
            <Icone nome="lista" tamanho={16} />
            {lista ? 'Um por vez' : 'Ver em lista'}
          </button>
          {!lista && (
            <>
              <button type="button" className="btn ghost" onClick={() => vai(indice - 1)} disabled={indice === 0}>
                <Icone nome="seta-esquerda" tamanho={16} />
                Anterior
              </button>
              <button type="button" className="btn" onClick={() => vai(indice + 1)} disabled={indice >= lotes.length - 1}>
                Próximo
                <Icone nome="seta-direita" tamanho={16} />
              </button>
            </>
          )}
        </div>
      </div>

      {lista ? (
        <ListaResultados
          lotes={lotes}
          onEscolhe={(i) => {
            onIndice(i)
            setLista(false)
          }}
        />
      ) : (
        <CartaoLote
          key={lote.lote_id}
          lote={lote}
          direcao={direcao}
          salvo={salvos.includes(lote.lote_id)}
          onAbrirFicha={() => onAbrirFicha(lote.lote_id)}
          tituloRef={titulo}
        />
      )}
      <p className="deck-premissas">{resultado.premissas}</p>
    </div>
  )
}

function CartaoLote({
  lote: l,
  direcao,
  salvo,
  onAbrirFicha,
  tituloRef,
}: {
  lote: LoteRanqueado
  direcao: 'frente' | 'tras'
  salvo: boolean
  onAbrirFicha: () => void
  tituloRef: React.RefObject<HTMLHeadingElement>
}) {
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const endereco = l.logradouro ? nomeRua(l.logradouro) : `Lote ${l.lote_id}`
  const inviavel = l.residual_total <= 0

  async function salvar() {
    setSalvando(true)
    setErro(null)
    try {
      await addLandbank({ id: l.lote_id, logradouro: l.logradouro, bairro: l.bairro, area_geom_m2: l.area_m2 })
    } catch (err) {
      setErro((err as Error).message)
    } finally {
      setSalvando(false)
    }
  }

  return (
    <article className={`cartao entra-${direcao}`} aria-labelledby={`cartao-${l.lote_id}`}>
      <div className="cartao-mapa">
        <MiniMapa
          loteId={l.lote_id}
          centro={l.centroid ?? null}
          rotulo={`Vista de satélite do terreno em ${endereco}${l.bairro ? `, ${nomeProprio(l.bairro)}` : ''}`}
        />
      </div>
      <div className="cartao-corpo">
        <div className="cartao-topo">
          <span className="cartao-pos" aria-hidden="true">
            {l.posicao}º
          </span>
          <span className="cartao-nota" title="Nota deste terreno para a sua busca, de 0 a 100">
            nota <strong>{Math.round(l.nota)}</strong>
          </span>
          {l.direto && (
            <span className="cartao-direto">
              <Icone nome="selo" tamanho={16} />
              Proprietário direto verificado
            </span>
          )}
        </div>
        <h2 className="cartao-end" id={`cartao-${l.lote_id}`} ref={tituloRef} tabIndex={-1}>
          <span className="sr-only">{l.posicao}º lugar: </span>
          {endereco}
        </h2>
        <p className="cartao-meta">
          {[l.bairro && nomeProprio(l.bairro), m2(l.area_m2), l.sigla ? `zona ${l.sigla}` : null, l.dist_orla_m != null && l.dist_orla_m < 3000 ? `${metros(l.dist_orla_m)} do mar` : null]
            .filter(Boolean)
            .join(' · ')}
        </p>

        <dl className="cartao-nums">
          <div className="destaque">
            <dt>Quanto pagar</dt>
            <dd>{inviavel ? 'não fecha' : <>até <Contagem valor={l.residual_total} /></>}</dd>
          </div>
          <div>
            <dt>VGV potencial</dt>
            <dd>{reaisCurto(l.vgv_total)}</dd>
          </div>
          <div>
            <dt>Terreno / VGV</dt>
            <dd>{pct(l.terreno_pct_vgv)}</dd>
          </div>
          <div>
            <dt>Projeção no térreo</dt>
            <dd>{m2(l.area_projecao_m2)}</dd>
          </div>
        </dl>

        {l.tir_anual != null && (
          <dl className="cartao-nums cartao-retorno" aria-label="Retorno nas premissas padrão">
            <div>
              <dt>TIR ao ano</dt>
              <dd>{pct(l.tir_anual)}</dd>
            </div>
            <div>
              <dt>ROI sobre a exposição</dt>
              <dd>{pct(l.roi_exposicao)}</dd>
            </div>
            <div>
              <dt>VPL à TMA</dt>
              <dd>{reaisCurto(l.vpl)}</dd>
            </div>
            <div>
              <dt>Payback</dt>
              <dd>{l.payback_mes != null ? `mês ${l.payback_mes}` : '—'}</dd>
            </div>
          </dl>
        )}

        {l.motivos.length > 0 && (
          <section className="cartao-lista motivos" aria-label="Por que este terreno">
            <h3>Por que este</h3>
            <ul>
              {l.motivos.map((m) => (
                <li key={m}>
                  <Icone nome="check" tamanho={16} />
                  {m}
                </li>
              ))}
            </ul>
          </section>
        )}
        {l.atencao.length > 0 && (
          <section className="cartao-lista atencao" aria-label="O que pede atenção">
            <h3>Atenção</h3>
            <ul>
              {l.atencao.map((m) => (
                <li key={m}>
                  <Icone nome="alerta" tamanho={16} />
                  {m}
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="cartao-acoes">
          <button type="button" className="btn" onClick={onAbrirFicha}>
            Ver ficha completa
          </button>
          {salvo ? (
            <span className="btn salvo" role="status">
              <Icone nome="marcador" tamanho={16} />
              No landbank
            </span>
          ) : (
            <button type="button" className="btn ghost" onClick={() => void salvar()} disabled={salvando}>
              <Icone nome="marcador" tamanho={16} />
              {salvando ? 'Salvando…' : 'Salvar no landbank'}
            </button>
          )}
        </div>
        {erro && (
          <p className="save-err" role="alert">
            Não deu certo: {erro}
          </p>
        )}
      </div>
    </article>
  )
}

function ListaResultados({ lotes, onEscolhe }: { lotes: LoteRanqueado[]; onEscolhe: (i: number) => void }) {
  return (
    <ol className="deck-lista">
      {lotes.map((l, i) => (
        <li key={l.lote_id}>
          <button type="button" onClick={() => onEscolhe(i)}>
            <span className="deck-lista-pos">{l.posicao}º</span>
            <span className="deck-lista-end">
              <strong>{l.logradouro ? nomeRua(l.logradouro) : `Lote ${l.lote_id}`}</strong>
              <span>
                {[l.bairro && nomeProprio(l.bairro), m2(l.area_m2), l.direto ? 'proprietário direto' : null].filter(Boolean).join(' · ')}
              </span>
            </span>
            <span className="deck-lista-num">
              {l.residual_total > 0 ? `até ${reaisCurto(l.residual_total)}` : 'não fecha'}
            </span>
            <span className="deck-lista-nota">{Math.round(l.nota)}</span>
          </button>
        </li>
      ))}
    </ol>
  )
}

/** Nothing matched everything: say which criteria to relax, in the person's terms. */
function SemResultado({ criterios: c }: { criterios: Criterios }) {
  const dicas: string[] = []
  if (c.bairros.length) dicas.push(`buscar fora de ${c.bairros.join(', ')}`)
  if (c.area_min != null || c.area_max != null) dicas.push('ampliar a faixa de área')
  if (c.orcamento_terreno != null) dicas.push('aumentar o orçamento do terreno')
  if (c.dist_orla_max_m != null) dicas.push('aceitar terrenos mais longe do mar')
  if (c.so_direto) dicas.push('incluir terrenos sem proprietário direto')
  if (c.vgv_min != null || c.vgv_max != null) dicas.push('mudar a faixa de VGV')
  if (c.pavimentos_min != null) dicas.push('pedir menos pavimentos')
  return (
    <div className="deck-vazio" role="status">
      <h2>Nenhum terreno vago combina com tudo isso.</h2>
      {dicas.length > 0 ? (
        <>
          <p>Para achar opções, tente:</p>
          <ul>
            {dicas.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </>
      ) : (
        <p>Tente descrever o terreno de outro jeito.</p>
      )}
    </div>
  )
}

/**
 * A money figure that counts up from zero when its card arrives, so the answer reads as computed
 * for this lot. Screen readers and reduced motion get the final value at once.
 */
function Contagem({ valor }: { valor: number }) {
  const [mostra, setMostra] = useState(() => (semMovimento() ? valor : 0))
  useEffect(() => {
    if (semMovimento()) {
      setMostra(valor)
      return
    }
    const inicio = performance.now()
    const DUR = 750
    let quadro = 0
    const passo = (agora: number) => {
      const t = Math.min(1, (agora - inicio) / DUR)
      setMostra(valor * (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t)))
      if (t < 1) quadro = requestAnimationFrame(passo)
    }
    quadro = requestAnimationFrame(passo)
    return () => cancelAnimationFrame(quadro)
  }, [valor])
  return (
    <>
      <span aria-hidden="true">{reaisCurto(mostra)}</span>
      <span className="sr-only">{reaisCurto(valor)}</span>
    </>
  )
}

const semMovimento = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
