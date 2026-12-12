---
name: IncorpoData
description: Land for João Pessoa's developers, ranked by their own criteria, drawn as an isometric survey plate.
colors:
  forest-field: "#0f2a1f"
  forest-raised: "#163829"
  forest-glow: "#174a33"
  field-ink: "#eef4ec"
  field-muted: "#a9bfb1"
  plot-green-deep: "#1d6a45"
  plot-green-hover: "#15553a"
  plot-green-wash: "#e4f1e8"
  plot-line: "#46b06d"
  survey-gold: "#d8b64a"
  lamp-gold: "#e2c35a"
  gold-ink: "#76590f"
  thread-gold: "#c9a13a"
  sage-ground: "#f1f4f0"
  sheet-white: "#ffffff"
  sheet-tint: "#f8faf7"
  sheet-well: "#e9eee8"
  hairline: "#dde5dd"
  hairline-strong: "#c6d1c7"
  ink: "#13201a"
  muted-ink: "#526058"
  quiet-ink: "#5e6b63"
  saved-green: "#8fe3a8"
  saved-line: "#2f8f4e"
  saved-ink: "#0f3d22"
  owner-violet: "#4f3aa8"
  owner-violet-wash: "#f1edfb"
  danger: "#a61b1b"
  danger-wash: "#fbeeee"
  warn-ink: "#7a4d05"
  warn-wash: "#fdf3e1"
  warn-line: "#ecc98b"
typography:
  display:
    fontFamily: "'Source Serif 4 Variable', 'Source Serif Pro', Georgia, 'Times New Roman', serif"
    fontSize: "clamp(32px, 4.2vw, 48px)"
    fontWeight: 600
    lineHeight: 1.12
    letterSpacing: "-0.015em"
  headline:
    fontFamily: "'Source Serif 4 Variable', 'Source Serif Pro', Georgia, 'Times New Roman', serif"
    fontSize: "clamp(28px, 3.2vw, 42px)"
    fontWeight: 600
    lineHeight: 1.14
  rank-numeral:
    fontFamily: "'Source Serif 4 Variable', 'Source Serif Pro', Georgia, 'Times New Roman', serif"
    fontSize: "44px"
    fontWeight: 600
    lineHeight: 1
  title:
    fontFamily: "'Source Serif 4 Variable', 'Source Serif Pro', Georgia, 'Times New Roman', serif"
    fontSize: "27px"
    fontWeight: 600
    lineHeight: 1.2
  wordmark:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "19px"
    fontWeight: 700
    letterSpacing: "-0.02em"
  prompt:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.5
  lead:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.55
  body:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "'cv11', 'ss01'"
  figure:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "20px"
    fontWeight: 650
    fontFeature: "'cv11', 'ss01', 'tnum'"
  nav:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "13.5px"
    fontWeight: 500
  button:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "13px"
    fontWeight: 600
  caption:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "12.5px"
    fontWeight: 400
  data-label:
    fontFamily: "'Inter Variable', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    letterSpacing: "0.1em"
rounded:
  sm: "7px"
  md: "10px"
  card: "14px"
  prompt: "16px"
  pill: "999px"
spacing:
  hair: "4px"
  xs: "6px"
  sm: "8px"
  md: "14px"
  lg: "24px"
  xl: "28px"
