import { useState } from 'react'
import { CadastroForm, EntrarForm } from './AuthForms'
import { Icone } from './Icone'
import { Marca, PlantaIso } from './PlantaIso'
import type { TipoConta } from '../api/types'

const JA_ENTROU_KEY = 'incorpodata:ja-entrou'

type Aba = 'entrar' | 'criar'

/**
 * First screen without a session: what IncorpoData does, in three steps, next to the login and
 * sign-up card. Sign-up first asks who the person is (developer or landowner).
 */
export function Onboarding() {
  const [aba, setAba] = useState<Aba>(() => (localStorage.getItem(JA_ENTROU_KEY) ? 'entrar' : 'criar'))
  const [tipo, setTipo] = useState<TipoConta | null>(null)
  const lembra = () => {
    try {
      localStorage.setItem(JA_ENTROU_KEY, '1')
    } catch {
      /* storage blocked */
    }
  }

  return (
    <div className="onb">
      <section className="onb-lado" aria-labelledby="onb-titulo">
        <p className="onb-marca">
          <Marca tamanho={30} />
        </p>
        <h1 id="onb-titulo">Diga que terreno você procura. O IncorpoData mostra o melhor primeiro.</h1>
        <p className="onb-lead">
          Mais de 19 mil terrenos vagos de João Pessoa com zoneamento, altura da orla e a conta de
          viabilidade já feitos. Você descreve o lote em uma frase; o ranking segue os seus critérios.
        </p>
        <ol className="onb-passos">
          <li>
            <strong>Descreva</strong>
            <span>Área, bairro, orçamento, perto da praia. Em português, do jeito que você falaria.</span>
          </li>
          <li>
            <strong>Compare um por um</strong>
            <span>Do 1º ao 10º, com quanto pagar, o VGV e o que pede atenção em cada terreno.</span>
          </li>
          <li>
            <strong>Leve ao comitê</strong>
            <span>Ficha completa em PDF ou Excel, com as suas premissas de custo e margem.</span>
          </li>
        </ol>
        <p className="onb-dono">
          <Icone nome="selo" tamanho={20} />
          <span>
            Tem um terreno? Cadastre de graça, receba a ficha técnica do que a lei deixa construir e o
            selo de proprietário verificado. Sem comissão.
          </span>
        </p>
      </section>

      <main className="onb-auth">
        {/* The plate lies on the sheet side, under the card, clear of the pitch text. */}
        <PlantaIso className="onb-planta" />
        <div className="auth-card">
          <div className="auth-abas" role="tablist" aria-label="Acesso">
            <button
              type="button"
              role="tab"
              id="aba-entrar"
              aria-selected={aba === 'entrar'}
              aria-controls="painel-auth"
              className={aba === 'entrar' ? 'on' : ''}
              onClick={() => setAba('entrar')}
            >
              Entrar
            </button>
            <button
              type="button"
              role="tab"
              id="aba-criar"
              aria-selected={aba === 'criar'}
              aria-controls="painel-auth"
              className={aba === 'criar' ? 'on' : ''}
              onClick={() => setAba('criar')}
            >
              Criar conta
            </button>
          </div>
          <div id="painel-auth" role="tabpanel" aria-labelledby={aba === 'entrar' ? 'aba-entrar' : 'aba-criar'}>
            {aba === 'entrar' ? (
              <EntrarForm onEntrou={lembra} />
            ) : tipo == null ? (
              <EscolheTipo onEscolhe={setTipo} />
            ) : (
              <CadastroForm tipo={tipo} onTrocarTipo={() => setTipo(null)} onCriou={lembra} />
            )}
          </div>
        </div>
        <p className="auth-rodape">
          Só quer oferecer um terreno, sem criar conta? <a href="/proprietario">Use o formulário rápido</a>.
        </p>
      </main>
    </div>
  )
}

function EscolheTipo({ onEscolhe }: { onEscolhe: (t: TipoConta) => void }) {
  return (
    <fieldset className="auth-tipo">
      <legend>Quem é você?</legend>
      <button type="button" onClick={() => onEscolhe('incorporadora')}>
        <strong>Sou incorporadora ou construtora</strong>
        <span>Busque e compare terrenos. A conta é liberada depois que conferimos o CNPJ.</span>
      </button>
      <button type="button" onClick={() => onEscolhe('proprietario')}>
        <strong>Tenho um terreno para vender</strong>
        <span>Cadastre o terreno e acompanhe a verificação. Grátis e sem comissão.</span>
      </button>
    </fieldset>
  )
}
