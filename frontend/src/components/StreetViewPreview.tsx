import { useEffect, useState } from 'react'
import { BASE, getStreetView } from '../api/client'
import type { StreetViewInfo } from '../api/types'

const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

/** "2023-05" → "mai/2023". */
function dataFoto(d: string | null): string | null {
  const m = d?.match(/^(\d{4})-(\d{2})/)
  if (!m) return null
  const mes = MESES[Number(m[2]) - 1]
  return mes ? `${mes}/${m[1]}` : null
}

function linkStreetView(info: StreetViewInfo | null, centroid: number[] | null | undefined): string | null {
  if (info?.pano) {
    const h = info.heading != null ? `&heading=${info.heading}` : ''
    return `https://www.google.com/maps/@?api=1&map_action=pano&pano=${encodeURIComponent(info.pano)}${h}`
  }
  if (centroid) return `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${centroid[1]},${centroid[0]}`
  return null
}

/**
 * Street photo of the lot (DECISOES 34), facing it, with the "Google Maps" attribution Google's
 * terms ask for. The image goes through our API (the key stays on the server) and is never stored
 * by us. Without a key, past the daily cap or with no photo nearby, only the link remains.
 */
export function StreetViewPreview({ lotId, centroid }: { lotId: number; centroid?: number[] | null }) {
  const [info, setInfo] = useState<StreetViewInfo | null>(null)
  const [estado, setEstado] = useState<'carregando' | 'ok' | 'falhou'>('carregando')

  useEffect(() => {
    let vivo = true
    setInfo(null)
    setEstado('carregando')
    getStreetView(lotId)
      .then((i) => vivo && setInfo(i))
      .catch(() => vivo && setInfo(null))
    return () => {
      vivo = false
    }
  }, [lotId])

  const link = linkStreetView(info, centroid)
  const quando = dataFoto(info?.data ?? null)
  const foto = info?.disponivel && info.pano && estado !== 'falhou'
  const src = info?.pano
    ? `${BASE}/streetview/imagem?pano=${encodeURIComponent(info.pano)}${info.heading != null ? `&heading=${info.heading}` : ''}`
    : null

  return (
    <div className="streetview">
      {foto && src && (
        <figure className="streetview-foto">
          <a href={link ?? undefined} target="_blank" rel="noopener noreferrer" title="Abrir no Google Street View (nova aba)">
            <img
              key={src}
              src={src}
              alt={`Foto de rua em frente ao lote${quando ? `, de ${quando}` : ''}`}
              width={640}
              height={360}
              loading="lazy"
              className={estado === 'ok' ? 'pronta' : undefined}
              onLoad={() => setEstado('ok')}
              onError={() => setEstado('falhou')}
            />
          </a>
          <figcaption>
            <span translate="no" className="gmp-attr">Google Maps</span>
            {quando && <span> · foto de {quando}</span>}
            {info?.distancia_m != null && info.distancia_m >= 10 && (
              <span> · tirada a ~{Math.round(info.distancia_m)} m do lote</span>
            )}
          </figcaption>
        </figure>
      )}

      {info?.motivo === 'sem_foto' && <p className="streetview-nota">Sem foto de rua a até 60 m do lote.</p>}

      {link && (
        <a
          className="streetview-link"
          href={link}
          target="_blank"
          rel="noopener noreferrer"
          title="Abre o Google Street View na localização do lote (nova aba)"
        >
          📍 Ver na rua (Street View)
        </a>
      )}
    </div>
  )
}
