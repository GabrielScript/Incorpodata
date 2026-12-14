# IncorpoData — Inteligência de terrenos de João Pessoa

Base de dados viva da **oferta de solo** de João Pessoa/PB, cruzando cadastro, zoneamento. Cliente-âncora: **construtoras/incorporadoras/Imobiliárias/Corretores**.

## Estratégia (decidida)
- **Cliente-âncora:** construtora.
- **Ordem:** construir o **ativo de dados** primeiro.
- **Moat (núcleo legal e durável):** espinha geo + zoneamento (Filipeia + LUOS).
- **Gatilho de demanda (camada efêmera):** anúncios raspados (preço, "à venda agora", contato sob demanda).

## Os dois layers
1. **Geo/zoneamento (legítimo, baixável):**
   - **Filipeia** — geoportal oficial da PMJP. Download em shapefile/CSV/DWG/PDF.
     - Portal: https://filipeia.joaopessoa.pb.gov.br/
     - Downloads: https://filipeia.joaopessoa.pb.gov.br/files/donwload/
     - SigWEB (viewer): https://filipeia.joaopessoa.pb.gov.br/sigweb/
     - Ficha cadastral/IPTU: https://receita.joaopessoa.pb.gov.br/dsf_jpa_portal/
     - Camadas-chave: **lotes** (geometria, área real), quadras, bairros, logradouros, **zoneamento**.
   - **LUOS — Lei Complementar nº 166/2024** (zoneamento, uso e ocupação do solo).
     - Portal: https://planodiretor.joaopessoa.pb.gov.br/
     - Parâmetros por zona: CA (coef. aproveitamento), TO (taxa ocupação), gabarito, recuos.
     - Anexo II = Mapa de Zoneamento.
2. **Anúncios (efêmero, gatilho de demanda):** ChavesNaMão, VivaReal, ImovelWeb, OLX.

## Cálculo-produto (modelo real de João Pessoa)
A LUOS de JP **não** usa "área × coeficiente de aproveitamento". O que cabe no lote vem de:
- **projeção no térreo** = `TO_máx (Anexo V) × área do lote`
- **área permeável mín** = `TAP_mín × área do lote`
- **altura / nº de pavimentos = ESPACIAL**: faixa de **500m da orla** (Anexo III) + **IPHAEP** (centro histórico) — não é número por zona.
- **usos** dependem da **hierarquia viária** (Anexo IV: local/coletora/arterial/expressa).

## The app today (December 2026)

IncorpoData is a sign-in web app for real-estate developers (incorporadoras) in João Pessoa. A
developer describes the land it wants in one sentence; the app ranks the city's ~19,500 vacant,
zoned lots without alerts and shows the best one first, with what can be built, the potential VGV
and how much to pay for the land. Landowners have their own accounts to offer land directly.

Product truth lives in `PRODUCT.md`, the visual system in `DESIGN.md`, every decision with its
reason in `DECISOES.md`.

### Screens (`frontend/src/`)
- **Onboarding / sign-in** (`Onboarding.tsx`, `AuthForms.tsx`): what the app does in three steps,
  login and sign-up. Sign-up asks who the person is: incorporadora (starts *pendente* until the
  CNPJ is checked) or landowner (active at once, reaches only the owner panel).
- **Buscar** (home, `BuscaView.tsx`): one prompt in the middle of the screen plus optional filters
  (bairros, area, land budget, near the beach, verified direct owner) and development indicators at
  the default premises (VGV range, construction cost, cost ÷ VGV, land ÷ VGV, minimum ROI and IRR,
  maximum payback, minimum floors, only positive NPV; DECISOES 36). The answer is a deck of up to
  10 lots, one at a time (`ResultadoDeck.tsx`): satellite view of the lot, rank, score, "Quanto
  pagar" (residual land value), VGV, land / VGV, ground-floor footprint, IRR, ROI, NPV and payback,
  why it ranked and what needs attention; ← → move through the ten; "Ver em lista" shows them all.
- **Glossário** (`GlossarioView.tsx`, terms in `glossario.ts`): the development terms used in the
  app, most important first, with what each means in IncorpoData and a search box.
- **Explorar**: map of the vacant lots (MapLibre, vector tiles) with filters; "Ocultar lotes com
  alerta" and "Só proprietário direto" start unchecked.
