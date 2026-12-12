"""Entrada da API IncorpoData.

Rodar (na raiz do projeto, com o PostGIS no ar):
    uvicorn src.api.main:app --reload
Docs interativas: http://localhost:8000/docs
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from starlette.concurrency import run_in_threadpool

from src.api import access, contas
from src.api.auth import router as auth_router
from src.api.busca import router as busca_router
from src.api.conjunto import router as conjunto_router
from src.api.contas import router as contas_router
from src.api.painel_proprietario import router as painel_router
from src.api.feedback import router as feedback_router
from src.api.landbank import router as landbank_router
from src.api.landbank_xlsx import router as landbank_xlsx_router
from src.api.lots import router as lots_router
from src.api.proprietarios import router as proprietarios_router
from src.api.streetview import router as streetview_router

app = FastAPI(title="IncorpoData API", version="0.1.0")

# CORS: em dev libera o Vite (5173); em prod o front é servido pela própria API (mesma
# origem) → CORS_ORIGINS pode ficar vazio. Lista extra via env (separada por vírgula).
_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
_origins += [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# O Cloud Run não comprime nada sozinho. Os lotes da cidade inteira no mapa são ~13 MB de
# GeoJSON cru → ~2 MB em gzip; de quebra comprime o bundle do frontend.
app.add_middleware(GZipMiddleware, minimum_size=1024)


# Access gate (src/api/access.py, contas.py). Registered BEFORE security_headers: Starlette
# puts the last-registered middleware outermost, so security_headers wraps this one and the
# 401 still carries the security headers. Preflight OPTIONS passes through.
@app.middleware("http")
async def access_gate(request: Request, call_next):
    # Opens only with an approved incorporadora session (src/api/contas.py). The session check
    # may hit the database (cached 60 s), so it runs off the event loop.
    if (
        request.method != "OPTIONS"
        and access.caminho_travado(request.url.path)
        and not await run_in_threadpool(contas.libera_app, request)
    ):
        return JSONResponse({"detail": "Entre com sua conta para continuar."}, status_code=401)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    return resp


app.include_router(lots_router)
app.include_router(conjunto_router)
app.include_router(auth_router)
app.include_router(landbank_router)
app.include_router(proprietarios_router)
app.include_router(contas_router)
app.include_router(busca_router)
app.include_router(painel_router)
app.include_router(feedback_router)
app.include_router(landbank_xlsx_router)
app.include_router(streetview_router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


# Frontend buildado (container único no Cloud Run). Montado por último p/ não capturar /api.
# Caminho via FRONTEND_DIST; default = frontend/dist na raiz do projeto.
_dist = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if _dist.is_dir():
    # Public owner page ("cadastre seu terreno"): same single-page app, opened at /proprietario.
    # StaticFiles has no SPA fallback, so the path is served explicitly.
    @app.get("/proprietario", include_in_schema=False)
    def pagina_proprietario() -> FileResponse:
        return FileResponse(_dist / "index.html")

    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="frontend")
