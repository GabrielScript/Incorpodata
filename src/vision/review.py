"""Página local de revisão à mão: a verdade que decide se p(vago) vale alguma coisa.

Gera data/vision/revisao/index.html (abre direto no navegador, nada sai da máquina). Cada
cartão mostra o chip com o contorno do lote; atalhos 1–5 classificam, ←/→ navegam, o
progresso fica no localStorage e "Exportar CSV" baixa revisao.csv → mover p/ data/vision/.

O tipo do cadastro NÃO aparece (enviesaria o revisor). A amostra é estratificada e o estrato
vai no CSV, p/ reportar métrica por estrato em vez de uma média que esconde onde erra:
  aleatorio_territorial / aleatorio_predial   retrato honesto da população
  territorial_com_edificacao                   cadastro diz vago, footprint diz construído
  predial_sem_edificacao                       cadastro diz construído, footprint quase vazio
  territorial_ambiguo                          TERRITORIAL com edificação parcial (2–20%)

    python -m src.vision.review
"""
from __future__ import annotations

import argparse
import json

import geopandas as gpd
import pandas as pd

from src.vision import DIR_VISAO
from src.vision.chips import CAMADA_ORTO, CHIP_PX, INDICE, janela_da_linha
from src.vision.labels import CONSTRUIDO_MIN_PCT, ROTULOS, VAGO_MAX_PCT

DIR_REVISAO = DIR_VISAO / "revisao"
CLASSES = [("1", "vago", "Vago"), ("2", "vegetacao", "Vago c/ mato"), ("3", "obra", "Obra"),
           ("4", "construido", "Construído"), ("5", "incerto", "Incerto")]


def estratificar(df: pd.DataFrame, seed: int) -> pd.DataFrame:
    terr, pred = df["tipo"] == "TERRITORIAL", df["tipo"] == "PREDIAL"
    pct = df["pct_edificado"]
    estratos = {
        "aleatorio_territorial": (terr, 150),
        "aleatorio_predial": (pred, 100),
        "territorial_com_edificacao": (terr & (pct >= CONSTRUIDO_MIN_PCT), 60),
        "predial_sem_edificacao": (pred & (pct < VAGO_MAX_PCT), 60),
        "territorial_ambiguo": (terr & (pct >= VAGO_MAX_PCT) & (pct < CONSTRUIDO_MIN_PCT), 40),
    }
    partes, usados = [], set()
    for nome, (filtro, n) in estratos.items():
        pool = df[filtro & ~df["lote_id"].isin(usados)]
        amostra = pool.sample(n=min(n, len(pool)), random_state=seed).assign(estrato=nome)
        usados |= set(amostra["lote_id"])
        partes.append(amostra)
    # Embaralha p/ o revisor não "pegar o ritmo" de um estrato.
    return pd.concat(partes).sample(frac=1, random_state=seed).reset_index(drop=True)


def contorno_svg(geom, jan, px: int = CHIP_PX) -> str:
    """Path SVG do polígono no referencial do chip (viewBox 0..px)."""
    esc = px / jan.lado
    partes = []
    for poly in getattr(geom, "geoms", [geom]):
        if poly.geom_type != "Polygon":
            continue
        for anel in [poly.exterior, *poly.interiors]:
            pts = " L".join(f"{(x - jan.minx) * esc:.1f},{(jan.maxy - y) * esc:.1f}" for x, y, *_ in anel.coords)
            partes.append(f"M{pts} Z")
    return " ".join(partes)