- **Oportunidades**: top of a bairro by residual land value.
- **Lot sheet** (drawer or side panel, `LotFichaPanel.tsx`): cadastre, LUOS zoning, setbacks, orla
  height (tangent line, TAC 09/12/2026), VGV with the Q1–Q3 range, residual land value, cost reading
  (construction cost ÷ VGV, break-even price, ±10% cost), monthly cash flow (IRR, NPV, peak exposure,
  payback, MOIC), market VSO, alerts, certidão dossier, verified owner offer, the developer's own
  premises (cost, margin, efficiency), save to landbank, PDF and Excel.
- **Somar lotes vizinhos** (in the sheet, `SomarVizinhos.tsx`): pick up to 3 touching lots of the
  same LUOS zone and see the joined site: summed area and footprint, the orla height of the lot
  nearest the sea, "quanto pagar" for the set, separated × joined, and each owner's share (split by
  land area, with the lot's inscrição).
- **Landbank**: kanban by stage (triagem → análise → opção → due diligence → adquirido/descartado),
  notes, Excel export. Kept in the browser, per account (never sent to the server to be stored).
- **Feedback** and **Sobre** (method, sources with dates, privacy, limits).
- **Owner panel** (`PainelProprietario.tsx`) and the public form at `/proprietario`: an owner
  offers a lot with consent; it shows in the app as "proprietário direto verificado" after the
  check. Owners get the lot's technical sheet without any price.

### API (`src/api/`)
Everything under `/api` sits behind the account gate (`access.py`, `contas.py`) except account
routes, the owner panel, feedback and the public owner form, which check the session themselves.
The gate is always on in Cloud Run; locally it is on only with `EXIGE_CONTA=1`.

| Route | What it does |
|---|---|
| `POST /api/contas/registro` · `entrar` · `sair` · `GET eu` | Accounts: bcrypt, session in an HttpOnly cookie (JWT), brute-force brakes, generic errors. |
| `POST /api/busca` · `GET /api/busca/bairros` | Prompt search: DeepSeek turns the sentence into validated criteria (rule parser as fallback); SQL ranks `geo.lote_score`. The prompt is masked and never logged. |
| `GET /api/lots` · `GET /api/tiles/lotes/{z}/{x}/{y}.pbf` · `GET /api/bairros` | Map: GeoJSON list and vector tiles of the vacant lots, filters `bairro`, `area_min/max`, `sem_alerta`, `so_direto`. |
| `GET /api/lots/{id}` · `POST /api/lots/{id}/ficha` | Lot sheet at default or user premises (premises in the body, never in the URL). |
| `POST /api/lots/{id}/pdf` · `POST /api/lots/{id}/xlsx` | Sheet as PDF (ReportLab) or Excel (with the monthly cash flow). |
| `GET /api/lots/{id}/vizinhos` · `POST /api/lots/conjunto` | Touching lots; viability of 2–4 adjacent lots of one zone as one site, with each owner's share. |
| `GET /api/oportunidades` | Top of a bairro by residual value. |
| `POST /api/landbank/xlsx` | Landbank export (the list comes from the browser). |
| `POST /api/proprietarios/ofertas` · `GET /api/painel-proprietario` | Owner offers (public, with consent) and the owner's own panel. |
| `POST /api/feedback` | Messages from signed-in accounts. |

Core calculations are pure and tested: `viability.py` (envelope, orla height, VGV, residual),
`fluxo.py` (cash flow), `busca/` (criteria, rules, ranking).

### Data (PostgreSQL + PostGIS, SRID 31985)
- `geo.lotes` (Filipeia cadastre, 02/10/2026), `geo.lote_zona` (LUOS footprint), `geo.lote_restricao`
  (orla, IPHAEP, barreira), `geo.lote_alerta` (built-up, water, river, APP, protected area),
  `geo.lote_cobertura_dl` (deep-learning land cover), `geo.lote_score` (prompt search ranking,
  rebuilt with `python -m src.ingest.lote_score`).
- `market.comps` (apartment sales comps, July 2026), `market.oferta_proprietario` (owner offers).
- `app.users` (accounts), `app.feedback`.
- Schema changes are SQL files in `sql/migrations/` (`*.up.sql` / `*.down.sql`), applied to the
  database **before** deploying the code that reads them.

