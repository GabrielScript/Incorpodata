import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import '@fontsource-variable/source-serif-4'
import 'maplibre-gl/dist/maplibre-gl.css'
import './index.css'
import { SessionGate } from './components/SessionGate'
import { ProprietarioPage } from './components/ProprietarioPage'

// /proprietario is the public owner form (no account): no map, no lot data.
const paginaProprietario = window.location.pathname.replace(/\/+$/, '') === '/proprietario'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {paginaProprietario ? (
      <ProprietarioPage />
    ) : (
      <SessionGate />
    )}
  </StrictMode>,
)
