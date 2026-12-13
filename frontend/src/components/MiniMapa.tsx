import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import type { Map as MLMap, StyleSpecification } from 'maplibre-gl'
import { lotTilesUrl } from '../api/client'

// Satellite view of one lot (the result card): Esri World Imagery plus the lot outline from the
// API's vector tiles, where the lot id is the feature id (ST_AsMVT(..., 'id') in src/api/lots.py).
const TILES_LOTE = lotTilesUrl({ bairro: '', areaMin: '', areaMax: '', semAlerta: false, soDireto: false })

const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    esri: {
      type: 'raster',
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
      tileSize: 256,
      maxzoom: 19, // z20+ is a grey placeholder in João Pessoa
      attribution: 'Imagery © Esri, Vantor, Earthstar Geographics',
    },
    lote: { type: 'vector', tiles: [TILES_LOTE], minzoom: 13, maxzoom: 16 },
  },
  layers: [
    { id: 'esri', type: 'raster', source: 'esri' },
    {
      id: 'lote-fill',
      type: 'fill',
      source: 'lote',
      'source-layer': 'lotes',
      filter: ['==', ['id'], -1],
      paint: { 'fill-color': '#e2c35a', 'fill-opacity': 0 },
    },
    {
      id: 'lote-line',
      type: 'line',
      source: 'lote',
      'source-layer': 'lotes',
      filter: ['==', ['id'], -1],
      paint: { 'line-color': '#e2c35a', 'line-width': 2.5, 'line-opacity': 0 },
    },
  ],
}

const ZOOM = 17.6
// The camera arrives from a little higher, so the lot reads as found, not as a static tile.
const ZOOM_CHEGADA = 16.3

export function MiniMapa({ loteId, centro, rotulo }: { loteId: number; centro: [number, number] | null; rotulo: string }) {
  const caixa = useRef<HTMLDivElement>(null)
  const mapa = useRef<MLMap | null>(null)
  const pronto = useRef(false)
  const alvo = useRef({ loteId, centro })
  alvo.current = { loteId, centro }

  useEffect(() => {
    if (!caixa.current) return
    const m = new maplibregl.Map({
      container: caixa.current,
      style: STYLE,
      center: centro ?? [-34.86, -7.12],
      zoom: centro ? (semMovimento() ? ZOOM : ZOOM_CHEGADA) : 12,
      maxZoom: 19.5,
      attributionControl: { compact: true },
      cooperativeGestures: true, // the page scrolls; zooming the map needs Ctrl/two fingers
    })
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    m.on('load', () => {
      pronto.current = true
      aplica(m, alvo.current.loteId, alvo.current.centro, true)
      // The outline fades in while the camera settles. Transitions go through setPaintProperty:
      // the style types do not list the '-transition' keys, the runtime does.
      m.setPaintProperty('lote-line', 'line-opacity-transition', { duration: 600, delay: 450 })
      m.setPaintProperty('lote-fill', 'fill-opacity-transition', { duration: 700, delay: 650 })
      m.setPaintProperty('lote-line', 'line-opacity', 1)
      m.setPaintProperty('lote-fill', 'fill-opacity', 0.16)
    })
    mapa.current = m
    return () => {
      pronto.current = false
      m.remove()
      mapa.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const m = mapa.current
    if (m && pronto.current) aplica(m, loteId, centro, true)
  }, [loteId, centro])

  return <div className="minimapa" ref={caixa} role="img" aria-label={rotulo} />
}

function aplica(m: MLMap, loteId: number, centro: [number, number] | null, anima: boolean): void {
  const filtro: maplibregl.FilterSpecification = ['==', ['id'], loteId]
  m.setFilter('lote-fill', filtro)
  m.setFilter('lote-line', filtro)
  if (!centro) return
  if (anima && !semMovimento()) m.easeTo({ center: centro, zoom: ZOOM, duration: 1100, easing: saida })
  else m.jumpTo({ center: centro, zoom: ZOOM })
}

const semMovimento = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
/** Exponential ease-out: quick start, long settle. */
const saida = (t: number) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t))
