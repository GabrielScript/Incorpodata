"""Accounts per incorporadora and per landowner (DECISOES 29), with a session cookie.

Security mechanism:
- Passwords: bcrypt (security.py), 10–72 bytes, not the e-mail, not only digits.
- Incorporadora sign-up starts `pendente`: it sees nothing until Gabriel checks the CNPJ and
  approves it (`python -m src.ingest.contas --aprovar ID`). Owners are active at once but only
  reach their own panel (src/api/painel_proprietario.py); the app stays closed to them.
- Session: HttpOnly + SameSite=Lax (+ Secure on https) cookie with a signed token carrying the
  account id and `sessao_versao`, 7 days. Bumping the version or blocking the account ends every
  session; the gate rechecks the account through a 60 s in-process cache.
- Brute force: 10 failed logins per IP and 5 per e-mail per 15 min; one generic error whether or
  not the e-mail exists (and a dummy bcrypt check so the timing matches); 5 sign-ups per IP/hour.
- The token has its own audience, so it is never accepted as the old bearer token of /api/auth.
- No shared password any more (retired 2026-12-12): only accounts open the app.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.engine import Connection

from src.api import access, security
from src.api.access import _Freio, _https, _ip_cliente
from src.api.db import engine, get_conn

log = logging.getLogger("incorpodata.contas")

COOKIE = "incorpodata_sessao"
SESSAO_DIAS = 7
_AUD = "incorpodata-sessao"
# Version of the terms of use shown on sign-up (frontend `TERMOS_VERSAO`). Bump both together.
TERMOS_VERSAO = "v1-2026-12-12"

MAX_FALHAS_IP = 10
MAX_FALHAS_EMAIL = 5
JANELA_S = 15 * 60
freio_ip = _Freio(MAX_FALHAS_IP, JANELA_S)
freio_email = _Freio(MAX_FALHAS_EMAIL, JANELA_S)
freio_registro = _Freio(5, 60 * 60)

CACHE_S = 60.0
_DUMMY_HASH = security.hash_senha("senha-que-nao-existe-em-conta-alguma")


# ───────── pure rules ─────────
def cnpj_valido(cnpj: str | None) -> bool:
    """CNPJ with valid check digits (14 digits, not all equal)."""
    d = re.sub(r"\D", "", cnpj or "")
    if len(d) != 14 or d == d[0] * 14:
        return False

    def digito(base: str, pesos: list[int]) -> str:
        resto = sum(int(n) * p for n, p in zip(base, pesos)) % 11
        return "0" if resto < 2 else str(11 - resto)

    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    dv1 = digito(d[:12], p1)
    dv2 = digito(d[:12] + dv1, [6] + p1)
    return d[12:] == dv1 + dv2


def problema_senha(senha: str, email: str) -> str | None:
    """Why the password is refused, or None if it is acceptable."""
    if len(senha) < 10:
        return "a senha precisa de pelo menos 10 caracteres"
    if len(senha.encode()) > 72:
        return "a senha pode ter no máximo 72 bytes"
    if senha.strip().lower() == email.strip().lower():
        return "a senha não pode ser o e-mail"
    if senha.isdigit():
        return "a senha não pode ser só números"
    return None


def cria_token_sessao(conta_id: int, tipo: str, sessao_versao: int) -> str:
    agora = datetime.now(UTC)
    payload = {
        "sub": "sessao", "aud": _AUD, "cid": conta_id, "tipo": tipo, "sv": sessao_versao,
        "iat": agora, "exp": agora + timedelta(days=SESSAO_DIAS),
    }
    return jwt.encode(payload, security.JWT_SECRET, algorithm=security.JWT_ALG)


def le_token_sessao(token: str | None) -> tuple[int, int] | None:
    """(account id, session version) from a valid session token, else None."""
    if not token:
        return None
    try:
        p = jwt.decode(token, security.JWT_SECRET, algorithms=[security.JWT_ALG], audience=_AUD)
    except JWTError:
        return None
    if p.get("sub") != "sessao":
        return None
    try:
        return int(p["cid"]), int(p["sv"])
    except (KeyError, TypeError, ValueError):
        return None


# ───────── session lookup (used by the access gate) ─────────
@dataclass(frozen=True)
class ContaSessao:
    id: int
    tipo: str
    status: str
    nome: str | None
    empresa: str | None
    sessao_versao: int

    @property
    def abre_o_app(self) -> bool:
        return self.tipo == "incorporadora" and self.status == "ativo"


_cache: dict[int, tuple[float, ContaSessao | None]] = {}
_cache_lock = threading.Lock()


def limpa_cache(conta_id: int | None = None) -> None:
    with _cache_lock:
        if conta_id is None:
            _cache.clear()
        else:
            _cache.pop(conta_id, None)


def _busca_conta(conta_id: int) -> ContaSessao | None:
    with _cache_lock:
        hit = _cache.get(conta_id)
        if hit and hit[0] > time.monotonic():
            return hit[1]
    with engine().connect() as c:
        row = c.execute(
            text(
                "SELECT id, tipo, status, nome, empresa, sessao_versao FROM app.users "
                "WHERE id = :i AND ativo AND status <> 'bloqueado'"
            ),
            {"i": conta_id},
        ).mappings().first()
    conta = ContaSessao(**row) if row else None
    with _cache_lock:
        _cache[conta_id] = (time.monotonic() + CACHE_S, conta)
    return conta


def conta_da_requisicao(request: Request) -> ContaSessao | None:
    """The account behind the request's session cookie, if the session is still valid."""
    lido = le_token_sessao(request.cookies.get(COOKIE))
    if lido is None:
        return None
    conta = _busca_conta(lido[0])
    if conta is None or conta.sessao_versao != lido[1]:
        return None
    return conta


