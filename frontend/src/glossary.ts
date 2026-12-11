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
  'Custo/VGV':
    'Custo de obra dividido pelo VGV. Referência de mercado: 40% a 55%, conforme o padrão do produto.',
  'Preço de equilíbrio':
    'Preço de venda por m² privativo em que o valor residual zera: abaixo dele, nenhum preço de terreno fecha a conta com a margem-alvo.',
  Sensibilidade:
    'Quanto o máximo a pagar muda se o custo de obra variar 10% para mais ou para menos. Substitui o desvio padrão do orçamento, que exige orçamentos de obras já feitas.',
  TIR: 'Taxa Interna de Retorno: a taxa que zera o fluxo de caixa mês a mês. Compare com a TMA.',
  TMA: 'Taxa Mínima de Atratividade: o retorno mínimo que justifica o investimento.',
  VPL: 'Valor Presente Líquido: o fluxo de caixa descontado à TMA. Positivo = supera a TMA.',
  Exposição:
    'Maior saldo negativo do caixa acumulado: o capital próprio necessário no pior mês, sem financiamento à produção.',
  ROI: 'Lucro dividido pela exposição máxima: retorno sobre o capital próprio no período todo.',
  Payback: 'Primeiro mês, depois do pior momento, em que o caixa acumulado volta a ser positivo.',
  VSO: 'Venda Sobre Oferta: vendas do mês ÷ estoque à venda. O de mercado vem do Índice Creci 360° (CRECI-PB), mensal; o ritmo de vendas do fluxo é premissa.',
  'Valor residual':
    'Quanto vale pagar pelo terreno: o que sobra do VGV depois de obra, impostos, comercialização, indiretos e a margem-alvo do incorporador (método involutivo).',
}
