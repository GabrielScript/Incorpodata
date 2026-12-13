# Prompt-first IncorpoData: search, accounts, owner incentives (design)

Date: 2026-12-12. Asked by Gabriel; autonomous mode (CLAUDE.md), so the calls below marked
**(call)** were made by Claude and logged in DECISOES.md item 29 for review.

## Intent

Today the app opens on a map with every vacant lot of João Pessoa (22,920) and a filter sidebar.
A developer (incorporadora) does not want to browse lots; it wants *the lot that fits its
product*. The new app opens on one centred prompt box ("terreno de 1.000 a 2.000 m² no Bessa,
perto da praia"). Enter returns a top-10 ranked by the developer's own criteria, shown one lot at
a time: the best first, "Próximo" for the second, and so on. The map stays, as the "Explorar" tab.

Also asked: an onboarding page; sign-up for both incorporadoras and landowners with a security
mechanism; incentives for owners to register their land; a top bar with Explorar, Oportunidades,
Landbank and Sobre.

## Goals

1. Prompt (or manual filters) → top-10 in about one second plus one LLM call.
2. Result shown one lot at a time with the numbers that justify its place and a way to the full
   lot sheet (ficha), the landbank and the next lot.
3. Accounts per company (replaces the single shared password as the main door) and owner accounts.
4. Owner incentives that do not hurt the developers who pay for the product.

## Non-goals

- No change to the viability math (VGV, residual, IncorpoScore, cash flow) or to the ficha.
- No e-mail sending, payments or plan enforcement (PLANS_ENFORCED stays as is).
- No deploy to production in this work (code + migrations + runbook only).
- No zoning-by-use filter ("zona residencial") in this version.

## Anti-goals (a failure even if it works)

- The LLM inventing numbers or ranking lots by itself (unauditable, slow, costly).
- One company seeing another's searches, landbank or premises; any "N companies looked at this
  lot" signal ([[incorpodata-multi-incorporadora]]).
- Owners paying for or being boosted in the ranking: the ranking must stay the developer's.
- Telling owners what their land is worth to a developer (anchors asking prices up against the
  paying customers) **(call)**.
- Commission on sales (brokerage needs a CRECI; classifieds model stays).

## Approaches considered

| | How | Trade-off |
|---|---|---|
| A. LLM ranks | Send candidate lots to DeepSeek, ask for a top-10 | Slow (thousands of lots), costly, can invent numbers, not reproducible |
| **B. LLM interprets, engine ranks (chosen)** | DeepSeek turns the prompt into validated JSON criteria; SQL ranks a precomputed score table | One small LLM call; numbers always from the viability engine; works without the LLM (manual filters, rule fallback) |
| C. No LLM, filters only | Form only | Fails the "simple prompt" ask |

B also needs a precomputed table: today `/api/oportunidades` computes each ficha on request and
only scores 120 lots per call.

## Design

### 1. Score table `geo.lote_score`

One row per vacant lot (`TERRITORIAL`) with zoning, no alert (same `_ALERTA_SQL` rule as the
map default and the ranking) and a computable score at the **default premises**. Columns: lot id,
logradouro, bairro, `bairro_chave` (upper, no accents, A-Z0-9), area, zone sigla, projection
area, VGV total, residual total and per floor, land % of VGV, reference R$/m² and its source and
comp count, score total and its four axes, orla distance and max floors, historic centre and
barreira flags, centroid lng/lat, `calculado_em`.

Built by `python -m src.ingest.lote_score` by calling the same `_load_ficha` the API uses, so the
table can never disagree with the ficha. It reads from one database and writes to another
(default: the same), so it can compute on the local copy and write to Neon in one COPY-sized
batch **(call)**: computing lot by lot over Neon's latency would take hours. Rebuild after any
cadastre sync, comps reload or CUB update (runbook in DECISOES).

### 2. Prompt interpretation (`src/busca/`)

- `criterios.py`: Pydantic `Criterios` (bairros, area_min/max, dist_orla_max_m, pavimentos_min,
  vgv_min/max, orcamento_terreno, so_direto, pesos per axis 0–3, `entendi` one-line summary).
  Every field is clamped; bairros are kept only if they match the known list.
- `llm.py`: DeepSeek chat completions, model from env `DEEPSEEK_MODEL`, default
  `deepseek-flash` (the API refuses `deepseek-v4.1-flash-1017`; on 2026-12-12 the account lists
  only `deepseek-flash` and `deepseek-v4-pro`). JSON output mode, temperature 0, 600 max tokens,
  10 s timeout, one retry on empty content. The system prompt is constant per process (rules, JSON
  example, bairro list) so DeepSeek's prefix cache hits (deepseek-cache-economy skill).
- Privacy: only the prompt text is sent: no company, user or IP. Before sending, e-mails, CPF/CNPJ
  and phone numbers are masked. The prompt is never logged. The Sobre page and the terms say the
  text goes to DeepSeek.
- Fallback (`regras.py`): no key, timeout, bad JSON → a rule parser (bairro names, "N a M m²",
  "praia/orla/mar", "R$ N mi", "proprietário direto"). The response says which one ran.
- Manual filters sent with the prompt override what the LLM inferred.

### 3. Ranking (`src/busca/ranking.py`, `POST /api/busca`)

Rank value 0–100 = weighted mean of the axes (rentabilidade, aproveitamento, localizacao,
confianca from IncorpoScore, plus `mar` = 10 at the shore falling linearly to 0 at 3 km) with the
criteria weights. Defaults 3/2/2/1/0; "perto da praia" sets mar=3. Tie-break: residual, lot id.
Hard filters: bairros, area range, orla distance, VGV range, minimum floors (excludes lots whose
known max floors is lower), owner-direct only. `orcamento_terreno` keeps lots whose residual is
between 0.75× and 1.5× the budget, i.e. lots that still close the target margin when bought near
the budget **(call)**.

Each result carries deterministic `motivos` (why it ranks: residual, projection area, orla
distance, verified owner) and `atencao` (few comps, floors capped by the orla, historic centre).
The LLM writes nothing about individual lots.

Rate: 30 searches per account per hour (in memory, per instance).

### 4. Accounts (`src/api/contas.py`)

`app.users` gains `tipo` (incorporadora | proprietario), `status` (pendente | ativo | bloqueado),
empresa, cnpj, telefone, terms version and time, `sessao_versao`, last login.

- Sign-up: incorporadora gives name, company, CNPJ (check digits validated), phone, e-mail,
  password; owner gives name, phone, e-mail, password. Both accept the versioned terms.
- Password: 10–72 bytes, bcrypt (existing `security.py`), not equal to the e-mail.
- **Security mechanism:** incorporadora accounts start `pendente` and only see the app after
  Gabriel approves them (`python -m src.ingest.contas --aprovar ID [--prod]`, after checking the
  CNPJ) **(call)**: it keeps competitors and scrapers out of the data and protects the DeepSeek
  bill, without e-mail infrastructure. Owner accounts are active at once but only reach their own
  panel; their offers still wait for verification as today.
- Session: HttpOnly, Secure, SameSite=Lax cookie with a signed token (account id, type,
  `sessao_versao`), 7 days. Bumping `sessao_versao` or blocking logs the account out; the access
  middleware rechecks the account in the database through a 60 s in-process cache.
- Brute force: 10 failures per IP and 5 per e-mail per 15 min; generic error message.
- The shared password is retired (interview): only accounts open the app; Gabriel is support.
  Gate always on in Cloud Run; locally on with `EXIGE_CONTA=1`.

### 5. Owner incentives (`src/api/painel_proprietario.py`)

- Free technical sheet of the owner's verified lot: zone, max ground coverage, projection area,
  setbacks, height rule. No price, no residual (anti-goal above).
- "Proprietário direto verificado" badge in results and the map, and the existing filter. No
  ranking boost.
- Offers sent while logged in are linked to the account (`oferta_proprietario.conta_id`), so the
  owner follows their status in the panel. The public form at /proprietario stays.

### 6. Frontend

- `main.tsx`: /proprietario (public form) or the session gate. Signed out → onboarding (three
  short steps, then "Sou incorporadora" / "Sou proprietário" / "Já tenho conta"). Pending account →
  "cadastro em análise". Owner → owner panel. Active incorporadora or shared password → app.
- App: top bar (brand = home/search, Explorar, Oportunidades, Landbank, Sobre, account menu). The
  left sidebar goes away; Explorar keeps the map with the filters in its own side panel.
- Home: one centred prompt box, example chips, "Filtros" toggle (bairro, area, perto da praia,
  land budget, owner direct). Enter searches.
- Result: one large card per lot (rank "1 de 10", mini satellite map of the lot, key numbers,
  motivos, atenção, Ver ficha completa (drawer with the existing `LotFichaPanel`), Salvar no
  landbank, Tenho interesse when owner-direct, Anterior/Próximo, keyboard ← →), plus a "ver lista"
  toggle and the "Entendi: …" line with editable criteria chips.
- Sobre: what the app does, method, data sources and dates, privacy (DeepSeek), contact.
- Look: keeps the current tokens (off-white, navy, deep teal, gold thread, Source Serif titles,
  Inter tabular numbers) so the redesign feels like the same product.

### 7. Asked during the build

- Feedback tab: a short form (kind, message, optional page context) stored in
  `app.feedback` with the account id; read by Gabriel with `python -m src.ingest.feedback`.
- Excel export (.xlsx, openpyxl) of the lot sheet (same numbers and premises as the PDF) and of
  the landbank (built in the browser from its local list plus each lot's numbers).

## Left to the builder

Component split, CSS details, the exact example prompts, the score-table builder's batching.
