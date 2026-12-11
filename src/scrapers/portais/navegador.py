"""A real, visible Chromium window that opens one results page at a time, at a human pace.

Probe of 2026-12-10: headless Chromium gets a Cloudflare 403 on all four portals, while a
visible window on a home connection loads them normally. Limits kept on purpose: no CAPTCHA
solving, no stealth/fingerprint tricks, no IP rotation. A challenge page stops that portal
(`PortalBloqueado`); the run carries on with the others and the loader treats the blocked
portal as incomplete (nothing of it is deactivated).
"""
from __future__ import annotations

import random
import time
from types import TracebackType
from typing import Self

from playwright.sync_api import Browser, BrowserContext, Playwright, sync_playwright

from src.scrapers.portais.parse import pagina_bloqueada

PAUSA_MIN_S = 4.0   # pause between pages (random in [min, max]) — human pace
PAUSA_MAX_S = 8.0
ESPERA_RENDER_MS = 5000  # time for the Next.js page to stream its flight chunks
TIMEOUT_MS = 60000


class PortalBloqueado(RuntimeError):
    """The portal answered with a bot challenge instead of results."""


class Navegador:
    """Context manager around one visible Chromium window (minimised when the OS allows)."""

    def __init__(self, visivel: bool = True, pausa_s: tuple[float, float] = (PAUSA_MIN_S, PAUSA_MAX_S)) -> None:
        self._visivel = visivel
        self._pausa_s = pausa_s
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._ctx: BrowserContext | None = None
        self._ultima = 0.0

    def __enter__(self) -> Self:
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=not self._visivel, args=["--start-minimized"] if self._visivel else []
        )
        self._ctx = self._browser.new_context(locale="pt-BR")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._ctx is not None:
            self._ctx.close()
        if self._browser is not None:
            self._browser.close()
        if self._pw is not None:
            self._pw.stop()

    def _pausa(self) -> None:
        espera = random.uniform(*self._pausa_s) - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)

    def abrir(self, url: str) -> str:
        """HTML of the rendered page; raises PortalBloqueado on a challenge page."""
        assert self._ctx is not None, "use Navegador as a context manager"
        self._pausa()
        pagina = self._ctx.new_page()
        try:
            resp = pagina.goto(url, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
            pagina.wait_for_timeout(ESPERA_RENDER_MS)
            titulo = pagina.title()
            if pagina_bloqueada(titulo, resp.status if resp else None):
                raise PortalBloqueado(f"{titulo!r} (HTTP {resp.status if resp else '?'}) em {url}")
            return pagina.content()
        finally:
            pagina.close()
            self._ultima = time.monotonic()
