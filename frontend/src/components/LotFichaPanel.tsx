import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import type { Fluxo, LotFicha, PremissasFicha, ProprietarioDireto, Residual, Restricao } from '../api/types'
import { abrirPdf, addLandbank, baixarFichaXlsx, landbankDoLote, removeLandbankLote } from '../api/client'
import { CARTORIOS_JP, ONR_CERTIDAO_URL, textoPedidoCertidao } from '../certidao'
import { GLOSSARY } from '../glossary'
import { Icone } from './Icone'
import { SomarVizinhos } from './SomarVizinhos'

const nf0 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 })
const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 })
const m2 = (v?: number | null) => (v == null ? '—' : `${nf0.format(v)} m²`)
const pct = (v?: number | null) => (v == null ? '—' : `${nf0.format(v)}%`)
const nf1 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const nf2 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const pct1 = (frac?: number | null) => (frac == null ? '—' : `${nf1.format(frac * 100)}%`)

// Orla row: tangent-line height (TAC 09/12/2026) at the lot's point nearest the sea.
function orlaLabel(r: Restricao): string {
  if (!r.faixa_orla) return 'não'
  if (r.altura_max_m == null) return 'sim (12,90 m no início da faixa até 35 m no fim)'
  return `até ${nf1.format(r.altura_max_m)} m (~${r.pavimentos_max} pavimentos), estimativa`
}

// Where the VGV floor count comes from: the orla's tangent line or the default premise.
const pavFonte = (fonte?: string) => (fonte === 'orla' ? 'máx. da orla' : 'premissa')

/** Termo técnico com explicação no hover (tooltip). `k` é a chave do glossário. */
function Term({ k, label }: { k: string; label?: string }) {
  const def = GLOSSARY[k]
  const text = label ?? k
  return def ? (
    <abbr className="term" title={def}>
      {text}
    </abbr>
  ) : (
    <>{text}</>
  )
}

interface Props {
  lot: LotFicha | null
  loading: boolean
  error: Error | null
  premissas: PremissasFicha
  onPremissas: (p: PremissasFicha) => void
  /** The lot is already in the landbank (painted green on the map). */
  salvo: boolean
  onBack: () => void
}

export function LotFichaPanel({ lot, loading, error, premissas, onPremissas, salvo, onBack }: Props) {
  const [tab, setTab] = useState<'resumo' | 'completo'>('resumo')
  return (
    <div className="ficha">
      <div className="ficha-top">
        <button className="back" onClick={onBack}>
          <Icone nome="seta-esquerda" tamanho={15} />
          resultados
        </button>
        <div className="seg">
          <button
            className={tab === 'resumo' ? 'on' : ''}
            aria-pressed={tab === 'resumo'}
            onClick={() => setTab('resumo')}
          >
            Resumo
          </button>
          <button
            className={tab === 'completo' ? 'on' : ''}
            aria-pressed={tab === 'completo'}
            onClick={() => setTab('completo')}
          >
            Completo
          </button>
        </div>
      </div>
      {loading && <div className="state">Carregando ficha…</div>}
      {error && <div className="state error">Erro: {error.message}</div>}
      {lot &&
        (tab === 'resumo' ? (
          <Resumo key={lot.id} lot={lot} premissas={premissas} onPremissas={onPremissas} salvo={salvo} />
        ) : (
          <Completo lot={lot} />
        ))}
    </div>
  )
}

type SaveState = 'idle' | 'busy' | 'confirmar' | 'error'

