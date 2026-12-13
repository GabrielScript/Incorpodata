# Land feasibility courses vs IncorpoData (2026-12-12)

Four public YouTube videos on choosing land for real-estate development, read in full from their
auto-generated Portuguese captions (ScrapeCreators transcript endpoint; about 31k words). The
transcripts are not stored in the repo (third-party content); this note keeps only what bears on
the product.

| # | Video | Who | Length |
|---|---|---|---|
| 1 | [ObV1WibAF5c](https://www.youtube.com/watch?v=ObV1WibAF5c) "Como escolher o melhor terreno para construir um empreendimento", Construir para Vender #75 (Oct 2023) | Leo Ribeiro (CP8) with Vitor Crestani (land sourcing, lot developments, SC) | 1:30:50 |
| 2 | [BjAU0leMKMQ](https://www.youtube.com/watch?v=BjAU0leMKMQ) "Como escolher o terreno ideal para construir uma casa e vender" | Leo Ribeiro (CP8) | ~15 min |
| 3 | [GeydQftJ_HY](https://www.youtube.com/watch?v=GeydQftJ_HY) "Descubra como encontramos o terreno ideal para incorporação imobiliária" (Feb 2026) | Capital Concreto (São Paulo) | 19:34 |
| 4 | [DjeD9tk4Rcw](https://www.youtube.com/watch?v=DjeD9tk4Rcw) "Como escolher o terreno ideal para incorporação imobiliária", Construir para Vender #105 (May 2024) | Leo Ribeiro with Gabriel Cervo (CP8 new business) | 57:36 |

## What the courses teach (condensed)

- **"A lot is worth what can be built on it."** Price comes from the building potential
  (coefficient, height, setbacks), never from the house on top or the owner's history (1, 3, 4).
- **Reverse engineering from a target margin.** Fix the net margin you need (CP8 and Crestani use
  25% of VGV; below it they walk away), then derive how much land, in units or cash, the project
  can pay (1, 4). Capital Concreto prices land at 10–20% of VGV (3).
- **Small details swing the number.** A row of houses ("vila") next to the lot caps height at
  28 m in São Paulo's ZEU and cuts a 57 M VGV to 21 M on the same 530 m² lot; lot shape
  (narrow vs wide frontage) changes the result (3). Garages per slab and common-area share decide
  feasibility of a tower (1).
- **Assemblage.** Neighbouring old houses joined into one lot make the good projects; walking the
  street to spot "three lots side by side" is the core of active sourcing (4, 3).
- **Cash vs barter (permuta).** R$ 10 M in future units is worth about R$ 6–7 M in cash today;
  a mixed offer (some cash now, some units) fits older owners; regional barter shares vary from
  10% to 50% of the built area (1, 4). Barter can be split among several buyers who pre-buy units
  at a discount to fund a cash purchase (4).
- **Owner meeting as information, not negotiation.** Show the owner what can be built, the
  market price and what any developer could pay; align expectation ranges first (1).
- **Active, strategic sourcing.** Start from a money goal (e.g. R$ 6 M profit over a 60-month
  cycle → 24 M VGV at 25% → m² of sales → coefficient → lot size and zone), write a "buy box"
  (zone, bairro, lot size, minimum frontage, deal type, margin) and hand it to a few specialist
  brokers; a funnel of 5–20 lots per deal closed; keep a landbank (1, 4).
- **Basic checks before buying (2):** clean title (matrícula with no liens or lawsuits) and
  registering the purchase contract; flat, regular lot; topographic survey; the city's
  feasibility consultation; soil test; no vegetation, springs or streams; sun orientation.
- **Viability lines people forget (1):** cost of money when building with third-party capital,
  and a post-delivery reserve of at least 1% of VGV.
- **Liquidity over margin (1):** product that sells (VSO) keeps cash flow alive.

## Already in IncorpoData

| Course idea | Where in the app |
|---|---|
| Land worth = building potential | LUOS zoning, setbacks, coefficient, orla height (`viability.py`) |
| Reverse engineering from target margin | "Quanto pagar" = residual land value at `margem_alvo` (default 20%, editable 0–60%; the courses use 25%) |
| Land / VGV share | "Terreno / VGV" on the card and the sheet |
| Barter, cancellations, outorga, RET, brokerage, TMA | `FluxoPremissas` in `fluxo.py` (permuta_pct, distratos_pct, outorga, tma_anual) |
| Vegetation, water, APP, protected areas | Lot alerts (cadastre layers + DL land cover) |
| Liquidity | Market VSO (Creci 360°) on the sheet |
| Landbank and funnel | Landbank board, per company |
| Title documents | Certidão dossier in the lot sheet |
| Owner channel | Owner offers with consent ("proprietário direto") |
| Strategic search by criteria | Prompt search ranks by area, bairro, budget, VGV, beach distance |

## Gaps worth considering (ordered by value for effort)

1. **Assemblage ("somar lotes vizinhos").** Pick two or three adjacent lots on the map or the
   sheet and run viability on the union (area, frontage, coefficient, orla height, residual).
   The courses call this the main source of good tower sites; the app evaluates one lot at a
   time. Needs a union-geometry endpoint and a multi-select on the map.
2. **Cash vs barter equivalence on the sheet.** Show the residual three ways: all cash today,
   all barter (units, % of private area), and a mixed offer, using the sheet's own TMA and
   timeline. Turns "Quanto pagar" into an offer the developer can take to the owner.
   Caveat: PRODUCT.md says owners never see a valuation in the app; this stays a developer-only
   export.
3. **Lot shape and frontage.** Compute frontage on the street and a regularity index from the
   lot polygon; warn on narrow or irregular lots ("testada < X m", "lote irregular"). Both
   courses say shape moves the number; the data is already in the cadastre geometry.
4. **Slope alert.** "Terreno plano" is check #3 of the basic list. A slope from a public DEM
   (Copernicus GLO-30 or local survey) per lot would add an alert like the APP ones. Needs a
   data source decision.
5. **Post-delivery reserve and cost of money as explicit premises.** Two lines in the
   premises: assistência técnica (default 1% of VGV, per course 1) and financing cost when the
   developer uses bank or investor money. Today they hide inside "indiretos".
6. **Search from a profit goal.** Let the prompt say "quero R$ 6 milhões de lucro" and turn it
   into a minimum VGV at the account's margin (VGV ≥ lucro ÷ margem), which the ranking already
   supports (`vgv_min`).
7. **Buy box for brokers.** Export the current search criteria as a one-page brief (zone,
   bairros, lot size, minimum frontage, deal type, margin) to send to partner brokers, which is
   how both CP8 and Crestani scale sourcing.
8. **Parking and efficiency premise.** Garages per slab and private/built efficiency (fixed at
   0.80 today) decide tower feasibility; expose them as premises.

## Not to adopt

- **Owner background lookup** (course 1 suggests checking the owner's companies and finances
  before the visit): against the project's LGPD rules and the decision not to pull owner data
  in bulk (memory "proprietários dos lotes"; LotesRurais is off-limits).
- **Sun orientation rule** ("prefer south-facing frontage"): stated for southern Brazil; João
  Pessoa sits at 7°S and the rule does not transfer without an architect's input.
- **Regional barter shares (10–50%)** as defaults: they are anecdotes from SC and RS, not João
  Pessoa data; keep barter as a user premise.
