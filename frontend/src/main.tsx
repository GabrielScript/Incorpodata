import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import '@fontsource-variable/source-serif-4'
import 'maplibre-gl/dist/maplibre-gl.css'
import './index.css'
import App from './App'
import { AccessGate } from './components/AccessGate'
import { ProprietarioPage } from './components/ProprietarioPage'

// /proprietario is the public owner form: no access password, no map, no lot data.
const paginaProprietario = window.location.pathname.replace(/\/+$/, '') === '/proprietario'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {paginaProprietario ? (
      <ProprietarioPage />
    ) : (
      <AccessGate>
        <App />
      </AccessGate>
    )}
  </StrictMode>,
)