function Resumo({
  lot,
  premissas,
  onPremissas,
  salvo,
}: {
  lot: LotFicha
  premissas: PremissasFicha
  onPremissas: (p: PremissasFicha) => void
  salvo: boolean
}) {
  const v = lot.viability
  const proj = v?.area_projecao_max_m2
  const vgv = lot.vgv
  const residual = lot.residual
  const [save, setSave] = useState<SaveState>('idle')
  const [saveMsg, setSaveMsg] = useState<string | null>(null)
  const [pdf, setPdf] = useState<'idle' | 'busy'>('idle')
  const [xlsx, setXlsx] = useState<'idle' | 'busy'>('idle')
  const [pdfErro, setPdfErro] = useState<string | null>(null)

  async function onPdf() {
    setPdf('busy')
    setPdfErro(null)
    try {
      await abrirPdf(lot.id, premissas)
    } catch (err) {
      setPdfErro(`PDF não saiu: ${(err as Error).message}`)
    } finally {
      setPdf('idle')
    }
  }

  async function onXlsx() {
    setXlsx('busy')
    setPdfErro(null)
    try {
      await baixarFichaXlsx(lot.id, premissas)
    } catch (err) {
      setPdfErro(`Excel não saiu: ${(err as Error).message}`)
    } finally {
      setXlsx('idle')
    }
  }

  // Saved state comes from the landbank (prop `salvo`), so saving or unsaving anywhere shows here.
  async function onSaveLandbank() {
    setSave('busy')
    setSaveMsg(null)
    try {
      await addLandbank(lot)
      setSave('idle')
    } catch (e) {
      setSave('error')
      setSaveMsg((e as Error).message)
    }
  }

  // Unsave in place. A lot with notes or a stage past "triagem" asks once, inline: those go too.
  async function onUnsave(confirmado = false) {
    const item = landbankDoLote(lot.id)
    const temTrabalho = item != null && (Boolean(item.notas?.trim()) || item.estagio !== 'triagem')
    if (temTrabalho && !confirmado) {
      setSave('confirmar')
      return
    }
    setSave('busy')
    setSaveMsg(null)
    try {
      await removeLandbankLote(lot.id)
      setSave('idle')
    } catch (e) {
      setSave('error')
      setSaveMsg((e as Error).message)
    }
  }

  return (
    <div className="resumo">
      <h2>{lot.logradouro ?? `Lote ${lot.id}`}</h2>
      <div className="sub">
        {lot.bairro ?? '—'} · {m2(lot.area_geom_m2)} · {v?.sigla ?? 's/ zona'}
      </div>

      {lot.centroid && (
        <a
          className="streetview-link"
          href={`https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${lot.centroid[1]},${lot.centroid[0]}`}
          target="_blank"
          rel="noopener noreferrer"
          title="Abre o Google Street View na localização do lote (nova aba)"
        >
          📍 Ver na rua (Street View)
        </a>
      )}

      {lot.proprietario_direto && <DonoDireto d={lot.proprietario_direto} residual={residual} />}

      {lot.geometria_suspeita && (
        <div className="aviso-suspeita" role="alert">
          <Icone nome="alerta" tamanho={15} /> {lot.geometria_aviso ?? 'Área acima do padrão de lote urbano (gleba/ZEPA). VGV de prédio único não se aplica.'}
        </div>
      )}

      {lot.alertas?.map((aviso) => (
        <div key={aviso} className="aviso-alerta" role="note">
          <Icone nome="alerta" tamanho={15} /> {aviso}
        </div>
      ))}

      {vgv && (
        <div className="vgv">
          <div className="vgv-h">
            <Term k="VGV" label="VGV potencial" />
            <span className="tag prelim" title="Estimativa preliminar de estudo de massa — não substitui projeto/avaliação">
              preliminar
            </span>
          </div>
          <div className="vgv-nums">
            <div>
              <div className="vgv-big">{brl.format(vgv.vgv_por_pavimento)}</div>
              <div className="k">
                por pavimento
                {vgv.vgv_por_pavimento_min != null && vgv.vgv_por_pavimento_max != null && (
                  <>
                    {' '}
                    · faixa {brl.format(vgv.vgv_por_pavimento_min)}–{brl.format(vgv.vgv_por_pavimento_max)}
                  </>
                )}
              </div>
            </div>
            <div>
              <div className="vgv-big">{brl.format(vgv.vgv_total)}</div>
              <div className="k">total · {vgv.pavimentos} pav ({pavFonte(vgv.pavimentos_fonte)})</div>
            </div>
          </div>
          <div className="vgv-foot">
            {brl.format(vgv.preco_m2_venda)}/m²
            {vgv.preco_m2_q1 != null && vgv.preco_m2_q3 != null && (
              <> (Q1–Q3 {brl.format(vgv.preco_m2_q1)}–{brl.format(vgv.preco_m2_q3)})</>
            )}{' '}
            · n={nf0.format(vgv.n_comps)} · {vgv.fonte_preco === 'raio' ? 'raio do lote' : 'bairro'} · efic{' '}
            {pct(vgv.eficiencia * 100)}
          </div>
        </div>
      )}

      {residual && (
        <div className="residual">
          <div className="residual-h">
            <Term k="Valor residual" label="Quanto pagar" />
            <span
              className="prelim"
              title="Máximo a pagar pelo terreno p/ atingir a margem-alvo — método involutivo, preliminar"
            >
              involutivo
            </span>
          </div>
          {residual.residual_total > 0 ? (
            <>
              <div className="residual-big">até {brl.format(residual.residual_total)}</div>
              <div className="k">
                máx p/ margem de {pct(residual.margem_alvo * 100)}
                {residual.terreno_pct_vgv != null && <> · {pct(residual.terreno_pct_vgv * 100)} do VGV</>}
                {residual.residual_total_min != null && residual.residual_total_max != null && (
                  <>
                    {' '}
                    · faixa {brl.format(residual.residual_total_min)}–{brl.format(residual.residual_total_max)}
                  </>
                )}
              </div>
            </>
          ) : (
            <div className="residual-inviavel">Inviável às premissas — custo + margem superam o VGV</div>
          )}
          <CustoLeitura r={residual} />
          {residual.gap_pct != null && (
            <div className={`barganha ${residual.cabe_no_bolso ? 'ok' : 'caro'}`}>
              {residual.cabe_no_bolso ? <><Icone nome="check" tamanho={15} /> cabe no bolso</> : <><Icone nome="fechar" tamanho={15} /> caro demais</>}
              {residual.preco_pedido != null && <> · pedido {brl.format(residual.preco_pedido)}</>} ·{' '}
              {pct(Math.abs(residual.gap_pct) * 100)} {residual.cabe_no_bolso ? 'de folga' : 'acima do máximo'}
            </div>
          )}
        </div>
      )}

      {lot.fluxo && <FluxoBloco f={lot.fluxo} />}

      {(vgv || residual) && (
        <PremissasForm
          key={`${lot.residual?.custo_obra_m2}-${lot.residual?.margem_alvo}-${lot.vgv?.eficiencia}`}
          lot={lot}
          premissas={premissas}
          onPremissas={onPremissas}
        />
      )}

      <div className="cards">
        <div className="card">
          <div className="k">
            <Term k="Projeção térreo" label="Cabe no térreo" />
          </div>
          <div className="big">{m2(proj)}</div>
          <div className="k">
            <Term k="TO" label="Taxa de ocupação" /> {pct(v?.to_max_pct)}
          </div>
        </div>
        <div className="card">
          <div className="k">
            <Term k="TAP" label="Área permeável mín." />
          </div>
          <div className="big">{m2(v?.area_permeavel_min_m2)}</div>
          <div className="k">
            <Term k="TAP" label="Taxa permeável" /> {pct(v?.tap_min_pct)}
          </div>
        </div>
      </div>

      <div className="altura">
        <span className="altura-k">
          <Term k="Altura" label="Quanto pode subir" />
        </span>
        <strong>{lot.restricao.altura_label}</strong>
      </div>

      <p className="plain">
        Em miúdos: a construção pode ocupar até <strong>{m2(proj)}</strong> no térreo, e o quanto
        sobe depende da altura acima e dos recuos.
      </p>

      {v?.usos_obs && (
        <div className="usos">
          <strong>
            <Term k="Usos" label="O que pode funcionar ali" />:
          </strong>{' '}
          {v.usos_obs}
        </div>
      )}
      <SomarVizinhos key={lot.id} lot={lot} premissas={premissas} />
      <div className="actions">
        {salvo ? (
          <>
            <span className="btn salvo" role="status">
              <Icone nome="check" tamanho={15} />
              Lote salvo
            </span>
            <button
              className="btn ghost"
              onClick={() => void onUnsave()}
              disabled={save === 'busy'}
              title="Tira o lote do landbank e o verde do mapa"
            >
              Desmarcar
            </button>
          </>
        ) : (
          <button
            className="btn"
            onClick={() => void onSaveLandbank()}
            disabled={save === 'busy'}
            title="Guarda o lote no seu landbank e pinta ele de verde no mapa"
          >
            {save === 'busy' ? 'salvando…' : 'Salvar lote'}
          </button>
        )}
        <button className="btn ghost" onClick={() => void onPdf()} disabled={pdf === 'busy'}>
          {pdf === 'busy' ? 'gerando…' : 'PDF'}
        </button>
        <button className="btn ghost" onClick={() => void onXlsx()} disabled={xlsx === 'busy'}>
          {xlsx === 'busy' ? 'gerando…' : 'Excel'}
        </button>
      </div>
      {save === 'confirmar' && salvo && (
        <div className="unsave-confirm" role="alert">
          Este lote tem notas ou estágio no landbank, que serão apagados.
          <div className="actions">
            <button className="btn" onClick={() => void onUnsave(true)}>
              Desmarcar mesmo
            </button>
            <button className="btn ghost" onClick={() => setSave('idle')}>
              Manter salvo
            </button>
          </div>
        </div>
      )}
      {save === 'error' && <div className="save-err">Não deu certo: {saveMsg}</div>}
      {pdfErro && (
        <div className="save-err" role="alert">
          {pdfErro}
        </div>
      )}
    </div>
  )
}