## Stack
- **Data / ingest:** Python 3.12, geopandas, Playwright (light scraping), PyTorch (land-cover model, offline).
- **Database:** PostgreSQL + PostGIS (Docker locally; Neon in production).
- **API:** FastAPI, SQLAlchemy 2.0 (< 2.1), passlib/bcrypt, python-jose, ReportLab, openpyxl; DeepSeek
  (`deepseek-flash`) for reading the prompt.
- **Frontend:** Vite + React 18 + TypeScript + MapLibre GL JS; fonts Inter and Source Serif 4.

## Production
- Cloud Run (project `incorpodata-app`, region `southamerica-east1`, service `incorpodata`) with the
  built frontend served by the API; database on Neon.
- Live revision on 2026-12-12: `incorpodata-00078-gul` (main `5438362`, before the prompt search and
  accounts). The new version is committed and waiting for its deploy (runbook in `DECISOES.md` item 29
  and `deploy/prep_neon_20261212.py`).
- Deploy: new tables and columns in Neon first, then `gcloud run deploy --source <clean copy>
  --no-traffic --tag candidato`, test the candidate URL, then `update-traffic --to-latest`. Env changes
  only with `--update-env-vars` (never `--set-env-vars`). Secrets (`DATABASE_URL`, `JWT_SECRET`,
  `DEEPSEEK_API_KEY`) live only in the Cloud Run env.
- Account support: `python -m src.ingest.contas --listar | --aprovar ID | --bloquear ID |
  --nova-senha ID` (add `--prod` for Neon). Feedback: `python -m src.ingest.feedback`.

## How to run (local)
One command on Windows, from the repo root:
```powershell
.\abrir_local.ps1              # database (docker), API on :8000 and site on :5173, opens the browser
.\abrir_local.ps1 -Aprovar     # list accounts and approve one
.\abrir_local.ps1 -NovaSenha 3 # set a password for account #3
.\abrir_local.ps1 -Parar       # stop everything
```
It reads `DATABASE_URL` and `DEEPSEEK_API_KEY` from `.env` (the API does not read `.env` by itself)
and refuses to start if the database is not local. The local database is a copy of production
(`python -m src.db.copia_local`).

By hand:
```bash
docker compose up -d                       # PostGIS on 127.0.0.1:5432
pip install -r requirements.txt
uvicorn src.api.main:app --reload          # http://localhost:8000/docs (export DEEPSEEK_API_KEY first)
cd frontend && npm install && npm run dev  # http://localhost:5173 (proxies /api to :8000)
```
Tests: `python -m pytest` (database tests need `INCORPODATA_DB_TESTS=1` and the local copy; they
delete accounts under `@exemplo-teste.com.br`).

## Atualizar o cadastro de lotes (Filipeia)

Sem trocar ids (links e landbank seguem valendo):
baixe o `Lotes.zip` novo no portal (manual: o portal bloqueia robôs) e rode
```bash
python -m src.ingest.sync_lotes --zip data/raw/Lotes.zip            # simula: diff + relatório em data/sync/
python -m src.ingest.sync_lotes --zip data/raw/Lotes.zip --aplicar  # grava numa transação; zona/altura só dos lotes tocados
```
Travas barram base que encolhe (±5%), perde >2% dos lotes ou tem fração de vagos implausível
(`--forcar` ignora). `--wfs` lê o GeoServer público, mas em 09/2026 ele era um recorte **mais
velho** que o portal (faltavam ~9 mil lotes reais) e a trava bloqueia. Histórico em `geo.cadastro_sync`.

Depois de atualizar o cadastro, recalcule os **alertas dos vagos** (construção, água ou rio no
lote, medidos contra EDIFICACOES / MassasDagua / Rios do Filipeia). Lote com alerta sai âmbar
no mapa, com o motivo na ficha, e não entra no ranking de Oportunidades:
```bash
python -m src.ingest.alertas_lotes --simular   # distribuição, sem gravar
python -m src.ingest.alertas_lotes             # refaz geo.lote_alerta (~1 min)
```
A API faz join em `geo.lote_alerta`: a tabela precisa existir antes do deploy do código.

**Demo — camada "à venda":** popula uma amostra de anúncios de *exemplo* (não são comps
reais) casados a lotes de Bancários, para o app mostrar preço + "cabe Y" no térreo:
```bash
docker exec -i terraiq-postgis psql -U terraiq < sql/seed_demo_anuncios.sql
# remover:  docker exec terraiq-postgis psql -U terraiq -c "DELETE FROM market.anuncios WHERE fonte='exemplo';"
```
