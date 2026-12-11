// Where to request a lot's certidão de matrícula in João Pessoa (lot dossier, ficha "Completo").
// Two real-estate registries serve the city. Which bairro belongs to which is not published in an
// open source (checked 2026-12-11), so the ficha lists both and asks the user to confirm.

export interface Cartorio {
  nome: string
  oficio: string
  endereco: string
  telefone?: string
  site: string
}

export const CARTORIOS_JP: Cartorio[] = [
  {
    nome: 'Cartório Carlos Ulysses',
    oficio: '1º Registro de Imóveis · Zona Sul',
    endereco: 'Av. Presidente Epitácio Pessoa, João Pessoa/PB',
    site: 'https://www.cartoriocarlosulysses.com.br',
  },
  {
    nome: 'Cartório Eunápio Torres',
    oficio: '2º Registro de Imóveis · Zona Norte',
    endereco: 'Av. Com. Renato Ribeiro Coutinho, 300, Altiplano, João Pessoa/PB',
    telefone: '(83) 3219-1234',
    site: 'https://www.eunapiotorres.com.br',
  },
]

/** Online request through the ONR (Registro de Imóveis do Brasil); needs the requester's login. */
export const ONR_CERTIDAO_URL = 'https://ridigital.org.br/CertidaoDigital/frmPedidosCertidao.aspx'

/** Text block with the lot's data, ready to paste into a certidão request. */
export function textoPedidoCertidao(l: {
  logradouro?: string | null
  bairro?: string | null
  inscricao?: string | null
  setor?: string | null
  quadra?: string | null
  lote?: string | null
  area_geom_m2?: number | null
}): string {
  const area = l.area_geom_m2 != null ? `${Math.round(l.area_geom_m2).toLocaleString('pt-BR')} m²` : '—'
  return [
    'Pedido: certidão de inteiro teor da matrícula, com ônus reais e ações reais e pessoais reipersecutórias.',
    `Imóvel: ${l.logradouro ?? '—'}, bairro ${l.bairro ?? '—'}, João Pessoa/PB`,
    `Código cartográfico (inscrição imobiliária): ${l.inscricao ?? '—'}`,
    `Setor / quadra / lote: ${l.setor ?? '—'} / ${l.quadra ?? '—'} / ${l.lote ?? '—'}`,
    `Área aproximada (cadastro da prefeitura): ${area}`,
    'Finalidade: avaliação para possível aquisição do terreno.',
  ].join('\n')
}
