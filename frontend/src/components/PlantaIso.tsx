import { useEffect, useState, type CSSProperties } from 'react'

/** True while the browser tab is in the background: looping strokes stop costing paint. */
function useAbaOculta(): boolean {
  const [oculta, setOculta] = useState(() => document.hidden)
  useEffect(() => {
    const muda = () => setOculta(document.hidden)
    document.addEventListener('visibilitychange', muda)
    return () => document.removeEventListener('visibilitychange', muda)
  }, [])
  return oculta
}

// The brand's plate, drawn from LOGO.jpeg: an isometric survey of city lots in green line, a few
// extruded blocks and a pin in gold. It traces itself in once; a gold sweep then crosses the lots
// (fast while a search runs). All motion is CSS (index.css, "planta"), off under reduced motion.

const W = 56 // rhombus width of one lot
const H = 28 // rhombus height (2:1 isometric)
const N = 12 // lots per side
const QUADRA = 3 // lots per block side; a street runs between blocks
const RUA = 0.38 // street width, in lots

/** Isometric position of lot-grid corner (a, b), in grid units with streets between blocks. */
const eixo = (a: number) => a + Math.floor(Math.min(a, N - 1) / QUADRA) * RUA
const ponto = (a: number, b: number, dz = 0): [number, number] => {
  const x = eixo(a)
  const y = eixo(b)
  return [(x - y) * (W / 2), (x + y) * (H / 2) - dz]
}
const fmt = (p: [number, number]) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`

function losango(i: number, j: number, dz = 0): string {
  // Corners of lot (i, j): its own far edge is i+1 / j+1 minus the street, if one follows.
  const a0 = eixo(i)
  const b0 = eixo(j)
  const c = (x: number, y: number): [number, number] => [(x - y) * (W / 2), (x + y) * (H / 2) - dz]
  return `M${fmt(c(a0, b0))} L${fmt(c(a0 + 1, b0))} L${fmt(c(a0 + 1, b0 + 1))} L${fmt(c(a0, b0 + 1))} Z`
}

/** A block standing on lot (i, j), `h` px tall, as line art: top face, three edges, front base. */
function bloco(i: number, j: number, h: number): string {
  const a0 = eixo(i)
  const b0 = eixo(j)
  const c = (x: number, y: number, z = 0): [number, number] => [(x - y) * (W / 2), (x + y) * (H / 2) - z]
  const esq = [a0, b0 + 1] as const
  const frente = [a0 + 1, b0 + 1] as const
  const dir = [a0 + 1, b0] as const
  const topo = `M${fmt(c(a0, b0, h))} L${fmt(c(...dir, h))} L${fmt(c(...frente, h))} L${fmt(c(...esq, h))} Z`
  const arestas = [esq, frente, dir].map((p) => `M${fmt(c(...p))} L${fmt(c(...p, h))}`).join(' ')
  const base = `M${fmt(c(...esq))} L${fmt(c(...frente))} L${fmt(c(...dir))}`
  // A window line halfway up the front faces, as in the logo.
  const meio = `M${fmt(c((esq[0] + frente[0]) / 2, (esq[1] + frente[1]) / 2))} L${fmt(c((esq[0] + frente[0]) / 2, (esq[1] + frente[1]) / 2, h * 0.92))}`
  return `${topo} ${arestas} ${base} ${meio}`
}

/** The block's outline as one closed shape, filled with the field colour so lots behind it hide. */
function silhueta(i: number, j: number, h: number): string {
  const a0 = eixo(i)
  const b0 = eixo(j)
  const c = (x: number, y: number, z = 0) => fmt([(x - y) * (W / 2), (x + y) * (H / 2) - z])
  return `M${c(a0, b0 + 1)} L${c(a0 + 1, b0 + 1)} L${c(a0 + 1, b0)} L${c(a0 + 1, b0, h)} L${c(a0, b0, h)} L${c(a0, b0 + 1, h)} Z`
}

const BLOCOS: { i: number; j: number; h: number }[] = [
  { i: 5, j: 4, h: 46 },
  { i: 4, j: 5, h: 34 },
  { i: 5, j: 5, h: 78 },
  { i: 9, j: 2, h: 28 },
  { i: 2, j: 9, h: 22 },
  { i: 9, j: 9, h: 36 },
]
const ALVO = { i: 7, j: 6 } // the lot the survey settles on (gold fill)

const LOTES = Array.from({ length: N * N }, (_, k) => ({ i: k % N, j: Math.floor(k / N) }))

const xs = [ponto(0, N)[0], ponto(N, 0)[0]]
const VIEW = {
  x: xs[0] - 8,
  y: ponto(0, 0)[1] - 130,
  w: xs[1] - xs[0] + 16,
  h: ponto(N, N)[1] - ponto(0, 0)[1] + 140,
}

export function PlantaIso({
  className,
  varrendo = false,
  varredura = false,
  style,
}: {
  className?: string
  /** A search is running: the sweep goes fast. */
  varrendo?: boolean
  /** Idle gold sweep after the plate draws (only where the plate is the subject). */
  varredura?: boolean
  style?: CSSProperties
}) {
  const topoAlto = ponto(5.5, 5.5, 78 + 8)
  const pausada = useAbaOculta() && (varredura || varrendo)
  const classes = ['planta', varrendo && 'varrendo', varredura && 'com-varredura', pausada && 'pausada', className]
  return (
    <svg
      className={classes.filter(Boolean).join(' ')}
      viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.w} ${VIEW.h}`}
      preserveAspectRatio="xMidYMax meet"
      aria-hidden="true"
      focusable="false"
      style={style}
    >
      <g className="planta-lotes">
        {LOTES.map(({ i, j }) => (
          <path
            key={`${i}-${j}`}
            d={losango(i, j)}
            pathLength={1}
            className="planta-lote"
            style={{ '--d': i + j } as CSSProperties}
          />
        ))}
      </g>
      <path d={losango(ALVO.i, ALVO.j)} className="planta-alvo" />
      <g className="planta-blocos">
        {BLOCOS.map((b, k) => (
          <g key={k} style={{ '--k': k } as CSSProperties}>
            <path d={silhueta(b.i, b.j, b.h)} className="planta-bloco-fundo" />
            <path d={bloco(b.i, b.j, b.h)} pathLength={1} className="planta-bloco" />
          </g>
        ))}
      </g>
      <g className="planta-pino" transform={`translate(${topoAlto[0].toFixed(1)} ${topoAlto[1].toFixed(1)})`}>
        <g className="planta-pino-corpo">
          <path d="M0 0 C-4 -9 -15 -16 -15 -28 A15 15 0 1 1 15 -28 C15 -16 4 -9 0 0 Z" />
          <circle cx="0" cy="-28" r="5.5" />
        </g>
      </g>
    </svg>
  )
}

