import { useEffect, useRef, useState } from 'react'
import { FiltersBar } from './components/FiltersBar'
import { MapView } from './components/MapView'
import { ResultsList } from './components/ResultsList'
import { LotFichaPanel } from './components/LotFichaPanel'
import { LandbankBoard } from './components/LandbankBoard'
import { OportunidadesView } from './components/OportunidadesView'
import { BuscaView } from './components/BuscaView'
import { FeedbackView } from './components/FeedbackView'
import { SobreView } from './components/SobreView'
import { GlossarioView } from './components/GlossarioView'
import { TopBar, type View } from './components/TopBar'
import { useAsync } from './hooks/useApi'
import {
  getLot,
  gravarPremissas,
  LANDBANK_MUDOU,
  lerPremissas,
  listBairros,
  savedLotIds,
  listLots,
  lotTilesUrl,
  type LotFilters,
} from './api/client'
import type { Conta, PremissasFicha } from './api/types'

/** The app of an approved incorporadora account. Premises and landbank live in this browser,
 *  under this account (api/client.ts usarContaNoNavegador). */
export default function App({ conta }: { conta: Conta }) {
  const [view, setView] = useState<View>('buscar')
  const [veioDe, setVeioDe] = useState<View>('buscar')
  const [filters, setFilters] = useState<LotFilters>({
    bairro: '',
    areaMin: '',
    areaMax: '',
    semAlerta: false, // Gabriel 2026-12-12: both map filters start unchecked
    soDireto: false,
    sort: 'none',
  })
  const [selectedId, setSelectedId] = useState<number | null>(null)
  // Lot sheet opened over the current tab (search result, landbank) without leaving it.
  const [gavetaId, setGavetaId] = useState<number | null>(null)
  const [premissas, setPremissas] = useState<PremissasFicha>(lerPremissas)
  // Saved (landbank) lots: light green on the map, "No landbank" on result cards.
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
  useEffect(() => gravarPremissas(premissas), [premissas])

  const muda = (v: View) => {
    if (v !== view) setVeioDe(view)
    setView(v)
  }

  return (
    <div className="app-topo">
      <TopBar view={view} onView={muda} conta={conta} />
      {/* The search stays mounted (hidden) so its result and card survive other tabs. */}
      <div className="app-corpo" hidden={view !== 'buscar'}>
        <BuscaView salvos={salvos} onAbrirFicha={setGavetaId} />
      </div>
      {(view === 'explorar' || view === 'oportunidades') && (
        <div className="app-corpo app-lado">
          <aside className="sidebar" aria-label="Filtros do mapa">
            <FiltersBarComBairros value={filters} onChange={setFilters} />
          </aside>
          {view === 'explorar' ? (
            <Explorar
              filters={filters}
              selectedId={selectedId}
              onSelect={setSelectedId}
              premissas={premissas}
              onPremissas={setPremissas}
              salvos={salvos}
            />
          ) : (
            <main className="main" id="conteudo">
              <OportunidadesView
                bairro={filters.bairro}
                onOpenLot={(id) => {
                  setSelectedId(id)
                  muda('explorar')
                }}
              />
            </main>
          )}
        </div>
      )}
      {view === 'landbank' && (
        <div className="app-corpo">
          <main className="main" id="conteudo">
            <LandbankBoard onOpenLot={setGavetaId} />
          </main>
        </div>
      )}
      {view === 'glossario' && (
        <div className="app-corpo">
          <GlossarioView />
        </div>
      )}
      {view === 'feedback' && (
        <div className="app-corpo">
          <FeedbackView pagina={veioDe} />
        </div>
      )}
      {view === 'sobre' && (
        <div className="app-corpo">
          <SobreView />
        </div>
      )}
      {gavetaId != null && (
        <FichaGaveta
          id={gavetaId}
          premissas={premissas}
          onPremissas={setPremissas}
          salvo={salvos.includes(gavetaId)}
          onFechar={() => setGavetaId(null)}
        />
      )}
    </div>
  )
}

