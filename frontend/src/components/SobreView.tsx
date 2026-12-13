/** "Sobre": what IncorpoData does, how the ranking works, the sources and their dates, privacy
 *  and limits. Keep the dates in step with the data (memory: datas das fontes). */
export function SobreView() {
  return (
    <main className="pagina-leitura sobre" id="conteudo">
      <h1>Sobre o IncorpoData</h1>
      <p className="pagina-lead">
        O IncorpoData ajuda incorporadoras e construtoras a escolher onde construir em João Pessoa:
        você descreve o terreno que procura e recebe os terrenos vagos da cidade em ordem, do que
        melhor atende aos seus critérios ao décimo, com a conta de viabilidade já feita.
      </p>

      <section aria-labelledby="sobre-ranking">
        <h2 id="sobre-ranking">Como o ranking funciona</h2>
        <p>
          Cada terreno vago tem uma nota de 0 a 100, a média ponderada de cinco eixos: rentabilidade (quanto
          sobra para pagar o terreno), aproveitamento (o que o zoneamento deixa construir),
          localização, confiança nos preços de venda e proximidade do mar. Sem outra indicação, os
          pesos são 3, 2, 2, 1 e 0.
        </p>
        <p>
          A sua frase é lida por um modelo de linguagem (DeepSeek), que só a traduz em filtros e
          pesos: bairros, faixa de área, orçamento, distância do mar, o que importa mais. Quem ordena
          os terrenos e faz cada conta é o motor do IncorpoData, sempre do mesmo jeito; a linha
          "Entendi" mostra o que foi lido, para você conferir. Se o DeepSeek não responder, regras
          próprias leem a frase.
        </p>
        <p>
          Proprietários não pagam para aparecer e não sobem no ranking. O selo de proprietário direto
          verificado só indica que dá para negociar sem intermediário.
        </p>
      </section>

      <section aria-labelledby="sobre-fontes">
        <h2 id="sobre-fontes">De onde vêm os dados</h2>
        <dl className="sobre-fontes">
          <div>
            <dt>Lotes e terrenos vagos</dt>
            <dd>Cadastro imobiliário da Prefeitura de João Pessoa, 02/10/2026.</dd>
          </div>
          <div>
            <dt>Zoneamento</dt>
            <dd>Lei de Uso e Ocupação do Solo (LUOS, LC 166/2024): taxa de ocupação, permeabilidade, recuos e usos.</dd>
          </div>
          <div>
            <dt>Altura na orla</dt>
            <dd>Regra da linha tangente (TAC de 09/12/2026 e Decreto 9.718/2021), de 12,90 m no início da faixa a 35 m no fim.</dd>
          </div>
          <div>
            <dt>Preço de venda</dt>
            <dd>Anúncios de imóveis à venda coletados em julho de 2026, comparados por raio ou por bairro.</dd>
          </div>
          <div>
            <dt>Custo de obra</dt>
            <dd>CUB-PB de outubro de 2026, ajustável por você na ficha de cada terreno.</dd>
          </div>
          <div>
            <dt>Velocidade de vendas</dt>
            <dd>VSO de João Pessoa do Índice Creci 360° (setembro de 2026).</dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="sobre-privacidade">
        <h2 id="sobre-privacidade">Privacidade</h2>
        <ul>
          <li>Cada empresa tem a própria conta e vê só as próprias buscas, landbank e premissas.</li>
          <li>
            Landbank e premissas ficam guardados neste navegador, separados por conta. O servidor os usa
            para calcular e exportar, sem guardar.
          </li>
          <li>
            A frase da busca vai ao DeepSeek (servidores fora do Brasil) sem e-mail, CNPJ ou telefone e
            não fica guardada. Quem prefere não enviar pode buscar só pelos filtros.
          </li>
          <li>Dados de proprietários só aparecem com o consentimento deles, depois de verificados.</li>
        </ul>
      </section>

      <section aria-labelledby="sobre-limites">
        <h2 id="sobre-limites">Limites</h2>
        <p>
          VGV, valor residual e fluxo de caixa são preliminares, calculados por premissas que você pode
          mudar na ficha. Não substituem projeto, avaliação nem a consulta de viabilidade na
          prefeitura. Um terreno pode estar vago no cadastro e ocupado hoje: confira a vista de
          satélite e os alertas antes de seguir.
        </p>
      </section>
    </main>
  )
}
