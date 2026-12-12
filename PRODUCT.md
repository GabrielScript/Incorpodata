# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Incorporadoras (developers) in João Pessoa (PB).** Two people per company use it together:
  the director/partner of new business, who asks the question and decides the purchase, and
  the prospecting analyst, who goes deep into the lot sheet and prepares the viability study.
  Mostly on an office computer (confirmed in the 2026-12-12 interview).
- **Landowners** who want to sell to developers: individuals (often heirs, little familiarity
  with development), companies/land subdividers with several lots, and brokers representing an
  owner (with a power of attorney).
- **Gabriel** runs support for every incorporadora and approves their accounts.

## Product Purpose

Hand the incorporadora the land that fits its product, with the numbers ready: describe the lot
in one sentence (or filters), get a top-10 ranked by its own criteria, best first, one at a
time. Success on the first search (all four confirmed): finding a lot it did not know about,
having the viability ready (how much to pay, VGV) without a spreadsheet, talking directly to the
owner, and cutting triage time.

## Positioning

The ranking comes from a viability engine over the whole city's cadastre (22,920 vacant lots),
zoning (LUOS), the orla height rule, sale comps and alerts (built, water, protected areas). The
LLM only reads the request; every number comes from the engine and can be audited.

## Operating Context

Office desktop; the result goes to the purchase committee as the lot sheet, exported to PDF or
Excel. Developers keep a private landbank (pipeline) per browser.

## Capabilities and Constraints

- One account per incorporadora, approved by Gabriel after checking the CNPJ; no shared password
  (retired 2026-12-12). Owners have their own accounts and panel.
- One company never sees another's searches, landbank or premises.
- Owner incentives: free technical sheet of the lot without any price, and the "proprietário
  direto verificado" badge. No ranking boost, no valuation shown to owners, no commission (no
  CRECI: classifieds model).
- The prompt goes to DeepSeek (servers abroad) as masked text, never logged.
- Feedback tab inside the app; lot sheet and landbank exportable to PDF and Excel (.xlsx).

## Brand Commitments

Name IncorpoData ("Incorpo" + "Data"), pt-BR copy. Current look ("institucional sóbrio":
off-white, navy, deep teal, gold thread, Source Serif titles, Inter tabular numbers) kept and
made friendlier; not replaced.

## Evidence on Hand

Real data only: cadastre of 02/10/2026, comps of July/2026, CUB Oct/2026. No customers,
testimonials or case studies exist yet: never fabricate them.

## Product Principles

1. The developer's criteria rank; nobody pays to rise.
2. Every number is traceable to data and premises shown next to it.
3. Answer first, depth on demand: best lot first, full sheet one click away.
4. Each company's business stays private.