components:
  button-primary:
    backgroundColor: "{colors.plot-green-deep}"
    textColor: "{colors.sheet-white}"
    typography: "{typography.button}"
    rounded: "{rounded.sm}"
    padding: "8px 14px"
  button-primary-hover:
    backgroundColor: "{colors.plot-green-hover}"
  button-ghost:
    backgroundColor: "{colors.sheet-white}"
    textColor: "{colors.ink}"
    typography: "{typography.button}"
    rounded: "{rounded.sm}"
    padding: "8px 14px"
  button-ghost-hover:
    backgroundColor: "{colors.sheet-tint}"
  button-saved:
    backgroundColor: "{colors.saved-green}"
    textColor: "{colors.saved-ink}"
    rounded: "{rounded.sm}"
    padding: "8px 14px"
  prompt-sheet:
    backgroundColor: "{colors.sheet-white}"
    textColor: "{colors.ink}"
    typography: "{typography.prompt}"
    rounded: "{rounded.prompt}"
    padding: "14px 12px 10px 18px"
  prompt-send:
    backgroundColor: "{colors.plot-green-deep}"
    textColor: "{colors.sheet-white}"
    rounded: "{rounded.pill}"
    size: "40px"
  prompt-send-hover:
    backgroundColor: "{colors.plot-green-hover}"
  example-pill:
    textColor: "{colors.field-ink}"
    rounded: "{rounded.pill}"
    padding: "6px 12px"
  filter-chip:
    backgroundColor: "{colors.sheet-tint}"
    textColor: "{colors.muted-ink}"
    rounded: "{rounded.pill}"
    padding: "6px 12px"
  filter-chip-active:
    backgroundColor: "{colors.plot-green-wash}"
    textColor: "{colors.plot-green-hover}"
  top-bar:
    backgroundColor: "{colors.forest-field}"
    textColor: "{colors.field-ink}"
    height: "56px"
    padding: "0 20px"
  nav-tab:
    textColor: "{colors.field-muted}"
    typography: "{typography.nav}"
    padding: "0 13px"
  nav-tab-active:
    textColor: "{colors.field-ink}"
  result-card:
    backgroundColor: "{colors.sheet-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "24px 28px"
  figure-cell:
    backgroundColor: "{colors.sheet-white}"
    typography: "{typography.figure}"
    padding: "12px 14px"
  figure-cell-lead:
    backgroundColor: "{colors.forest-field}"
    textColor: "{colors.lamp-gold}"
  auth-card:
    backgroundColor: "{colors.sheet-white}"
    rounded: "{rounded.card}"
    padding: "4px 26px 26px"
    width: "470px"
---

# Design System: IncorpoData

<!-- Recorded 2026-12-12 from the shipped build (frontend/src/index.css, PlantaIso.tsx, TopBar.tsx,
BuscaView.tsx, ResultadoDeck.tsx, MiniMapa.tsx, Onboarding.tsx, Icone.tsx, formato.ts), refreshed
after the same day's fix batch. The world is "survey plate",
drawn from LOGO.jpeg. PRODUCT.md's "Brand Commitments" line still describes the older
"institucional sóbrio" look (off-white, navy, deep teal); that look is superseded by this world.
PRODUCT.md was not edited. -->

## Overview

**Creative North Star: "The Survey Plate"**

Every screen is drawn from the logo's own plate: an isometric survey of João Pessoa's lots in plot-green and gold line on a forest field. The forest field is the brand's ground (top bar, search home, onboarding pitch, the folded results band, the drawer backdrop), and it carries line art, never pictures: a 12 by 12 grid of rhombus lots with streets between 3-lot blocks, six extruded gold blocks and a gold pin, generated in `PlantaIso.tsx` as SVG. The search is shown surveying that grid; the best lot lands as a surveyed plot on a satellite minimap. The same plate, drawn small in deeper gold, sits under the sign-in card on the sage side.

Working surfaces are paper on a sage table: white sheets on a cool sage ground with green-tinted hairlines, where the numbers live. Source Serif 4 asks the questions and names the lots; Inter, tabular, carries every figure. Plot green is the only action colour. Gold is a surveyor's ink: it draws lines, marks rank, rings focus and rides under the active tab, and on white it only appears as the dark gold-ink.

Motion is the survey itself: lines trace in once, a gold sweep crosses the lots only where the plate is the subject (the search home) and races while a search runs, arrivals ease out exponentially, and the camera settles onto the chosen lot. The build rejects the generic SaaS shell it replaced: navy chrome, cream ground, static white cards.

**Key Characteristics:**
- Forest field ground with 1.6px (mark) and 0.9 to 1.8px (plate) line art in plot green and gold.
- White working sheets on a sage ground, hairlines tinted green.
- One action colour (deep plot green); gold reserved for lines, rank, focus and the active tab.
- Serif for questions, titles and rank; Inter tabular for every number.
- Motion as surveying: trace, sweep, settle. Reduced motion keeps fades and colour only.

## Colors

A forest-and-gold field from the logo, opening onto white sheets on sage, with one green for action.