function Completo({ lot }: { lot: LotFicha }) {
  const v = lot.viability
  return (
    <div className="completo">
      <h2>{lot.logradouro ?? `Lote ${lot.id}`}</h2>
      <div className="sub">
        {lot.inscricao ?? '—'} · {lot.bairro ?? '—'} · {lot.tipo ?? '—'}
      </div>

      <Section title="Terreno">
        <Row k="Área cadastral" val={lot.area_cad_m2 != null ? m2(lot.area_cad_m2) : '—'} />
        <Row k="Área (geometria)" val={m2(lot.area_geom_m2)} />
        <Row k="Quadra / Lote" val={`${lot.quadra ?? '—'} / ${lot.lote ?? '—'}`} />
      </Section>

      {lot.proprietario_direto && (
        <Section title="Proprietário direto (verificado)">
          <DonoDireto d={lot.proprietario_direto} residual={lot.residual} />
        </Section>
      )}

      <Section title="Dossiê para a certidão (quem é o dono)">
        <Dossie lot={lot} />
      </Section>

      <Section title="Zoneamento (LUOS 166/2024)">
        <Row term="Zona" k="Zona" val={v?.sigla ? `${v.sigla}${v.nome_zona ? ` · ${v.nome_zona}` : ''}` : '—'} />
        <Row term="Altura" k="Altura" val={lot.restricao.altura_label} />
        <Row term="Orla" k="Orla (linha tangente)" val={orlaLabel(lot.restricao)} />
        <Row term="IPHAEP" k="IPHAEP" val={lot.restricao.em_centro_historico ? 'sim' : 'não'} />
      </Section>

      <Section title="O que cabe">
        <Row term="Projeção térreo" k="Projeção térreo (TO)" val={`${m2(v?.area_projecao_max_m2)} (${pct(v?.to_max_pct)})`} />
        <Row term="Permeável mín" k="Permeável mín (TAP)" val={`${m2(v?.area_permeavel_min_m2)} (${pct(v?.tap_min_pct)})`} />
        <Row term="Recuo" k="Recuo frontal" val={v?.recuo_frontal_m != null ? `${v.recuo_frontal_m} m` : '—'} />
        <Row term="Recuo" k="Recuo lateral" val={v?.recuo_lateral ?? '—'} />
        <Row term="Recuo" k="Recuo fundo" val={v?.recuo_fundo ?? '—'} />
        <Row term="Usos" k="Usos" val={v?.usos_obs ?? '—'} />
      </Section>

      {lot.vgv && (
        <Section title="VGV potencial (estudo de massa · preliminar)">
          <Row term="VGV" k="VGV por pavimento" val={brl.format(lot.vgv.vgv_por_pavimento)} />
          {lot.vgv.vgv_por_pavimento_min != null && lot.vgv.vgv_por_pavimento_max != null && (
            <Row
              k="Faixa por pavimento (Q1–Q3)"
              val={`${brl.format(lot.vgv.vgv_por_pavimento_min)} – ${brl.format(lot.vgv.vgv_por_pavimento_max)}`}
            />
          )}
          <Row k={`VGV total (${lot.vgv.pavimentos} pav, ${pavFonte(lot.vgv.pavimentos_fonte)})`} val={brl.format(lot.vgv.vgv_total)} />
          <Row
            k={`R$/m² venda (${lot.vgv.fonte_preco === 'raio' ? 'raio do lote' : 'bairro'})`}
            val={
              lot.vgv.preco_m2_q1 != null && lot.vgv.preco_m2_q3 != null
                ? `${brl.format(lot.vgv.preco_m2_venda)} · Q1–Q3 ${brl.format(lot.vgv.preco_m2_q1)}–${brl.format(lot.vgv.preco_m2_q3)} · n=${lot.vgv.n_comps}`
                : `${brl.format(lot.vgv.preco_m2_venda)} · n=${lot.vgv.n_comps}`
            }
          />
          <Row k="Área privativa total" val={m2(lot.vgv.area_privativa_total_m2)} />
          <Row k="Eficiência" val={pct(lot.vgv.eficiencia * 100)} />
        </Section>
      )}

      {lot.residual && (
        <Section title="Valor residual — quanto pagar (involutivo · preliminar)">
          <Row
            term="Valor residual"
            k="Máximo a pagar (total)"
            val={lot.residual.residual_total > 0 ? brl.format(lot.residual.residual_total) : 'inviável às premissas'}
          />
          {lot.residual.residual_total_min != null && lot.residual.residual_total_max != null && (
            <Row
              k="Faixa (Q1–Q3)"
              val={`${brl.format(lot.residual.residual_total_min)} – ${brl.format(lot.residual.residual_total_max)}`}
            />
          )}
          <Row k="Máx por pavimento" val={brl.format(lot.residual.residual_por_pavimento)} />
          {lot.residual.terreno_pct_vgv != null && (
            <Row k="Terreno / VGV" val={pct(lot.residual.terreno_pct_vgv * 100)} />
          )}
          <Row k="Margem-alvo" val={pct(lot.residual.margem_alvo * 100)} />
          <Row k="Custo de obra (premissa)" val={`${brl.format(lot.residual.custo_obra_m2)}/m²`} />
          {lot.residual.custo_obra_pct_vgv != null && (
            <Row term="Custo/VGV" k="Custo de obra / VGV" val={`${pct1(lot.residual.custo_obra_pct_vgv)} (ref. 40–55%)`} />
          )}
          {lot.residual.preco_equilibrio_m2 != null && (
            <Row
              term="Preço de equilíbrio"
              k="Preço de equilíbrio"
              val={`${brl.format(lot.residual.preco_equilibrio_m2)}/m² privativo`}
            />
          )}
          {lot.residual.residual_total_custo_menor != null && lot.residual.residual_total_custo_maior != null && (
            <Row
              term="Sensibilidade"
              k={`Residual com custo ±${pct((lot.residual.sensibilidade_custo_pct ?? 0) * 100)}`}
              val={`${brl.format(lot.residual.residual_total_custo_maior)} a ${brl.format(lot.residual.residual_total_custo_menor)}`}
            />
          )}
          {lot.residual.cub_variacao_pct != null && (
            <Row
              k={`CUB-PB R8-N ${lot.residual.cub_base_ref}→${lot.residual.cub_ref}`}
              val={`+${nf2.format(lot.residual.cub_variacao_pct * 100)}% (~${pct1(lot.residual.cub_variacao_anual_pct)} a.a.)`}
            />
          )}
          {lot.residual.gap_pct != null && (
            <Row
              k="Barganha vs pedido"
              val={`${lot.residual.cabe_no_bolso ? 'cabe' : 'caro'} · ${pct(Math.abs(lot.residual.gap_pct) * 100)} ${
                lot.residual.cabe_no_bolso ? 'de folga' : 'acima'
              }`}
            />
          )}
        </Section>
      )}

      {lot.fluxo && (
        <Section title="Retorno no tempo (fluxo de caixa · preliminar)">
          <Row term="TIR" k="TIR" val={lot.fluxo.tir_anual != null ? `${pct1(lot.fluxo.tir_anual)} a.a.` : 'sem TIR única'} />
          <Row term="TMA" k="TMA" val={`${pct(lot.fluxo.tma_anual * 100)} a.a.`} />
          <Row term="VPL" k="VPL à TMA" val={brl.format(lot.fluxo.vpl)} />
          <Row
            term="Exposição"
            k="Exposição máxima"
            val={`${brl.format(lot.fluxo.exposicao_maxima)} (mês ${lot.fluxo.mes_exposicao_maxima})`}
          />
          <Row term="ROI" k="Lucro / exposição" val={pct1(lot.fluxo.roi_exposicao)} />
          <Row k="MOIC" val={lot.fluxo.moic != null ? `${nf2.format(lot.fluxo.moic)}×` : '—'} />
          <Row term="Payback" k="Payback" val={lot.fluxo.payback_mes != null ? `mês ${lot.fluxo.payback_mes}` : 'não recupera'} />
          <Row k="Lucro" val={brl.format(lot.fluxo.lucro)} />
          <Row k="Margem bruta / líquida" val={`${pct1(lot.fluxo.margem_bruta)} / ${pct1(lot.fluxo.margem_liquida)}`} />
          <Row
            k="Terreno no fluxo"
            val={`${brl.format(lot.fluxo.custo_terreno)} (${lot.fluxo.fonte_terreno === 'pedido' ? 'preço pedido' : 'valor residual'})`}
          />
          <Row k="Entrega / repasse" val={`mês ${lot.fluxo.mes_entrega} / mês ${lot.fluxo.mes_repasse}`} />
          <Row
            term="VSO"
            k="Vendas (premissa)"
            val={`${pct(lot.fluxo.vso_lancamento * 100)} no lançamento, o resto em ${lot.fluxo.meses_vender_premissa} meses`}
          />
          <Row
            term="VSO"
            k="VSO de mercado (JP)"
            val={`${pct1(lot.fluxo.vso_mercado)} ao mês (${lot.fluxo.vso_mercado_ref})${
              lot.fluxo.meses_vender_90_mercado != null
                ? ` · nesse ritmo, 90% vendido em ~${nf0.format(lot.fluxo.meses_vender_90_mercado)} meses`
                : ''
            }`}
          />
          <div className="fnote">{lot.fluxo.premissas}</div>
        </Section>
      )}
    </div>
  )
}

