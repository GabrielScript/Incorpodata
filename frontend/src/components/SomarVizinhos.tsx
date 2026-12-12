import { useState } from 'react'
import { getConjunto, getVizinhos } from '../api/client'
import type { ConjuntoFicha, LotFicha, PremissasFicha, Vizinho } from '../api/types'
import { m2, nomeRua, reaisCurto } from '../formato'
import { Icone } from './Icone'

const MAX_EXTRA = 3 // the open lot + 3 neighbours = 4, the API's limit

/**
 * "Somar lotes vizinhos" (DECISOES 32): pick the lots that touch this one and see the joined
 * site, plus how much of its "quanto pagar" goes to each owner (split by land area). The owners
 * themselves stay out of the app: each lot's certidão dossier is the way to find them.
 */
export function SomarVizinhos({ lot, premissas }: { lot: LotFicha; premissas: PremissasFicha }) {
  const [vizinhos, setVizinhos] = useState<Vizinho[] | null>(null)
  const [marcados, setMarcados] = useState<number[]>([])
  const [conjunto, setConjunto] = useState<ConjuntoFicha | null>(null)
  const [fase, setFase] = useState<'idle' | 'carregando' | 'calculando'>('idle')
  const [erro, setErro] = useState<string | null>(null)

  async function abrir() {
    setFase('carregando')
    setErro(null)
    try {
      setVizinhos(await getVizinhos(lot.id))
    } catch (err) {
      setErro((err as Error).message)
    } finally {
      setFase('idle')
    }
  }

  async function calcular() {
    setFase('calculando')
    setErro(null)
    try {
      setConjunto(await getConjunto([lot.id, ...marcados], premissas))
    } catch (err) {
      setErro((err as Error).message)
      setConjunto(null)
    } finally {
      setFase('idle')
    }
  }

  function alterna(id: number) {
    setConjunto(null)
    setMarcados((m) => (m.includes(id) ? m.filter((x) => x !== id) : m.length < MAX_EXTRA ? [...m, id] : m))
  }

  if (vizinhos == null) {
    return (
      <div className="somar">
        <button type="button" className="btn ghost somar-abrir" onClick={() => void abrir()} disabled={fase !== 'idle'}>
          <Icone nome="lista" tamanho={15} />
          {fase === 'carregando' ? 'procurando vizinhos…' : 'Somar lotes vizinhos'}
        </button>
        {erro && <div className="save-err" role="alert">{erro}</div>}
      </div>
    )
  }

  return (
    <section className="somar aberto" aria-labelledby={`somar-${lot.id}`}>
      <h3 id={`somar-${lot.id}`} className="somar-h">Somar lotes vizinhos</h3>
      {vizinhos.length === 0 ? (
        <p className="somar-nota">Nenhum lote encosta neste no cadastro.</p>
      ) : (
        <>
          <p className="somar-nota">
            Marque até {MAX_EXTRA} lotes que tocam este. Só somam lotes da mesma zona da LUOS.
          </p>
          <ul className="somar-lista">
            {vizinhos.map((v) => (
              <li key={v.id}>
                <label className={v.mesma_zona ? '' : 'desligado'}>
                  <input
                    type="checkbox"
                    checked={marcados.includes(v.id)}
                    disabled={!v.mesma_zona || (!marcados.includes(v.id) && marcados.length >= MAX_EXTRA)}
                    onChange={() => alterna(v.id)}
                  />
                  <span className="somar-end">{v.logradouro ? nomeRua(v.logradouro) : `Lote ${v.id}`}</span>
                  <span className="somar-meta">
                    {m2(v.area_m2)}
                    {!v.vago && ' · com construção no cadastro'}
                    {!v.mesma_zona && ` · outra zona (${v.sigla ?? 'sem zona'})`}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <button
            type="button"
            className="btn"
            onClick={() => void calcular()}
            disabled={marcados.length === 0 || fase !== 'idle'}
          >
            {fase === 'calculando' ? 'calculando…' : `Ver o terreno somado (${marcados.length + 1} lotes)`}
          </button>
        </>
      )}
      {erro && <div className="save-err" role="alert">{erro}</div>}
      {conjunto && <Resultado c={conjunto} />}
    </section>
  )
}

function Resultado({ c }: { c: ConjuntoFicha }) {
  const f = c.ficha
  const r = f.residual
  const ganho = c.ganho_residual
  return (
    <div className="somar-res" role="status">
      <div className="somar-res-h">
        Terreno somado: {c.lotes.length} lotes · {m2(f.area_geom_m2)} · zona {f.viability?.sigla ?? '—'}
      </div>
      <dl className="somar-nums">
        <div className="destaque">
          <dt>Quanto pagar pelo conjunto</dt>
          <dd>{r == null ? '—' : r.residual_total > 0 ? `até ${reaisCurto(r.residual_total)}` : 'não fecha'}</dd>
        </div>
        <div>
          <dt>VGV potencial</dt>
          <dd>{f.vgv ? reaisCurto(f.vgv.vgv_total) : '—'}</dd>
        </div>
        <div>
          <dt>Projeção no térreo</dt>
          <dd>{m2(f.viability?.area_projecao_max_m2)}</dd>
        </div>
        <div>
          <dt>Altura</dt>
          <dd className="somar-altura">{f.restricao.altura_label}</dd>
        </div>
      </dl>
      {c.residual_separados != null && ganho != null && (
        <p className={`somar-comp ${ganho >= 0 ? 'ok' : 'menos'}`}>
          Separados, os lotes valem até {reaisCurto(c.residual_separados)}; juntos, até{' '}
          {reaisCurto(c.residual_separados + ganho)}
          {Math.abs(ganho) >= 1000 &&
            (ganho >= 0
              ? ` (${reaisCurto(ganho)} a mais).`
              : ` (${reaisCurto(-ganho)} a menos: a altura do lote mais perto do mar vale para todos).`)}
          {Math.abs(ganho) < 1000 && '.'}
        </p>
      )}
      <table className="somar-tab">
        <caption>Parte de cada dono (pela área)</caption>
        <thead>
          <tr>
            <th scope="col">Lote</th>
            <th scope="col">Área</th>
            <th scope="col">Parte</th>
            <th scope="col">Sozinho</th>
          </tr>
        </thead>
        <tbody>
          {c.lotes.map((lt) => (
            <tr key={lt.id}>
              <th scope="row">
                {lt.logradouro ? nomeRua(lt.logradouro) : `Lote ${lt.id}`}
                {lt.direto && <span className="somar-direto"> · proprietário direto</span>}
                {lt.inscricao && <span className="somar-insc">inscrição {lt.inscricao}</span>}
              </th>
              <td>
                {m2(lt.area_m2)} ({Math.round(lt.parte_area_pct * 100)}%)
              </td>
              <td>{lt.parte_residual != null ? reaisCurto(lt.parte_residual) : '—'}</td>
              <td>{lt.residual_sozinho != null ? reaisCurto(lt.residual_sozinho) : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {(f.alertas ?? []).map((a) => (
        <div key={a} className="aviso-alerta" role="note">
          <Icone nome="alerta" tamanho={15} /> {a}
        </div>
      ))}
      <p className="somar-nota">{c.nota}</p>
    </div>
  )
}
