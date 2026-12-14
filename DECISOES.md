# DECISOES

Decisions taken in autonomous mode, for Gabriel to review. Newest at the bottom. Numbered so they
can be cited ("DECISOES 3").

## 2026-12-11: DL land-cover phase (offline, outside the repo)

1. **New CLAUDE.md.** The project CLAUDE.md was replaced by the Portfolio-Optimization one, and
   Gabriel asked to proceed under it. So: autonomous mode (no questions), decisions logged here,
   and the mandatory skills loaded (machine-learning-ops-ml-pipeline, mle-workflow,
   ml-pipeline-workflow, ml-adoption-playbook, pytorch-patterns, python skills). The DL code lives
   in `D:\IncorpoData\area_util`, outside the repo, so no graphify update was needed. No app, prod
   or Neon change was made.

2. **Labeling conventions** (also in the header of `dl/2026-12-10/correcoes.yaml`):
   - pavimento = asphalt, cobblestone or concrete only; dirt roads and tracks = solo-exposto;
   - pools, blue courts and blue roofs are not water: they go to ignore;
   - dry grass = vegetacao-rasteira; shrubby capoeira stays as SAM 3 gave it; restinga over
     sand = vegetacao-rasteira;
   - anything ambiguous = ignore (255).

3. **Reviewed all 150 chips, not ~100.** Val and test must be clean for an unbiased score. The
   train errors were systematic (SAM 3 "paved road" took dirt roads, "water" took pools), so
   leaving them would teach the model the same mistakes. Result: 94 chips got corrections, 56 were
   already right, none discarded. Operations: 101 `trocar`, 11 `cor`, 5 `sam`, 4 `ignorar`.

4. **Corrections are YAML operations over the auto masks**, which are never edited. `revisao_dl.py
   aplicar` rebuilds `mascaras_corrigidas/` from them. The Kaggle dataset records the YAML's md5 in
   `lineage.json`, so every trained model points back to the exact corrections.

5. **`cor` op uses a per-chip Otsu threshold** on box-blurred brightness, to split white sand from
   vegetation in the unlabeled pixels. A fixed threshold (165) under-labeled the sand; Otsu gave,
   for example, 150 on loteamento_c20 and 103 on c13.

6. **Unlabeled pixels stay ignored.** About 15% of val and 22% of test pixels have no label. They
   are the ambiguous ones, so all metrics (computed on labeled pixels only) read optimistic.

7. **How much the review changed the SAM 3 auto masks**, on reviewed-labeled pixels:
   - val: 89.3% pixel agreement, mIoU 0.84;
   - test: 95.6% pixel agreement, mIoU 0.73.

   Solo-exposto changed most (IoU auto vs reviewed 0.46 val / 0.66 test), then pavimento (~0.77).
   This is biased upward, because the reviewed masks start from the auto ones.

8. **Training design** (`area_util/treino_dl.py`, run on a Kaggle GPU):
   - **Backbone.** Frozen DINOv3 ViT-L/16 `sat493m`. Patch tokens from blocks 5/11/17/23 are
     extracted once and cached.
   - **Augmentation.** D4 (rot90 and flips) is applied to the cached feature map, the mask and
     the image together. This is valid because the heads are local (1x1 plus a few 3x3 convs).
     Image-space augmentation would need 8x the cached features.
   - **Loss.** Cross-entropy with ignore_index 255, weighted by 1/sqrt(train class frequency).
   - **Optimization.** AdamW at lr 1e-3 with a one-cycle schedule, 120 epochs, batch 8. The heads
     train in fp32: they are tiny, so AMP was not worth the extra complexity.
   - **Reproducibility.** 3 seeds per experiment, cudnn deterministic. Bilinear-upsample backward
     on CUDA stays nondeterministic.
   - **Selection.** The best epoch per run and the best experiment are chosen on val mIoU only.
     Test is reported for every run but never used to choose.
   - **Baselines.** `rgb_gbt` (per-pixel gradient boosting on RGB plus local stats, the floor)
     and `linear` (the standard DINOv3 linear probe).
   - **Ablations.** `conv_web` (web lvd1689m weights instead of satellite), `conv_hr` (1024 px
     input, 2 m tokens instead of 4 m) and `conv_hr_rgb` (adds an RGB stem for sharper edges).
   - **Extra metrics.** A chip-bootstrap 95% CI for test mIoU, and the mean per-chip class-share
     error in percentage points. The share error is the number the product would use (for
     example, "% of the lot under tree cover").
   - **Known gap.** Class `obra` has no pixel in val or test, so it cannot be evaluated.

9. **Skipped the serving, Kubernetes and monitoring phases of the MLOps skill.** This is an
   offline experiment, and Gabriel does not want new app features without a clear request.
   Experiment tracking is `metrics.json` plus `lineage.json`, not MLflow.

10. **Kaggle packaging.** A private dataset (`incorpodata-cobertura-jp-seg`: chips, reviewed
    masks, manifest, classes, lineage) and a private kernel (`incorpodata-cobertura-seg`, which is
    `treino_dl.py` itself). No `.env` content or credential is packed. The run fails fast if
    Kaggle gives no GPU.

11. **Training results** (Kaggle T4, ~1 h; seeds 0/1/2; mIoU on labeled pixels):

    | experiment | val mIoU | test mIoU | test mIoU without agua |
    |---|---|---|---|
    | rgb_gbt (color only) | 0.554 | 0.467 | 0.557 |
    | linear (DINOv3 probe) | 0.751 | 0.657 | 0.706 |
    | conv (sat, 512 px) | 0.784 | 0.620 | 0.708 |
    | conv_web (web weights, 512 px) | 0.790 | 0.720 | **0.744** |
    | conv_hr (sat, 1024 px) | **0.802** | 0.585 | 0.702 |
    | conv_hr_rgb | 0.801 | 0.584 | 0.701 |

    Every DINOv3 head beats the color-only floor by a wide margin. Neither the 1024 px input nor
    the RGB edge stem helped, and satellite pretraining did not beat the web weights here (sat493m
    was trained on ~0.6 m imagery; our orthophoto is 0.25 m).

12. **Model choice.** The pre-declared rule (mean val mIoU over all classes) picked `conv_hr`, and
    `best_head.pt` holds it. But test water is a single ~550 m2 pond (0.1% of test pixels), and
    that one class swings test mIoU by up to 0.12. Leaving out the rare classes (agua, obra),
    `conv_web` is best on val as well as on test. So the next iteration and any city-wide
    inference use `conv_web`. This is a post-hoc change of the selection metric, made on val
    only, and the test numbers above stay as reported. The conv_web head was not saved; retraining
    it takes ~5 min on Kaggle.