const RELACAO: Record<ProprietarioDireto['relacao'], string> = {
  proprietario: 'proprietário',
  coproprietario: 'coproprietário',
  herdeiro: 'herdeiro',
  procurador: 'procurador do proprietário',
}

/** 83998760000 → (83) 99876-0000; anything else is shown as typed. */
function foneBR(digitos: string): string {
  const m = /^(\d{2})(\d{4,5})(\d{4})$/.exec(digitos)
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : digitos
}

/** Verified owner offer: contact the owner consented to share, asking price vs residual. */
function DonoDireto({ d, residual }: { d: ProprietarioDireto; residual?: Residual | null }) {
  const desde = new Date(d.desde).toLocaleDateString('pt-BR')
  const tel = d.telefone?.replace(/\D/g, '')
  const gap =
    d.preco_pedido != null && residual != null && residual.residual_total > 0
      ? d.preco_pedido / residual.residual_total - 1
      : null
  return (
    <div className="dono-direto">
      <div className="dono-h">
        <span className="dono-selo">proprietário direto</span>
        <span className="dono-desde">verificado · {desde}</span>
      </div>
      <div className="dono-nome">
        {d.nome} <span className="dono-rel">({RELACAO[d.relacao]})</span>
      </div>
      <div className="dono-contato">
        {tel && (
          <a href={`tel:+55${tel}`} title="Ligar para o proprietário">
            {foneBR(tel)}
          </a>
        )}
        {tel && (
          <a href={`https://wa.me/55${tel}`} target="_blank" rel="noopener noreferrer" title="Abrir conversa no WhatsApp">
            WhatsApp
          </a>
        )}
        {d.email && <a href={`mailto:${d.email}`}>{d.email}</a>}
      </div>
      {d.preco_pedido != null && (
        <div className="dono-preco">
          Pede {brl.format(d.preco_pedido)}
          {d.area_m2 != null && ` · ${m2(d.area_m2)} informados`}
          {gap != null && (
            <span className={gap <= 0 ? 'cabe' : 'caro'}>
              {gap <= 0
                ? ` · ${pct(Math.abs(gap) * 100)} abaixo do valor residual`
                : ` · ${pct(gap * 100)} acima do valor residual`}
            </span>
          )}
        </div>
      )}
      {d.mensagem && <p className="dono-msg">“{d.mensagem}”</p>}
      <div className="fnote">
        O dono autorizou mostrar este contato às incorporadoras do IncorpoData. Use só para negociar
        este terreno.
      </div>
    </div>
  )
}

