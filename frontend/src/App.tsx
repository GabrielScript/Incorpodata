import { useEffect, useState } from 'react'
import { FiltersBar } from './components/FiltersBar'
import { MapView } from './components/MapView'
import { ResultsList } from './components/ResultsList'
import { LotFichaPanel } from './components/LotFichaPanel'
import { LandbankBoard } from './components/LandbankBoard'
import { OportunidadesView } from './components/OportunidadesView'
import { useAsync } from './hooks/useApi'
import {
  getLot,
  LANDBANK_MUDOU,
  listBairros,
  savedLotIds,
  listLots,
  lotTilesUrl,
  sairDoAcesso,
  type LotFilters,
} from './api/client'
import type { PremissasFicha } from './api/types'

// Premissas da ficha ficam no navegador: são o "caderno de custos" de quem usa o app.
const PREMISSAS_KEY = 'incorpodata:premissas'
const MENU_RECOLHIDO_KEY = 'incorpodata:menu-recolhido'

function lerPremissas(): PremissasFicha {
  try {
    const raw = localStorage.getItem(PREMISSAS_KEY)
    return raw ? (JSON.parse(raw) as PremissasFicha) : {}
  } catch {
    return {}
  }
}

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
    semAlerta: true,
    soDireto: false,
    sort: 'none',
  })
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [premissas, setPremissas] = useState<PremissasFicha>(lerPremissas)
  // Saved (landbank) lots, painted light green on the map; kept in step with every save/remove.
  const [salvos, setSalvos] = useState<number[]>(savedLotIds)
  useEffect(() => {
    const atualiza = () => setSalvos(savedLotIds())
    window.addEventListener(LANDBANK_MUDOU, atualiza)
    window.addEventListener('storage', atualiza) // another tab changed the landbank
    return () => {
      window.removeEventListener(LANDBANK_MUDOU, atualiza)
      window.removeEventListener('storage', atualiza)
    }
  }, [])
  useEffect(() => {
    localStorage.setItem(PREMISSAS_KEY, JSON.stringify(premissas))
  }, [premissas])
  // Collapsed side menu ("«"): the map takes the freed width; the choice survives reloads.
  const [menuRecolhido, setMenuRecolhido] = useState(
    () => localStorage.getItem(MENU_RECOLHIDO_KEY) === '1',
  )
  useEffect(() => {
    localStorage.setItem(MENU_RECOLHIDO_KEY, menuRecolhido ? '1' : '0')
  }, [menuRecolhido])

  const bairros = useAsync(() => listBairros(), [])
  const lots = useAsync(
    () => listLots(filters),
    [filters.bairro, filters.areaMin, filters.areaMax, filters.semAlerta, filters.soDireto, filters.sort],
  )
  const ficha = useAsync(
    () => (selectedId == null ? Promise.resolve(null) : getLot(selectedId, premissas)),
    [selectedId, premissas.custo_obra_m2, premissas.margem_alvo, premissas.eficiencia],
  )

  const count = lots.data?.features.length ?? 0
  // Só o centroide da ficha DO lote selecionado (a anterior fica em ficha.data enquanto carrega).
  const selectedCenter =
    ficha.data != null && ficha.data.id === selectedId ? (ficha.data.centroid ?? null) : null

  return (
    <div className="app">
      <aside id="menu-lateral" className={menuRecolhido ? 'sidebar recolhida' : 'sidebar'}>
        <button
          className="sidebar-toggle"
          type="button"
          aria-controls="menu-lateral"
          aria-expanded={!menuRecolhido}
          aria-label={menuRecolhido ? 'Expandir menu' : 'Recolher menu'}
          title={menuRecolhido ? 'Expandir menu' : 'Recolher menu'}
          onClick={() => setMenuRecolhido((r) => !r)}
        >
          <span aria-hidden="true">{menuRecolhido ? '»' : '«'}</span>
        </button>
        {!menuRecolhido && (
          <>
            <h1 className="brand">
              <span className="brand-incorpo">Incorpo</span>
              <span>Data</span>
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
          </>
        )}
      </aside>
      {view === 'explorar' && (
        <main className="main">
          <MapView
            data={lots.data}
            tilesUrl={lotTilesUrl(filters)}
            selectedId={selectedId}
            selectedCenter={selectedCenter}
            savedIds={salvos}
            onSelect={setSelectedId}
          />
          <aside className="panel">
            {selectedId != null ? (
              <LotFichaPanel
                lot={ficha.data}
                loading={ficha.loading}
                error={ficha.error}
                premissas={premissas}
                onPremissas={setPremissas}
                salvo={ficha.data != null && salvos.includes(ficha.data.id)}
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
