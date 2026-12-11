// Explicações curtas, em linguagem simples, dos termos técnicos da ficha.
// Usadas como tooltip (hover) no componente <Term/>.
export const GLOSSARY: Record<string, string> = {
  'Projeção térreo':
    'Área máxima que a construção pode ocupar no térreo = Taxa de Ocupação × área do lote.',
  TO: 'Taxa de Ocupação: quanto do lote (%) a edificação pode cobrir no térreo.',
  'Permeável mín':
    'Área do lote que deve ficar sem pavimentar, para absorver a chuva (Taxa de Área Permeável).',
  TAP: 'Taxa de Área Permeável: % mínimo do lote que deve permanecer permeável (sem piso/laje).',
  Recuo: 'Distância mínima obrigatória entre a construção e os limites do lote (frente, lados, fundo).',
  Zona: 'Classificação da LUOS que define o que e quanto se pode construir no lote.',
  Altura:
    'Em João Pessoa a altura é espacial: "livre" (limitada só pelos recuos), pela linha tangente na faixa de 500 m da orla, ou restrita (centro histórico).',
  IPHAEP:
    'Instituto do Patrimônio Histórico do estado — impõe restrição de altura e de intervenção no lote.',
  Orla:
    'Na faixa de 500 m da orla a altura segue a linha tangente (TAC de 09/12/2026 e Decreto 9.718/2021, art. 54): 12,90 m no início da faixa, subindo em linha reta até 35 m no fim. O último pavimento vale se a linha passar de metade do pé-direito; na 1ª quadra de frente para o mar ele ocupa no máximo 30%. O marco inicial oficial sai do levantamento de cada projeto, então a altura aqui é estimativa.',
  Usos: 'Atividades permitidas (residencial, comércio, serviço…), conforme a hierarquia da via (Anexo IV).',
  'R$/m² terreno': 'Preço pedido no anúncio dividido pela área do lote.',
  VGV: 'Valor Geral de Vendas: receita potencial total das unidades = área privativa × R$/m² de venda.',
  'Valor residual':
    'Quanto vale pagar pelo terreno: o que sobra do VGV depois de obra, impostos, comercialização, indiretos e a margem-alvo do incorporador (método involutivo).',
}