/** Everything needed to ask a registry for the certidão (owner + liens), ready to copy. */
function Dossie({ lot }: { lot: LotFicha }) {
  const [copiado, setCopiado] = useState(false)
  async function copiar() {
    try {
      await navigator.clipboard.writeText(textoPedidoCertidao(lot))
      setCopiado(true)
      window.setTimeout(() => setCopiado(false), 2500)
    } catch {
      setCopiado(false)
    }
  }
  return (
    <div className="dossie">
      <Row k="Código cartográfico (inscrição)" val={lot.inscricao ?? '—'} />
      <Row k="Setor / quadra / lote" val={`${lot.setor ?? '—'} / ${lot.quadra ?? '—'} / ${lot.lote ?? '—'}`} />
      <Row k="Endereço" val={`${lot.logradouro ?? '—'}, ${lot.bairro ?? '—'}, João Pessoa/PB`} />
      <div className="dossie-acoes">
        <button type="button" className="btn ghost" onClick={() => void copiar()}>
          {copiado ? <><Icone nome="check" tamanho={15} /> Dados copiados</> : 'Copiar dados do pedido'}
        </button>
        <a className="btn ghost" href={ONR_CERTIDAO_URL} target="_blank" rel="noopener noreferrer">
          Pedir certidão online (ONR)
        </a>
      </div>
      <span className="sr-only" role="status" aria-live="polite">
        {copiado ? 'Dados do pedido copiados' : ''}
      </span>
      <ul className="cartorios">
        {CARTORIOS_JP.map((c) => (
          <li key={c.nome}>
            <a href={c.site} target="_blank" rel="noopener noreferrer">
              {c.nome}
            </a>
            <span>{c.oficio}</span>
            <span>
              {c.endereco}
              {c.telefone && ` · ${c.telefone}`}
            </span>
          </li>
        ))}
      </ul>
      <div className="fnote">
        A certidão de inteiro teor mostra o dono atual e os ônus do terreno. O pedido é um por
        imóvel, com a sua identificação (Provimento CNJ 149/2023). Qual bairro fica em cada cartório
        não é publicado: confirme com o cartório antes de pedir. Sem o número da matrícula, o
        cartório busca pelo endereço e pode pedir a finalidade.
      </div>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="section">
      <div className="section-h">{title}</div>
      {children}
    </div>
  )
}

