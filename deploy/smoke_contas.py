"""Smoke test of a Cloud Run revision with account sessions (2026-12-12 deploy).

    python deploy/smoke_contas.py <BASE_URL>   (repo root; PYTHONIOENCODING=utf-8; DATABASE_URL unset)

Reads JWT_SECRET from Cloud Run in memory and the session version of account #1 from Neon;
mints a session cookie for it. Prints only statuses and short facts, never secrets.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests
from jose import jwt
from sqlalchemy import text

sys.path.insert(0, str(Path.cwd()))
from src.scrapers.portais.banco import engine_neon  # noqa: E402

BASE = sys.argv[1].rstrip("/")
CONTA = 1
LOTE = 196495

env = json.loads(subprocess.run(
    "gcloud run services describe incorpodata --region southamerica-east1 --project incorpodata-app "
    "--format=json", shell=True, capture_output=True, text=True, check=True).stdout)
segredo = next(e["value"] for e in env["spec"]["template"]["spec"]["containers"][0]["env"]
               if e["name"] == "JWT_SECRET")
with engine_neon().connect() as c:
    tipo, sv = c.execute(text("SELECT tipo, sessao_versao FROM app.users WHERE id=:i"), {"i": CONTA}).one()
agora = datetime.now(UTC)
token = jwt.encode({"sub": "sessao", "aud": "incorpodata-sessao", "cid": CONTA, "tipo": tipo, "sv": sv,
                    "iat": agora, "exp": agora + timedelta(minutes=20)}, segredo, algorithm="HS256")

ok = 0
falhas: list[str] = []


def checa(nome: str, cond: bool, extra: str = "") -> None:
    global ok
    print(("OK   " if cond else "FAIL ") + nome + (f"  ({extra})" if extra else ""))
    if cond:
        ok += 1
    else:
        falhas.append(nome)


anon = requests.Session()
s = requests.Session()
s.cookies.set("incorpodata_sessao", token)

r = anon.get(f"{BASE}/api/health", timeout=60); checa("health 200", r.status_code == 200)
r = anon.get(f"{BASE}/api/lots?bairro=CENTRO", timeout=60); checa("lots 401 sem sessão", r.status_code == 401, str(r.status_code))
r = anon.get(f"{BASE}/", timeout=60); checa("index 200", r.status_code == 200 and "<div id" in r.text)
r = anon.get(f"{BASE}/favicon.svg", timeout=60)
if r.status_code != 200:
    r = anon.get(f"{BASE}/favicon.ico", timeout=60)
checa("favicon", r.status_code == 200, r.headers.get("content-type", ""))
r = anon.post(f"{BASE}/api/proprietarios/ofertas", json={}, timeout=60); checa("oferta pública 422 (não 401)", r.status_code == 422, str(r.status_code))

r = s.get(f"{BASE}/api/contas/eu", timeout=60); checa("contas/eu 200", r.status_code == 200, str(r.status_code))
r = s.get(f"{BASE}/api/lots?bairro=CENTRO", timeout=90); checa("lots com sessão", r.status_code == 200, str(r.status_code))
r = s.get(f"{BASE}/api/lots/{LOTE}", timeout=90)
checa("ficha 200", r.status_code == 200, str(r.status_code))
r = s.post(f"{BASE}/api/lots/{LOTE}/ficha", json={"custo_obra_m2": 3000}, timeout=90)
checa("ficha POST premissas", r.status_code == 200, str(r.status_code))
r = s.post(f"{BASE}/api/lots/{LOTE}/ficha", json={"custo_m2": 3000}, timeout=90)
checa("ficha POST campo extra 422", r.status_code == 422, str(r.status_code))
r = s.get(f"{BASE}/api/lots/{LOTE}/pdf", timeout=120)
checa("PDF", r.status_code == 200 and r.content[:4] == b"%PDF", str(r.status_code))
r = s.post(f"{BASE}/api/lots/{LOTE}/xlsx", json={}, timeout=120)
checa("Excel ficha", r.status_code == 200 and r.content[:2] == b"PK", str(r.status_code))

r = s.get(f"{BASE}/api/lots/{LOTE}/vizinhos", timeout=90)
viz = r.json() if r.status_code == 200 else []
checa("vizinhos", r.status_code == 200, f"{len(viz)} vizinhos")
base, vagos = LOTE, [v["id"] for v in viz if v.get("vago")]
if not vagos:
    ops = s.get(f"{BASE}/api/oportunidades", timeout=120).json()
    for o in ops[:15]:
        oid = o.get("id") or o.get("lot_id")
        vz = s.get(f"{BASE}/api/lots/{oid}/vizinhos", timeout=90).json()
        vagos = [v["id"] for v in vz if v.get("vago")]
        if vagos:
            base = oid
            break
if vagos:
    r = s.post(f"{BASE}/api/lots/conjunto", json={"ids": [base, vagos[0]]}, timeout=120)
    print(f"     conjunto {base}+{vagos[0]}")
    j = r.json() if r.status_code == 200 else {}
    partes = sum(l["parte_area_pct"] for l in j.get("lotes", []))
    checa("conjunto", r.status_code == 200 and abs(partes - 1) < 1e-6, f"{r.status_code}, soma partes {partes:.3f}")
else:
    print("SKIP conjunto (sem vizinho vago)")

r = s.post(f"{BASE}/api/busca", json={"prompt": "terreno no Bessa acima de 1000 m2", "limite": 5}, timeout=120)
j = r.json() if r.status_code == 200 else {}
checa("busca DeepSeek", r.status_code == 200 and j.get("fonte") == "deepseek",
      f"{r.status_code}, fonte={j.get('fonte')}, total={j.get('total')}")
# Development-indicator filters (DECISOES 36): geo.lote_score must have the new columns filled.
r = s.post(f"{BASE}/api/busca", json={"filtros": {"tir_anual_min": 0.15, "vpl_min": 0}, "limite": 5}, timeout=120)
j = r.json() if r.status_code == 200 else {}
top = (j.get("resultados") or [{}])[0]
checa("busca por TIR e VPL", r.status_code == 200 and j.get("total", 0) > 0 and top.get("tir_anual", 0) >= 0.15
      and top.get("vpl", -1) >= 0, f"{r.status_code}, total={j.get('total')}, tir={top.get('tir_anual')}")
r = s.post(f"{BASE}/api/busca", json={"filtros": {"vpl_min": 0}, "limite": 1}, timeout=120)
checa("busca só VPL positivo", r.status_code == 200, str(r.status_code))
r = s.post(f"{BASE}/api/busca", json={"filtros": {"roi_min": -1}}, timeout=60)
checa("filtro inválido 422", r.status_code == 422, str(r.status_code))
html = anon.get(f"{BASE}/", timeout=60).text
js = next((p for p in html.split('"') if p.startswith("/assets/index-") and p.endswith(".js")), None)
bundle = anon.get(f"{BASE}{js}", timeout=60).text if js else ""
checa("bundle: recomenda o melhor lote, Glossário, indicadores",
      "recomenda o melhor lote" in bundle and "Glossário" in bundle and "tir_anual_min" in bundle, js or "sem bundle")

r = s.get(f"{BASE}/api/oportunidades", timeout=120); checa("oportunidades", r.status_code == 200, str(r.status_code))
r = s.get(f"{BASE}/api/tiles/lotes/15/13211/17034.pbf", timeout=90); checa("tile", r.status_code in (200, 204), str(r.status_code))

print(f"\n{ok} OK, {len(falhas)} falhas: {falhas}")