function FiltersBarComBairros({ value, onChange }: { value: LotFilters; onChange: (f: LotFilters) => void }) {
  const bairros = useAsync(() => listBairros(), [])
  return <FiltersBar bairros={bairros.data ?? []} value={value} onChange={onChange} />
}

/** The whole-city map with the lot list and the sheet of the selected lot (the old home). */
function Explorar({
  filters,
  selectedId,
  onSelect,
  premissas,
  onPremissas,
  salvos,
}: {
  filters: LotFilters
  selectedId: number | null
  onSelect: (id: number | null) => void
  premissas: PremissasFicha
  onPremissas: (p: PremissasFicha) => void
  salvos: number[]
}) {
  const lots = useAsync(
    () => listLots(filters),
    [filters.bairro, filters.areaMin, filters.areaMax, filters.semAlerta, filters.soDireto, filters.sort],
  )
  const ficha = useAsync(
    () => (selectedId == null ? Promise.resolve(null) : getLot(selectedId, premissas)),
    [selectedId, premissas.custo_obra_m2, premissas.margem_alvo, premissas.eficiencia],
  )
  const count = lots.data?.features.length ?? 0
  // Only the centroid of THE selected lot (the previous sheet stays in ficha.data while loading).
  const selectedCenter = ficha.data != null && ficha.data.id === selectedId ? (ficha.data.centroid ?? null) : null

  return (
    <main className="main" id="conteudo">
      <MapView
        data={lots.data}
        tilesUrl={lotTilesUrl(filters)}
        selectedId={selectedId}
        selectedCenter={selectedCenter}
        savedIds={salvos}
        onSelect={onSelect}
      />
      <aside className="panel">
        {selectedId != null ? (
          <LotFichaPanel
            lot={ficha.data}
            loading={ficha.loading}
            error={ficha.error}
            premissas={premissas}
            onPremissas={onPremissas}
            salvo={ficha.data != null && salvos.includes(ficha.data.id)}
            onBack={() => onSelect(null)}
          />
        ) : (
          <ResultsList
            data={lots.data}
            loading={lots.loading}
            error={lots.error}
            count={count}
            sort={filters.sort}
            selectedId={selectedId}
            onSelect={onSelect}
          />
        )}
      </aside>
    </main>
  )
}

/** Full lot sheet in a side drawer over the current tab. Esc or the backdrop closes it. */
function FichaGaveta({
  id,
  premissas,
  onPremissas,
  salvo,
  onFechar,
}: {
  id: number
  premissas: PremissasFicha
  onPremissas: (p: PremissasFicha) => void
  salvo: boolean
  onFechar: () => void
}) {
  const ficha = useAsync(
    () => getLot(id, premissas),
    [id, premissas.custo_obra_m2, premissas.margem_alvo, premissas.eficiencia],
  )
  const caixa = useRef<HTMLDivElement>(null)
  // The latest onFechar without re-running the effect: App re-renders on every premise edit,
  // and re-running would pull the focus out of the field being typed in.
  const fechar = useRef(onFechar)
  fechar.current = onFechar

  useEffect(() => {
    const antes = document.activeElement
    caixa.current?.focus()
    const tecla = (e: KeyboardEvent) => {
      if (e.key === 'Escape') fechar.current()
    }
    window.addEventListener('keydown', tecla)
    return () => {
      window.removeEventListener('keydown', tecla)
      if (antes instanceof HTMLElement) antes.focus()
    }
  }, [])

  return (
    <div className="drawer-fundo" onClick={onFechar}>
      <div
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Ficha do terreno"
        tabIndex={-1}
        ref={caixa}
        onClick={(e) => e.stopPropagation()}
      >
        <LotFichaPanel
          lot={ficha.data}
          loading={ficha.loading}
          error={ficha.error}
          premissas={premissas}
          onPremissas={onPremissas}
          salvo={salvo}
          onBack={onFechar}
        />
      </div>
    </div>
  )
}
