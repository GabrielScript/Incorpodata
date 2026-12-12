# Prompt-first IncorpoData Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Open the app on a prompt box that returns a top-10 of lots ranked by the developer's criteria, shown one at a time, with company/owner accounts and owner incentives.

**Architecture:** DeepSeek turns the prompt into validated JSON criteria; SQL ranks a precomputed `geo.lote_score` table built with the API's own `_load_ficha`. Accounts extend `app.users` with a session cookie checked by the existing access middleware. React frontend swaps the sidebar for a top bar.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (psycopg2), PostGIS, pytest; React 18 + Vite + TypeScript + MapLibre; DeepSeek chat completions over `requests`.

**Spec:** docs/superpowers/specs/2026-12-12-busca-por-prompt-design.md

## Global Constraints

- Project text (code, comments, identifiers, docs) in US English; UI copy in pt-BR.
- Python code follows the python-patterns, python-design-patterns and backend-patterns skills.
- SQLAlchemy < 2.1; bcrypt < 4.1 (passlib); passwords 10–72 bytes.
- DeepSeek: env `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` default `deepseek-flash`, JSON output, temperature 0, max_tokens 600, timeout 10 s, one retry on blank content; constant system prompt.
- Never log the prompt; mask e-mails, CPF/CNPJ, phones before sending.
- Searches: 30 per account per hour. Login brake: 10 failures/IP and 5/e-mail per 15 min.
- Session cookie `incorpodata_sessao`, HttpOnly, SameSite=Lax, Secure on https, 7 days.
- Land budget keeps residual in [0.75×, 1.5×] budget. `mar` axis: 10 at 0 m → 0 at 3,000 m.
- Default weights rentabilidade 3, aproveitamento 2, localizacao 2, confianca 1, mar 0.
- No commits (Gabriel commits), no deploy.

## Review Focus

- Blank prompt and no filters → 422 "Descreva o terreno ou use os filtros" (test in Task 4).
- LLM returns an unknown bairro, negative or swapped area range → dropped/clamped, never a SQL error (Task 2).
- No lot matches → `resultados: []`, `total: 0`, UI shows how to relax the search (Tasks 4, 8).
- A pending or blocked account calling `/api/lots` or `/api/busca` → 401, not data (Task 5).
- Prompt containing an e-mail or CPF → masked in the text sent to DeepSeek (Task 3).

---

### Task 1: Migrations and score-table builder

**Files:**
- Create: `sql/migrations/20261212_lote_score.up.sql`, `.down.sql`
- Create: `sql/migrations/20261212_contas.up.sql`, `.down.sql` (app.users columns, `oferta_proprietario.conta_id`, `market.interesse_lote`)
- Create: `src/ingest/lote_score.py`
- Test: `tests/test_lote_score.py`

**Interfaces:**
- Produces: `chave_bairro(nome: str | None) -> str` (upper, no accents, A-Z0-9) in `src/busca/texto.py`; `linha_score(ficha: LotFicha) -> dict | None`; `construir(origem: Engine, destino: Engine) -> int` (rows written); CLI `python -m src.ingest.lote_score [--destino-prod]`.

- [ ] Test `linha_score` returns None when `ficha.score` is None and the expected keys/values for a fake ficha; `chave_bairro("Jardim Oceânia") == "JARDIMOCEANIA"`.
- [ ] Implement; `construir` selects candidates with the oportunidades SQL (no LIMIT), calls `_load_ficha`, writes in batches of 500 inside one transaction (DELETE + INSERT).
- [ ] DB test (skips without local copy): build on `incorpodata_prod` copy, row count > 1000.

### Task 2: Criteria model and rule parser

**Files:** Create `src/busca/__init__.py`, `src/busca/texto.py`, `src/busca/criterios.py`, `src/busca/regras.py`; Test `tests/test_busca_criterios.py`

**Interfaces:**
- Produces: `class Pesos(BaseModel)` (rentabilidade, aproveitamento, localizacao, confianca, mar: int 0–3); `class Criterios(BaseModel)` (bairros: list[str], area_min/area_max/dist_orla_max_m/vgv_min/vgv_max/orcamento_terreno: float | None, pavimentos_min: int | None, so_direto: bool, pesos: Pesos, entendi: str); `Criterios.saneado(bairros_validos: Sequence[str]) -> Criterios`; `mesclar(base: Criterios, manual: CriteriosManuais) -> Criterios`; `criterios_por_regras(texto: str, bairros: Sequence[str]) -> Criterios`.

