import { useState } from 'react'
import { FiltersBar } from './components/FiltersBar'
import { MapView } from './components/MapView'
import { ResultsList } from './components/ResultsList'
import { LotFichaPanel } from './components/LotFichaPanel'
import { LandbankBoard } from './components/LandbankBoard'
import { OportunidadesView } from './components/OportunidadesView'
import { useAsync } from './hooks/useApi'
import {
  getLot,
  listBairros,
  listLots,
  lotTilesUrl,
  sairDoAcesso,
  type LotFilters,
} from './api/client'

type View = 'explorar' | 'oportunidades' | 'landbank'

const VIEWS: ReadonlyArray<readonly [View, string]> = [
  ['explorar', 'Explorar'],
  ['oportunidades', 'Oportunidades'],
  ['landbank', 'Landbank'],
]

export default function App() {
  const [view, setView] = useState<View>('explorar')
  const [filters, setFilters] = useState<LotFilters>({
    bairro: '',
    areaMin: '',
    areaMax: '',
    sort: 'none',
  })
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const bairros = useAsync(() => listBairros(), [])
  const lots = useAsync(
    () => listLots(filters),
    [filters.bairro, filters.areaMin, filters.areaMax, filters.sort],
  )
  const ficha = useAsync(
    () => (selectedId == null ? Promise.resolve(null) : getLot(selectedId)),
    [selectedId],
  )

  const count = lots.data?.features.length ?? 0
  // Só o centroide da ficha DO lote selecionado (a anterior fica em ficha.data enquanto carrega).
  const selectedCenter =
    ficha.data != null && ficha.data.id === selectedId ? (ficha.data.centroid ?? null) : null

  return (
    <div className="app">
      <aside className="sidebar">
        <h1 className="brand">
          Incorpo<span>Data</span>
          <small>Viabilidade de terrenos</small>
        </h1>
        <nav className="viewnav" aria-label="Seções">
          {VIEWS.map(([id, label]) => (
            <button
              key={id}
              className={view === id ? 'on' : ''}
              aria-current={view === id ? 'page' : undefined}
              onClick={() => setView(id)}
            >
              {label}
            </button>
          ))}
        </nav>
        {view !== 'landbank' && (
          <FiltersBar bairros={bairros.data ?? []} value={filters} onChange={setFilters} />
        )}
        <button className="sidebar-sair" type="button" onClick={() => void sairDoAcesso()}>
          Sair
        </button>
      </aside>
      {view === 'explorar' && (
        <main className="main">
          <MapView
            data={lots.data}
            tilesUrl={lotTilesUrl(filters)}
            selectedId={selectedId}
            selectedCenter={selectedCenter}
            onSelect={setSelectedId}
          />
          <aside className="panel">
            {selectedId != null ? (
              <LotFichaPanel
                lot={ficha.data}
                loading={ficha.loading}
                error={ficha.error}
                onBack={() => setSelectedId(null)}
              />
            ) : (
              <ResultsList
                data={lots.data}
                loading={lots.loading}
                error={lots.error}
                count={count}
                sort={filters.sort}
                selectedId={selectedId}
                onSelect={setSelectedId}
              />
            )}
          </aside>
        </main>
      )}
      {view === 'oportunidades' && (
        <main className="main">
          <OportunidadesView
            bairro={filters.bairro}
            onOpenLot={(id) => {
              setSelectedId(id)
              setView('explorar')
            }}
          />
        </main>
      )}
      {view === 'landbank' && (
        <main className="main">
          <LandbankBoard
            onOpenLot={(id) => {
              setSelectedId(id)
              setView('explorar')
            }}
          />
        </main>
      )}
    </div>
  )
}
