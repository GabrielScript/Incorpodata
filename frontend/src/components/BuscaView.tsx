import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { bairrosBusca, buscar } from '../api/busca'
import type { FiltrosBusca, ResultadoBusca } from '../api/types'
import { lerNumero, lerReais } from '../formato'
import { Icone } from './Icone'
import { PlantaIso } from './PlantaIso'
import { ResultadoDeck } from './ResultadoDeck'

const EXEMPLOS = [
  'Terreno de 1.000 a 3.000 m² perto da praia',
  'Até R$ 2 milhões no Bessa ou no Jardim Oceania',
  'Melhor aproveitamento no Altiplano Cabo Branco',
  'De 500 a 1.000 m² em Manaíra, até R$ 1,5 milhão',
]

interface FiltrosForm {
  bairros: string[]
  areaMin: string
  areaMax: string
  orcamento: string
  praia: boolean
  direto: boolean
  // Development indicators (percent fields are typed as percent: "25" = 25%).
  vgvMin: string
  vgvMax: string
  custoMax: string
  custoVgvMax: string
  terrenoVgvMax: string
  roiMin: string
  tirMin: string
  paybackMax: string
  pavimentosMin: string
  vplPositivo: boolean
}

const FILTROS_VAZIOS: FiltrosForm = {
  bairros: [],
  areaMin: '',
  areaMax: '',
  orcamento: '',
  praia: false,
  direto: false,
  vgvMin: '',
  vgvMax: '',
  custoMax: '',
  custoVgvMax: '',
  terrenoVgvMax: '',
  roiMin: '',
  tirMin: '',
  paybackMax: '',
  pavimentosMin: '',
  vplPositivo: false,
}

/** "25" or "25%" → 0.25; empty, zero or invalid → undefined. */
function lerPct(v: string): number | undefined {
  const n = lerNumero(v.replace('%', ''))
  return n != null && n > 0 ? n / 100 : undefined
}

/** Whole positive number ("48 meses" → 48); empty or invalid → undefined. */
function lerInteiro(v: string): number | undefined {
  const n = lerNumero(v.replace(/[^\d.,]/g, ''))
  return n != null && n >= 1 ? Math.round(n) : undefined
}

function paraApi(f: FiltrosForm): FiltrosBusca {
  const out: FiltrosBusca = {}
  if (f.bairros.length) out.bairros = f.bairros
  const min = lerNumero(f.areaMin)
  const max = lerNumero(f.areaMax)
  if (min != null) out.area_min = min
  if (max != null) out.area_max = max
  const orc = lerReais(f.orcamento)
  if (orc != null) out.orcamento_terreno = orc
  if (f.praia) out.perto_da_praia = true
  if (f.direto) out.so_direto = true
  const indicadores: Partial<FiltrosBusca> = {
    vgv_min: lerReais(f.vgvMin),
    vgv_max: lerReais(f.vgvMax),
    custo_obra_max: lerReais(f.custoMax),
    custo_vgv_max: lerPct(f.custoVgvMax),
    terreno_pct_vgv_max: lerPct(f.terrenoVgvMax),
    roi_min: lerPct(f.roiMin),
    tir_anual_min: lerPct(f.tirMin),
    payback_max_meses: lerInteiro(f.paybackMax),
    pavimentos_min: lerInteiro(f.pavimentosMin),
    vpl_min: f.vplPositivo ? 0 : undefined,
  }
  for (const [k, v] of Object.entries(indicadores)) {
    if (v != null) (out as Record<string, unknown>)[k] = v
  }
  return out
}

const quantosFiltros = (f: FiltrosForm) => Object.keys(paraApi(f)).length

type Fase = 'inicio' | 'buscando' | 'pronto' | 'erro'

interface Props {
  salvos: number[]
  onAbrirFicha: (id: number) => void
}

/**
 * Home of the app: one prompt box in the middle of the screen, optional filters, and after
 * Enter the ranked lots one at a time (ResultadoDeck). Kept mounted while other tabs are open,
 * so the result and the card position survive a trip to the map or the landbank.
 */