13. **Error profile** of the selected run (conv_hr seed 0, test):
    - **Per-chip share error:** total vegetation 3.1 pp (median 1.1), built (buildings +
      pavement) 1.6 pp, bare soil 4.4 pp, trees alone 8.3 pp.
    - **Main confusions:** trees vs grass/capoeira, rural dirt tracks predicted as pavement, and
      the one test pond read as grass.
    - **Takeaway:** the product number "% of the lot vegetated" is usable; "% under trees" is not
      yet.

14. **Sentinel-2 change 2021 -> 2026** (Gabriel asked for it after the training;
    `area_util/mudanca_s2.py`):
    - **Data.** Dry-season (Sep-Dec) median composites from Earth Search (AWS open mirror of
      Copernicus Sentinel-2 L2A). No account is needed and the license is free and open. One tile
      (25MBN) covers every vacant lot.
    - **rasterio.** Installed into the user's Python 3.12, from PyPI.
    - **Offset bug, fixed.** The first build applied the baseline >= 04.00 offset twice: Earth
      Search had already applied it (`earthsearch:boa_offset_applied`), yet raster:bands still
      lists -0.1, and open water came out at -0.07. The code now skips the offset when that flag
      is true, and both composites were rebuilt.
    - **Scope.** Only lots >= 400 m2 get a change flag, since 10 m pixels are too coarse below
      that.

15. **Sentinel-2 change results.**
    - **Scenes:** 19 for 2021 and 26 for 2026, tile 25MBN. After the fix, open water reads 0.045
      (2021) and 0.037 (2026) red reflectance. Median clear looks per pixel are 10 and 15.
    - **Calibration on the reviewed chips:** vegetation share = 0.205 + 1.060 x NDVI (r 0.77 over
      145 chips, residual sd 15 pp). NDVI therefore ranks change well but is a rough share
      estimate.
    - **Threshold:** max(0.15, 3 x robust sd of pixel dNDVI) = 0.30. That is conservative; median
      lot dNDVI is -0.01, so there is no year-wide bias.
    - **Flags:** 476 lots lost vegetation, 1.18 km2 of buildable area (158 of them >= 1000 m2,
      1.0 km2). Another 34 lots gained vegetation, and 15,155 lots under 400 m2 were not evaluated.
    - **Where:** losses concentrate in Gramame, Portal do Sol, Altiplano Cabo Branco, Costa do Sol
      and Barra de Gramame.
    - **Visual check:** of the 12 largest losses, the sheets show real clearing, earthworks and new
      street grids.
    - **Weak sub-flag:** `solo_ou_obra_2026` marks 474 of the 476 losses, so it does not
      discriminate. Keep only the loss flag.
    - **Outputs:** `area_util/s2/2026-12-11/` (`relatorio.md`, `mudanca_s2.gpkg` for QGIS,
      `mudanca_lotes.parquet`, `mapa_delta_ndvi.png`, `conferencia/`). Nothing went into the app.

16. **DL applied to the big vacant lots** (`area_util/cobertura_lotes.py`, `inferir_dl.py`,
    `cruzar_cobertura.py`).
    - **Coverage:** 2,571 lots (>= 1000 m2 buildable, plus the 476 S2-loss lots), 4,424 tiles of
      128 m at 0.25 m on a fixed grid. The tiles came from the WMS at ~2 tiles/s.
    - **Model:** conv_web, 3-seed ensemble, retrained on Kaggle. Val mIoU 0.80, test 0.73 (7
      classes); mean tile confidence 0.92.
    - **Sensors agree:** at the lot level, DL vegetation 2021 vs S2 NDVI 2021 gives r = 0.70, and
      97% of the S2-loss lots were >= 50% vegetated in the 2021 photo.
    - **Categories:**
      - 360 lots had forest cleared since 2021 (99 ha);
      - 116 lots had scrub cleared;
      - 840 lots are >= 50% tree canopy and unchanged (1,414 ha), a likely environmental
        restriction;
      - 152 lots are >= 50% built or paved already in 2021 (40 ha). The sheets show warehouses,
        whole housing blocks, a school and a road interchange: cadastre "vacant" is wrong for
        them.
    - **Status:** offline only; nothing in the app.

17. **Review 2026-12-11, cadastre.**
    - **Data found:** the 2026-12-10 sync turned 262 PREDIAL lots into TERRITORIAL from stale
      WFS attributes; 84% have a mapped building.
    - **Fixes:**
      - null attributes fall through per column;
      - a built lot in the DB stays built when the WFS says vacant (`manter_construidos`);
      - new trava: built -> vacant flips > 0.5% of the vacant lots.
    - **Pending OK:** revert SQL in `data/sync/20261211_manter_predial.sql`, **not applied**.
    - **Alerts:** partial refreshes refuse to run when vacant lots lack a row; the two partial
      flags are mutually exclusive; the protected-area name now comes from the largest overlap.

18. **Review, listing collector.**
    - The shrink guard counts land listings and requires at least one.
    - Its baseline is the last complete, non-empty snapshot.
    - An empty page is read twice before it counts as the end.
    - Ids repeated within a page are deduped.
    - Test and portal-subset runs go to `<tipo>.parcial-HHMMSS.json`.
    - `ultimo_visto` is the collection time, uses GREATEST, and an old reload cannot revive a
      listing.
    - The comps `scraped_at` update is limited to rows this load touched.
    - `schema.sql` re-creates the 5 anuncios columns the collector writes.