function Row({ k, val, term }: { k: string; val: string; term?: string }) {
  return (
    <div className="frow">
      <span className="fk">{term ? <Term k={term} label={k} /> : k}</span>
      <span className="fv">{val}</span>
    </div>
  )
}

/** Leituras do lado do custo: custo/VGV, preço de equilíbrio, sensibilidade ±10% e CUB. */
function CustoLeitura({ r }: { r: Residual }) {
  const s = pct((r.sensibilidade_custo_pct ?? 0) * 100)
  return (
    <div className="custo-leitura">
      {r.custo_obra_pct_vgv != null && (
        <div>
          <Term k="Custo/VGV" label="Obra / VGV" />: <strong>{pct1(r.custo_obra_pct_vgv)}</strong>
          <span className="ref"> (ref. 40–55%)</span>
        </div>
      )}
      {r.preco_equilibrio_m2 != null && (
        <div>
          <Term k="Preço de equilíbrio" />: <strong>{brl.format(r.preco_equilibrio_m2)}/m²</strong>
          <span className="ref"> de venda</span>
        </div>
      )}
      {r.residual_total_custo_menor != null && r.residual_total_custo_maior != null && (
        <div>
          <Term k="Sensibilidade" label={`Custo ±${s}`} />: máximo a pagar de{' '}
          <strong>{brl.format(r.residual_total_custo_maior)}</strong> a{' '}
          <strong>{brl.format(r.residual_total_custo_menor)}</strong>
        </div>
      )}
      {r.cub_variacao_pct != null && (
        <div className="ref">
          CUB-PB R8-N {r.cub_base_ref}→{r.cub_ref}: +{nf2.format(r.cub_variacao_pct * 100)}% (~
          {pct1(r.cub_variacao_anual_pct)} a.a.)
        </div>
      )}
    </div>
  )
}

