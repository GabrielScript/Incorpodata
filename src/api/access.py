"""Shared access password: one password gates the whole API (and the API docs).

The password lives only in the env `ACCESS_PASSWORD` (Cloud Run), never in the repo. A correct
password sets an HttpOnly cookie with a signed token valid for `ACCESS_DAYS` days. The token
carries a fingerprint of the current password, so changing the env logs everyone out.

Gate rules (`trava_ativa`):
- `ACCESS_PASSWORD` set → gate on.
- Unset on Cloud Run (`K_SERVICE` is set there) → gate on with no valid password: fails closed,
  so a deploy that loses the env locks the app instead of opening it.
- Unset elsewhere (local dev, tests) → gate off.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response, status
from jose import JWTError, jwt
from pydantic import BaseModel, Field

from src.api import security

COOKIE = "incorpodata_acesso"
ACCESS_DAYS = 30
_SUB = "acesso"

# Paths that answer without the cookie: health check, the password endpoint itself and the
# public owner form (src/api/proprietarios.py; it only writes a pending offer, reads nothing).
CAMINHOS_LIVRES = frozenset({"/api/health", "/api/acesso", "/api/proprietarios/ofertas"})
# Prefixes behind the gate. The static frontend stays public (the repo is public anyway);
# it shows the password screen when the API says 401.
PREFIXOS_TRAVADOS = ("/api", "/docs", "/redoc", "/openapi.json")

# Brute-force brake: at most MAX_FALHAS wrong passwords per client IP per JANELA_S seconds.
MAX_FALHAS = 10
JANELA_S = 15 * 60


def _senha() -> str:
    """Configured password, read at call time (tests and env changes take effect)."""
    return os.getenv("ACCESS_PASSWORD", "").strip()


def trava_ativa() -> bool:
    return bool(_senha()) or bool(os.getenv("K_SERVICE"))


def caminho_travado(path: str) -> bool:
    if path in CAMINHOS_LIVRES:
        return False
    return any(path == p or path.startswith(p + "/") for p in PREFIXOS_TRAVADOS)


def senha_confere(tentativa: str | None) -> bool:
    senha = _senha()
    if not senha or not tentativa:
        return False
    return hmac.compare_digest(tentativa.strip().encode(), senha.encode())


def _impressao_senha() -> str:
    """Keyed fingerprint of the current password (not the password, not a plain hash)."""
    return hmac.new(security.JWT_SECRET.encode(), _senha().encode(), hashlib.sha256).hexdigest()[:32]


def cria_token_acesso() -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": _SUB,
        "pw": _impressao_senha(),
        "iat": now,
        "exp": now + timedelta(days=ACCESS_DAYS),
    }
    return jwt.encode(payload, security.JWT_SECRET, algorithm=security.JWT_ALG)


def token_acesso_valido(token: str | None) -> bool:
    if not token or not _senha():
        return False
    try:
        payload = jwt.decode(token, security.JWT_SECRET, algorithms=[security.JWT_ALG])
    except JWTError:
        return False
    if payload.get("sub") != _SUB:  # a user JWT from /api/auth is not an access token
        return False
    return hmac.compare_digest(str(payload.get("pw", "")), _impressao_senha())


def liberado(request: Request) -> bool:
    return not trava_ativa() or token_acesso_valido(request.cookies.get(COOKIE))


# ───────── brute-force brake (in memory, per instance) ─────────
class _Freio:
    def __init__(self, max_falhas: int, janela_s: float) -> None:
        self.max_falhas = max_falhas
        self.janela_s = janela_s
        self._falhas: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _limpa(self, ip: str, agora: float) -> deque[float]:
        fila = self._falhas.setdefault(ip, deque())
        while fila and agora - fila[0] > self.janela_s:
            fila.popleft()
        return fila

    def bloqueado(self, ip: str) -> bool:
        with self._lock:
            return len(self._limpa(ip, time.monotonic())) >= self.max_falhas

    def falhou(self, ip: str) -> None:
        with self._lock:
            agora = time.monotonic()
            self._limpa(ip, agora).append(agora)
            if len(self._falhas) > 10_000:  # bounded memory under a spray of IPs
                self._falhas = {k: v for k, v in self._falhas.items() if v}

    def zera(self, ip: str) -> None:
        with self._lock:
            self._falhas.pop(ip, None)


freio = _Freio(MAX_FALHAS, JANELA_S)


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


# ───────── routes ─────────
router = APIRouter(prefix="/api/acesso", tags=["acesso"])


class EstadoAcesso(BaseModel):
    liberado: bool


class EntradaAcesso(BaseModel):
    senha: str = Field(min_length=1, max_length=200)


@router.get("", response_model=EstadoAcesso)
def estado(request: Request) -> EstadoAcesso:
    return EstadoAcesso(liberado=liberado(request))


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
def entrar(body: EntradaAcesso, request: Request, response: Response) -> Response:
    ip = _ip_cliente(request)
    if freio.bloqueado(ip):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Espere 15 minutos e tente de novo.",
        )
    if not senha_confere(body.senha):
        freio.falhou(ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Senha incorreta.")
    freio.zera(ip)
    response.status_code = status.HTTP_204_NO_CONTENT
    response.set_cookie(
        COOKIE,
        cria_token_acesso(),
        max_age=ACCESS_DAYS * 24 * 3600,
        httponly=True,
        secure=_https(request),
        samesite="lax",
        path="/",
    )
    return response


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def sair(response: Response) -> Response:
    response.status_code = status.HTTP_204_NO_CONTENT
    response.delete_cookie(COOKIE, path="/")
    return response