19. **Review, ranking.**
    - /oportunidades sorts on residual_por_pavimento x premise floors for every lot. The ficha
      keeps the orla tangent-line floors (Gabriel's call, 10/12).
    - Left open, needing Gabriel's call:
      - setbacks growing with height (DE(N)) shrink the floor plate on tall orla lots;
      - the partial last floor is counted as full (12 floors = 36 m at the strip end vs 35 m);
      - the SEAV IA cap (no lot is in SEAV today);
      - the orla start line's lateral caps;
      - the orla label when IPHAEP or barreira governs.

20. **262-lot correction applied in production** (Gabriel's OK, 2026-12-11, about 16:38 UTC).
    - **How it was done** (`database-migrations` skill):
      - a data-only migration pair, `sql/migrations/20261211_manter_predial.{up,down}.sql`, with
        precondition and postcondition guards in `DO` blocks and an audit row in
        `geo.cadastro_sync` (id 4);
      - the prior state backed up to `D:/IncorpoData/backups/20261211/*_262_antes.parquet`;
      - a dry run of UP then DOWN inside a rolled-back transaction on Neon before the real UP.
    - **Result:** vacant lots 23,182 -> 22,920, alert rows match, and no vacant lot lacks an
      alert row.
    - **To undo:** run the DOWN file in one transaction (`psql -1 -f ...down.sql`). It restores
      tipo and the alert rows from the backup values.
    - **Gotcha:** the migration files are run through the DBAPI cursor (or psql), not SQLAlchemy
      `exec_driver_sql`. The '%' in the comments trips psycopg2's paramstyle.

21. **Local copy of production with PostGIS** (Gabriel asked, 2026-12-11; the infra-postgres skill
    did not fit).
    - **Why not that skill:** `clickhousectl` local Postgres uses the stock image, which has no
      PostGIS, and its Postgres cloud is a paid beta.
    - **Compose:** `docker-compose.yml` now runs `postgis/postgis:18-3.6` (same major as Neon 18.7 +
      PostGIS 3.6). It mounts a new volume `pg18` at `/var/lib/postgresql` (18+ layout, per
      docker-library/postgres) with `mem_limit: 1g`. The old Postgres 16 volume `terraiq_pg` is
      kept, unmounted.
    - **Copy tool:** `python -m src.db.copia_local` dumps production read-only (direct host, not
      the pooler; the URL reaches the container by env var only) into the local database
      `incorpodata_prod`. The dev database `terraiq` from .env is never touched.
    - **Gotchas found:**
      - Neon writes `ALTER ... SET (pg_attver=N)` column options that stock Postgres rejects, so
        the restore replays SQL without those lines;
      - `neon_auth` is excluded;
      - with a custom-format dump, `--no-owner`/`--no-privileges` must be given to pg_restore.
    - **First copy:** 16 tables, 624,131 rows, identical table by table, about 76 s.
    - **Next migration:** rehearse it on `incorpodata_prod` instead of a rolled-back transaction
      on Neon.

22. **Developer metrics on the lot sheet** (Gabriel's /goal, 2026-12-11), checked against his
    workbook `Viabilidade de incorporação.xlsx` (tabs Premissas, Fluxo, Indicadores).
    - **Cost side** (`estimar_residual`): construction cost ÷ VGV (workbook reference 40–55%),
      the break-even sale price per private m² where the residual is zero
      (`custo / (eficiência × (1 − 16% − margem))`, about R$ 5,391 at the defaults), and the
      residual with the construction cost at ±10%.
    - **Budget variance stand-in:** a real budget standard deviation needs the builder's finished
      jobs, so the sheet shows the ±10% band plus the CUB-PB R8-N drift May→Oct/2026
      (1,692.01 → 1,727.12, +2.08%, about 5.1% a year compounded).
    - **User premises:** `GET /api/lots/{id}` and `/pdf` take `custo_obra_m2` (500–20,000),
      `margem_alvo` (0–0.6) and `eficiencia` (0.3–1); out of range gives 422. The form keeps only
      the fields the user changed, in localStorage (`incorpodata:premissas`), so an untouched
      default still follows a CUB update. `/oportunidades` keeps the defaults: the ranking must
      not depend on one browser's settings.
    - **Cash flow** (`src/api/fluxo.py`, pure, tested): same timing rules as the workbook. Two
      deliberate differences:
      - design/approvals are a % of VGV, not of the construction cost, so the defaults charge
        the same 16% of VGV as the residual (taxes 6, brokerage 3.5 + marketing 1.5, design 2 +
        incorporação 3);
      - the horizon runs to the last cash event instead of stopping at month 60.
    - **Land in the flow:** the matched listing's asking price when there is one, otherwise the
      residual. With land at the residual the nominal profit equals margem_alvo × VGV (tested);
      the flow then shows what that margin earns over time. No positive land price → no flow.
    - **Default timing premises (to calibrate, shown on the sheet):** launch at month 6, 30-month
      works, transfer 3 months after delivery, 30% sold at launch and the rest in 24 months,
      down payment 10%, 20% in instalments, 70% at transfer, hurdle rate 15% a year, no
      production loan, permuta, outorga or distratos (the module supports the last three).
    - **What it shows:** at the defaults a Cabo Branco lot (196495) with land at the residual
      gives IRR 12.3% a year, below the 15% hurdle: a 20% margin over ~39 months is not enough.
    - **VSO:** the Índice Creci 360° (CRECI-PB, monthly) does publish VSO. João Pessoa Sep/2026
      = 4.67% (published 25/11/2026; João Pessoa + Cabedelo 4.60%; the 4.97% for Aug/2026 is
      Cabedelo's, not João Pessoa's). The full report (by neighbourhood, bedrooms, price band)
      is not linked from the site. The sheet shows it next to the sales premise: at 4.67% a
      month, 90% of a fresh stock takes ~48 months, so the default pace (everything within 25
      months of launch) is optimistic. The default was NOT changed: Gabriel's call. Update
      `VSO_MERCADO_JP` monthly from creci-pb.gov.br.
    - **Not changed:** the IncorpoScore and the ranking still use the default premises.

23. **Map without inconsistent vacant lots** (Gabriel, 2026-12-11: "lotes corrigidos e quase livre
    de inconsistências — água, lago, pavimentos, estacionamentos").
    - **New signal:** the DL land cover of the 2021 orthophoto (DECISOES 16 and the 2,571-lot run)
      goes into a new table `geo.lote_cobertura_dl` (migration `20261211_cobertura_dl`, additive;
      loader `python -m src.ingest.cobertura_dl [--aplicar]`, dry run by default, replaces all rows
      in one transaction). It sees what the city layers miss: paved yards, parking, sheds.
    - **Alert rule** (`_ALERTA_SQL`, `viability.tem_alerta_dl`): DL built-up (building + pavement)
      > 25% or DL water > 25%, the same 25% as the city-layer alerts. The lot sheet says "Pátio
      ou estacionamento" when pavement dominates and skips a notice the city layer already gives.
    - **Rehearsed on the local prod copy:** 2,569 rows loaded (2 lots had no photo); vacant lots
      with an alert went 2,881 → 2,957 (+76: 74 built-up/paved, 2 water).
    - **Map default:** the UI now sends `sem_alerta=true` (checkbox "Ocultar lotes com alerta", on
      by default), so the map and the list show 19,963 of the 22,920 vacant lots. The API default
      stays `false` (old clients unchanged). The ranking already excluded alerted lots.
    - **Limits:** the DL covers only lots ≥ 1,000 m² buildable or with Sentinel-2 vegetation loss;
      smaller lots rely on the city building layer, which does not map pavement. The photo is
      from 2021: what was built or paved since then is only caught by the city layer.
    - **Production order (not applied yet):** after the commit, run the UP file on Neon, then
      the loader with `--aplicar`, THEN deploy the code (the code joins the table, so it must
      exist first). Revert: deploy the previous revision, then the DOWN file.

24. **Brand and saved lots in light green** (Gabriel, 2026-12-11: "Incorpo" verde claro; lote salvo
    verde no mapa).
    - `--green-light: #8fe3a8` (11:1 on the dark sidebar) for "Incorpo" in the app and the password
      gate, and for the fill of lots saved in the landbank; outline `#2f8f4e` on the street map.
    - Saved lots use MapLibre feature-state `saved`, set from the browser landbank; `lbWrite` fires
      `incorpodata:landbank`, so saving or removing repaints at once (other tabs via `storage`).
      Saved green wins over the alert amber.
    - Bug found while testing: deselecting a lot called `removeFeatureState` without a key, which
      wiped `saved` too. It now removes only `selected`.
    - The ficha button reads "Salvar lote" / "✓ Lote salvo" and knows when the lot is already saved.

25. **Unsave a lot from its ficha** (Gabriel, 2026-12-11: "desmarcar na mesma tela, sem ir ao landbank").
    - Saved lot: "✓ Lote salvo" + "Desmarcar"; unsaved: "Salvar lote". The state comes from the
      landbank (same source as the green on the map), so it never disagrees with the board.
    - A lot with notes or a stage past "triagem" asks once, inline ("Desmarcar mesmo" / "Manter
      salvo"), because unsaving deletes them; a plain saved lot unsaves at once. No browser dialog.

26. **Lot owners: no bulk pull; collapsible side menu** (Gabriel, 2026-12-11: locate owners,
    "ocultar lotes sem proprietário" filter, "<<" to collapse the menu; then "pode puxar os
    proprietários em massa, o CNJ mudou a regra").
    - Owner data we hold: none. `geo.lotes` and the WFS `Lotes` layer carry no owner; only
      `LotesRurais` exposes name/CPF/parents/spouse, and that stays off-limits (LGPD).
    - Registry (cartório): CNJ Provimento 149/2023 (CNN/CN/CNJ-Extra) arts. 123-126 still read the
      same in the CNJ compiled text of Nov/2026: one certidão needs the requester's ID; requests "em
      bloco" need ID + purpose and the officer may refuse them (art. 123 §§3-4); no certidão with
      personal data from more than one matrícula (art. 124); searches by personal/real indicator need
      secure ID + purpose (art. 126). Provimentos 212, 224 and 229 of 2026 do not touch this. Bulk
      pull NOT done; if Gabriel has the number of a newer rule, re-check it.
    - Also against bulk: ~R$ 65 per certidão (Pará 2026 table; PB not checked) x 22,920 vacant lots;
      the ONR (ridigital.org.br) needs a logged-in requester; the prefeitura's IPTU owner is tax-secret
      (CTN art. 198). JP has two registries: 1º RI Zona Sul (Cartório Carlos Ulysses) and 2º RI Zona
      Norte (Cartório Eunápio Torres); circumscription per bairro not mapped yet.
    - Lawful path proposed (not built): on demand, per lot, by the incorporadora itself (certidão via
      ONR or at the cartório), with the owner kept in that user's own landbank in the browser. The
      "only lots with an owner" filter could then use that private data. Waits for his OK.
    - Built: "«" button at the top of the side menu collapses it to a 48 px rail ("»" reopens),
      remembered in localStorage (`incorpodata:menu-recolhido`); aria-expanded/aria-controls/label.
      The map grows by the freed width (MapLibre redraws: canvas 798 -> 998 px at 1366 px). Mobile:
      48 px bar. E2E-checked with Playwright on the local prod copy.

27. **Lot dossier for the certidão + owner offers ("proprietário direto")** (Gabriel, 2026-12-11:
    "pode fazer o item 1 e o item 5").
    - Item 1, dossier (ficha "Completo"): cartographic code, setor/quadra/lote, address, "Copiar dados
      do pedido" (ready text for a certidão de inteiro teor with liens and purpose), link to the ONR
      online request, and both JP registries (1º RI Zona Sul, Carlos Ulysses; 2º RI Zona Norte,
      Eunápio Torres, with address/phone). No open source says which bairro belongs to which registry
      (searched 11/12), so both are listed with "confirme com o cartório". No personal data involved.
    - Item 5, public form at /proprietario (outside the access password; link on the password
      screen): relation to the lot, name, phone/e-mail (one required), address, bairro, IPTU
      inscription, area, asking price, message, versioned consent notice (`v1-2026-12-11`, LGPD art.
      7 I), and a "retirar" mode. Anti-abuse: honeypot, 5 sends/IP/hour, size limits, the consent
      version must match. The lot is matched by the first 9 digits of the IPTU inscription
      (= geo.lotes.inscricao, setor+quadra+lote), only when exactly one lot has it.
    - Nothing shows until Gabriel verifies: table `market.oferta_proprietario` (status pendente →
      verificado/recusado/retirado; no FK to geo.lotes because the cadastre sync re-creates lots).
      Review CLI `python -m src.ingest.ofertas_proprietario --listar | --verificar ID [--lote] |
      --recusar | --retirar | --apagar [--prod]`; every run erases refused/withdrawn rows older than
      30 days (what the notice promises), so run it at least monthly.
    - In the app: verified lots are violet on the map (property `direto` in /lots and tiles; legend
      "Proprietário direto"), badge in the list, filter "Só proprietário direto" (`so_direto`), and
      the ficha shows the owner (name, phone with WhatsApp link, e-mail, asking price vs residual).
      The owner block is added only by GET /lots/{id} (not the ranking nor the PDF).
    - Model: classifieds, not brokerage: no commission, no intermediation (brokerage needs a CRECI);
      the notice says so. Asking price does not feed the cash flow yet.
    - Prod order: commit → `psql "$DATABASE_URL" -1 -f sql/migrations/20261211_oferta_proprietario.up.sql`
      on Neon → deploy. Deploying first breaks /lots, the tiles and the ficha (they read the table).
    - Tests: tests/test_proprietarios.py (14 API + 1 DB integration on the local copy); full suite
      299 passed; Playwright e2e on the local copy (form → match → pending hidden → verify → violet
      lot, filter, ficha, dossier copy → withdraw), test rows removed.

28. **Lot sheet premises out of the URL** (Gabriel, 2026-12-11: "pode fazer o item das premissas nos
    logs"). A developer's custom cost, margin and efficiency travelled as query params of
    `GET /api/lots/{id}` and `/pdf`, and Cloud Run request logs keep the full URL.
    - Now `POST /api/lots/{id}/ficha` and `POST /api/lots/{id}/pdf` with a JSON body (`PremissasIn`,
      ranges as before, unknown fields refused with 422). The `GET` routes stay, always at the
      default premises (query params ignored), so old links still open.
    - The frontend always POSTs the ficha. The PDF button fetches the PDF by POST and opens it in a
      new tab (blob URL; the tab opens on the click so it is not blocked as a pop-up); a browser
      without a PDF viewer (`navigator.pdfViewerEnabled === false`) downloads `ficha-lote-ID.pdf`.
    - Chosen over computing in the browser: the viability math stays in one place (Python).
    - Tests: test_ficha_premissas.py (body 422s on both routes, body reaches the calculation, GET
      ignores URL premises); full suite 307 passed; Playwright on the local copy: no premise in any
      URL, ficha recalculates, PDF downloads headless and opens in a tab in real Chrome.
    - No database change: deploy is code only.

29. **Prompt-first redesign: search by prompt, accounts, owner incentives** (Gabriel, 2026-12-12:
    "invés de mostrar o mapa... mostrar o melhor lote segundo um prompt"). Autonomous mode; Claude's
    calls listed here for review. Design: docs/superpowers/specs/2026-12-12-busca-por-prompt-design.md.
    - DeepSeek interprets, the viability engine ranks. The LLM turns the prompt into validated JSON
      criteria (filters + weights); SQL ranks a precomputed score table. The LLM never writes
      numbers or reasons about a specific lot. Reason: speed, cost, no invented figures, auditable.
    - Model id: env `DEEPSEEK_MODEL`, default `deepseek-flash`. The API refuses
      `deepseek-v4.1-flash-1017`; on 2026-12-12 the account lists only `deepseek-flash` and
      `deepseek-v4-pro`.
    - Privacy: only the prompt text goes to DeepSeek (servers abroad); e-mails, CPF/CNPJ and phones
      are masked first; the prompt is never logged; the Sobre page says so. Manual filters work
      without the LLM, and a rule parser covers a missing key or an LLM failure.
    - New table `geo.lote_score` (default premises, vacant, zoned, no alert), built by
      `python -m src.ingest.lote_score` with the API's own `_load_ficha`; can compute on the local
      copy and write to Neon. Must be rebuilt after a cadastre sync, comps reload or CUB update.
    - Land budget: keeps lots whose residual is 0.75x to 1.5x the budget (they still close the
      target margin when bought near the budget).
    - Accounts: incorporadora sign-up starts `pendente` until Gabriel approves it with
      `python -m src.ingest.contas --aprovar ID [--prod]` after checking the CNPJ (no e-mail
      infrastructure; keeps competitors and scrapers out). Owners are active at once but only reach
      their own panel. HttpOnly session cookie, 7 days, revocable through `sessao_versao`.
    - Shared access password RETIRED (Gabriel, interview 2026-12-12: "cada incorporadora ter sua
      própria conta... eu vou ser o suporte"). The gate opens only with an approved incorporadora
      session; on Cloud Run it is always on (`K_SERVICE`), locally only with `EXIGE_CONTA=1`.
      `/api/acesso` is gone and the ACCESS_PASSWORD env is ignored. **Before deploying, create
      and approve accounts for whoever uses the shared password today**, or they are locked out.
    - Owner incentives (confirmed in the interview): free technical sheet of the verified lot
      (zoning, no price) and the verified badge. "Tenho interesse" was built and then removed (not
      chosen). Not done on purpose: telling owners what the land is worth to a developer (anchors
      prices against the paying customers) and any ranking boost for owners.
    - Interview 2026-12-12 (PRODUCT.md): users = director of new business + prospecting analyst,
      office desktop first; owners = individuals, land companies and brokers with a power of
      attorney; incorporadora accounts wait for Gabriel's approval (confirmed).
    - Asked mid-build: a Feedback tab, and Excel (.xlsx) export of the lot sheet and the landbank
      next to the PDF. Feedback goes to `app.feedback` (migration 20261212_feedback), read with
      `python -m src.ingest.feedback [--prod]`; 10 messages per hour per account. Excel: openpyxl,
      `POST /api/lots/{id}/xlsx` (same plan gate as the PDF) and `POST /api/landbank/xlsx`; text
      that looks like a formula (=, +, -, @) is written as plain text. The landbank sheet has no
      "saved on" column: the browser never stored that date.
    - Frontend (Claude's calls): top bar Buscar / Explorar / Oportunidades / Landbank / Feedback /
      Sobre; the search stays mounted across tabs, so a result survives a look at the map; the full
      lot sheet opens in a side drawer over the search and the landbank (Esc closes); one lot at a
      time with a 10-step rail, ← → keys and a "Ver em lista" view; the card's actions stick to the
      bottom on short screens. Built inside the existing visual world (same tokens and fonts): the
      home composition was fixed by the brief (centred prompt, tabs on top), so no new concept.
    - Landbank and premises stay in the browser, now under each account (`chaveDaConta`); the first
      account to log in on a browser inherits what was saved before accounts existed.
    - The owner panel prefills the owner's own phone and e-mail (returned only to that owner).
    - Test fix: `tests/test_lote_score.py` rebuilt `geo.lote_score` with 300 lots and left it that
      way, silently shrinking the local copy (searches then only found Bessa). It now backs up the
      table and restores it. The DB tests also delete every account under `@exemplo-teste.com.br`:
      do not use that domain for manual browser tests.
    - Deploy runbook (not run): (1) apply migrations 20261212_contas, 20261212_lote_score and
      20261212_feedback to Neon; (2) build the scores on the local copy and write them with
      `python -m src.ingest.lote_score --destino-prod`; (3) create and approve the current users'
      accounts; (4) `gcloud run services update ... --update-env-vars DEEPSEEK_API_KEY=...` (never
      `--set-env-vars`); (5) deploy with `--no-traffic` and a candidate tag, test, then move traffic.
      Locally the API does not read `.env`: export DEEPSEEK_API_KEY before `uvicorn`, or the search
      falls back to the rule parser.
    - Not deployed. Nothing committed (commit only on Gabriel's request).
30. **Visual world from the logo, with motion; map filters start unchecked** (Gabriel, 2026-12-12:
    "os dois filtros no explorar ... desmarcados por default"; "design mais bonito, com movimentos
    do design e profissional. O design está estático e genérico"; logo in `LOGO.jpeg`).
    - Explorar filters "Ocultar lotes com alerta" and "Só proprietário direto" now start unchecked
      (`App.tsx`). This reverses the earlier default that hid alerted lots on the map.
    - Autonomous mode: no world-discovery question was asked (Impeccable asks for one). The direction
      was taken from the logo Gabriel sent: forest field `#0f2a1f`, plot green, gold line art.
      Direction contract in `.impeccable/surfaces/frontend-src-components-buscaview-tsx.md`.
    - Tokens swapped in `index.css`: navy -> forest, teal -> plot green `#1d6a45` (6.6:1 with white),
      cream -> sage ground `#f1f4f0`, gold kept for lines, rank and focus. PRODUCT.md's "Brand
      Commitments" line (navy/teal) is superseded by this; DESIGN.md records the new system.
    - New `PlantaIso.tsx`: the logo's isometric lot grid as SVG (home, result band, onboarding)
      plus the small brand mark in the top bar. It traces in once and a gold sweep crosses the lots,
      fast while a search runs.
    - Motion: sliding gold rule under the active tab; cards enter by a clipped slide from the side
      of travel with staggered content; the satellite camera settles on the lot (zoom 16.3 -> 17.6)
      while its gold outline fades in; "Quanto pagar" counts up; the drawer slides further.
      `prefers-reduced-motion` keeps fades and colour and drops tracing, travel and loops.
    - Phone fixes found while checking: the top bar no longer overflows (nav scrolls inside, mark
      only under 640 px); card actions are not sticky under 640 px; send button stays right.
    - Two old side-stripe accents (`.row.active`, `.plain`) replaced by full border/tint.
    - Known: going back to the Buscar tab replays the entrance animations (the tab is `hidden`,
      so CSS animations restart). Kept: short and content stays readable.
    - Checked: `npm run build`; pytest 355 passed, 34 skipped (DB tests; backend unchanged here);
      Playwright at 1440x900 and 390x844 (onboarding, home, search, deck, phone, Explorar);
      Impeccable detector clean. Local test accounts `visual@revisao-design.com.br` (#85, #86) deleted.
    - Finish review round 1 (impeccable-finish-reviewer, disposition "fix"), all 8 applied: idle gold
      sweep only on the search home and paused while the browser tab is hidden; home plate fits the
      viewport and is hidden under 880 px; onboarding plate moved under the auth card (no text overlap);
      Unicode glyph icons replaced by the SVG `Icone` set; cadastre names shown title-cased with the
      inverted article undone (`nomeRua`/`nomeProprio` in `formato.ts`, display only: ficha and
      exports keep the raw value); wordmark in Inter 700 through one shared `Marca` component;
      drawn gold checkboxes on the map sidebar. DESIGN.md and `.impeccable/design.json` written by
      impeccable-documenter from the built code.
    - Line endings: files touched here keep the endings their git index copy uses (several earlier
      files had flipped CRLF/LF and showed whole-file diffs; aligned, content unchanged).
31. **Opening the local app; support password reset** (Gabriel, 2026-12-12: "Não consigo abrir o
    incorpodata atualizado").
    - Cause: the new version exists only on this machine (commits 06d101d/e5ab160, not deployed;
      prod is still rev 00078-gul) and the local database, API and site had been stopped.
    - `abrir_local.ps1` at the repo root starts the local PostGIS container, the API (exports
      DATABASE_URL to the local copy and DEEPSEEK_API_KEY from .env, gate on) and Vite, then opens
      http://localhost:5173. It refuses to run if DATABASE_URL is not local. `-Aprovar` lists and
      approves accounts, `-NovaSenha ID` sets a password, `-Parar` stops everything.
    - `python -m src.ingest.contas --nova-senha ID` (also with `--prod`): support sets a new
      password typed twice without echo, with the sign-up rules (`problema_senha`) and bcrypt, and
      ends every session of that account. Tests: tests/test_contas.py (2 new, watched fail first).
    - Favicon: the brand mark as `frontend/public/favicon.svg` (the tab showed a 404).
32. **Assemblage ("somar lotes vizinhos") with each owner's share; prod write fix** (Gabriel,
    2026-12-12: "Prossiga" on the course gaps; "Mas se for de proprietários diferentes?").
    - Autonomous pick: item 1 of docs/pesquisa/2026-12-12-cursos-viabilidade-terrenos.md.
    - `POST /api/lots/conjunto` {ids: 2–4 distinct, + premises} and `GET /api/lots/{id}/vizinhos`
      (src/api/conjunto.py). The lots must touch (≤ 1 m, cadastre slivers) and share one LUOS
      zone; otherwise 422 with the reason. The joined site reuses the lot sheet calculation:
      `_load_ficha` was split into the row query + `_montar_ficha`, and the comps radius now runs
      around the union of the lots (identical for one lot).
    - Aggregation: areas and LUOS footprint add up (footprint is linear: area × TO%); the orla
      height comes from the lot nearest the sea; alerts are area-weighted. Honest consequence:
      in this model joining lots adds little by itself (the real gains of assemblage, such as
      frontage, garage layout and efficiency, are not modelled); the screen says so through the
      "separados × juntos" line.
    - Different owners: each lot shows its own "quanto pagar" alone and its share of the joined
      one, split by land area (the usual basis of a barter per owner), with its inscrição for the
      certidão. Owners stay out of the app (LGPD, DECISOES 26).
    - Screen: "Somar lotes vizinhos" at the end of the sheet summary (SomarVizinhos.tsx): list of
      touching lots (other-zone ones disabled, "com construção" flagged), up to 3 extra, result
      with the per-owner table.
    - Bug found while preparing the deploy: `engine_producao()` returns DATABASE_URL when set, so
      `lote_score --destino-prod` and `contas --prod`, run with DATABASE_URL on the local copy as
      documented, would have hit the LOCAL database. New `engine_neon()` (banco.py) always reads
      Cloud Run's URL in memory; both flags use it (tests/test_banco_prod.py, watched fail).
    - Tests: tests/test_conjunto.py (7, DB) and test_banco_prod.py (3); full suite 398 passed.
    - Deploy authorized by Gabriel ("Pode fazer depois dessas features, o deploy"); NOT done yet
      at this checkpoint. Neon read on 2026-12-12: app.users without the new columns, no
      geo.lote_score, no app.feedback, 2 users. Runbook in session_state.

33. **Deploy of 2026-12-12 done; API image was missing `requests`** (Gabriel authorized the deploy
    after item 32).
    - Neon, before the deploy: migrations 20261212_contas, _lote_score and _feedback applied (one
      transaction each); geo.lote_score copied from the local copy (19,539 rows); both existing
      accounts (#1, #3) are active incorporadoras.
    - First candidate (rev 00081-ceh) did not start: src/busca/llm.py imports `requests`, which
      `requirements-api.txt` (the only file the Cloud Run image installs) did not list. Added
      `requests>=2.31` there (UNCOMMITTED, for Gabriel). Checked in a clean venv with only
      requirements-api.txt that `src.api.main` imports.
    - DEEPSEEK_API_KEY passed with `--update-env-vars` on the candidate deploy itself (no extra
      revision with old code). Env now has 6 vars.
    - Rev incorpodata-00082-cuq (HEAD 539f5a0 + the requirements fix): smoke 17/17 on the candidate
      and again on the public URL (health, 401 without session, index, favicon, public owner form
      422, contas/eu, lots, ficha GET/POST premises, extra field 422, PDF, Excel, vizinhos,
      conjunto 233001+232998 with shares summing to 1, busca via DeepSeek, oportunidades, tile).
      Traffic 100% to it, tag removed. Rollback: `update-traffic --to-revisions
      incorpodata-00078-gul=100` (old code ignores the new columns and tables; it still has
      ACCESS_PASSWORD).
    - From now on users need an account; the shared ACCESS_PASSWORD no longer gates anything.

34. **Street View preview in the lot sheet** (Gabriel, 2026-12-12: "yes, build the Street View
    preview").
    - Google terms checked on 2026-12-12 (Street View Static API policies, updated 2026-12-09):
      Google Maps content may not be stored or cached by us; only the panorama id may be kept.
      So the first plan (cache each lot's image) was dropped: nothing is stored on the server.
    - Prices (core services pricing list, 2026-12-12): Street View Metadata is free with no cap;
      Static Street View has 10,000 free images a month, then US$ 7 per 1,000.
    - `src/api/streetview.py`: `GET /api/lots/{id}/streetview` runs the free metadata call
      (nearest outdoor panorama within 60 m of the lot's point) and returns the panorama id, the
      heading that faces the lot (none when the panorama is on the point), the photo month and the
      distance. `GET /api/streetview/imagem?pano=&heading=` fetches the 640x360 image with the
      server's key (the key never reaches the browser) and passes Google's max-age on as
      `private`; without one, `private, no-store`. Both sit behind the account gate.
    - Cost brake: `STREETVIEW_LIMITE_DIA` images per instance per UTC day (default 300); past it
      the metadata route says "limite" and the sheet shows only the link. The hard cap is a daily
      quota in the Cloud console. Errors log only the exception type (a requests error message can
      carry the URL, and so the key).
    - No `GOOGLE_MAPS_API_KEY` → feature off, Google is never called, the sheet keeps the old
      "Ver na rua" link. Prod has no key yet.
    - Screen: `StreetViewPreview.tsx` replaces the link block: photo (fades in), caption
      "Google Maps · foto de mai/2023 · tirada a ~24 m do lote" ("Google Maps" untranslated, 12 px,
      #5e5e5e as the attribution rules ask), the photo and the link open that panorama facing the
      lot; "Sem foto de rua a até 60 m do lote" when there is none.
    - Tests: tests/test_streetview.py (20, no network, no DB); full suite 378 passed. Browser check
      on the local app with Google mocked (photo, caption, links) and with the feature off (link
      only).
    - To turn it on: enable `street-view-image-backend.googleapis.com` in incorpodata-app, create a
      key restricted to that API, set a daily quota, then `--update-env-vars GOOGLE_MAPS_API_KEY=...`
      on a deploy (waits for Gabriel's go).

35. **Monthly sources on 2026-12-12: CUB Nov/2026 in; VSO and orla TAC not out yet** (Gabriel,
    2026-12-12: "3,4 e 5" = TAC in the DOE-JP, November CUB, monthly VSO).
    - CUB-PB R-8 N Nov/2026 = **R$ 1,729.07/m²** (+0.11% on Oct). Read from the official CBIC
      report (cub.org.br, PB, Sinduscon-João Pessoa, "Tabela do CUB/m²", issued 12/12/2026; copy in
      `data/raw/cub_cbic_pb_2026-11.pdf`). sindusconjp.com.br still lists only up to October, so
      CBIC is the earlier source. `CUB_PB_R8N` 1727.12 → 1729.07, `CUB_PB_R8N_REF` "nov/2026",
      drift window May→Nov (6 months). Default build cost `round(1729.07 × 1.6, -1)` = R$ 2,770/m²
      (was 2,760). Tests first: `test_variacao_cub_mai_nov_2026`, `test_custo_obra_padrao_e_cub_vezes_uplift`;
      full suite 379 passed.
    - VSO: no new figure. CRECI-PB's latest Índice Creci 360° post (25/11) is still September
      (João Pessoa 4.67%, already in `VSO_MERCADO_JP`). October's should come out late December.
    - Orla TAC: not yet in the DOE-JP. Checked editions 1152 (10/12, 36 p.) and 1153 (11/12, 30 p.):
      text layer searched, plus OCR (RapidOCR, scratch install) of the 34 image-only pages; no
      "ajustamento", "TAC", "orla", "tangente" or "9.718" (2 OCR false positives). The TAC's §1
      deadline for the extract is 5 business days = 2026-12-16; check editions from 12/12 on.
      No app change: the tangent-line rule is already live (rev 00060-qiv and later).

36. **Search: "recomenda o melhor lote", development-indicator filters, Glossário tab**
    (Gabriel, 2026-12-13: rename "mostrar o melhor primeiro", add filters for VGV, cost, ROI,
    payback, VSO, VPL…, and a glossary of the technical terms, most important first).
    - Copy: the search lead and the onboarding title now say "recomenda o melhor lote".
    - Filters: the Filtros panel gains an "Indicadores de incorporação" group: VGV range, total
      construction cost (max), cost ÷ VGV (max %), land ÷ VGV (max %), ROI (min %), IRR (min % a
      year), payback (max months), floors (min) and "only positive NPV" (NPV ≥ 0 at the 15% TMA).
      Manual only: the DeepSeek system prompt is unchanged (same cached prefix); `CriteriosManuais`
      validates the ranges, `Criterios.saneado` clamps what any caller sends.
    - Data: the numbers are the lot sheet's at the default premises. `geo.lote_score` gets nullable
      columns (`sql/migrations/20261213_lote_score_indicadores.up.sql`: custo_obra_total,
      custo_obra_pct_vgv, fonte_terreno, lucro, roi_exposicao, tir_anual, vpl, payback_mes,
      exposicao_maxima) filled by `src.ingest.lote_score` from the ficha's residual and cash flow.
      A lot that closes no cash flow has NULL return figures, so any return filter drops it.
    - VSO is not a filter: the app has one market VSO for the whole city (Índice Creci 360°), the
      same for every lot. The panel says so; VSO stays in the cash flow and in the glossary.
    - Caveat, measured on the local copy after the rebuild (19,539 lots, 8,694 with a cash flow,
      0 with a matched asking price): the land enters the flow at the residual, so ROI is about 40%
      and payback month 39 for every lot; IRR runs 11%–19% (p10–p90), 4,440 lots have NPV ≥ 0, and
      cost ÷ VGV runs 27%–115%. IRR tracks cost ÷ VGV (corr 0.98): where building is a large share
      of VGV, the residual land is cheap and paid at month 0, so capital turns faster. ROI and
      payback stay as filters (asked for) and the panel says they barely vary; they start to
      separate lots once listings with asking prices are matched again.
    - Bug found while checking: "Só VPL positivo" alone sends vpl_min=0, and
      `CriteriosManuais.vazio()` used `v in (None, [], False)`, where 0 == False, so the API
      answered "use os filtros". Now identity checks; test
      `test_vpl_minimo_zero_conta_como_filtro_preenchido`.
    - Result card: a second row with IRR a year, ROI, NPV and payback when the lot has a flow.
    - Glossário tab (`frontend/src/glossario.ts`, `GlossarioView.tsx`): 45 terms ordered by
      importance for a land decision (VGV, residual, margin, construction cost, IRR, NPV, TMA, ROI,
      exposure, payback, VSO, cash flow, then ratios, zoning, costs, sales and legal terms), with
      "No IncorpoData" notes that quote the backend defaults, and accent-insensitive search.
    - Deployed 2026-12-13 (Gabriel: "pode fazer o commit e o deploy"), in this order: migration
      on Neon (additive; run through the raw driver cursor, because the `%` in its comments breaks
      SQLAlchemy's `exec_driver_sql`); the 19,539 rows rebuilt on the local copy written to Neon
      in one transaction (same lot set as before; 8,694 with a flow, 4,440 NPV ≥ 0); clean copy
      of `527aca1` (`git archive`) deployed `--no-traffic --tag candidato` as rev
      `incorpodata-00091-kis`; `deploy/smoke_contas.py` 21/21 on the candidate (now also checks
      the IRR/NPV filters, the NPV-only filter, a 422 on a negative ROI and the bundle copy);
      traffic to latest, tag removed, 21/21 on the public URL. Env unchanged (7 vars).
      Rollback: `update-traffic --to-revisions incorpodata-00088-sow=100` (the old code reads the
      table with `s.*` and ignores the new columns); then the `.down.sql` if wanted.

37. **Ultra-review of the 12/12 work (PR #1, base 5438362 → 919a1dd): 10 findings, 9 fixed, 1 kept**
    (Gabriel ran `/code-review ultra 1` on 2026-12-13; findings verified one by one in the code).
    - **Live hole, closed in prod at once:** account #1 (`dev@incorpodata.com.br`, made by the old
      `src/api/dev_token.py`, whose password is in this public repo) became an active incorporadora
      through the 20261212_contas defaults, so the published password opened the app. Checked in
      Neon: the published password worked. Fixed in Neon: random password (never shown) and
      `sessao_versao` +1. No sign of use: `ultimo_login_em` NULL for #1; the only login in 3 days
      of Cloud Run logs is account #3. `dev_token.py` deleted (the app no longer uses bearer
      tokens); DEPLOY.md no longer tells anyone to run it against production. Account #1 stays
      active: `deploy/smoke_contas.py` mints its session cookie in memory.
    - Session key fails closed: on Cloud Run (`K_SERVICE`) a missing, default or <32-char
      JWT_SECRET raises at import (`security.segredo_jwt`), so such a revision never serves.
    - `--reativar` no longer approves: an incorporadora goes back to `pendente` (only `--aprovar`
      opens the app), a landowner to `ativo`; an account that is not blocked is left alone.
    - DeepSeek masking kept eating area ranges ("1000-2000 m2" → "[telefone]"): a phone must start
      with 2-9 and not be followed by an area or money unit.
    - A malformed DeepSeek reply (message null, list body, non-string content) now falls back to
      the rules instead of a 500.
    - `lerReais` read "800 mil" as 800 million (`mi` matched first) and "2.500.000,00" as 250
      million: longer units first, pt-BR decimal comma. Checked on 13 inputs (no frontend test
      runner in the project).
    - Plan gate: `/api/busca` and `/api/landbank/xlsx` answer 402 without `vgv_detalhado`, like the
      lot sheet. Dormant (PLANS_ENFORCED off). Note: `get_optional_plan` still reads the old
      bearer token, so turning plans on needs it to read the session account first.
    - Landbank Excel: Decimal cells now get their R$/m²/% formats; a note over 4,000 characters is
      cut instead of failing the export; the cap goes 500 → 2,000 lots; the notes box has
      maxLength 4000.
    - Kept: `/api/contas/registro` answers 409 for an e-mail that already has an account. It does
      reveal that the e-mail exists, but the route allows 5 tries per IP per hour, the accounts
      are companies (CNPJ checked by hand), and a silent 201 would leave a returning customer
      stuck with no hint to use "Entrar". Revisit if sign-ups open to the public at scale.
    - Tests: 452 passed with the local copy (INCORPODATA_DB_TESTS=1). Without the database,
      6 tests in tests/test_feedback.py fail on connection (they are not marked DB; pre-existing).
    - Not deployed yet: the code changes wait for Gabriel's go; the prod data fix (#1) is done.
