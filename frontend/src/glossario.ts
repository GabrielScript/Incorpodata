// Glossary page: the technical terms of land-based real-estate development used in IncorpoData,
// ordered from the most to the least important for deciding on a lot. Text is pt-BR (UI copy).
// App defaults quoted here must match the backend premises (src/api/viability.py, src/api/fluxo.py).

export type Tema = 'Receita' | 'Custo' | 'Retorno' | 'Vendas' | 'Terreno e lei' | 'Mercado' | 'App'

export interface Verbete {
  termo: string
  /** Full name when the term is an acronym. */
  nome?: string
  tema: Tema
  definicao: string
  /** How IncorpoData uses it. */
  noApp?: string
}

export const GLOSSARIO: readonly Verbete[] = [
  {
    termo: 'VGV',
    nome: 'Valor Geral de Vendas',
    tema: 'Receita',
    definicao:
      'Receita total do empreendimento se todas as unidades forem vendidas: área privativa total × preço de venda por m². É a base de quase todos os outros indicadores.',
    noApp:
      'Estimado para cada lote com o que a zona deixa construir e o R$/m² de venda dos imóveis comparáveis da região.',
  },
  {
    termo: 'Valor residual',
    nome: 'método involutivo',
    tema: 'Custo',
    definicao:
      'Quanto vale pagar pelo terreno: o que sobra do VGV depois de pagar obra, impostos, comercialização, custos indiretos e a margem-alvo do incorporador.',
    noApp:
      'É o "Quanto pagar" do cartão. Se o preço pedido pelo terreno passa dele, o negócio não fecha a margem-alvo.',
  },
  {
    termo: 'Margem',
    tema: 'Retorno',
    definicao:
      'Lucro dividido pelo VGV. A margem-alvo é o lucro mínimo que o incorporador exige do projeto para assumir o risco.',
    noApp: 'Margem-alvo padrão de 20% do VGV, editável nas premissas da ficha.',
  },
  {
    termo: 'Custo de obra',
    tema: 'Custo',
    definicao:
      'Quanto custa construir: custo por m² de área construída × área construída. É a premissa que mais mexe no resultado.',
    noApp: 'Parte do CUB-PB com um acréscimo para chegar ao custo real de obra. Editável na ficha.',
  },
  {
    termo: 'TIR',
    nome: 'Taxa Interna de Retorno',
    tema: 'Retorno',
    definicao:
      'A taxa de juros que zera o fluxo de caixa mês a mês do projeto. Se a TIR passa da TMA, o projeto rende acima do mínimo exigido.',
    noApp: 'Mostrada ao ano, no cartão do resultado e na ficha. Pode ser usada como filtro.',
  },
  {
    termo: 'VPL',
    nome: 'Valor Presente Líquido',
    tema: 'Retorno',
    definicao:
      'Todo o fluxo de caixa trazido a valor de hoje, descontado pela TMA. Positivo: o projeto rende mais que a TMA. Negativo: rende menos.',
    noApp: 'Calculado à TMA de 15% ao ano. O filtro "Só VPL positivo" deixa só os lotes que superam a TMA.',
  },
  {
    termo: 'TMA',
    nome: 'Taxa Mínima de Atratividade',
    tema: 'Retorno',
    definicao:
      'O retorno mínimo que justifica investir no projeto em vez de deixar o dinheiro aplicado com menos risco.',
    noApp: 'Padrão de 15% ao ano.',
  },
  {
    termo: 'ROI',
    nome: 'Retorno sobre o investimento',
    tema: 'Retorno',
    definicao: 'Lucro dividido pelo capital investido.',
    noApp:
      'Lucro ÷ exposição máxima de caixa: quanto rende, no projeto inteiro, o capital próprio colocado no pior momento.',
  },
  {
    termo: 'Exposição máxima de caixa',
    tema: 'Retorno',
    definicao:
      'O maior saldo negativo do caixa acumulado: quanto dinheiro próprio o projeto exige no pior mês.',
    noApp: 'Calculada sem financiamento à produção, o caso mais conservador.',
  },
  {
    termo: 'Payback',
    nome: 'tempo de retorno',
    tema: 'Retorno',
    definicao:
      'Quanto tempo o capital leva para voltar: o primeiro mês, depois do pior momento, em que o caixa acumulado volta a ficar positivo.',
    noApp: 'Contado em meses desde a compra do terreno. Pode ser usado como filtro ("Payback em até").',
  },
  {
    termo: 'VSO',
    nome: 'Vendas Sobre Oferta',
    tema: 'Vendas',
    definicao:
      'Unidades vendidas no mês ÷ unidades à venda. Mede a velocidade de vendas do mercado: com VSO baixo, vender demora mais e o capital fica exposto por mais tempo.',
    noApp:
      'O de João Pessoa vem do Índice Creci 360° (CRECI-PB), mensal. Como vale para a cidade inteira, aparece no fluxo da ficha e não como filtro.',
  },
  {
    termo: 'Fluxo de caixa',
    tema: 'Retorno',
    definicao:
      'As entradas e saídas do projeto mês a mês: terreno, projetos, obra, vendas (sinal, parcelas e repasse) e impostos. É dele que saem TIR, VPL, payback e exposição.',
    noApp:
      'Terreno no mês 0, lançamento no mês 6, obra de 30 meses e repasse 3 meses após a entrega, nas premissas padrão.',
  },
  {
    termo: 'Terreno ÷ VGV',
    tema: 'Custo',
    definicao:
      'Quanto o terreno representa do VGV. Régua de bolso do mercado: de 15% a 20%. Acima disso, sobra pouco para obra e margem.',
  },
  {
    termo: 'Custo de obra ÷ VGV',
    tema: 'Custo',
    definicao:
      'Custo de obra dividido pelo VGV. Referência de mercado: de 40% a 55%, conforme o padrão do produto.',
  },
  {
    termo: 'Preço de equilíbrio',
    tema: 'Receita',
    definicao:
      'O preço de venda por m² privativo em que o valor residual zera. Abaixo dele, nenhum preço de terreno fecha a conta com a margem-alvo.',
  },
  {
    termo: 'CUB',
    nome: 'Custo Unitário Básico',
    tema: 'Custo',
    definicao:
      'Custo por m² de construção publicado todo mês pelo Sinduscon de cada estado, por padrão de obra (NBR 12.721). Serve de referência e de índice de reajuste de contratos.',
    noApp: 'Usa o CUB-PB do padrão R8-N (residencial de 8 pavimentos, padrão normal).',
  },
  {
    termo: 'Área privativa',
    tema: 'Receita',
    definicao:
      'Área de uso exclusivo de cada unidade, a que se vende. A eficiência é a área privativa ÷ área construída: o resto é circulação e área comum.',
    noApp: 'Eficiência padrão de 80%.',
  },
  {
    termo: 'Área construída',
    tema: 'Terreno e lei',
    definicao:
      'Soma das áreas de todos os pavimentos. O máximo depende do que a zona deixa ocupar no térreo e de quantos pavimentos cabem na altura permitida.',
  },
  {
    termo: 'Zona',
    nome: 'LUOS',
    tema: 'Terreno e lei',
    definicao:
      'A Lei de Uso e Ocupação do Solo de João Pessoa põe cada lote numa zona, que define os usos permitidos, a taxa de ocupação, os recuos e a regra de altura.',
  },
  {
    termo: 'TO',
    nome: 'Taxa de Ocupação',
    tema: 'Terreno e lei',
    definicao: 'Quanto do lote (%) a edificação pode cobrir no térreo.',
  },
  {
    termo: 'Projeção no térreo',
    tema: 'Terreno e lei',
    definicao: 'Área máxima que a construção pode ocupar no térreo: taxa de ocupação × área do lote.',
  },
  {
    termo: 'TAP',
    nome: 'Taxa de Área Permeável',
    tema: 'Terreno e lei',
    definicao: 'Parte mínima do lote (%) que deve ficar sem piso ou laje, para a chuva infiltrar.',
  },
  {
    termo: 'Recuo',
    tema: 'Terreno e lei',
    definicao:
      'Distância mínima obrigatória entre a construção e os limites do lote: frente, lados e fundo.',
  },
  {
    termo: 'Altura na orla',
    nome: 'linha tangente',
    tema: 'Terreno e lei',
    definicao:
      'Na faixa de 500 m da orla a altura segue a linha tangente: 12,90 m no início da faixa, subindo em linha reta até 35 m no fim (TAC de 09/12/2026 e Decreto 9.718/2021, art. 54). Fora dela, a altura é limitada pelos recuos, salvo áreas restritas como o centro histórico.',
    noApp: 'A altura mostrada é estimativa: o marco inicial oficial sai do levantamento de cada projeto.',
  },
  {
    termo: 'Pavimentos',
    tema: 'Terreno e lei',
    definicao: 'Número de andares do prédio. Na orla, a linha tangente limita quantos cabem.',
    noApp: 'Pode ser usado como filtro ("Pavimentos, no mínimo").',
  },
  {
    termo: 'Comparáveis',
    nome: 'comps',
    tema: 'Mercado',
    definicao:
      'Imóveis parecidos, anunciados ou vendidos perto do lote, usados para estimar o preço de venda por m². Quanto mais comparáveis, mais confiável a estimativa.',
  },
  {
    termo: 'R$/m² de venda',
    tema: 'Mercado',
    definicao: 'Preço de venda por m² de área privativa na região do lote. Multiplicado pela área privativa, dá o VGV.',
  },
  {
    termo: 'Impostos',
    nome: 'RET',
    tema: 'Custo',
    definicao:
      'Tributos sobre a receita das vendas. O RET (Regime Especial de Tributação) junta IRPJ, CSLL, PIS e Cofins numa alíquota única de 4% sobre a receita, para incorporações com patrimônio de afetação.',
    noApp: 'Premissa de 6% do VGV.',
  },
  {
    termo: 'Comercialização',
    tema: 'Custo',
    definicao: 'Gastos para vender: corretagem e marketing (estande, apartamento decorado, mídia).',
    noApp: 'Premissa de 5% do VGV.',
  },
  {
    termo: 'Custos indiretos',
    tema: 'Custo',
    definicao: 'Projetos, aprovações e legalização, registro da incorporação e administração da obra.',
    noApp: 'Premissa de 5% do VGV.',
  },
  {
    termo: 'Incorporação imobiliária',
    tema: 'Terreno e lei',
    definicao:
      'Atividade de promover a construção de um prédio e vender suas unidades antes ou durante a obra (Lei 4.591/1964). Antes de vender, o incorporador registra a incorporação no cartório de imóveis.',
  },
  {
    termo: 'Patrimônio de afetação',
    tema: 'Terreno e lei',
    definicao:
      'Separa o patrimônio de cada empreendimento do patrimônio da incorporadora (Lei 10.931/2004): protege os compradores e dá direito ao RET.',
  },
  {
    termo: 'Lançamento',
    tema: 'Vendas',
    definicao: 'Início oficial das vendas do empreendimento.',
    noApp: 'No mês 6, com 30% das unidades vendidas no lançamento e o resto em 24 meses, nas premissas padrão.',
  },
  {
    termo: 'Repasse',
    tema: 'Vendas',
    definicao:
      'Quando o banco financia o comprador e paga à incorporadora o saldo da unidade, depois da entrega. Costuma ser a maior entrada de caixa do projeto.',
    noApp: 'Recebimento padrão: sinal de 10%, 20% em parcelas durante a obra e o resto no repasse.',
  },
  {
    termo: 'Habite-se',
    tema: 'Terreno e lei',
    definicao:
      'Documento da prefeitura que atesta que a obra foi concluída conforme o projeto aprovado. Libera a entrega das chaves e o repasse.',
  },
  {
    termo: 'Permuta',
    tema: 'Custo',
    definicao:
      'Pagar o terreno com unidades do próprio empreendimento em vez de dinheiro. Reduz o caixa no início, mas cede parte do VGV ao dono do terreno.',
  },
  {
    termo: 'Distrato',
    tema: 'Vendas',
    definicao:
      'Desistência da compra pelo comprador, com devolução de parte do que pagou (Lei 13.786/2018). Reduz a receita e atrasa o caixa.',
  },
  {
    termo: 'MOIC',
    nome: 'Múltiplo sobre o capital investido',
    tema: 'Retorno',
    definicao: 'Quantas vezes o capital colocado volta: total recebido ÷ capital investido.',
  },
  {
    termo: 'Sensibilidade',
    tema: 'Custo',
    definicao:
      'Quanto o máximo a pagar pelo terreno muda se o custo de obra variar 10% para mais ou para menos.',
  },
  {
    termo: 'Matrícula',
    tema: 'Terreno e lei',
    definicao:
      'Registro do imóvel no cartório, com dono, área, ônus e histórico. A certidão de inteiro teor da matrícula é o primeiro documento a pedir antes de negociar um terreno.',
  },
  {
    termo: 'APP',
    nome: 'Área de Preservação Permanente',
    tema: 'Terreno e lei',
    definicao:
      'Faixa protegida pelo Código Florestal, como margens de rios e mangues, onde não se pode construir.',
    noApp: 'Lotes que cortam APP recebem alerta.',
  },
  {
    termo: 'IPHAEP',
    nome: 'Instituto do Patrimônio Histórico e Artístico do Estado da Paraíba',
    tema: 'Terreno e lei',
    definicao: 'Órgão estadual de patrimônio: impõe restrição de altura e de intervenção nos lotes da sua área de proteção.',
  },
  {
    termo: 'Landbank',
    tema: 'Mercado',
    definicao: 'Carteira de terrenos que a incorporadora guarda para projetos futuros.',
    noApp: 'A aba Landbank reúne os lotes que você salvou.',
  },
  {
    termo: 'IncorpoScore',
    tema: 'App',
    definicao:
      'Nota de 0 a 100 do IncorpoData: média ponderada de rentabilidade, aproveitamento, localização, confiança nos preços e proximidade do mar.',
  },
  {
    termo: 'Proprietário direto',
    tema: 'App',
    definicao:
      'Selo de lote cujo dono se cadastrou e foi verificado: dá para negociar sem intermediário. Não muda a posição no ranking.',
  },
]