export function BuscaView({ salvos, onAbrirFicha }: Props) {
  const [prompt, setPrompt] = useState('')
  const [filtros, setFiltros] = useState<FiltrosForm>(FILTROS_VAZIOS)
  const [verFiltros, setVerFiltros] = useState(false)
  const [fase, setFase] = useState<Fase>('inicio')
  const [erro, setErro] = useState<string | null>(null)
  const [resultado, setResultado] = useState<ResultadoBusca | null>(null)
  const [indice, setIndice] = useState(0)
  const pedido = useRef(0)

  async function executa() {
    const filtrosApi = paraApi(filtros)
    if (!prompt.trim() && Object.keys(filtrosApi).length === 0) {
      setErro('Descreva o terreno que você procura ou use os filtros.')
      setFase(resultado ? 'pronto' : 'erro')
      return
    }
    const meu = ++pedido.current
    setFase('buscando')
    setErro(null)
    try {
      const r = await buscar(prompt, filtrosApi)
      if (meu !== pedido.current) return // a newer search already started
      setResultado(r)
      setIndice(0)
      setFase('pronto')
    } catch (err) {
      if (meu !== pedido.current) return
      setErro((err as Error).message || 'Não foi possível buscar agora.')
      setFase(resultado ? 'pronto' : 'erro')
    }
  }

  const caixa = (
    <PromptBox
      prompt={prompt}
      onPrompt={setPrompt}
      onEnviar={() => void executa()}
      buscando={fase === 'buscando'}
      compacta={resultado != null}
      nFiltros={quantosFiltros(filtros)}
      verFiltros={verFiltros}
      onVerFiltros={() => setVerFiltros((v) => !v)}
    />
  )
  const painelFiltros = verFiltros && <PainelFiltros valor={filtros} onChange={setFiltros} onLimpar={() => setFiltros(FILTROS_VAZIOS)} />

  if (resultado == null) {
    return (
      <div className="busca-home">
        <PlantaIso className="busca-planta" varredura varrendo={fase === 'buscando'} />
        <div className="busca-centro">
          <h1 className="busca-titulo">Qual terreno você procura?</h1>
          <p className="busca-lead">
            Descreva em uma frase. O IncorpoData ranqueia os terrenos vagos de João Pessoa pelos seus
            critérios e recomenda o melhor lote.
          </p>
          {caixa}
          {painelFiltros}
          {fase === 'buscando' ? (
            <p className="busca-procurando" role="status">
              <span className="busca-pulso" aria-hidden="true" />
              Procurando entre os terrenos vagos…
            </p>
          ) : (
            <ul className="busca-exemplos" aria-label="Exemplos de busca">
              {EXEMPLOS.map((e) => (
                <li key={e}>
                  <button type="button" onClick={() => setPrompt(e)}>
                    {e}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {erro && (
            <p className="busca-erro" role="alert">
              {erro}
            </p>
          )}
          <p className="busca-privacidade">
            A frase é lida pelo DeepSeek (servidores fora do Brasil), sem e-mail, CNPJ ou telefone, e
            não fica guardada. Prefere não enviar? Use só os filtros.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="busca-res-pagina">
      {/* The forest field of the home folds into a band that keeps the prompt; the plate runs
          along it and sweeps again while a new search is on. */}
      <div className="busca-res-faixa">
        <PlantaIso className="faixa-planta" varrendo={fase === 'buscando'} />
        <div className="busca-res-topo">
          {caixa}
          {painelFiltros}
          {erro && (
            <p className="busca-erro" role="alert">
              {erro}
            </p>
          )}
          <p className="busca-entendi">
            <strong>Entendi:</strong> {resultado.entendi}{' '}
            <span className="busca-fonte">{FONTE[resultado.fonte]}</span>
          </p>
        </div>
      </div>
      <div className="busca-res">
        <ResultadoDeck
          resultado={resultado}
          indice={indice}
          onIndice={setIndice}
          atualizando={fase === 'buscando'}
          salvos={salvos}
          onAbrirFicha={onAbrirFicha}
        />
      </div>
    </div>
  )
}

const FONTE: Record<ResultadoBusca['fonte'], string> = {
  deepseek: 'Frase lida pelo DeepSeek.',
  regras: 'Frase lida pelas regras do IncorpoData (DeepSeek indisponível agora).',
  filtros: 'Só pelos filtros.',
}

function PromptBox({
  prompt,
  onPrompt,
  onEnviar,
  buscando,
  compacta,
  nFiltros,
  verFiltros,
  onVerFiltros,
}: {
  prompt: string
  onPrompt: (v: string) => void
  onEnviar: () => void
  buscando: boolean
  compacta: boolean
  nFiltros: number
  verFiltros: boolean
  onVerFiltros: () => void
}) {
  const ref = useRef<HTMLTextAreaElement>(null)
  const id = useId()

  useEffect(() => {
    if (!compacta) ref.current?.focus()
  }, [compacta])

  // Grows with the text, up to a few lines.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }, [prompt])

  function teclas(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      onEnviar()
    }
  }

  function enviar(e: FormEvent) {
    e.preventDefault()
    onEnviar()
  }

  return (
    <form className={compacta ? 'prompt compacta' : 'prompt'} onSubmit={enviar} role="search">
      <label htmlFor={id} className="sr-only">
        Descreva o terreno que você procura
      </label>
      <textarea
        id={id}
        ref={ref}
        rows={compacta ? 1 : 2}
        value={prompt}
        onChange={(e) => onPrompt(e.target.value)}
        onKeyDown={teclas}
        maxLength={500}
        placeholder="Ex.: terreno de 1.500 a 3.000 m² perto da praia, até R$ 3 milhões"
      />
      <div className="prompt-barra">
        <button
          type="button"
          className={verFiltros || nFiltros > 0 ? 'prompt-filtros on' : 'prompt-filtros'}
          aria-expanded={verFiltros}
          onClick={onVerFiltros}
        >
          <Icone nome="filtros" tamanho={16} />
          Filtros{nFiltros > 0 ? ` (${nFiltros})` : ''}
        </button>
        <span className="prompt-dica">Enter para buscar · Shift+Enter quebra a linha</span>
        <button className="prompt-enviar" type="submit" disabled={buscando} aria-label="Buscar">
          {buscando ? <span className="prompt-girando" aria-hidden="true" /> : <Icone nome="enviar" tamanho={20} />}
        </button>
      </div>
    </form>
  )
}

function PainelFiltros({
  valor,
  onChange,
  onLimpar,
}: {
  valor: FiltrosForm
  onChange: (f: FiltrosForm) => void
  onLimpar: () => void
}) {
  const [bairros, setBairros] = useState<string[] | null>(null)
  const id = useId()
  useEffect(() => {
    let vivo = true
    bairrosBusca()
      .then((b) => vivo && setBairros(b))
      .catch(() => vivo && setBairros([]))
    return () => {
      vivo = false
    }
  }, [])
  const set = (p: Partial<FiltrosForm>) => onChange({ ...valor, ...p })

  return (
    <fieldset className="filtros-busca">
      <legend className="sr-only">Filtros da busca</legend>
      <p className="filtros-nota">Os filtros valem mais que a frase quando os dois falam da mesma coisa.</p>
      <div className="filtros-grade">
        <div className="filtros-campo filtros-bairros">
          <label htmlFor={`${id}-b`}>Bairros</label>
          <select
            id={`${id}-b`}
            value=""
            onChange={(e) => e.target.value && set({ bairros: [...valor.bairros, e.target.value] })}
            disabled={bairros == null}
          >
            <option value="">{bairros == null ? 'carregando…' : 'Adicionar bairro'}</option>
            {(bairros ?? [])
              .filter((b) => !valor.bairros.includes(b))
              .map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
          </select>
          {valor.bairros.length > 0 && (
            <ul className="filtros-chips">
              {valor.bairros.map((b) => (
                <li key={b}>
                  {b}
                  <button type="button" aria-label={`Tirar ${b}`} onClick={() => set({ bairros: valor.bairros.filter((x) => x !== b) })}>
                    <Icone nome="fechar" tamanho={14} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="filtros-campo">
          <span id={`${id}-a`}>Área do terreno (m²)</span>
          <div className="filtros-faixa" role="group" aria-labelledby={`${id}-a`}>
            <input inputMode="numeric" aria-label="Área mínima" placeholder="de" value={valor.areaMin} onChange={(e) => set({ areaMin: e.target.value })} maxLength={9} />
            <input inputMode="numeric" aria-label="Área máxima" placeholder="até" value={valor.areaMax} onChange={(e) => set({ areaMax: e.target.value })} maxLength={9} />
          </div>
        </div>
        <div className="filtros-campo">
          <label htmlFor={`${id}-o`}>Orçamento para o terreno</label>
          <input id={`${id}-o`} placeholder="ex.: 2,5 mi" value={valor.orcamento} onChange={(e) => set({ orcamento: e.target.value })} maxLength={20} />
        </div>
        <div className="filtros-campo filtros-checks">
          <label>
            <input type="checkbox" checked={valor.praia} onChange={(e) => set({ praia: e.target.checked })} />
            Perto da praia (até 1 km do mar)
          </label>
          <label>
            <input type="checkbox" checked={valor.direto} onChange={(e) => set({ direto: e.target.checked })} />
            Só proprietário direto verificado
          </label>
        </div>
      </div>
      <Indicadores valor={valor} set={set} />
      <button type="button" className="auth-link" onClick={onLimpar}>
        Limpar filtros
      </button>
    </fieldset>
  )
}

type CampoTexto = Exclude<keyof FiltrosForm, 'bairros' | 'praia' | 'direto' | 'vplPositivo'>

/** One number field of the indicator group: label, unit hint and an input. */
function CampoIndicador({
  rotulo,
  campo,
  exemplo,
  valor,
  set,
  numerico = true,
}: {
  rotulo: string
  campo: CampoTexto
  exemplo: string
  valor: FiltrosForm
  set: (p: Partial<FiltrosForm>) => void
  numerico?: boolean
}) {
  const id = useId()
  return (
    <div className="filtros-campo">
      <label htmlFor={id}>{rotulo}</label>
      <input
        id={id}
        inputMode={numerico ? 'decimal' : undefined}
        placeholder={exemplo}
        value={valor[campo]}
        onChange={(e) => set({ [campo]: e.target.value } as Partial<FiltrosForm>)}
        maxLength={20}
      />
    </div>
  )
}

/**
 * Development indicators of each lot at the default premises (the same numbers as the lot
 * sheet): sales value, cost, return and time. A lot that closes no cash flow has no return
 * figures, so any return filter leaves it out.
 */
function Indicadores({ valor, set }: { valor: FiltrosForm; set: (p: Partial<FiltrosForm>) => void }) {
  const id = useId()
  return (
    <section className="filtros-indicadores" aria-labelledby={`${id}-t`}>
      <h3 id={`${id}-t`} className="filtros-subtitulo">
        Indicadores de incorporação
      </h3>
      <p className="filtros-nota">
        Calculados nas premissas padrão, os mesmos números da ficha do lote. Cada termo está explicado
        na aba Glossário.
      </p>
      <div className="filtros-grade">
        <div className="filtros-campo">
          <span id={`${id}-vgv`}>VGV do projeto</span>
          <div className="filtros-faixa" role="group" aria-labelledby={`${id}-vgv`}>
            <input aria-label="VGV mínimo" placeholder="de, ex.: 20 mi" value={valor.vgvMin} onChange={(e) => set({ vgvMin: e.target.value })} maxLength={20} />
            <input aria-label="VGV máximo" placeholder="até, ex.: 80 mi" value={valor.vgvMax} onChange={(e) => set({ vgvMax: e.target.value })} maxLength={20} />
          </div>
        </div>
        <CampoIndicador rotulo="Custo de obra total, até" campo="custoMax" exemplo="ex.: 30 mi" valor={valor} set={set} numerico={false} />
        <CampoIndicador rotulo="Custo de obra ÷ VGV, até (%)" campo="custoVgvMax" exemplo="ex.: 50" valor={valor} set={set} />
        <CampoIndicador rotulo="Terreno ÷ VGV, até (%)" campo="terrenoVgvMax" exemplo="ex.: 20" valor={valor} set={set} />
        <CampoIndicador rotulo="ROI mínimo (%)" campo="roiMin" exemplo="ex.: 40" valor={valor} set={set} />
        <CampoIndicador rotulo="TIR mínima (% ao ano)" campo="tirMin" exemplo="ex.: 15" valor={valor} set={set} />
        <CampoIndicador rotulo="Payback em até (meses)" campo="paybackMax" exemplo="ex.: 40" valor={valor} set={set} />
        <CampoIndicador rotulo="Pavimentos, no mínimo" campo="pavimentosMin" exemplo="ex.: 10" valor={valor} set={set} />
        <div className="filtros-campo filtros-checks">
          <label>
            <input type="checkbox" checked={valor.vplPositivo} onChange={(e) => set({ vplPositivo: e.target.checked })} />
            Só VPL positivo (supera a TMA de 15% ao ano)
          </label>
        </div>
      </div>
      <p className="filtros-nota filtros-vso">
        Sem preço pedido, o terreno entra no fluxo pelo valor residual, e a margem fica na margem-alvo.
        Por isso ROI e payback variam pouco de um lote para outro; TIR, VPL e custo ÷ VGV separam
        mais. O VSO é medido para João Pessoa inteira (Índice Creci 360°), igual para todos os lotes:
        aparece na ficha, no fluxo de caixa, e não como filtro.
      </p>
    </section>
  )
}
