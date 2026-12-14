import { useLayoutEffect, useRef, useState } from 'react'
import { sair } from '../api/contas'
import type { Conta } from '../api/types'
import { Icone } from './Icone'
import { Marca } from './PlantaIso'

export type View = 'buscar' | 'explorar' | 'oportunidades' | 'landbank' | 'glossario' | 'feedback' | 'sobre'

const ABAS: ReadonlyArray<readonly [View, string]> = [
  ['buscar', 'Buscar'],
  ['explorar', 'Explorar'],
  ['oportunidades', 'Oportunidades'],
  ['landbank', 'Landbank'],
  ['glossario', 'Glossário'],
  ['feedback', 'Feedback'],
  ['sobre', 'Sobre'],
]

/** Top bar: brand (back to the search), the app's areas, and the account. One gold rule slides
 *  under the active area, so a change of tab reads as movement along the bar. */
export function TopBar({ view, onView, conta }: { view: View; onView: (v: View) => void; conta: Conta }) {
  const nav = useRef<HTMLElement>(null)
  const [regua, setRegua] = useState<{ x: number; w: number } | null>(null)

  useLayoutEffect(() => {
    const mede = () => {
      const on = nav.current?.querySelector<HTMLButtonElement>('button.on')
      if (on) setRegua({ x: on.offsetLeft + 13, w: on.offsetWidth - 26 })
    }
    mede()
    window.addEventListener('resize', mede)
    void document.fonts?.ready.then(mede) // widths change once the web font arrives
    return () => window.removeEventListener('resize', mede)
  }, [view])

  return (
    <header className="topbar">
      <button type="button" className="topbar-marca" onClick={() => onView('buscar')} aria-label="IncorpoData, voltar à busca">
        <Marca />
      </button>
      <nav className="topbar-nav" aria-label="Áreas do app" ref={nav}>
        {ABAS.map(([id, rotulo]) => (
          <button
            key={id}
            type="button"
            className={view === id ? 'on' : ''}
            aria-current={view === id ? 'page' : undefined}
            onClick={() => onView(id)}
          >
            {rotulo}
          </button>
        ))}
        {regua && (
          <span
            className="topbar-regua"
            aria-hidden="true"
            style={{ transform: `translateX(${regua.x}px) scaleX(${regua.w / 100})` }}
          />
        )}
      </nav>
      <span className="topbar-conta">
        <span className="topbar-empresa" title={conta.nome ?? undefined}>
          {conta.empresa ?? conta.nome}
        </span>
        <button type="button" className="topbar-sair" onClick={() => void sair()}>
          <Icone nome="sair" tamanho={16} />
          Sair
        </button>
      </span>
    </header>
  )
}