def libera_app(request: Request) -> bool:
    """Gate rule: no gate (local dev) or an approved incorporadora session."""
    if not access.trava_ativa():
        return True
    conta = conta_da_requisicao(request)
    return conta is not None and conta.abre_o_app


def exige_proprietario(request: Request) -> ContaSessao:
    conta = conta_da_requisicao(request)
    if conta is None or conta.tipo != "proprietario":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Entre com sua conta de proprietário.")
    return conta


def exige_incorporadora(request: Request) -> ContaSessao | None:
    """Approved incorporadora account; None only in local dev with the gate off."""
    conta = conta_da_requisicao(request)
    if conta is not None and conta.abre_o_app:
        return conta
    if not access.trava_ativa():
        return None
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Entre com a conta da incorporadora.")


# ───────── routes ─────────
router = APIRouter(prefix="/api/contas", tags=["contas"])


class RegistroIn(BaseModel):
    tipo: Literal["incorporadora", "proprietario"]
    nome: str = Field(min_length=3, max_length=120)
    email: EmailStr
    senha: str = Field(max_length=200)
    telefone: str = Field(max_length=30)
    empresa: str | None = Field(None, max_length=160)
    cnpj: str | None = Field(None, max_length=20)
    aceite_termos: bool
    termos_versao: str = Field(max_length=40)
    site: str | None = Field(None, max_length=200)  # honeypot

    @field_validator("nome", "empresa")
    @classmethod
    def _limpa(cls, v: str | None) -> str | None:
        return " ".join(v.split()) or None if v is not None else None

    @field_validator("telefone")
    @classmethod
    def _telefone(cls, v: str) -> str:
        d = re.sub(r"\D", "", v)
        if not 10 <= len(d) <= 13:
            raise ValueError("telefone com DDD, só números (10 a 13 dígitos)")
        return d

    @model_validator(mode="after")
    def _regras(self) -> RegistroIn:
        self.email = self.email.lower()
        if (p := problema_senha(self.senha, self.email)) is not None:
            raise ValueError(p)
        if not self.aceite_termos:
            raise ValueError("é preciso aceitar os termos de uso")
        if self.termos_versao != TERMOS_VERSAO:
            raise ValueError("os termos mudaram; recarregue a página")
        if self.tipo == "incorporadora":
            if not self.empresa or len(self.empresa) < 2:
                raise ValueError("informe o nome da incorporadora")
            if not cnpj_valido(self.cnpj):
                raise ValueError("CNPJ inválido")
            self.cnpj = re.sub(r"\D", "", self.cnpj or "")
        else:
            self.empresa = self.cnpj = None
        return self