### Primary
- **Plot Green Deep** (#1d6a45): every action: primary buttons, the round send button, focus outline on sheets, active filter chip border, the reasons icons. 6.6:1 with white text.
- **Plot Green Hover** (#15553a): hover and pressed state of actions, and green text on the wash (active chip, highlighted values on sheets).
- **Plot Green Wash** (#e4f1e8): active chip fill and the soft 4px focus halo around the prompt on sheets.

### Secondary
- **Survey Gold** (#d8b64a): line art only: plate blocks and pin, the target lot fill (32% opacity), the active rank tick, the active auth tab underline.
- **Lamp Gold** (#e2c35a): gold that must read on forest: the "Data" half of the wordmark, the sliding top-bar rule, focus rings on the field (`3px` at 75% alpha around the prompt), the lead figure on a card, step numerals in onboarding, the minimap lot outline, the drawn checkboxes on the map sidebar. 9.4:1 on forest.
- **Gold Ink** (#76590f): gold as text on white or sage: the rank numeral on the result card, sheet section heads, the "Data" half of the wordmark on light pages. 6.0:1 on white.
- **Thread Gold** (#c9a13a): gold line on light ground: the blocks and pin of the onboarding plate on sage, plus the legacy thread on the map shell (brand underline, link underline). Lines only, never text.

### Tertiary
- **Plot Line** (#46b06d): the lots of the plate and the logo mark's ground, at 0.5 stroke opacity at rest; the "seen" ticks on the rank rail. Never text, never fills.
- **Saved Green** (#8fe3a8) with **Saved Line** (#2f8f4e) and **Saved Ink** (#0f3d22): the "No landbank" saved state and the "Incorpo" half of the wordmark on forest (on light pages "Incorpo" is Plot Green Deep).
- **Owner Violet** (#4f3aa8 on #f1edfb): the "proprietário direto" badge, matching owner offers on the map. 7.6:1.
- **Danger** (#a61b1b on #fbeeee) and **Warn** (#7a4d05 on #fdf3e1, line #ecc98b): errors and lot alerts.

### Neutral
- **Forest Field** (#0f2a1f): the brand ground. Top bar, search home, results band, onboarding side, minimap backing, the lead figure cell, the drawer backdrop at 50% alpha.
- **Forest Raised** (#163829) and **Forest Glow** (#174a33): raised controls on the field, and the low radial glow at the foot of the search home and onboarding (`radial-gradient(120% 70% at 50% 108%, #174a33, #0f2a1f 62%)`).
- **Field Ink** (#eef4ec) and **Field Muted** (#a9bfb1): text on forest; muted is 7.7:1.
- **Sage Ground** (#f1f4f0): the page behind working sheets.
- **Sheet White** (#ffffff), **Sheet Tint** (#f8faf7), **Sheet Well** (#e9eee8): sheets, quiet fills, wells.
- **Hairline** (#dde5dd) and **Hairline Strong** (#c6d1c7): borders and grid gaps; the strong one for ghost buttons and inputs.
- **Ink** (#13201a), **Muted Ink** (#526058, 6.6:1), **Quiet Ink** (#5e6b63, 5.6:1): text on sheets.

### Named Rules
**The Surveyor's Ink Rule.** Gold draws; it does not label. Survey Gold and Lamp Gold mark lines, rank, focus and the active tab on forest, Thread Gold draws lines on sage; on a white or sage surface gold text is always Gold Ink (#76590f). Audit test: no #d8b64a, #e2c35a or #c9a13a text sits on a white or sage surface.

**The One Action Rule.** Plot Green Deep is the only fill a person can press. Gold, violet and saved green never fill a primary action.

**The Field and Sheet Rule.** Forest is ground and chrome; white is where work happens. A sheet may sit on the field (the prompt, the auth card); the field never sits inside a sheet except as the lead figure cell and the minimap backing.

## Typography

**Display Font:** Source Serif 4 Variable (fallback Source Serif Pro, Georgia, Times New Roman), weight 600 throughout: questions, lot addresses and rank numerals, set slightly tight.
**Body Font:** Inter Variable (fallback ui-sans-serif, system-ui, Segoe UI, Roboto, Arial) with `cv11` and `ss01` on the body; every figure is `font-variant-numeric: tabular-nums`, because these numbers are read as money and areas side by side.

### Hierarchy
- **Display** (600, clamp(32px, 4.2vw, 48px), 1.12, -0.015em): the question on the search home, field ink on forest, centred.
- **Headline** (600, clamp(28px, 3.2vw, 42px), 1.14, max 21ch): the onboarding pitch on forest.
- **Rank Numeral** (600, 44px, 1): the lot's position on the result card, in Gold Ink; 34px on short screens.
- **Title** (600, 27px, 1.2): the lot address heading the card; 23px on short screens. Deck heads use 20px.
- **Wordmark** (Inter 700, 19px in the top bar, -0.02em): sans like the logo's lettering, always rendered by the shared `Marca` component (mark plus "Incorpo" green, "Data" gold); on light pages "Incorpo" is Plot Green Deep and "Data" is Gold Ink.
- **Prompt** (400, 17px, 1.5): text typed into the prompt sheet; 15px in the compact prompt.
- **Lead** (400, 16px, 1.55, max 560px): lead under the question, field muted on forest.
- **Body** (400, 14px, 1.45): running text, card lists, metadata.
- **Figure** (650, 20px, tabular): values in the card's figure grid; 18px on short screens.
- **Nav** (500, 13.5px; 600 when active): top-bar tabs.
- **Button** (600, 13px; 14px in card actions).
- **Caption** (400, 12.5px): figure labels (`dt`), badges, premises line.
- **Data Label** (600, 10.5 to 11px, 0.1 to 0.12em, uppercase): field keys, table column heads and sheet section heads on the dense map and lot sheet only.

**The Two Voices Rule.** The serif speaks words; Inter speaks numbers. No figure is ever set in the serif except the rank numeral and onboarding step numerals, which are ordinals, not quantities.

**The Cadastre Speaks Plainly Rule.** Cadastre names arrive in capitals ("COQUEIROS, DOS"); they are shown through `nomeRua` and `nomeProprio` (`formato.ts`) as "Dos Coqueiros", particles lower-case, numbers and roman numerals as written. This is display only: stored and exported values stay as the source wrote them.

## Layout

The shell is a 56px forest top bar over one scrolling area (`.app-corpo`); the map area adds its legacy 248px forest sidebar of filters. The search home is a full-viewport forest field: the content column is `min(760px, 100%)` centred, with top padding `clamp(40px, 9vh, 104px)`, and the plate sits at the foot of the field (bottom 2%, height 40%, `width: min(1180px, 124%)`, masked to fade upward). Results fold the field into a band that keeps the compact prompt (max 780px, aligned to a 1152px content measure), with a smaller plate fading in from the right.

The result card is a two-column grid (`minmax(0, 1fr) minmax(0, 1.08fr)`, min height 540px): satellite minimap left, body right with 14px gaps and 24px 28px padding. The figure grid is two columns separated by 1px hairline gaps. The drawer is `min(560px, 100vw)` from the right. Onboarding splits `1.05fr / 1fr`, forest pitch left, auth card (max 470px) right on the sage ground, with a small plate (86% wide, 26% high, bottom 2%) lying under the card.

Spacing rhythm is small and dense: 4, 6, 8, 10, 14, 18, 22, 24, 28px, with 8px between pills, 14px inside cards, 24 to 28px card padding.

Breakpoints are max-width 980, 880, 720, 640 and 560px plus max-height 820px. At 880px both the home plate and the band plate are hidden, so the prompt never sits over line art. At 820px height the card loses its min-height and tightens type and padding. At 640px the top bar tightens to 12px gaps and padding, the nav scrolls sideways inside the bar (`flex: 1 1 auto; min-width: 0`) while the account stays put, and the brand shows the mark alone; the card stacks map over text and its actions stop being sticky so they do not cover the rank and address on arrival. The send button always sits at the right end of the prompt bar (`margin-left: auto`), even when the keyboard hint is hidden.

## Elevation & Depth

Depth is tonal first: forest ground, sage table, white sheet. Shadows are soft, green-tinted and ambient, never offset hard.

**Shadow Vocabulary**
- **shadow-sm** (`0 1px 2px rgba(15,42,31,0.06), 0 1px 1px rgba(15,42,31,0.03)`): buttons, compact prompt.
- **shadow-md** (`0 10px 28px -10px rgba(15,42,31,0.2), 0 2px 4px rgba(15,42,31,0.05)`): result card, prompt on sheets, auth card.
- **sheet-on-field** (`0 26px 60px -24px rgba(0,0,0,0.6), 0 2px 6px rgba(0,0,0,0.18)`): the white prompt resting on the forest field.
- **gold-focus-on-field** (`0 0 0 3px rgba(226,195,90,0.75)` plus sheet-on-field): prompt focus on the field.
- **green-focus-on-sheet** (`0 0 0 4px #e4f1e8` plus shadow-md): prompt focus on sheets.
- **gold-thread** (`inset 0 -1px 0 rgba(226,195,90,0.22)`): the hairline under the top bar and results band.
- **drawer** (`-14px 0 36px rgba(18,24,30,0.2)`): the lot sheet drawer over a 50% forest backdrop.

**The Sheet Lifts, the Field Stays Rule.** Only white sheets cast shadows; the forest field and its line art are flat.

## Shapes

Gently rounded and consistent: 7px on buttons and small controls, 10px on the figure grid and generic cards, 14px on the result card and auth card (the card's clip reveal uses the same 14px), 16px on the home prompt (12px compact), full pills for example pills, filter chips, badges and the round send button. Borders are 1px hairlines. The line art uses round joins and caps. The isometric rhombus (2:1, 56 by 28 units) is the brand's only figurative shape; it appears in the mark, the plate and nowhere as a container.

## Components

### Buttons
Firm, small, green. **Primary** (`.btn`): Plot Green Deep fill and border, white 13px/600 text, 7px radius, 8px 14px padding, shadow-sm; hover Plot Green Hover; disabled 55% opacity, not-allowed cursor. **Ghost** (`.btn.ghost`): white fill, ink text, Hairline Strong border; hover Sheet Tint. **Saved** (`.btn.salvo`): Saved Green fill, Saved Line border, Saved Ink text; its check icon draws in (scale 0.4 and -12deg to rest, 420ms ease-out). Card actions use 10px 16px padding and 14px text, and stick to the bottom of the scrolling card on desktop.

### Prompt (signature)
The product's front door. White sheet, 16px radius, 14px 12px 10px 18px padding, 17px text, a bar below with the filters chip left, a keyboard hint, and the 40px round send button (Plot Green Deep, arrow icon) anchored right. On the field it loses its border and takes sheet-on-field; focus rings it in Lamp Gold. On sheets, focus turns the border green with the wash halo. Send hovers by nudging 2px right and presses to 0.95 scale; while searching it shows a white spinner. Compact variant: 12px radius, 15px text, 34px send, hint hidden.

### Example Pills and Filter Chips
On the field, example pills are 1px Lamp Gold borders at 34% alpha over a 3% white fill, field ink, 6px 12px; hover goes to solid Lamp Gold border, 12% gold fill, white text, 1px lift. The filters chip on sheets is a Sheet Tint pill with a Hairline border and muted text; hover or active turns it Plot Green Wash with a green border.

### Top Bar
Forest, 56px, gold-thread underline. Left: the shared `Marca` (isometric mark with plot-green ground, gold blocks and pin, 1.6px strokes, plus the two-colour Inter 700 wordmark); the mark lifts 1px and scales 1.06 on hover. Tabs are 13.5px field-muted text, field ink and 600 when active, with a single 2px Lamp Gold rule that slides and scales under the active tab (420ms ease-out). Right: company name and a quiet outlined "Sair" button.

### Result Card and Rank Rail
The answer. A 14px white card, minimap left on a forest backing, body right: Gold Ink rank numeral, score pill, owner badge, serif address (street via `nomeRua`), meta line (neighbourhood via `nomeProprio`), the two-column figure grid (the lead cell inverts to forest with a Lamp Gold value), reasons and attention lists, actions. The rank rail above is ten 4px ticks: hairline at rest, Plot Line once seen, Survey Gold and 1.75x taller when current. Cards enter from the side of travel (28px slide plus a 9% clip reveal, 520ms ease-out); body children rise 14px in a 60ms stagger; the price counts up.

### Satellite Minimap
MapLibre on satellite tiles with the lot outlined in Lamp Gold (2.5px line, translucent fill). On arrival the camera eases from zoom 16.3 to 17.6 over 1100ms while the outline fades in (600ms after 450ms) and the fill follows (700ms after 650ms). Cooperative gestures keep page scrolling free.

### The Plate (signature)
`PlantaIso` draws 144 lots, six blocks and a pin. Lots trace in (stroke-dashoffset, 900ms ease-out, staggered 26ms per lot), blocks trace after 450ms, the pin drops 22px at 1.15s, and the target lot fills gold at 1.45s. The idle gold sweep (every 7s) is opt-in through the `varredura` prop (`.com-varredura`) and is used only on the search home, where the plate is the subject; it pauses while the tab is hidden (`.pausada`, `animation-play-state: paused` on `visibilitychange`). The results band and onboarding plates only trace in. While a search runs (`varrendo`), the sweep races every 1.25s and the pin bobs 6px. On sage (onboarding) the plate redraws for the light ground: lots at 1.5 stroke and 0.6 opacity, blocks at 2, blocks and pin in Thread Gold, block backfill in Sage Ground. It is decorative (`aria-hidden`), pointer-transparent and masked to fade into its ground.

### Icons
A small stroke set (`Icone.tsx`): 24-unit grid, 2px round strokes in `currentColor`, decorative unless labelled. Arrows, check, close, filters, download, alert, bookmark, sign-out and the owner seal all come from this set; no Unicode glyph stands in for an icon.

### Map Sidebar Checkboxes
Drawn, not native: 16px boxes with a 1.5px Lamp Gold border and 4px radius on the forest sidebar; hover tints 14% gold; checked fills Lamp Gold with a forest check (the Icone check path); focus rings in Lamp Gold.

### Inputs and Auth
Auth card: 470px white sheet, 14px radius, shadow-md, tabs underlined in Survey Gold when active. Fields stack label over input with 6px gaps; errors use Danger on Danger Wash in a 7px-radius block.

## Do's and Don'ts

### Do:
- **Do** put brand moments on Forest Field (#0f2a1f) with line art in Plot Line (#46b06d) and Survey Gold (#d8b64a), and put work on Sheet White over Sage Ground (#f1f4f0).
- **Do** use Plot Green Deep (#1d6a45) for every pressable action, with Plot Green Hover (#15553a) on hover.
- **Do** set every figure in Inter with tabular numerals; set questions, addresses and rank in Source Serif 4 at weight 600.
- **Do** use Lamp Gold (#e2c35a) for focus and emphasis on forest, and Gold Ink (#76590f) for gold text on white.
- **Do** use the house easings (`cubic-bezier(0.16, 1, 0.3, 1)` for arrivals, `cubic-bezier(0.2, 0.7, 0.2, 1)` for state changes at 150ms) and animate only transforms, opacity, clip-path and SVG strokes.
- **Do** give every motion a reduced-motion path that keeps fades and colour and drops tracing, travel and loops.
- **Do** keep the send button at the right end of the prompt bar and let the top-bar nav scroll inside the bar on phones.
- **Do** render the brand only through the shared `Marca` component, and cadastre names only through `nomeRua` and `nomeProprio`.
- **Do** keep the idle sweep on the search home alone, paused while the tab is hidden; elsewhere the plate traces in once.

### Don't:
- **Don't** bring back the navy chrome, cream ground and static white-card shell this world replaced, or PRODUCT.md's older navy/teal palette.
- **Don't** set Survey Gold, Lamp Gold or Thread Gold as text on white or sage.
- **Don't** fill buttons in gold, violet or saved green; those colours mean rank, owner and saved state.
- **Don't** use raster illustration or stock imagery on the field; the field carries only the SVG line plate and the logo mark.
- **Don't** put shadows on the forest field or its line art, and don't use hard offset shadows anywhere.
- **Don't** use Data Label caps as eyebrows above headings on new surfaces; they label fields, columns and sheet sections only.
- **Don't** let card actions stick over the rank and address on phones: they are static under 640px.
- **Don't** use Unicode glyphs (arrows, crosses, checks, chevrons) as icons; use the `Icone` SVG set.
- **Don't** loop the sweep behind numbers, forms or the results band.