/** Gráfico mínimo do caixa acumulado (SVG puro), com a linha do zero e o pior mês. */
function CaixaSpark({ f }: { f: Fluxo }) {
  const w = 280
  const h = 64
  const vals = f.meses.map((m) => m.acumulado)
  const min = Math.min(0, ...vals)
  const max = Math.max(0, ...vals)
  const span = max - min || 1
  const x = (i: number) => (i / Math.max(vals.length - 1, 1)) * w
  const y = (v: number) => h - ((v - min) / span) * h
  const pts = vals.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  const pior = vals[f.mes_exposicao_maxima] ?? 0
  return (
    <svg className="spark" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Caixa acumulado mês a mês">
      <line x1={0} x2={w} y1={y(0)} y2={y(0)} className="spark-zero" />
      <polyline points={pts} className="spark-line" />
      <circle cx={x(f.mes_exposicao_maxima)} cy={y(pior)} r={3} className="spark-min" />
    </svg>
  )
}

function FluxoBloco({ f }: { f: Fluxo }) {
  const acimaTma = f.tir_anual != null && f.tir_anual >= f.tma_anual
  return (
    <div className="fluxo">
      <div className="residual-h">
        <span>Retorno no tempo</span>
        <span className="prelim" title={f.premissas}>
          fluxo de caixa
        </span>
      </div>
      <div className="fluxo-nums">
        <div>
          <div className={`big ${acimaTma ? 'ok' : 'caro'}`}>{f.tir_anual != null ? pct1(f.tir_anual) : '—'}</div>
          <div className="k">
            <Term k="TIR" /> a.a. · <Term k="TMA" /> {pct(f.tma_anual * 100)}
          </div>
        </div>
        <div>
          <div className="big">{pct1(f.roi_exposicao)}</div>
          <div className="k">
            <Term k="ROI" label="ROI s/ exposição" />
          </div>
        </div>
      </div>
      <CaixaSpark f={f} />
      <div className="k">
        <Term k="VPL" /> {brl.format(f.vpl)} · <Term k="Exposição" label="exposição" />{' '}
        {brl.format(f.exposicao_maxima)} (mês {f.mes_exposicao_maxima}) · <Term k="Payback" label="payback" />{' '}
        {f.payback_mes != null ? `mês ${f.payback_mes}` : 'não recupera'}
      </div>
      <div className="k">
        Terreno no mês 0: {brl.format(f.custo_terreno)} ({f.fonte_terreno === 'pedido' ? 'preço pedido' : 'máximo a pagar'})
      </div>
      <div className="k">
        Vendas: {pct(f.vso_lancamento * 100)} no lançamento e o resto em {f.meses_vender_premissa} meses (premissa).{' '}
        <Term k="VSO" /> de mercado em JP: {pct1(f.vso_mercado)} ao mês
        {f.meses_vender_90_mercado != null && <> (90% vendido em ~{nf0.format(f.meses_vender_90_mercado)} meses)</>}.
      </div>
    </div>
  )
}