/** The small brand mark (top bar, favicon): a 2×2 lot grid, three blocks and a pin. */
export function MarcaIso({ tamanho = 26 }: { tamanho?: number }) {
  return (
    <svg className="marca-iso" width={tamanho} height={tamanho} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <path className="marca-iso-chao" d="M16 30 L30 23 L16 16 L2 23 Z M9 26.5 L23 19.5 M9 19.5 L23 26.5" />
      <path
        className="marca-iso-bloco"
        d="M10 22 V15 L13 13.5 L16 15 V22 M16 22 V11 L19.5 9.3 L23 11 V20.5 M16 11 L19.5 12.7 L23 11 M19.5 12.7 V21.5 M10 15 L13 16.5 L16 15"
      />
      <path className="marca-iso-pino" d="M19.5 8.2 C18.6 6.6 16.8 5.4 16.8 3.6 A2.7 2.7 0 1 1 22.2 3.6 C22.2 5.4 20.4 6.6 19.5 8.2 Z" />
    </svg>
  )
}

/** The brand as the logo sets it: the isometric mark, then "Incorpo" in green and "Data" in gold. */
export function Marca({ tamanho = 26 }: { tamanho?: number }) {
  return (
    <>
      <MarcaIso tamanho={tamanho} />
      <span>
        <span className="brand-incorpo">Incorpo</span>
        <span className="brand-data">Data</span>
      </span>
    </>
  )
}
