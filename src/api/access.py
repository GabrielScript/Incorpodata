"""Access gate: the API (and its docs) open only with an approved account (src/api/contas.py).

The shared access password (2026-12-10) was retired on 2026-12-12: every incorporadora has its
own account and Gabriel supports them (DECISOES 29). This module keeps the gate rules and the
helpers the account routes share (brute-force brake, client IP, https detection).

Gate rules (`trava_ativa`):
- On Cloud Run (`K_SERVICE` is set) → always on, so a deploy can never open the data by mistake.
- Elsewhere → on only with `EXIGE_CONTA=1` (tests, local trials); off for plain local dev.
"""
from __future__ import annotations

import os
import threading
import time
from collections import deque

from fastapi import Request

# Paths that answer without an account: health check and the public owner form
# (src/api/proprietarios.py; it only writes a pending offer, reads nothing).
CAMINHOS_LIVRES = frozenset({"/api/health", "/api/proprietarios/ofertas"})
# Account routes (sign-up, login, /eu), the owner panel and the feedback form: owners use them
# too, so each checks the session itself (src/api/contas.py, painel_proprietario.py, feedback.py).
PREFIXOS_LIVRES = ("/api/contas", "/api/painel-proprietario", "/api/feedback")
# Prefixes behind the gate. The static frontend stays public (the repo is public anyway); it
# shows onboarding and the login screen when the API says 401.
PREFIXOS_TRAVADOS = ("/api", "/docs", "/redoc", "/openapi.json")
# Cookie of the retired shared password; logging out still clears it from old browsers.
COOKIE_LEGADO = "incorpodata_acesso"


def trava_ativa() -> bool:
    if os.getenv("K_SERVICE"):
        return True
    return os.getenv("EXIGE_CONTA", "").strip().lower() in {"1", "true", "sim"}


def caminho_travado(path: str) -> bool:
    if path in CAMINHOS_LIVRES:
        return False
    if any(path == p or path.startswith(p + "/") for p in PREFIXOS_LIVRES):
        return False
    return any(path == p or path.startswith(p + "/") for p in PREFIXOS_TRAVADOS)


# ───────── brute-force brake (in memory, per instance) ─────────
class _Freio:
    def __init__(self, max_falhas: int, janela_s: float) -> None:
        self.max_falhas = max_falhas
        self.janela_s = janela_s
        self._falhas: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _limpa(self, chave: str, agora: float) -> deque[float]:
        fila = self._falhas.setdefault(chave, deque())
        while fila and agora - fila[0] > self.janela_s:
            fila.popleft()
        return fila

    def bloqueado(self, chave: str) -> bool:
        with self._lock:
            return len(self._limpa(chave, time.monotonic())) >= self.max_falhas

    def falhou(self, chave: str) -> None:
        with self._lock:
            agora = time.monotonic()
            self._limpa(chave, agora).append(agora)
            if len(self._falhas) > 10_000:  # bounded memory under a spray of IPs
                self._falhas = {k: v for k, v in self._falhas.items() if v}

    def zera(self, chave: str) -> None:
        with self._lock:
            self._falhas.pop(chave, None)


def _ip_cliente(request: Request) -> str:
    # Cloud Run appends the real client IP as the LAST X-Forwarded-For entry; earlier entries
    # are whatever the client sent, so they are not trusted.
    xff = request.headers.get("x-forwarded-for", "")
    if xff.strip():
        return xff.split(",")[-1].strip()
    return request.client.host if request.client else "desconhecido"


def _https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return proto.split(",")[0].strip() == "https"