class EntrarIn(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=1, max_length=200)


class ContaOut(BaseModel):
    id: int | None = None
    tipo: str
    status: str
    nome: str | None = None
    empresa: str | None = None


def _grava_cookie(response: Response, request: Request, conta_id: int, tipo: str, sv: int) -> None:
    response.set_cookie(
        COOKIE, cria_token_sessao(conta_id, tipo, sv), max_age=SESSAO_DIAS * 24 * 3600,
        httponly=True, secure=_https(request), samesite="lax", path="/",
    )


@router.post("/registro", status_code=status.HTTP_201_CREATED)
def registrar(
    body: RegistroIn, request: Request, response: Response, conn: Connection = Depends(get_conn)
) -> ContaOut:
    ip = _ip_cliente(request)
    if freio_registro.bloqueado(ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitos cadastros. Tente de novo em uma hora.")
    freio_registro.falhou(ip)
    if body.site:  # honeypot: look successful, store nothing
        return ContaOut(tipo=body.tipo, status="pendente")
    if conn.execute(text("SELECT 1 FROM app.users WHERE lower(email) = :e"), {"e": body.email}).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma conta com este e-mail. Use Entrar.")
    situacao = "pendente" if body.tipo == "incorporadora" else "ativo"
    row = conn.execute(
        text(
            """
            INSERT INTO app.users (email, senha_hash, nome, tipo, status, empresa, cnpj, telefone,
                                   termos_versao, termos_em, ultimo_login_em)
            VALUES (:email, :hash, :nome, :tipo, :status, :empresa, :cnpj, :telefone, :tv, now(), now())
            RETURNING id, sessao_versao
            """
        ),
        {
            "email": body.email, "hash": security.hash_senha(body.senha), "nome": body.nome,
            "tipo": body.tipo, "status": situacao, "empresa": body.empresa, "cnpj": body.cnpj,
            "telefone": body.telefone, "tv": body.termos_versao,
        },
    ).mappings().one()
    conn.commit()
    log.info("conta criada id=%s tipo=%s status=%s", row["id"], body.tipo, situacao)
    _grava_cookie(response, request, row["id"], body.tipo, row["sessao_versao"])
    return ContaOut(id=row["id"], tipo=body.tipo, status=situacao, nome=body.nome, empresa=body.empresa)


@router.post("/entrar", status_code=status.HTTP_204_NO_CONTENT)
def entrar(body: EntrarIn, request: Request, conn: Connection = Depends(get_conn)) -> Response:
    ip, email = _ip_cliente(request), body.email.lower()
    if freio_ip.bloqueado(ip) or freio_email.bloqueado(email):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Espere 15 minutos.")
    row = conn.execute(
        text(
            "SELECT id, tipo, senha_hash, sessao_versao FROM app.users "
            "WHERE lower(email) = :e AND ativo AND status <> 'bloqueado'"
        ),
        {"e": email},
    ).mappings().first()
    ok = security.verifica_senha(body.senha, row["senha_hash"] if row else _DUMMY_HASH)
    if row is None or not ok:
        freio_ip.falhou(ip)
        freio_email.falhou(email)
        log.warning("login falhou (ip=%s)", ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    freio_email.zera(email)
    conn.execute(text("UPDATE app.users SET ultimo_login_em = now() WHERE id = :i"), {"i": row["id"]})
    conn.commit()
    limpa_cache(row["id"])
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _grava_cookie(response, request, row["id"], row["tipo"], row["sessao_versao"])
    return response


@router.post("/sair", status_code=status.HTTP_204_NO_CONTENT)
def sair() -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(access.COOKIE_LEGADO, path="/")
    return response


@router.get("/eu")
def eu(request: Request) -> ContaOut:
    conta = conta_da_requisicao(request)
    if conta is not None:
        return ContaOut(id=conta.id, tipo=conta.tipo, status=conta.status, nome=conta.nome, empresa=conta.empresa)
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sem sessão.")
