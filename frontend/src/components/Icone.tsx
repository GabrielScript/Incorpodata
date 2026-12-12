/** Small stroke icon set (24-unit grid, currentColor). Decorative unless `rotulo` is given. */
const PATHS = {
  enviar: 'M12 19V5M5 12l7-7 7 7',
  'seta-direita': 'M5 12h14M13 6l6 6-6 6',
  'seta-esquerda': 'M19 12H5M11 6l-6 6 6 6',
  filtros: 'M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4',
  check: 'M5 12.5l4.5 4.5L19 7',
  alerta: 'M12 9v4M12 17h.01M10.3 3.9L2.4 17.6A2 2 0 0 0 4.1 20.6h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z',
  fechar: 'M6 6l12 12M18 6L6 18',
  baixar: 'M12 4v11M7 10l5 5 5-5M5 20h14',
  lista: 'M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01',
  marcador: 'M6 3h12v18l-6-4-6 4z',
  onda: 'M2 15c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M2 19c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2',
  sair: 'M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l4-4-4-4M14 12H4',
  selo: 'M12 3l2.6 2 3.2-.3.9 3.1 2.6 1.9-1.2 3 1.2 3-2.6 1.9-.9 3.1-3.2-.3L12 21l-2.6-2-3.2.3-.9-3.1-2.6-1.9 1.2-3-1.2-3 2.6-1.9.9-3.1 3.2.3z M9 12l2 2 4-4',
} as const

export type NomeIcone = keyof typeof PATHS

export function Icone({ nome, tamanho = 18, rotulo }: { nome: NomeIcone; tamanho?: number; rotulo?: string }) {
  return (
    <svg
      className="icone"
      width={tamanho}
      height={tamanho}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      role={rotulo ? 'img' : undefined}
      aria-label={rotulo}
      aria-hidden={rotulo ? undefined : true}
      focusable="false"
    >
      <path d={PATHS[nome]} />
    </svg>
  )
}