- [ ] Tests: "terreno de 1.000 a 2.000 m² no Bessa perto da praia" → bairros ["BESSA"-matched name], area 1000–2000, dist_orla_max_m 1000, pesos.mar 3; "até R$ 3 mi" → orcamento 3_000_000; swapped area range is swapped back; unknown bairro dropped; pesos clamped to 0–3; all-zero weights fall back to defaults.

### Task 3: DeepSeek interpreter

**Files:** Create `src/busca/llm.py`; Test `tests/test_busca_llm.py`

**Interfaces:**
- Produces: `mascarar(texto: str) -> str`; `system_prompt(bairros: Sequence[str]) -> str`; `interpretar(texto: str, bairros: Sequence[str], *, post=requests.post) -> tuple[Criterios, str]` (source "deepseek" or "regras").

- [ ] Tests (fake `post`): valid JSON → source deepseek; blank content twice → regras; timeout → regras; no key → regras without calling post; masked e-mail/CPF/phone in the payload; system prompt identical across two calls.

### Task 4: Ranking and `/api/busca`

**Files:** Create `src/busca/ranking.py`, `src/api/busca.py`; Modify `src/api/main.py`; Test `tests/test_busca_api.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces: `POST /api/busca` body `{prompt?: str (≤500), filtros?: CriteriosManuais, limite?: 1–20 (10)}` → `ResultadoBusca {entendi, fonte, criterios, total, resultados: LoteRanqueado[]}`; `LoteRanqueado {posicao, lote_id, logradouro, bairro, area_m2, sigla, area_projecao_m2, vgv_total, residual_total, terreno_pct_vgv, dist_orla_m, pavimentos_max, nota, eixos, direto, oferta_id, centroid, motivos, atencao}`; `GET /api/busca/bairros`.

- [ ] Tests on the local copy (skip otherwise): prompt with bairro returns only that bairro, ordered by nota desc; mar weight puts closer-to-shore first; blank prompt and no filters → 422; zero matches → total 0; 31st search in an hour → 429.

### Task 5: Accounts and session

**Files:** Create `src/api/contas.py`, `src/ingest/contas.py`; Modify `src/api/access.py`, `src/api/main.py`, `src/api/security.py`; Test `tests/test_contas.py`

**Interfaces:**
- Produces: `POST /api/contas/registro`, `POST /api/contas/entrar`, `POST /api/contas/sair`, `GET /api/contas/eu` → `{tipo, status, nome, empresa, convidado}`; `conta_da_sessao(request) -> ContaSessao | None`; dependency `exige_incorporadora`, `exige_proprietario`; `cnpj_valido(cnpj: str) -> bool`.

- [ ] Tests: CNPJ check digits; registro incorporadora → pendente, can call /eu, gets 401 on /api/lots; aprovar → 200 on /api/lots; owner → 401 on /api/lots; wrong password ×5 same e-mail → 429; bumping sessao_versao invalidates cookie; shared-password cookie still opens /api/lots.

### Task 6: Owner panel and interest

**Files:** Create `src/api/painel_proprietario.py`; Modify `src/api/proprietarios.py` (attach `conta_id` when logged in); Test `tests/test_painel_proprietario.py`

**Interfaces:**
- Produces: `GET /api/painel-proprietario` → `{ofertas: [{id, status, endereco, lote_id, ficha_tecnica|null, interesses: [{empresa, criado_em}]}]}`; `POST /api/busca/interesse {oferta_id}` (incorporadora, idempotent).

- [ ] Tests: offer sent logged in is listed; another owner does not see it; ficha técnica has zone fields and no price keys; interest shows company name; repeated interest is one row.

### Task 7: Frontend shell, onboarding, auth

**Files:** Modify `frontend/src/main.tsx`, `frontend/src/api/client.ts`, `frontend/src/api/types.ts`; Create `components/SessionGate.tsx`, `Onboarding.tsx`, `AuthForms.tsx`, `CadastroPendente.tsx`, `PainelProprietario.tsx`; remove `AccessGate.tsx` usage (keep shared password as a link).

### Task 8: Frontend app: top bar, search, results

**Files:** Modify `frontend/src/App.tsx`, `frontend/src/index.css`; Create `components/TopBar.tsx`, `BuscaHome.tsx`, `ResultadoBusca.tsx`, `MiniMapa.tsx`, `ExplorarView.tsx`, `SobreView.tsx`, `FichaDrawer.tsx`.

- [ ] `npm run build` passes (tsc strict).

### Task 9: End-to-end check

- [ ] Run API on the local copy + `npm run dev`; Playwright: onboarding → register incorporadora → pending → approve via CLI → search prompt → card 1 → Próximo → ficha drawer → save to landbank → Explorar map → Sobre; owner sign-up → panel → offer.
- [ ] Full pytest suite green; graphify update; DECISOES runbook lines.