def gerar_html(cartoes: list[dict]) -> str:
    dados = json.dumps(cartoes, ensure_ascii=False)
    botoes = "".join(f'<button data-c="{c}"><kbd>{k}</kbd> {rot}</button>' for k, c, rot in CLASSES)
    teclas = json.dumps({k: c for k, c, _ in CLASSES})
    pasta = CAMADA_ORTO.split(":")[-1]
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Revisão de lotes</title>
<style>
:root{{--bg:#f6f5f2;--fg:#1d1d1b;--mut:#6b6b66;--card:#fff;--line:#d9d7d0;--acc:#0b6e4f;--sel:#e7f3ee}}
@media (prefers-color-scheme:dark){{:root{{--bg:#151514;--fg:#ecebe6;--mut:#9a9992;--card:#1f1f1d;--line:#34332f;--acc:#4fc79b;--sel:#1d3a30}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.4 system-ui,sans-serif}}
main{{max-width:760px;margin:0 auto;padding:16px}}header{{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}}
.bar{{height:6px;background:var(--line);border-radius:3px;overflow:hidden;margin:10px 0 16px}}.bar i{{display:block;height:100%;background:var(--acc)}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}}
.chip{{position:relative;width:100%;max-width:512px;aspect-ratio:1;margin:0 auto}}.chip img,.chip svg{{position:absolute;inset:0;width:100%;height:100%}}
.chip img{{image-rendering:auto;border-radius:6px}}path{{fill:none;stroke:#ffd400;stroke-width:1.4;vector-effect:non-scaling-stroke}}
.meta{{color:var(--mut);margin:10px 0}}.btns{{display:flex;flex-wrap:wrap;gap:8px}}
button{{font:inherit;padding:8px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);cursor:pointer}}
button.on{{background:var(--sel);border-color:var(--acc)}}kbd{{font:12px ui-monospace,monospace;color:var(--mut)}}
.nav{{display:flex;justify-content:space-between;margin-top:12px}}label{{color:var(--mut)}}
</style></head><body><main>
<header><strong>Revisão de ocupação dos lotes</strong><span id="cont"></span>
<button id="exp">Exportar CSV</button></header>
<div class="bar"><i id="prog"></i></div>
<div class="card"><div class="chip"><img id="img" alt="chip da ortofoto 2021"><svg viewBox="0 0 {CHIP_PX} {CHIP_PX}"><path id="poly"/></svg></div>
<div class="meta" id="meta"></div><div class="btns">{botoes}</div>
<div class="nav"><button id="ant">← anterior</button><label><input type="checkbox" id="pula" checked> pular revisados</label><button id="prox">próximo →</button></div></div>
<p class="meta">Contorno amarelo = lote do cadastro. Classifique o que há DENTRO dele na foto de 2021.
Vago = sem edificação (solo, grama rala). Vago c/ mato = terreno sem edificação coberto de vegetação.
Obra = fundação, estrutura ou canteiro. Construído = edificação ocupando o lote (casa, prédio, galpão).</p>
</main><script>
const D={dados}, K={teclas}, CH="lotes_revisao_v1";
let R={{}}; try{{R=JSON.parse(localStorage.getItem(CH)||"{{}}")}}catch(e){{}}
let i=0; const $=id=>document.getElementById(id);
function salvar(){{try{{localStorage.setItem(CH,JSON.stringify(R))}}catch(e){{}}}}
function show(){{const d=D[i];$("img").src="../chips/{pasta}/"+d.lote_id+".jpg";$("poly").setAttribute("d",d.path);
$("meta").textContent=`#${{i+1}} · lote ${{d.lote_id}} · ${{d.bairro||"?"}} · ${{Math.round(d.area)}} m² · chip de ${{Math.round(d.lado)}} m`;
document.querySelectorAll(".btns button").forEach(b=>b.classList.toggle("on",R[d.lote_id]===b.dataset.c));
const n=Object.keys(R).length;$("cont").textContent=`${{n}} / ${{D.length}}`;$("prog").style.width=(100*n/D.length)+"%"}}
function mover(s){{let j=i;do{{j=(j+s+D.length)%D.length}}while($("pula").checked&&R[D[j].lote_id]&&j!==i&&s>0&&Object.keys(R).length<D.length);i=j;show()}}
function marcar(c){{R[D[i].lote_id]=c;salvar();show();setTimeout(()=>mover(1),120)}}
document.querySelectorAll(".btns button").forEach(b=>b.onclick=()=>marcar(b.dataset.c));
$("ant").onclick=()=>{{i=(i-1+D.length)%D.length;show()}};$("prox").onclick=()=>mover(1);
document.addEventListener("keydown",e=>{{if(K[e.key])marcar(K[e.key]);else if(e.key==="ArrowRight")mover(1);else if(e.key==="ArrowLeft"){{i=(i-1+D.length)%D.length;show()}}}});
$("exp").onclick=()=>{{const est=Object.fromEntries(D.map(d=>[d.lote_id,d.estrato]));
const csv="lote_id,classe,estrato\\n"+Object.entries(R).map(([k,v])=>`${{k}},${{v}},${{est[k]}}`).join("\\n");
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{{type:"text/csv"}}));a.download="revisao.csv";a.click()}};
show();
</script></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Gera a página local de revisão")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    lotes = gpd.read_parquet(INDICE)
    df = lotes.merge(pd.read_parquet(ROTULOS)[["lote_id", "pct_edificado"]], on="lote_id")
    amostra = estratificar(df, args.seed)
    cartoes = []
    for r in amostra.itertuples():
        jan = janela_da_linha(r)
        cartoes.append({"lote_id": int(r.lote_id), "bairro": r.bairro, "area": float(r.area_geom_m2 or 0),
                        "lado": jan.lado, "estrato": r.estrato, "path": contorno_svg(r.geometry, jan)})
    DIR_REVISAO.mkdir(parents=True, exist_ok=True)
    destino = DIR_REVISAO / "index.html"
    destino.write_text(gerar_html(cartoes), encoding="utf-8")
    # Mesma amostra vai p/ o Roboflow (SAM 3): humano, SAM 3 e DINOv3 comparáveis lote a lote.
    amostra[["lote_id", "estrato"]].to_csv(DIR_REVISAO / "amostra.csv", index=False)
    print(amostra["estrato"].value_counts().to_string())
    print(f"{len(cartoes)} lotes → {destino.resolve()}")


if __name__ == "__main__":
    main()
