import { useId, useMemo, useState } from 'react'
import { GLOSSARIO, type Verbete } from '../glossario'

/** Lowercase, no accents: "Área" and "area" match. */
const chave = (s: string) =>
  s
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLocaleLowerCase('pt-BR')

const casa = (v: Verbete, q: string) =>
  chave([v.termo, v.nome ?? '', v.definicao, v.noApp ?? '', v.tema].join(' ')).includes(q)

/** "Glossário": the development terms used in the app, most important first. The number is the
 *  rank in that order and stays the same while searching. */
export function GlossarioView() {
  const [busca, setBusca] = useState('')
  const id = useId()
  const q = chave(busca.trim())
  const lista = useMemo(
    () => GLOSSARIO.map((v, i) => ({ v, n: i + 1 })).filter(({ v }) => !q || casa(v, q)),
    [q],
  )

  return (
    <main className="pagina-leitura glossario" id="conteudo">
      <h1>Glossário</h1>
      <p className="pagina-lead">
        Os termos técnicos da incorporação imobiliária que aparecem no IncorpoData, do mais
        importante para decidir sobre um terreno ao menos importante.
      </p>
      <div className="glossario-busca">
        <label htmlFor={id} className="sr-only">
          Procurar um termo
        </label>
        <input
          id={id}
          type="search"
          placeholder="Procurar um termo, ex.: TIR, recuo, repasse"
          value={busca}
          onChange={(e) => setBusca(e.target.value)}
        />
      </div>
      <p className="glossario-contagem" role="status">
        {q ? `${lista.length} de ${GLOSSARIO.length} termos` : `${GLOSSARIO.length} termos`}
      </p>
      <ol className="glossario-lista">
        {lista.map(({ v, n }) => (
          <li key={v.termo} id={`termo-${n}`}>
            <span className="glossario-n" aria-hidden="true">
              {n}
            </span>
            <div>
              <h2>
                {v.termo}
                {v.nome && <span className="glossario-nome"> · {v.nome}</span>}
              </h2>
              <p>{v.definicao}</p>
              {v.noApp && (
                <p className="glossario-app">
                  <strong>No IncorpoData:</strong> {v.noApp}
                </p>
              )}
              <span className="glossario-tema">{v.tema}</span>
            </div>
          </li>
        ))}
      </ol>
      {lista.length === 0 && <p className="glossario-vazio">Nenhum termo com "{busca.trim()}".</p>}
    </main>
  )
}
