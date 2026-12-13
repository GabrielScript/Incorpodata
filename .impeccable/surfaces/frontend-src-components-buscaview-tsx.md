---
version: 1
slug: "frontend-src-components-buscaview-tsx"
primary_target: "frontend/src/components/BuscaView.tsx"
related_targets: ["frontend/src/components/ResultadoDeck.tsx","frontend/src/components/Onboarding.tsx","frontend/src/components/TopBar.tsx"]
---

# Surface brief: prompt-first app (search home, result deck, onboarding, top bar, Sobre/Feedback, owner panel)

- Mode: Operate (home first viewport carries the brand; results, sheet and tabs are task surfaces).
- Audience: incorporadora director + prospecting analyst on an office desktop, daylight; owners on the panel.
- Job: describe the land, get the best lot first with numbers ready, step through ten, save, take the sheet to committee.
- Constraints: pt-BR copy and product facts unchanged; Source Serif 4 titles + Inter tabular numbers kept;
  AA contrast; reduced-motion path; MapLibre minimaps; no new dependencies.
- Brand source: LOGO.jpeg (forest-green field, green + gold isometric line drawing of a lot grid, buildings, pin).
- Open decisions: none (Gabriel 2026-12-12: "design mais bonito, com movimentos, profissional; está estático e genérico").

## Direction contract

THESIS: Every screen is drawn from the logo's own plate: an isometric survey of João Pessoa's lots in gold and
green line on a forest field. The search is shown surveying the grid and the best lot lands as a surveyed plot.
It refuses the generic SaaS shell this app had become: navy chrome, cream ground, static white cards.

OWN-WORLD: Forest field #0f2a1f (top bar, search home, onboarding, pending, drawer backdrop) carrying 1.25px
line-art in gold #d8b64a and plot green #46b06d; working sheets white on a cool sage ground #f1f4f0 with hairlines
tinted green #dde5dd; actions in deep plot green #1d6a45; gold reserved for lines, rank, focus and the active tab;
Source Serif 4 for questions and titles, Inter tabular for every number.

STORY: The analyst lands on the forest field where the city's grid draws itself, types the land they want, sees the
grid being surveyed while DeepSeek and the engine work, then the first lot arrives: the satellite camera settles on
it, its outline traces in, the price counts up. They step 1 to 10 along the gold rail, save, open the sheet.

FIRST VIEWPORT: Top bar on forest; below it the whole viewport is forest field. Lower 60% holds the isometric lot
grid (gold and green lines, three extruded blocks and a pin, as in the logo) drawing in once, then a slow gold survey
sweep. Centred above it: the serif question in light ink at 44px, the lead in sage, the white prompt sheet 760px wide
with the green round send button at its right end (the primary action), gold-outlined example pills under it.

FORM: seed: none (pinned) layout: "uma caixa de prompt centralizado no meio da tela e encima no topo vai ter as áreas de
explorar o mapa com todos os terrenos disponíveis, o de oportunidades, o landbank e o sobre"; world: "Aqui está a Logo
do app: c:\IncorpoData\LOGO.jpeg" (the logo's forest field, green lot grid and gold line art pin the world).

FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

## Motion thesis

- Focal: the survey. Home grid traces in (stroke-dashoffset, 900 ms, staggered under 600 ms total), then a gold
  sweep crosses the cells every few seconds (home only: the result band and onboarding plates only trace in); while searching, cells light in a fast scan; when the first result
  lands, the minimap camera eases onto the lot (zoom 16.3 to 17.6) as the outline fades in and the price counts up.
- Continuity: the gold tab indicator slides between tabs; deck cards enter from the side of travel with a clip
  reveal; the drawer slides from the right; the rank rail fills.
- Feedback: send button press, save turns into "No landbank" with a check that draws, filter chips.
- Budget: SVG strokes and CSS transforms only; the sweep loop pauses when the home is hidden or the tab is in the
  background; prefers-reduced-motion keeps fades and colour, drops travel, tracing and loops.