/** Campos para o usuário calibrar custo/m², margem-alvo e eficiência. Vazio = padrão. */
function PremissasForm({
  lot,
  premissas,
  onPremissas,
}: {
  lot: LotFicha
  premissas: PremissasFicha
  onPremissas: (p: PremissasFicha) => void
}) {
  const custoAtual = lot.residual?.custo_obra_m2
  const margemAtual = lot.residual?.margem_alvo
  const eficAtual = lot.vgv?.eficiencia
  const [custo, setCusto] = useState(custoAtual != null ? String(Math.round(custoAtual)) : '')
  const [margem, setMargem] = useState(margemAtual != null ? String(Math.round(margemAtual * 100)) : '')
  const [efic, setEfic] = useState(eficAtual != null ? String(Math.round(eficAtual * 100)) : '')
  const [erro, setErro] = useState<string | null>(null)
  const ajustadas = Object.keys(premissas).length > 0

  // "2.760" e "2760,5" viram número; vazio = padrão do servidor; lixo = NaN.
  function num(v: string): number | undefined {
    const t = v.trim().replace(/\./g, '').replace(',', '.')
    if (!t) return undefined
    const n = Number(t)
    return Number.isFinite(n) ? n : NaN
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const c = num(custo)
    const m = num(margem)
    const ef = num(efic)
    if (c !== undefined && (Number.isNaN(c) || c < 500 || c > 20000)) {
      setErro('Custo entre R$ 500 e R$ 20.000/m².')
      return
    }
    if (m !== undefined && (Number.isNaN(m) || m < 0 || m > 60)) {
      setErro('Margem entre 0% e 60%.')
      return
    }
    if (ef !== undefined && (Number.isNaN(ef) || ef < 30 || ef > 100)) {
      setErro('Eficiência entre 30% e 100%.')
      return
    }
    setErro(null)
    // Keep only what the user set: an untouched default stays a default, so a CUB update on the
    // server still reaches this browser.
    const mudou = (v: number | undefined, atual: number | undefined, salvo: number | undefined) =>
      v !== undefined && (salvo !== undefined || atual === undefined || Math.abs(v - atual) > 1e-9)
    const cAtual = custoAtual != null ? Math.round(custoAtual) : undefined
    const mAtual = margemAtual != null ? Math.round(margemAtual * 100) : undefined
    const efAtual = eficAtual != null ? Math.round(eficAtual * 100) : undefined
    const salvoM = premissas.margem_alvo != null ? premissas.margem_alvo * 100 : undefined
    const salvoEf = premissas.eficiencia != null ? premissas.eficiencia * 100 : undefined
    onPremissas({
      ...(mudou(c, cAtual, premissas.custo_obra_m2) ? { custo_obra_m2: c } : {}),
      ...(mudou(m, mAtual, salvoM) ? { margem_alvo: (m as number) / 100 } : {}),
      ...(mudou(ef, efAtual, salvoEf) ? { eficiencia: (ef as number) / 100 } : {}),
    })
  }

  return (
    <form className="premissas-form" onSubmit={onSubmit}>
      <div className="residual-h">
        <span>Suas premissas</span>
        {ajustadas && <span className="prelim">ajustadas</span>}
      </div>
      <label>
        Custo de obra (R$/m² construído)
        <input inputMode="numeric" value={custo} onChange={(e) => setCusto(e.target.value)} />
      </label>
      <label>
        Margem-alvo (% do VGV)
        <input inputMode="decimal" value={margem} onChange={(e) => setMargem(e.target.value)} />
      </label>
      <label>
        Eficiência (% privativa ÷ construída)
        <input inputMode="decimal" value={efic} onChange={(e) => setEfic(e.target.value)} />
      </label>
      {erro && (
        <div className="save-err" role="alert">
          {erro}
        </div>
      )}
      <div className="actions">
        <button className="btn" type="submit">
          Recalcular
        </button>
        {ajustadas && (
          <button className="btn ghost" type="button" onClick={() => onPremissas({})}>
            Voltar ao padrão
          </button>
        )}
      </div>
      <div className="k">Valem para todos os lotes e ficam salvas neste navegador.</div>
    </form>
  )
}
